# Vertical Tracer-Bullet Tickets: Multi-Document Decoupled Engine

> **Spec Reference:** [SPEC_MULTI_DOC_ENGINE.md](./SPEC_MULTI_DOC_ENGINE.md)

## Dependency Graph

```text
T1 (Config & Models & Generic PDF Parser)
 ├──► T2 (Deduplication & OpenAlex Batch Enrichment)
 │     └──► T3 (Pointer-by-ID Graph Builder & Dynamic Clustering)
 │           └──► T4 (Multi-Input Pipeline, Python API, CLI & v1 Compatibility)
 │                 ├──► T5 (Optional Static Server & Generic Decoupled Web Viewer)
 │                 └──► T6 (End-to-End Integration Verification & Docs Update)
```

---

## Ticket T1: Config, Domain Models & Generic Multi-Format PDF Parser
- **Blocked by:** None
- **Deliverables:**
  - `article_map_maker/config.py`: `PipelineConfig` with `online_lookup: bool = True`, `fail_fast: bool = False`, `soft_limit: int = 20`, `max_papers: int = 50`, JSON load/save, CLI override merge, validation.
  - `article_map_maker/models.py`: `SeedInput`, `RawReference`, `ExtractedSeed`, `CanonicalPaper`.
  - `article_map_maker/pdf_parser.py`:
    - Backward-scan reference section detector (`References` / `Bibliography` / `Works Cited`, stopping before post-reference `Appendix`/`Supplementary`).
    - Multi-format entry splitter (`[1]`, `1.`, `1)`, and unnumbered Author-Year paragraphs).
    - Seed metadata extractor (title, DOI, arXiv ID, year, authors heuristic from first page / PDF info).
    - Safe UTF-8 handling on Windows.
- **Acceptance Criteria (TDD):**
  - Unit tests covering config defaults, JSON file loading, CLI precedence, `online_lookup`/`fail_fast` toggles, and validation errors.
  - Unit tests covering `[N]`, `N.`, `N)`, and unnumbered reference parsing + section boundary extraction (with post-reference appendix).
  - Legacy `scripts/extract_references.py` tests continue to pass 100%.

---

## Ticket T2: Cross-Paper Deduplication & OpenAlex Enrichment (Online/Offline + Batch)
- **Blocked by:** T1
- **Deliverables:**
  - `article_map_maker/enrichment.py`:
    - Preserve MD5 local cache (`cache_dir`).
    - Respect `config.online_lookup` (`False` => zero network calls, deterministic offline fallback).
    - Support DOI lookup, arXiv lookup, title search, and OpenAlex batch DOI filter (`filter=doi:...|...`, chunked by `openalex_batch_size`).
    - Seed resolution: enrich seed metadata & supplement missing seed references when `online_lookup=True`.
  - `article_map_maker/deduplication.py`:
    - Canonical ID cascade (`W...` > `doi:...` > normalized title+year `local:...`).
    - Cross-seed entity merging (preserving `is_seed`, `source_files`, richest metadata, unioned `referenced_works`).
- **Acceptance Criteria (TDD):**
  - Unit tests verifying `online_lookup=False` makes zero HTTP requests.
  - Unit tests verifying DOI batching & caching with mocked HTTP responses.
  - Unit tests verifying two seeds sharing a reference (by OpenAlex ID, DOI, or normalized title) collapse into a single canonical entity, and a seed citing another seed merges cleanly with `is_seed=True`.

---

## Ticket T3: Normalized Pointer-by-ID Graph Builder & Dynamic Clustering
- **Blocked by:** T2
- **Deliverables:**
  - `article_map_maker/graph_builder.py`:
    - Build unified graph with all canonical papers.
    - Populate bidirectional pointer arrays: `cites[]`, `cited_by[]`, `cited_by_seeds[]`, `coupled_with[{id, weight}]`.
    - Identify seed-to-seed citations explicitly in stats and pointers.
    - Inverted-index bibliographic coupling (O(shared pairs), filtered by `coupling_threshold`, capped per paper by `max_coupled_per_paper`).
    - Dynamic community detection (`greedy_modularity_communities`) + concept-based automatic cluster naming (zero domain hardcoding).
    - Export strict `schema_version: "2.0"` dict.
- **Acceptance Criteria (TDD):**
  - Pointer invariant test suite verifying:
    1. Every ID in `seeds`, `cites`, `cited_by`, `cited_by_seeds`, `coupled_with`, `clusters` exists in `papers`.
    2. `B in papers[A].cites` iff `A in papers[B].cited_by`.
    3. `seed_citation_count == len(cited_by_seeds)` and matches actual seed citations.
    4. `coupled_with` is symmetric with no self-loops.
  - Inverted-index coupling matches brute-force Jaccard results exactly.
  - Dynamic clusters produce non-empty domain-neutral labels.

---

## Ticket T4: Multi-Input Pipeline Orchestrator, Public Python API & CLI
- **Blocked by:** T3
- **Deliverables:**
  - `article_map_maker/pipeline.py` & `article_map_maker/__init__.py`:
    - `build_literature_graph(inputs, config=None)` returning the v2.0 dict and optionally writing `output_path`.
    - Input discovery for `--pdfs`, `--pdf-dir` (optional `--recursive`), `--doi`, `--arxiv`.
    - Soft limit warning (`len(inputs) > config.soft_limit`) and hard cap enforcement (`len(inputs) > config.max_papers` raises `ValueError` unless increased).
    - Per-paper error handling controlled strictly by `config.fail_fast` (`False` logs & records in `meta.failed_inputs`; `True` aborts immediately).
  - `run_pipeline.py`:
    - Default behavior for v2 multi-input flags (`--pdfs`, `--pdf-dir`, `--doi`, `--arxiv`, `--config`, `--offline`/`--online`, `--fail-fast`/`--no-fail-fast`, `--max-papers`, `-o`/`--output`): **pure data output, does NOT launch browser**.
    - Optional `--serve --input <json> --port <N>`.
    - Full backward compatibility for v1 flags (`--pdf`, `--all`, `--extract`, `--enrich`, `--graph`, `--skip-enrich`) and `scripts/*.py`.
  - Sample `config.example.json` in repo root.
- **Acceptance Criteria (TDD):**
  - Tests for soft-limit warning, hard-limit rejection, `--max-papers` override.
  - Tests for `fail_fast=False` (skips broken PDF, records `failed_inputs`, succeeds) vs `fail_fast=True` (raises error).
  - Tests for `--pdf-dir` scanning, `--pdfs` multi-file execution, and Python API `build_literature_graph`.
  - All 9 legacy tests pass without modification.

---

## Ticket T5: Optional Static Server & Generic Decoupled Web Viewer
- **Blocked by:** T4
- **Deliverables:**
  - `article_map_maker/server.py`: Optional HTTP server serving `web/` and exposing the target `--input <graph.json>` cleanly at `/api/graph.json` without mutating or coupling into `web/data/`.
  - `web/js/graph_adapter.js`:
    - Auto-detects v2.0 pointer JSON (`schema_version === "2.0"` / `papers` map) and legacy v1.0 `{nodes, links}`.
    - Applies client-side Graph Budget pruning (`maxNodes=300`, `maxEdges=1500`), always preserving 100% of seeds, then prioritizing `seed_citation_count`, `pagerank`, and `citations`.
  - `web/index.html`, `web/css/style.css`, `web/js/app.js`, `web/js/network_view.js`, `web/js/timeline_view.js`, `web/js/sidebar.js`:
    - Remove all `PhononCiteNet` / `ChemRxiv 2026` / hardcoded phonon cluster strings.
    - Add **Load JSON** button + drag-and-drop overlay so users can open any exported JSON directly in the browser.
    - Add Seed filter selector + render budget controls (Max Nodes slider) + live badge (`Showing X / Y papers · Z seeds`).
    - Multi-seed styling (distinct star/halo for `is_seed`, co-citation indicator for shared references).
    - Fix `timeline_view.js` node lookup from O(N) `.find()` to O(1) `Map` and dynamic year range.
    - Upgrade `sidebar.js` to show `Cited by K/M seeds`, separate `Cites` / `Cited By` / `Coupled` relations.
- **Acceptance Criteria:**
  - Node.js / Python verification of `graph_adapter.js` v2.0 adaptation, v1.0 fallback, and budget pruning invariants (or headless check).
  - Static server smoke test (`--serve --input <json>`) returns HTTP 200 for `/` and `/api/graph.json`.

---

## Ticket T6: Full Verification, Cleanup & Documentation Sync
- **Blocked by:** T5
- **Deliverables:**
  - Run complete `pytest tests/ -v` (legacy + all new v2 tests).
  - Verify `run_pipeline.py --help`, offline multi-PDF run, and `--serve` smoke probe.
  - Update `README.md` and `GEMINI.md` to document v2.0 multi-document API, Pointer-by-ID JSON schema, `config.json`, and decoupled web viewer.
