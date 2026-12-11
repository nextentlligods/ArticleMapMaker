from __future__ import annotations

import json
import os
from typing import Any, Callable, Dict, List, Optional, Sequence, Union

from .config import PipelineConfig
from .deduplication import PaperRegistry
from .enrichment import OpenAlexClient, short_openalex_id
from .graph_builder import assemble_pointer_graph
from .models import ExtractedSeed, RawReference, SeedInput
from .pdf_parser import clean_doi, extract_seed_from_pdf


def discover_seed_inputs(
    pdfs: Optional[Sequence[str]] = None,
    pdf_dir: Optional[str] = None,
    recursive: bool = False,
    dois: Optional[Sequence[str]] = None,
    arxiv_ids: Optional[Sequence[str]] = None,
) -> List[SeedInput]:
    """Collect and deduplicate SeedInput items from CLI/API sources."""
    inputs: List[SeedInput] = []
    seen = set()

    def _add(source: str, kind: str) -> None:
        key = (kind, os.path.normpath(source) if kind == "pdf" else source.strip().lower())
        if key not in seen:
            seen.add(key)
            inputs.append(SeedInput(source=source, kind=kind))

    for p in pdfs or []:
        if p and p.strip():
            _add(p.strip(), "pdf")

    if pdf_dir:
        if not os.path.isdir(pdf_dir):
            raise FileNotFoundError(f"PDF directory not found: {pdf_dir}")
        if recursive:
            for root, _, files in os.walk(pdf_dir):
                for fname in sorted(files):
                    if fname.lower().endswith(".pdf"):
                        _add(os.path.join(root, fname), "pdf")
        else:
            for fname in sorted(os.listdir(pdf_dir)):
                fpath = os.path.join(pdf_dir, fname)
                if os.path.isfile(fpath) and fname.lower().endswith(".pdf"):
                    _add(fpath, "pdf")

    for d in dois or []:
        if d and d.strip():
            _add(d.strip(), "doi")

    for a in arxiv_ids or []:
        if a and a.strip():
            _add(a.strip(), "arxiv")

    return inputs


def _normalize_inputs(inputs: Sequence[Union[SeedInput, str]]) -> List[SeedInput]:
    normalized: List[SeedInput] = []
    for item in inputs:
        if isinstance(item, SeedInput):
            normalized.append(item)
        elif isinstance(item, str):
            normalized.append(SeedInput(source=item, kind="pdf"))
        else:
            raise TypeError(f"Expected SeedInput or str path, got {type(item).__name__}")
    return normalized


def _extract_single_seed(
    seed_input: SeedInput,
    client: OpenAlexClient,
    pdf_extractor: Callable[[str], ExtractedSeed],
) -> ExtractedSeed:
    if seed_input.kind == "pdf":
        seed = pdf_extractor(seed_input.source)
        seed = client.enrich_seed(seed)
        return seed

    if seed_input.kind == "doi":
        cleaned = clean_doi(seed_input.source) or seed_input.source
        seed = ExtractedSeed(
            source=seed_input.source,
            kind="doi",
            title=cleaned,
            doi=cleaned,
        )
        seed = client.enrich_seed(seed)
        if not seed.openalex_id and not seed.references:
            raise RuntimeError(
                f"Could not resolve DOI '{seed_input.source}' (online_lookup={client.config.online_lookup})"
            )
        return seed

    if seed_input.kind == "arxiv":
        seed = ExtractedSeed(
            source=seed_input.source,
            kind="arxiv",
            title=f"arXiv:{seed_input.source}",
            arxiv_id=seed_input.source,
        )
        seed = client.enrich_seed(seed)
        if not seed.openalex_id and not seed.references:
            raise RuntimeError(
                f"Could not resolve arXiv ID '{seed_input.source}' (online_lookup={client.config.online_lookup})"
            )
        return seed

    raise ValueError(f"Unsupported SeedInput kind: {seed_input.kind}")


def _expand_citation_hops(
    registry: PaperRegistry,
    citation_pairs: List[tuple],
    oa_client: OpenAlexClient,
    cfg: PipelineConfig,
    warnings: List[str],
) -> List[tuple]:
    """Iteratively expand hop-2..hop-N references via OpenAlex batch ID lookup with budget protection."""
    if cfg.citation_depth <= 1:
        return citation_pairs

    if cfg.citation_depth > 2:
        warnings.append(
            f"citation_depth={cfg.citation_depth} can grow exponentially; "
            f"capped by max_expanded_papers={cfg.max_expanded_papers}."
        )
    if not cfg.online_lookup:
        warnings.append(
            f"citation_depth={cfg.citation_depth} requested with online_lookup=False; "
            f"only locally cached OpenAlex referenced works will be expanded."
        )

    pair_set = set(citation_pairs)
    all_pairs = list(citation_pairs)
    expanded_total = 0

    for current_hop in range(1, cfg.citation_depth):
        next_hop = current_hop + 1
        current_papers = registry.get_papers()

        # Prioritize frontier papers with highest global citation_count and deterministic ID tie-break
        frontier = [
            p
            for p in current_papers.values()
            if p.hop == current_hop and p.referenced_works
        ]
        if not frontier:
            break

        frontier.sort(key=lambda p: (-int(p.citation_count or 0), p.canonical_id))

        pending_links: List[tuple] = []
        ids_to_fetch: List[str] = []
        ids_to_fetch_set = set()
        cap_hit = False

        for src_paper in frontier:
            src_cid = registry.resolve(src_paper.canonical_id)
            ref_slice = src_paper.referenced_works[: cfg.max_refs_per_expansion]
            for rw in ref_slice:
                rw_short = short_openalex_id(rw)
                if not rw_short:
                    continue

                existing_cid = registry.lookup_by_openalex_id(rw_short)
                if existing_cid:
                    if existing_cid != src_cid and (src_cid, existing_cid) not in pair_set:
                        pair_set.add((src_cid, existing_cid))
                        all_pairs.append((src_cid, existing_cid))
                    continue

                if rw_short not in ids_to_fetch_set:
                    if expanded_total + len(ids_to_fetch) >= cfg.max_expanded_papers:
                        cap_hit = True
                        continue
                    ids_to_fetch_set.add(rw_short)
                    ids_to_fetch.append(rw_short)

                pending_links.append((src_cid, rw_short))

        if not ids_to_fetch:
            if cap_hit:
                warnings.append(
                    f"Reached max_expanded_papers cap ({cfg.max_expanded_papers}) during hop-{next_hop} expansion."
                )
            break

        hydrated = oa_client.fetch_batch_by_openalex_ids(ids_to_fetch)
        short_to_cid: Dict[str, str] = {}

        for idx, sid in enumerate(ids_to_fetch, 1):
            info = hydrated.get(sid)
            if not info:
                continue
            ref_obj = RawReference(
                ref_id=idx,
                raw_text=info.get("title") or sid,
                authors=info.get("authors_text") or "",
                title=info.get("title") or sid,
                venue=info.get("venue") or "",
                year=info.get("year"),
                doi=info.get("doi"),
                openalex_id=info.get("openalex_id") or f"https://openalex.org/{sid}",
                citation_count=int(info.get("citation_count") or 0),
                referenced_works=list(info.get("referenced_works") or []),
                concepts=list(info.get("concepts") or []),
            )
            new_cid = registry.register_reference(ref_obj, hop=next_hop)
            short_to_cid[sid] = new_cid
            expanded_total += 1

        for src_cid, rw_short in pending_links:
            tgt_cid = short_to_cid.get(rw_short) or registry.lookup_by_openalex_id(rw_short)
            if not tgt_cid:
                continue
            r_src = registry.resolve(src_cid)
            r_tgt = registry.resolve(tgt_cid)
            if r_src != r_tgt and (r_src, r_tgt) not in pair_set:
                pair_set.add((r_src, r_tgt))
                all_pairs.append((r_src, r_tgt))

        if cap_hit:
            warnings.append(
                f"Reached max_expanded_papers cap ({cfg.max_expanded_papers}) during hop-{next_hop} expansion."
            )
            break

    # Final pass: resolve any aliases introduced during multi-hop merges
    resolved_pairs: List[tuple] = []
    seen_final = set()
    for s, t in all_pairs:
        rs = registry.resolve(s)
        rt = registry.resolve(t)
        if rs != rt and (rs, rt) not in seen_final:
            seen_final.add((rs, rt))
            resolved_pairs.append((rs, rt))
    return resolved_pairs


def build_literature_graph(
    inputs: Sequence[Union[SeedInput, str]],
    config: Optional[PipelineConfig] = None,
    write_output: bool = True,
    client: Optional[OpenAlexClient] = None,
    pdf_extractor: Optional[Callable[[str], ExtractedSeed]] = None,
) -> Dict[str, Any]:
    """Run the decoupled multi-document literature graph engine and return v2.0 pointer JSON.

    This is the primary cross-project Python API. It performs NO web-server side effects.
    """
    cfg = config or PipelineConfig()
    cfg.validate()
    extractor = pdf_extractor or extract_seed_from_pdf

    seed_inputs = _normalize_inputs(inputs)
    if not seed_inputs:
        raise ValueError("No literature inputs provided. Pass at least one PDF, DOI, or arXiv ID.")

    warnings: List[str] = []
    if len(seed_inputs) > cfg.max_papers:
        raise ValueError(
            f"Input count ({len(seed_inputs)}) exceeds max_papers limit ({cfg.max_papers}). "
            f"Override via PipelineConfig(max_papers=...) or CLI --max-papers."
        )
    if len(seed_inputs) > cfg.soft_limit:
        warnings.append(
            f"Input count ({len(seed_inputs)}) exceeds recommended soft_limit ({cfg.soft_limit}); "
            f"un-cached online enrichment may take several minutes."
        )

    oa_client = client or OpenAlexClient(cfg)
    extracted_seeds: List[ExtractedSeed] = []
    failed_inputs: List[Dict[str, Any]] = []

    for seed_in in seed_inputs:
        try:
            extracted = _extract_single_seed(seed_in, oa_client, extractor)
            if not extracted.references:
                warnings.append(
                    f"Input '{seed_in.source}' yielded 0 references; kept as seed node."
                )
            extracted_seeds.append(extracted)
        except Exception as exc:
            if cfg.fail_fast:
                raise
            failed_inputs.append(
                {
                    "source": seed_in.source,
                    "kind": seed_in.kind,
                    "error": str(exc),
                }
            )
            warnings.append(f"Skipped failed input '{seed_in.source}': {exc}")

    # Batch enrich references across all successfully extracted seeds
    oa_client.enrich_references_across_seeds(extracted_seeds)

    # Consolidate cross-seed entities (Hop 0 + Hop 1)
    registry = PaperRegistry()
    _, seed_ids, citation_pairs = registry.build_corpus(extracted_seeds)

    # Optional multi-hop expansion (Hop 2 .. Hop citation_depth)
    citation_pairs = _expand_citation_hops(
        registry=registry,
        citation_pairs=citation_pairs,
        oa_client=oa_client,
        cfg=cfg,
        warnings=warnings,
    )
    papers = registry.get_papers()
    seed_ids = list(dict.fromkeys(registry.resolve(sid) for sid in seed_ids))

    # Assemble normalized v2.0 Pointer-by-ID JSON
    graph_doc = assemble_pointer_graph(
        papers=papers,
        seed_ids=seed_ids,
        seed_to_ref_pairs=citation_pairs,
        config=cfg,
        input_count=len(seed_inputs),
        succeeded_inputs=len(extracted_seeds),
        failed_inputs=failed_inputs,
        warnings=warnings,
    )

    if write_output and cfg.output_path:
        out_dir = os.path.dirname(os.path.abspath(cfg.output_path))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        with open(cfg.output_path, "w", encoding="utf-8") as f:
            json.dump(graph_doc, f, indent=2, ensure_ascii=False)

    return graph_doc
