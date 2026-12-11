from __future__ import annotations

import hashlib
import re
from typing import Dict, List, Optional, Sequence, Tuple

from .enrichment import normalize_title, short_openalex_id
from .models import CanonicalPaper, ExtractedSeed, RawReference
from .pdf_parser import clean_doi


def compute_canonical_id(
    openalex_id: Optional[str] = None,
    doi: Optional[str] = None,
    title: Optional[str] = None,
    year: Optional[int] = None,
    fallback_key: str = "",
) -> str:
    """Deterministic canonical ID priority cascade: OpenAlex W-ID > DOI > normalized title+year."""
    sid = short_openalex_id(openalex_id)
    if sid:
        return sid

    cleaned_doi = clean_doi(doi)
    if cleaned_doi:
        return f"doi:{cleaned_doi}"

    norm_title = normalize_title(title or "")
    if len(norm_title) >= 8:
        basis = f"{norm_title}|{year or ''}"
        digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:12]
        return f"local:{digest}"

    basis = fallback_key or norm_title or "unknown"
    digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:12]
    return f"local:{digest}"


def _id_strength(cid: str) -> int:
    if cid.startswith("W"):
        return 3
    if cid.startswith("doi:"):
        return 2
    return 1


def _parse_author_list(authors_text: str) -> List[str]:
    if not authors_text:
        return []
    parts = [p.strip() for p in re.split(r",|;|\band\b", authors_text) if p.strip()]
    return parts


def _merge_unique_str(existing: List[str], incoming: Sequence[str]) -> List[str]:
    seen = set(existing)
    result = list(existing)
    for item in incoming:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


class PaperRegistry:
    """Cross-paper deduplication and entity consolidation registry.

    Maintains secondary indices on OpenAlex ID, DOI, and normalized title so papers
    matched across different seeds collapse into one canonical entity even when one
    occurrence carries stronger identifiers than another.
    """

    def __init__(self) -> None:
        self._papers: Dict[str, CanonicalPaper] = {}
        self._aliases: Dict[str, str] = {}
        self._idx_oid: Dict[str, str] = {}
        self._idx_doi: Dict[str, str] = {}
        self._idx_title_year: Dict[str, str] = {}
        self._idx_title: Dict[str, str] = {}

    def resolve(self, cid: str) -> str:
        cur = cid
        visited = set()
        while cur in self._aliases and cur not in visited:
            visited.add(cur)
            cur = self._aliases[cur]
        return cur

    def _lookup_existing(
        self,
        openalex_id: Optional[str],
        doi: Optional[str],
        title: str,
        year: Optional[int],
    ) -> Optional[str]:
        sid = short_openalex_id(openalex_id)
        if sid and sid in self._idx_oid:
            return self.resolve(self._idx_oid[sid])

        cleaned_doi = clean_doi(doi)
        if cleaned_doi and cleaned_doi in self._idx_doi:
            return self.resolve(self._idx_doi[cleaned_doi])

        norm_t = normalize_title(title)
        if len(norm_t) >= 12:
            if year is not None:
                ty_key = f"{norm_t}|{year}"
                if ty_key in self._idx_title_year:
                    return self.resolve(self._idx_title_year[ty_key])
            # Match by normalized title alone when title is sufficiently specific
            if len(norm_t) >= 20 and norm_t in self._idx_title:
                existing_id = self.resolve(self._idx_title[norm_t])
                existing = self._papers.get(existing_id)
                if existing and (existing.year is None or year is None or existing.year == year):
                    return existing_id
        return None

    def _index_paper(self, paper: CanonicalPaper) -> None:
        cid = paper.canonical_id
        sid = short_openalex_id(paper.openalex_id)
        if sid:
            self._idx_oid[sid] = cid
        cleaned_doi = clean_doi(paper.doi)
        if cleaned_doi:
            self._idx_doi[cleaned_doi] = cid
        norm_t = normalize_title(paper.title)
        if len(norm_t) >= 12:
            if paper.year is not None:
                self._idx_title_year[f"{norm_t}|{paper.year}"] = cid
            if len(norm_t) >= 20:
                self._idx_title[norm_t] = cid

    def _merge_into(self, target: CanonicalPaper, incoming: CanonicalPaper) -> CanonicalPaper:
        # Promote canonical_id if incoming carries a stronger identifier
        if _id_strength(incoming.canonical_id) > _id_strength(target.canonical_id):
            old_id = target.canonical_id
            new_id = incoming.canonical_id
            if new_id in self._papers and new_id != old_id:
                # Merge target into already-existing stronger node
                other = self._papers[new_id]
                self._aliases[old_id] = new_id
                del self._papers[old_id]
                return self._merge_into(other, target)
            del self._papers[old_id]
            target.canonical_id = new_id
            self._papers[new_id] = target
            self._aliases[old_id] = new_id

        target.is_seed = target.is_seed or incoming.is_seed
        target.hop = 0 if target.is_seed else min(target.hop, incoming.hop)
        target.source_files = _merge_unique_str(target.source_files, incoming.source_files)

        if len(incoming.title) > len(target.title):
            target.title = incoming.title
        if len(incoming.authors) > len(target.authors):
            target.authors = list(incoming.authors)
            target.authors_text = incoming.authors_text or ", ".join(incoming.authors)
        elif not target.authors_text and incoming.authors_text:
            target.authors_text = incoming.authors_text
            target.authors = _parse_author_list(incoming.authors_text)

        if not target.venue and incoming.venue:
            target.venue = incoming.venue
        if target.year is None and incoming.year is not None:
            target.year = incoming.year
        if not target.doi and incoming.doi:
            target.doi = clean_doi(incoming.doi)
        if not target.arxiv_id and incoming.arxiv_id:
            target.arxiv_id = incoming.arxiv_id
        if not target.openalex_id and incoming.openalex_id:
            target.openalex_id = incoming.openalex_id

        target.citation_count = max(target.citation_count, incoming.citation_count)
        target.concepts = _merge_unique_str(target.concepts, incoming.concepts)
        target.referenced_works = _merge_unique_str(target.referenced_works, incoming.referenced_works)
        target.raw_texts = _merge_unique_str(target.raw_texts, incoming.raw_texts)
        for rid in incoming.local_ref_ids:
            if rid not in target.local_ref_ids:
                target.local_ref_ids.append(rid)

        self._index_paper(target)
        return target

    def register_paper(self, paper: CanonicalPaper) -> str:
        existing_id = self._lookup_existing(
            openalex_id=paper.openalex_id,
            doi=paper.doi,
            title=paper.title,
            year=paper.year,
        )
        if existing_id is None and paper.canonical_id in self._papers:
            existing_id = paper.canonical_id

        if existing_id is not None:
            merged = self._merge_into(self._papers[existing_id], paper)
            return merged.canonical_id

        self._papers[paper.canonical_id] = paper
        self._index_paper(paper)
        return paper.canonical_id

    def register_seed(self, seed: ExtractedSeed) -> str:
        cid = compute_canonical_id(
            openalex_id=seed.openalex_id,
            doi=seed.doi,
            title=seed.title,
            year=seed.year,
            fallback_key=f"seed:{seed.source}",
        )
        authors = list(seed.authors) if seed.authors else _parse_author_list(seed.authors_text)
        paper = CanonicalPaper(
            canonical_id=cid,
            is_seed=True,
            hop=0,
            source_files=[seed.source],
            title=seed.title,
            authors=authors,
            authors_text=seed.authors_text or ", ".join(authors),
            venue=seed.venue,
            year=seed.year,
            doi=clean_doi(seed.doi),
            arxiv_id=seed.arxiv_id,
            openalex_id=seed.openalex_id,
            citation_count=seed.citation_count,
            concepts=list(seed.concepts),
            referenced_works=[short_openalex_id(rw) or rw for rw in seed.referenced_works],
        )
        return self.register_paper(paper)

    def register_reference(self, ref: RawReference, hop: int = 1) -> str:
        cid = compute_canonical_id(
            openalex_id=ref.openalex_id,
            doi=ref.doi,
            title=ref.title or ref.raw_text,
            year=ref.year,
            fallback_key=f"ref:{ref.raw_text}",
        )
        authors = _parse_author_list(ref.authors)
        paper = CanonicalPaper(
            canonical_id=cid,
            is_seed=False,
            hop=hop,
            source_files=[],
            title=ref.title or ref.raw_text,
            authors=authors,
            authors_text=ref.authors or ", ".join(authors),
            venue=ref.venue,
            year=ref.year,
            doi=clean_doi(ref.doi),
            arxiv_id=ref.arxiv_id,
            openalex_id=ref.openalex_id,
            citation_count=ref.citation_count,
            concepts=list(ref.concepts),
            referenced_works=[short_openalex_id(rw) or rw for rw in ref.referenced_works],
            raw_texts=[ref.raw_text] if ref.raw_text else [],
            local_ref_ids=[ref.ref_id],
        )
        return self.register_paper(paper)

    def lookup_by_openalex_id(self, openalex_id: str) -> Optional[str]:
        sid = short_openalex_id(openalex_id)
        if sid and sid in self._idx_oid:
            return self.resolve(self._idx_oid[sid])
        return None

    def get_papers(self) -> Dict[str, CanonicalPaper]:
        return dict(self._papers)

    def build_corpus(
        self, seeds: Sequence[ExtractedSeed]
    ) -> Tuple[Dict[str, CanonicalPaper], List[str], List[Tuple[str, str]]]:
        """Register all seeds and references, returning canonical papers, seed IDs, and seed->ref citation pairs."""
        raw_seed_ids: List[str] = []
        raw_pairs: List[Tuple[str, str]] = []

        for seed in seeds:
            sid = self.register_seed(seed)
            raw_seed_ids.append(sid)
            for ref in seed.references:
                rid = self.register_reference(ref)
                raw_pairs.append((sid, rid))

        # Resolve any promoted aliases to final canonical IDs
        final_seeds: List[str] = []
        seen_seeds = set()
        for sid in raw_seed_ids:
            resolved = self.resolve(sid)
            if resolved not in seen_seeds:
                seen_seeds.add(resolved)
                final_seeds.append(resolved)

        final_pairs: List[Tuple[str, str]] = []
        seen_pairs = set()
        for src, tgt in raw_pairs:
            r_src = self.resolve(src)
            r_tgt = self.resolve(tgt)
            if r_src == r_tgt:
                continue
            if (r_src, r_tgt) not in seen_pairs:
                seen_pairs.add((r_src, r_tgt))
                final_pairs.append((r_src, r_tgt))

        return dict(self._papers), final_seeds, final_pairs
