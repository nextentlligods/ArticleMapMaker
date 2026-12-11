from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Sequence

from .config import PipelineConfig
from .models import ExtractedSeed, RawReference
from .pdf_parser import clean_doi

USER_AGENT = "ArticleMapMaker/2.0 (mailto:academic-research@uestc.edu.cn)"


def normalize_title(title: str) -> str:
    if not title:
        return ""
    cleaned = re.sub(r"[^\w\s]", " ", title)
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def short_openalex_id(raw_id: Optional[str]) -> Optional[str]:
    if not raw_id:
        return None
    s = str(raw_id).strip()
    m = re.search(r"\b(W\d+)\b", s, re.IGNORECASE)
    if m:
        return m.group(1).upper()
    return None


def _extract_work_fields(work: Dict[str, Any]) -> Dict[str, Any]:
    authorships = work.get("authorships") or []
    authors: List[str] = []
    for a in authorships:
        name = ((a or {}).get("author") or {}).get("display_name")
        if name:
            authors.append(name)

    primary_loc = work.get("primary_location") or {}
    source = primary_loc.get("source") or {}
    venue = source.get("display_name") or ""

    concepts = [
        c.get("display_name")
        for c in (work.get("concepts") or [])[:5]
        if isinstance(c, dict) and c.get("display_name")
    ]
    ref_works = [
        short_openalex_id(rw) or rw
        for rw in (work.get("referenced_works") or [])
        if rw
    ]

    return {
        "openalex_id": work.get("id"),
        "short_id": short_openalex_id(work.get("id")),
        "doi": clean_doi(work.get("doi")),
        "title": work.get("title") or work.get("display_name") or "",
        "authors": authors,
        "authors_text": ", ".join(authors),
        "year": work.get("publication_year"),
        "citation_count": int(work.get("cited_by_count") or 0),
        "referenced_works": ref_works,
        "concepts": concepts,
        "venue": venue,
    }


class OpenAlexClient:
    """MD5-cached OpenAlex client with strict online_lookup toggle and batch DOI/ID support."""

    def __init__(
        self,
        config: PipelineConfig,
        http_get_json: Optional[Callable[[str], Dict[str, Any]]] = None,
    ) -> None:
        self.config = config
        self._http_get_json = http_get_json or self._default_http_get_json

    def _cache_path(self, key: str) -> str:
        os.makedirs(self.config.cache_dir, exist_ok=True)
        digest = hashlib.md5(key.encode("utf-8")).hexdigest()
        return os.path.join(self.config.cache_dir, f"{digest}.json")

    def get_cached(self, key: str) -> Optional[Dict[str, Any]]:
        path = self._cache_path(key)
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def set_cached(self, key: str, value: Dict[str, Any]) -> None:
        path = self._cache_path(key)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=2)

    def _default_http_get_json(self, url: str) -> Dict[str, Any]:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _request_json(self, url: str) -> Optional[Dict[str, Any]]:
        if not self.config.online_lookup:
            return None
        try:
            data = self._http_get_json(url)
            if self.config.request_delay_sec > 0:
                time.sleep(self.config.request_delay_sec)
            return data
        except Exception:
            return None

    def fetch_by_doi(self, doi: str) -> Optional[Dict[str, Any]]:
        cleaned = clean_doi(doi)
        if not cleaned:
            return None
        cache_key = f"doi:{cleaned}"
        cached = self.get_cached(cache_key)
        if cached is not None:
            return cached
        if not self.config.online_lookup:
            return None

        encoded = urllib.parse.quote(f"https://doi.org/{cleaned}", safe="")
        url = f"https://api.openalex.org/works/{encoded}"
        data = self._request_json(url)
        if data and data.get("id"):
            extracted = _extract_work_fields(data)
            self.set_cached(cache_key, extracted)
            return extracted
        return None

    def fetch_by_arxiv(self, arxiv_id: str) -> Optional[Dict[str, Any]]:
        if not arxiv_id:
            return None
        clean_id = re.sub(r"v\d+$", "", arxiv_id.strip(), flags=re.IGNORECASE)
        cache_key = f"arxiv:{clean_id.lower()}"
        cached = self.get_cached(cache_key)
        if cached is not None:
            return cached
        if not self.config.online_lookup:
            return None

        # OpenAlex indexes arXiv DOIs as 10.48550/arxiv.<id>
        doi_res = self.fetch_by_doi(f"10.48550/arxiv.{clean_id}")
        if doi_res:
            self.set_cached(cache_key, doi_res)
            return doi_res

        url = f"https://api.openalex.org/works?search={urllib.parse.quote(clean_id)}&per_page=1"
        data = self._request_json(url)
        results = (data or {}).get("results") or []
        if results:
            extracted = _extract_work_fields(results[0])
            self.set_cached(cache_key, extracted)
            return extracted
        return None

    def fetch_by_title(self, title: str) -> Optional[Dict[str, Any]]:
        clean_title = normalize_title(title)
        if len(clean_title) < 5:
            return None
        # Support both raw title cache key (legacy compatibility) and normalized key
        cached = self.get_cached(title) or self.get_cached(f"title:{clean_title}")
        if cached is not None:
            return cached
        if not self.config.online_lookup:
            return None

        url = f"https://api.openalex.org/works?search={urllib.parse.quote(clean_title)}&per_page=1"
        data = self._request_json(url)
        results = (data or {}).get("results") or []
        if results:
            extracted = _extract_work_fields(results[0])
            self.set_cached(f"title:{clean_title}", extracted)
            return extracted
        return None

    def fetch_batch_by_dois(self, dois: Sequence[str]) -> Dict[str, Dict[str, Any]]:
        """Batch-fetch works by DOI, returning map {cleaned_doi: extracted_work}."""
        results_map: Dict[str, Dict[str, Any]] = {}
        missing: List[str] = []
        seen = set()

        for raw in dois:
            cleaned = clean_doi(raw)
            if not cleaned or cleaned in seen:
                continue
            seen.add(cleaned)
            cached = self.get_cached(f"doi:{cleaned}")
            if cached is not None:
                results_map[cleaned] = cached
            else:
                missing.append(cleaned)

        if not missing or not self.config.online_lookup:
            return results_map

        batch_size = min(50, max(1, self.config.openalex_batch_size))
        for start in range(0, len(missing), batch_size):
            chunk = missing[start : start + batch_size]
            filter_val = "|".join(f"https://doi.org/{d}" for d in chunk)
            url = (
                f"https://api.openalex.org/works"
                f"?filter=doi:{urllib.parse.quote(filter_val, safe='|:/')}&per_page={len(chunk)}"
            )
            data = self._request_json(url)
            for work in (data or {}).get("results") or []:
                extracted = _extract_work_fields(work)
                d = extracted.get("doi")
                if d:
                    self.set_cached(f"doi:{d}", extracted)
                    results_map[d] = extracted
        return results_map

    def fetch_batch_by_openalex_ids(self, work_ids: Sequence[str]) -> Dict[str, Dict[str, Any]]:
        """Batch-fetch works by OpenAlex short IDs (e.g. W12345)."""
        results_map: Dict[str, Dict[str, Any]] = {}
        missing: List[str] = []
        seen = set()

        for raw in work_ids:
            sid = short_openalex_id(raw)
            if not sid or sid in seen:
                continue
            seen.add(sid)
            cached = self.get_cached(f"oid:{sid}")
            if cached is not None:
                results_map[sid] = cached
            else:
                missing.append(sid)

        if not missing or not self.config.online_lookup:
            return results_map

        batch_size = min(50, max(1, self.config.openalex_batch_size))
        for start in range(0, len(missing), batch_size):
            chunk = missing[start : start + batch_size]
            filter_val = "|".join(chunk)
            url = (
                f"https://api.openalex.org/works"
                f"?filter=openalex:{urllib.parse.quote(filter_val, safe='|')}&per_page={len(chunk)}"
            )
            data = self._request_json(url)
            for work in (data or {}).get("results") or []:
                extracted = _extract_work_fields(work)
                sid = extracted.get("short_id")
                if sid:
                    self.set_cached(f"oid:{sid}", extracted)
                    results_map[sid] = extracted
        return results_map

    def enrich_seed(self, seed: ExtractedSeed, max_supplement_refs: int = 200) -> ExtractedSeed:
        """Enrich seed metadata and optionally supplement references via OpenAlex."""
        work: Optional[Dict[str, Any]] = None
        if seed.doi:
            work = self.fetch_by_doi(seed.doi)
        if work is None and seed.arxiv_id:
            work = self.fetch_by_arxiv(seed.arxiv_id)
        if work is None and seed.title:
            work = self.fetch_by_title(seed.title)

        if work:
            seed.openalex_id = work.get("openalex_id") or seed.openalex_id
            seed.doi = work.get("doi") or seed.doi
            if work.get("title"):
                seed.title = work["title"]
            if work.get("authors"):
                seed.authors = work["authors"]
                seed.authors_text = work.get("authors_text") or ", ".join(work["authors"])
            if work.get("year"):
                seed.year = work["year"]
            if work.get("venue"):
                seed.venue = work["venue"]
            seed.citation_count = int(work.get("citation_count") or seed.citation_count or 0)
            seed.concepts = list(work.get("concepts") or seed.concepts)
            seed.referenced_works = list(work.get("referenced_works") or seed.referenced_works)

        # Dual-track supplement: if local refs are missing (e.g. DOI/arXiv input or unparseable PDF)
        # and OpenAlex returned referenced_works, hydrate them in batches.
        if not seed.references and seed.referenced_works and self.config.online_lookup:
            ref_ids = seed.referenced_works[:max_supplement_refs]
            hydrated = self.fetch_batch_by_openalex_ids(ref_ids)
            supplemented: List[RawReference] = []
            for idx, rw in enumerate(ref_ids, 1):
                sid = short_openalex_id(rw)
                info = hydrated.get(sid or "")
                if info:
                    supplemented.append(
                        RawReference(
                            ref_id=idx,
                            raw_text=info.get("title") or rw,
                            authors=info.get("authors_text") or "",
                            title=info.get("title") or rw,
                            venue=info.get("venue") or "",
                            year=info.get("year"),
                            doi=info.get("doi"),
                            openalex_id=info.get("openalex_id"),
                            citation_count=int(info.get("citation_count") or 0),
                            referenced_works=list(info.get("referenced_works") or []),
                            concepts=list(info.get("concepts") or []),
                        )
                    )
            seed.references = supplemented

        return seed

    def enrich_references_across_seeds(self, seeds: Sequence[ExtractedSeed]) -> None:
        """Enrich all references across multiple seeds with DOI batching & title pre-deduplication."""
        all_refs: List[RawReference] = [ref for s in seeds for ref in s.references]
        if not all_refs:
            return

        # Pass 1: Batch fetch all references that carry a DOI
        dois = [ref.doi for ref in all_refs if ref.doi]
        doi_map = self.fetch_batch_by_dois(dois)

        # Pass 2: Pre-deduplicate remaining references by normalized title
        title_cache_local: Dict[str, Optional[Dict[str, Any]]] = {}

        for ref in all_refs:
            api_data: Optional[Dict[str, Any]] = None
            if ref.doi:
                cleaned = clean_doi(ref.doi)
                if cleaned and cleaned in doi_map:
                    api_data = doi_map[cleaned]

            if api_data is None and ref.arxiv_id:
                api_data = self.fetch_by_arxiv(ref.arxiv_id)

            if api_data is None and not ref.openalex_id:
                query_text = ref.title or ref.raw_text
                norm = normalize_title(query_text)
                if norm in title_cache_local:
                    api_data = title_cache_local[norm]
                else:
                    api_data = self.fetch_by_title(query_text)
                    title_cache_local[norm] = api_data

            if api_data:
                ref.openalex_id = api_data.get("openalex_id") or ref.openalex_id
                ref.doi = api_data.get("doi") or ref.doi
                if api_data.get("title"):
                    ref.title = api_data["title"]
                if api_data.get("authors_text") and not ref.authors:
                    ref.authors = api_data["authors_text"]
                if api_data.get("venue") and not ref.venue:
                    ref.venue = api_data["venue"]
                if api_data.get("year"):
                    ref.year = api_data["year"]
                ref.citation_count = int(api_data.get("citation_count") or ref.citation_count or 0)
                ref.referenced_works = list(api_data.get("referenced_works") or ref.referenced_works)
                ref.concepts = list(api_data.get("concepts") or ref.concepts)
