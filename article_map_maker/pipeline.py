from __future__ import annotations

import json
import os
from typing import Any, Callable, Dict, List, Optional, Sequence, Union

from .config import PipelineConfig
from .deduplication import PaperRegistry
from .enrichment import OpenAlexClient
from .graph_builder import assemble_pointer_graph
from .models import ExtractedSeed, SeedInput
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

    # Consolidate cross-seed entities
    registry = PaperRegistry()
    papers, seed_ids, seed_to_ref_pairs = registry.build_corpus(extracted_seeds)

    # Assemble normalized v2.0 Pointer-by-ID JSON
    graph_doc = assemble_pointer_graph(
        papers=papers,
        seed_ids=seed_ids,
        seed_to_ref_pairs=seed_to_ref_pairs,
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
