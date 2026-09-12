# GEMINI.md - Agent Handoff & Project Context Guide

> **Target Audience:** AI Coding Agents (Gemini, Antigravity, Claude Code, Codex, etc.) continuing development on this repository.  
> **Repository Root:** `C:\Users\Administrator\Documents\uestcProfiles\ArticleMapMaker`  
> **Current Status:** Feature complete v1.0. All 9 automated tests passing. Ready for generalization.

---

## 1. Project Mission & Context

**ArticleMapMaker** is a local-first academic citation network visualization and analysis system. It bridges the interaction paradigms of four leading academic mapping tools:
1. **Connected Papers:** Force-directed similarity clustering, citation-weighted node sizes, and bibliographic coupling.
2. **Inciteful:** Inter-reference network topology, detection of foundational prior works, and network centrality (Degree, PageRank).
3. **Litmaps:** Two-dimensional chronological progression (Year on X-axis vs. Citations on Y-axis).
4. **Research Rabbit:** Interactive paper detail drawer with bidirectional reference exploration and DOI/Scholar jumps.

### Crucial Domain Challenge Solved:
Most tools fail when given a newly released preprint because it has **zero incoming citations**. ArticleMapMaker builds a high-density citation graph (e.g., 80 nodes, 513 edges) by deriving structure from:
- Hop 0 Seed to all Hop 1 References (`type: "cites"`).
- Direct cross-citations between references (`type: "direct_citation"`).
- Bibliographic coupling Jaccard similarity (`type: "bibliographic_coupling"`).
- Topological community detection (Greedy Modularity).

---

## 2. Codebase Architecture & File Map

```
ArticleMapMaker/
├── README.md                      # Public documentation
├── GEMINI.md                      # This agent handoff guide
├── project_request.md             # Original specification and SDD implementation plan
├── run_pipeline.py                # Main orchestrator CLI & local HTTP server
│
├── data/
│   ├── cache/                     # MD5-hashed JSON responses from OpenAlex/CrossRef
│   ├── references.json            # Extracted references from the seed paper
│   ├── enriched_references.json   # Enriched works with IDs, citations, referenced_works
│   └── citation_graph.json        # Unified graph exported for D3.js visualization
│
├── scripts/
│   ├── extract_references.py      # PDF text extractor via pdfplumber + regex parser
│   ├── enrich_metadata.py         # OpenAlex API client with rate-limiting & hash cache
│   └── build_graph.py             # NetworkX topology builder, community clustering & metrics
│
├── tests/
│   ├── test_extract_references.py # Unit tests for PDF parsing
│   ├── test_enrich_metadata.py    # Unit tests for title normalization, caching & enrichment
│   ├── test_build_graph.py        # Unit tests for direct citation, coupling & graph output
│   └── test_pipeline.py           # Integration test for run_pipeline.py
│
└── web/
    ├── index.html                 # Single-page visualization application
    ├── css/style.css              # Custom dark-theme styling
    ├── data/citation_graph.json   # Synced copy of the graph for frontend fetch
    └── js/
        ├── app.js                 # Global coordinator, search filter, and SVG exporter
        ├── network_view.js        # D3.js force-directed network simulation
        ├── timeline_view.js       # D3.js chronological year-vs-citation timeline
        └── sidebar.js             # Research Rabbit style paper detail drawer
```

---

## 3. Key Design Decisions & Invariants

1. **Zero-Build Frontend:**
   - The web frontend (`web/index.html`) is written in pure vanilla JavaScript and D3.js v7 loaded via CDN with local fallbacks.
   - **DO NOT** introduce Webpack, Vite, React, Vue, or npm package dependencies unless explicitly requested by the user. Keep it a zero-friction, double-click/open local web tool.

2. **Aggressive Local Caching:**
   - Every OpenAlex / CrossRef query is MD5-hashed and stored in `data/cache/{hash}.json`.
   - The pipeline must never fail or crash if the network is disconnected. If the API cannot be reached, it must gracefully fallback to offline heuristics or cached data.

3. **Console Encoding Safety (Windows):**
   - When printing to stdout in Python scripts on Windows, always ensure UTF-8 encoding or safe ASCII sanitization (`errors='replace'`), as standard Windows consoles default to GBK or CP1252.

4. **TDD Discipline:**
   - All modules in `scripts/` have corresponding tests in `tests/`.
   - Before completing any task or feature, run `pytest tests/ -v` and ensure 100% pass rate.

---

## 4. Commands & Development Workflows

### Run Test Suite:
```bash
pytest tests/ -v
```

### Run Entire Pipeline:
```bash
# Execute extraction, enrichment, graph building, and serve
python run_pipeline.py --all

# Or skip re-querying APIs using local cached data:
python run_pipeline.py --all --skip-enrich
```

### Start Visualization Server Only:
```bash
python run_pipeline.py --serve --port 8000
```
Then navigate to `http://localhost:8000`.

---

## 5. Next Steps for the Next Agent (Generalization Roadmap)

The user moved this codebase to `C:\Users\Administrator\Documents\uestcProfiles\ArticleMapMaker` with the explicit goal of **transforming it into a universal, generic literature mapping tool**.

Here are the prioritized tasks for the incoming agent:

### Priority 1: Dynamic PDF Path Support (`--pdf`)
- **Current State:** `extract_references.py` and `run_pipeline.py` default to `"A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals.pdf"`.
- **Target:** Accept `--pdf <path_to_pdf>` as a CLI argument in `run_pipeline.py` and propagate it to `extract_references.py`. Support both absolute and relative file paths.

### Priority 2: Generic Reference Section Detection
- **Current State:** References are extracted from pages 38–43 of the specific preprint.
- **Target:** Implement automated detection of the "References" or "Bibliography" heading by scanning backwards from the end of the PDF, dynamically determining the start and end pages across any publisher format (APS, Elsevier, Springer, Nature, IEEE, arXiv).

### Priority 3: Support Seed Input by DOI or arXiv ID
- **Target:** Add a mode where the user does not even need a PDF:
  ```bash
  python run_pipeline.py --doi "10.1038/s41524-020-00440-1"
  python run_pipeline.py --arxiv "2305.12345"
  ```
  Directly fetch the paper's metadata and reference list via OpenAlex `works` endpoint, then build the graph.

### Priority 4: Export Options
- Add BibTeX export for all or filtered references directly from the web UI.
- Support saving the current graph snapshot as a standalone portable HTML file (inlining the graph data into a single `.html` document).

---

## 6. Verification Checklist for Any Future Edits

Before reporting work complete to the user:
- [ ] Run `pytest tests/ -v` to confirm all existing tests still pass.
- [ ] Write new unit tests for any newly added features (e.g. dynamic `--pdf` parsing).
- [ ] Verify `python run_pipeline.py --serve` starts without error.
- [ ] Check `git status` and create clean, atomic commits with descriptive messages.
