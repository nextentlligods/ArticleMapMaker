# ArticleMapMaker v2.0 🗺️📚

> **Domain-agnostic, multi-document citation graph engine — cleanly decoupled from an optional zero-build D3.js web viewer.**  
> Exports a lossless, normalized **Pointer-by-ID Adjacency JSON (`schema_version: "2.0"`)** so downstream literature-survey pipelines, scripts, and external projects can traverse citation networks in O(1) without touching a browser.

---

## 🌟 Highlights (v2.0)

- 📚 **Multi-Document Ingestion:** Feed multiple PDFs (`--pdfs`), scan a folder (`--pdf-dir [--recursive]`), or supply DOI / arXiv IDs (`--doi`, `--arxiv`) — all consolidated into one unified graph.
- 🔗 **Pointer-by-ID Adjacency JSON (`schema_version: "2.0"`):** Every deduplicated work lives once in `papers[canonical_id]` with direct bidirectional ID-pointer lists (`cites[]`, `cited_by[]`, `cited_by_seeds[]`, `coupled_with[{id, weight}]`) — like C++ pointer-linked structs serialized cleanly for cross-project reuse.
- 🧩 **Cross-Seed Deduplication & Co-Citation Analysis:** Automatically collapses shared references across seeds (by OpenAlex ID > DOI > normalized title+year), detects seed-to-seed direct citations, and computes fast inverted-index bibliographic coupling.
- ⚙️ **Configurable Toggles, Citation Depth & Two-Tier Limits:**
  - `citation_depth: int` (`--depth` / `--citation-depth`, default `1`): control multi-hop expansion depth (`1` = direct references, `2` = references of references, etc.) with `max_expanded_papers` (default `500`) fan-out cap.
  - `online_lookup: bool` (`--online` / `--offline`) — zero network calls in offline mode; MD5-cached OpenAlex batch lookup in online mode.
  - `fail_fast: bool` (`--fail-fast` / `--no-fail-fast`) — choose between immediate abort or warning-and-skip (`meta.failed_inputs`).
  - Top-level `citation_count` (global citations) and `in_graph_cited_by_count` on every `papers[id]` entry.
  - Data tier: soft warning at `20` inputs, default hard cap at `50` (`--max-papers` overridable), **always exports lossless JSON**.
  - Web viewer tier: client-side view budget (default `300` nodes / `1500` edges) preserving 100% of seeds and top co-cited bridges.
- 🖥️ **Optional, Generic Static Web Viewer:** Zero domain hardcoding. Launch via `--serve --input <graph.json>` or open `web/index.html` and drag & drop any exported `literature_graph.json`.

---

## 🚀 Quick Start

### 1. Requirements

- Python 3.10+
- Dependencies:
  ```bash
  pip install pdfplumber networkx pytest
  ```

### 2. CLI Usage (Pure Data Output by Default)

```bash
# Multi-PDF pure JSON output with 2-hop citation expansion (does NOT launch web browser)
python run_pipeline.py --pdfs paper_a.pdf paper_b.pdf --depth 2 --max-expanded-papers 300 -o output/survey.json

# Scan a folder of PDFs offline with custom config
python run_pipeline.py --pdf-dir ./papers --config config.example.json --offline -o output/offline.json

# Override input cap and enable strict fail-fast
python run_pipeline.py --pdf-dir ./papers --max-papers 30 --fail-fast -o output/strict.json

# Build directly from DOIs / arXiv IDs (requires online_lookup=True or cached entries)
python run_pipeline.py --doi 10.1038/s41524-020-00440-1 --arxiv 2305.12345 -o output/ids.json

# Optional: view ANY exported JSON in the generic web viewer
python run_pipeline.py --serve --input output/survey.json --port 8000
```

### 3. Cross-Project Python API

```python
from article_map_maker import PipelineConfig, SeedInput, build_literature_graph

cfg = PipelineConfig(
    online_lookup=False,
    fail_fast=False,
    max_papers=50,
    output_path="output/survey.json",
)
graph = build_literature_graph(
    ["papers/a.pdf", "papers/b.pdf", SeedInput("10.1038/s41524-020-00440-1", kind="doi")],
    config=cfg,
)

# O(1) pointer traversal across same-type paper nodes
for seed_id in graph["seeds"]:
    seed = graph["papers"][seed_id]
    for cited_id in seed["cites"]:
        cited_paper = graph["papers"][cited_id]
        print(seed["label"], "->", cited_paper["label"], "co-cited by:", cited_paper["metrics"]["seed_citation_count"])
```

---

## 📂 Project Structure

```text
ArticleMapMaker/
├── article_map_maker/             # Pure importable core engine (zero web dependency)
│   ├── __init__.py                # Public API exports
│   ├── config.py                  # PipelineConfig (online_lookup, fail_fast, limits)
│   ├── models.py                  # SeedInput, RawReference, ExtractedSeed, CanonicalPaper
│   ├── pdf_parser.py              # Generic backward section scan + multi-format ref parser
│   ├── enrichment.py              # OpenAlex batch client + MD5 cache + offline guard
│   ├── deduplication.py           # Canonical ID cascade & cross-seed entity registry
│   ├── graph_builder.py           # Inverted-index coupling, dynamic clusters, v2.0 JSON
│   ├── pipeline.py                # Multi-input orchestrator & build_literature_graph()
│   └── server.py                  # Optional static HTTP server mounting any target JSON
├── config.example.json            # Sample configuration file
├── docs/
│   ├── SPEC_MULTI_DOC_ENGINE.md   # Architecture specification & JSON v2.0 contract
│   └── TICKETS_MULTI_DOC_ENGINE.md# Vertical tracer-bullet ticket breakdown
├── run_pipeline.py                # Unified CLI (v2 pure data default + v1 legacy flags)
├── scripts/                       # Backward-compatible v1 single-PDF scripts
├── tests/                         # Comprehensive TDD unit & integration suite
└── web/                           # Optional zero-build generic D3.js static viewer
    ├── index.html                 # Drag & drop / file picker + view budget controls
    ├── css/style.css
    └── js/
        ├── graph_adapter.js       # Schema v2.0 & v1.0 adapter + client-side budget pruning
        ├── app.js                 # Generic coordinator, seed filter & SVG exporter
        ├── network_view.js        # Multi-seed force-directed visualization
        ├── timeline_view.js       # O(1) chronological timeline view
        └── sidebar.js             # Bidirectional pointer inspector drawer
```

---

## 🧪 Testing

```bash
pytest tests/ -v
```

Includes all 9 legacy v1 tests plus comprehensive v2 unit and integration tests covering config toggles, multi-format PDF parsing, offline isolation, DOI batching, cross-seed deduplication, pointer invariants, HTTP viewer mounting, and JS adapter budget pruning.

---

## 📄 License

MIT License. Open for academic and commercial use.
