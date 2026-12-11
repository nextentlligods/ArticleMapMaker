# Technical Specification: Multi-Document Decoupled Literature Graph Engine (v2.0)

> **Status:** Approved via `/grill-me` Design Tree Interview  
> **Scope:** Upgrade `ArticleMapMaker` from a single-preprint script into a domain-agnostic, multi-document citation graph engine decoupled from an optional generic static web viewer.

---

## 1. Domain Glossary

| Term | Definition |
|---|---|
| **Seed Input (`SeedInput`)** | A user-supplied source item representing a target paper (`kind`: `"pdf"`, `"doi"`, `"arxiv"`). |
| **Seed Paper** | A canonical paper entity in the graph that originated from a `SeedInput` (`is_seed: true`, `hop: 0`). Multiple seeds coexist in one unified graph. |
| **Canonical Paper Entity (`PaperNode`)** | A deduplicated scholarly work stored once in the `papers` dictionary and uniquely addressed by a stable `canonical_id` (e.g., OpenAlex ID `W...`, normalized DOI `doi:...`, or deterministic offline fingerprint `local:...`). |
| **Pointer-by-ID Adjacency Graph** | A normalized JSON graph representation where `papers` is an ID-keyed map (`dict[str, PaperNode]`) and every `PaperNode` stores direct ID-pointer arrays (`cites`, `cited_by`, `coupled_with`, `cited_by_seeds`) to same-type entities—mirroring C++ multi-pointer structs with O(1) lookup and zero metadata duplication. |
| **Co-citation / Shared Reference** | A paper referenced by 2 or more Seed Papers (`metrics.seed_citation_count >= 2`). |
| **Seed-to-Seed Citation** | A direct citation where Seed A cites Seed B; represented naturally in `papers[A].cites` and `papers[B].cited_by`. |
| **Graph Budget (View Pruning)** | Client-side / view-adapter node and edge capping (default 300 nodes / 1500 edges) applied *only* during visualization so the exported JSON remains 100% lossless. |

---

## 2. Architecture Decision Records (ADRs)

1. **ADR-01 (Multi-Input & Extensible Upstream):** CLI supports `--pdfs`, `--pdf-dir` (plus legacy `--pdf`), and reserves/exposes `--doi` and `--arxiv` through a unified `SeedInput` source adapter abstraction.
2. **ADR-02 (Unified Multi-Seed Graph Semantics):** All seeds merge into a single graph. Cross-seed duplicate references collapse into one `PaperNode` tracking `cited_by_seeds` and `seed_citation_count`. Seed-to-seed citations are preserved as first-class directed edges.
3. **ADR-03 (Two-Tier Limit & Budget Strategy):**
   - **Data Engine Tier (Lossless):** Soft warning at `20` inputs (`soft_limit=20`), default hard cap at `50` inputs (`max_papers=50`, overridable via config or `--max-papers`). Output JSON is always complete and unpruned.
   - **Web Viewer Tier (Budgeted):** Default render cap of `300` nodes and `1500` edges (configurable in UI), always retaining 100% of seeds, then prioritizing highest `seed_citation_count`, `pagerank`, and global `citations`.
4. **ADR-04 (Single Source of Truth — Pointer-by-ID JSON v2.0):** Engine outputs one normalized JSON file (`literature_graph.json`). No separate mandatory web JSON build step; the static viewer adapts v2.0 (and legacy v1.0) in memory.
5. **ADR-05 (Dual-Track Extraction + Configurable Toggles):** Local multi-format PDF parsing (section auto-detection + `[1]`, `1.`, and Author-Year formats) works fully offline; when `online_lookup=True`, OpenAlex corrects seed metadata, supplements missing references, and enriches citations. Error handling is governed by `fail_fast: bool` (default `False` = warn, record in `meta.failed_inputs`, and continue).
6. **ADR-06 (Decoupled CLI & Generic Static Web Viewer):** Running the pipeline outputs pure JSON only (does not auto-launch a browser). Web UI is strictly optional (`--serve --input <json>`) and also supports direct browser file-picker / drag-and-drop loading of any local v2.0/v1.0 JSON file, with zero domain hardcoding.
7. **ADR-07 (Three-in-One Reusable Interface):** Core logic lives in a clean importable package `article_map_maker/` (`build_literature_graph(inputs, config)`), configurable via `config.json` and CLI flags, while keeping `run_pipeline.py` and `scripts/*.py` backward-compatible.

---

## 3. Configuration Schema (`PipelineConfig`)

Configurable via Python dataclass, JSON file (`--config config.json`), and CLI overrides (precedence: **CLI > config.json > defaults**):

```json
{
  "online_lookup": true,
  "fail_fast": false,
  "soft_limit": 20,
  "max_papers": 50,
  "coupling_threshold": 0.05,
  "max_coupled_per_paper": 20,
  "cache_dir": "data/cache",
  "output_path": "output/literature_graph.json",
  "request_delay_sec": 0.05,
  "openalex_batch_size": 50,
  "web_max_nodes": 300,
  "web_max_edges": 1500
}
```

---

## 4. Normalized Pointer-by-ID JSON Schema (`schema_version: "2.0"`)

```json
{
  "schema_version": "2.0",
  "meta": {
    "generated_at": "2026-12-11T10:50:00Z",
    "generator": "ArticleMapMaker/2.0",
    "config": {
      "online_lookup": true,
      "fail_fast": false,
      "soft_limit": 20,
      "max_papers": 50,
      "coupling_threshold": 0.05
    },
    "input_count": 3,
    "succeeded_inputs": 3,
    "failed_inputs": [
      {
        "source": "corrupted.pdf",
        "kind": "pdf",
        "error": "No readable text or references extracted"
      }
    ],
    "warnings": [],
    "stats": {
      "total_papers": 142,
      "total_seeds": 3,
      "shared_references": 19,
      "direct_citation_edges": 185,
      "seed_to_seed_edges": 2,
      "coupling_edges": 310,
      "density": 0.0245
    }
  },
  "seeds": ["W2145678901", "local:seed_abc12345"],
  "clusters": {
    "0": {
      "id": 0,
      "name": "Materials Science / Phonons",
      "color": "#457b9d",
      "paper_ids": ["W2145678901", "W1987654321"]
    }
  },
  "papers": {
    "W2145678901": {
      "id": "W2145678901",
      "is_seed": true,
      "hop": 0,
      "source_files": ["paper_a.pdf"],
      "label": "Sahasrabuddhe (2026)",
      "title": "A High-Throughput ab initio Database...",
      "authors": ["H. Sahasrabuddhe", "J. Zheng"],
      "authors_text": "H. Sahasrabuddhe, J. Zheng",
      "venue": "ChemRxiv",
      "year": 2026,
      "doi": "10.26434/chemrxiv.15004632/v1",
      "openalex_id": "https://openalex.org/W2145678901",
      "concepts": ["Phonons", "Density functional theory"],
      "cites": ["W1987654321", "W2000111222"],
      "cited_by": [],
      "cited_by_seeds": [],
      "coupled_with": [
        {"id": "W3000999888", "weight": 0.142}
      ],
      "metrics": {
        "citations": 0,
        "degree": 81,
        "in_degree": 0,
        "out_degree": 79,
        "seed_citation_count": 0,
        "pagerank": 0.0312,
        "cluster": 0
      }
    }
  }
}
```

### Key Pointer Invariants
1. **Referential Integrity:** Every ID listed in `seeds`, `clusters[*].paper_ids`, `paper.cites`, `paper.cited_by`, `paper.cited_by_seeds`, and `paper.coupled_with[*].id` **MUST** exist as a key in `papers`.
2. **Bidirectional Consistency:** `B in papers[A].cites` **iff** `A in papers[B].cited_by`.
3. **Seed Co-citation Consistency:** `S in papers[B].cited_by_seeds` **iff** `papers[S].is_seed == True` and `B in papers[S].cites`; `papers[B].metrics.seed_citation_count == len(papers[B].cited_by_seeds)`.
4. **Coupling Symmetry:** `{"id": B, "weight": w}` in `papers[A].coupled_with` **iff** `{"id": A, "weight": w}` in `papers[B].coupled_with` (no self-loops).

---

## 5. Module Architecture

```text
ArticleMapMaker/
├── article_map_maker/               # Pure, importable core engine package
│   ├── __init__.py                  # Public API: PipelineConfig, SeedInput, build_literature_graph, ...
│   ├── config.py                    # PipelineConfig dataclass, JSON loader, validation & CLI merge
│   ├── models.py                    # SeedInput, RawReference, ExtractedSeed, CanonicalPaper dataclasses
│   ├── pdf_parser.py                # Generic section detection, multi-format ref parser, seed metadata extractor
│   ├── enrichment.py                # OpenAlex client (single + DOI batch), MD5 cache, offline mode
│   ├── deduplication.py             # Cross-paper canonical ID assignment & entity merging
│   ├── graph_builder.py             # Inverted-index bibliographic coupling, direct/seed citations, clustering, v2.0 JSON assembly
│   ├── pipeline.py                  # Multi-input orchestrator (soft/hard limits, fail_fast, warnings, JSON export)
│   └── server.py                    # Optional static HTTP server mounting web/ + serving target JSON at /api/graph.json
├── run_pipeline.py                  # Unified CLI entry (new v2 flags + backward-compatible v1 flags)
├── scripts/                         # Backward-compatible thin wrappers preserving existing v1 imports & tests
│   ├── extract_references.py
│   ├── enrich_metadata.py
│   └── build_graph.py
├── web/                             # Generic, domain-agnostic, zero-build static viewer
│   ├── index.html                   # Clean generic header, Load JSON button, drag-drop zone, view budget controls
│   ├── css/style.css
│   └── js/
│       ├── graph_adapter.js         # v2.0 pointer JSON & v1.0 legacy JSON adapter + client-side budget pruning
│       ├── app.js                   # Dynamic title/stats, JSON drag-drop/file load, seed filter, SVG export
│       ├── network_view.js          # Multi-seed rendering (star/ring), co-citation emphasis, cluster colors
│       ├── timeline_view.js         # O(1) node Map lookup, multi-seed support, dynamic year domain
│       └── sidebar.js               # Bidirectional cites/cited_by tabs, "Cited by K/M seeds" badge
└── tests/                           # Existing 9 tests + comprehensive new v2 unit & integration tests
```

---

## 6. Algorithm Upgrades (Performance & Generality)

1. **Generic Reference Section Detection (`pdf_parser.py`):**
   - Scan pages from the end backward to find headings matching `^\s*(?:\d+\.?\s*)?(?:References|Bibliography|Works Cited|Literature Cited)\s*$` (case-insensitive).
   - Detect end boundary (e.g., `Appendix`, `Supplementary`, `Acknowledgements` if appearing after references) or run to end of document.
   - Multi-format reference splitter supporting:
     - Bracket numbered: `[1] ...`
     - Dot/paren numbered: `1. ...` / `1) ...` (handling line-start numeric lists cleanly)
     - Author-Year paragraph fallback (when unnumbered)
   - Extract seed paper metadata from page 1 (and PDF metadata dictionary): DOI regex, arXiv ID regex, title heuristic (largest/top non-header text lines or PDF `/Title`), first-page year.
2. **Entity Deduplication (`deduplication.py`):**
   - Priority canonical key cascade:
     1. Short OpenAlex ID (`W\d+` extracted from `https://openalex.org/W...`)
     2. Normalized lowercase DOI (`doi:10.xxxx/...`, stripping URL prefix & trailing punctuation)
     3. Normalized title + year fingerprint (`local:<sha1(norm_title + '|' + year)[:12]>`) — or title-only hash when year is absent, merging safely when normalized titles match (length $\ge 15$).
   - Merging preserves `is_seed = a.is_seed or b.is_seed`, unions `source_files`, keeps richer metadata (preferring non-empty OpenAlex canonical fields), and unions `referenced_works`.
3. **Fast Bibliographic Coupling (`graph_builder.py`):**
   - Replace $O(N^2)$ pair loops with an **inverted index** `cited_work_id -> [paper_ids]`.
   - Accumulate intersection counts only for pairs sharing $\ge 1$ referenced work; compute Jaccard $|A \cap B| / (|A| + |B| - |A \cap B|)$, filter by `coupling_threshold`, and retain top `max_coupled_per_paper` neighbors per paper to keep JSON compact and meaningful.
4. **Dynamic Cluster Naming (`graph_builder.py`):**
   - Run `greedy_modularity_communities` on the undirected projection.
   - Name each cluster dynamically from the top 2–3 most frequent `concepts` (falling back to top venue/keywords or `"Cluster N"`), assigning colors cyclically from a 10-color accessible palette.
5. **Client-Side Budget Pruning (`web/js/graph_adapter.js`):**
   - Given a full v2.0 JSON and `(maxNodes, maxEdges, selectedSeedId)`:
     1. Always include all seed nodes (`is_seed === true`).
     2. Score non-seed nodes by `(seed_citation_count * 1000) + (pagerank * 500) + log10(citations + 1)`.
     3. Keep top `maxNodes - seeds.length` non-seed nodes.
     4. Collect edges within the kept node set: prioritize `seed_citation` / `cites`, then `direct_citation`, then top-weight `bibliographic_coupling` up to `maxEdges`.
     5. Display exact badge: e.g. `Showing 300 / 1,240 papers (12 seeds)` so users always know the JSON is lossless while the canvas stays smooth.

---

## 7. CLI Contract (`run_pipeline.py`)

```bash
# Pure multi-PDF data generation (default: no web server launched)
python run_pipeline.py --pdfs paper1.pdf paper2.pdf -o output/my_survey.json

# Scan a folder of PDFs with config file and offline mode
python run_pipeline.py --pdf-dir ./papers --config config.json --offline -o output/offline.json

# Override caps & fail-fast
python run_pipeline.py --pdf-dir ./papers --max-papers 30 --fail-fast

# DOI / arXiv list inputs (online mode)
python run_pipeline.py --doi 10.1038/s41524-020-00440-1 --arxiv 2305.12345 -o output/ids.json

# Optional generic web viewer loading any exported JSON
python run_pipeline.py --serve --input output/my_survey.json --port 8000

# Legacy v1 single-PDF workflow remains fully supported
python run_pipeline.py --pdf single.pdf --all --skip-enrich
```
