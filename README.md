# ArticleMapMaker 🗺️📚

> **Local-first, interactive citation network analysis & visualization toolkit for academic literature.**  
> Seamlessly integrates the best interaction models of **Connected Papers**, **Inciteful**, **Litmaps**, and **Research Rabbit** — with specialized native support for preprints and newly released papers with zero incoming citations.

---

## 🌟 Highlights

- 🎯 **Preprint & Zero-Citation First:** Most citation tools fail when an article has 0 citations. **ArticleMapMaker** solves this by leveraging **Hop-0 seed links**, **direct inter-reference citations**, **bibliographic coupling (Jaccard similarity)**, and **co-citation / foundational work extraction**.
- 🕸️ **Connected Papers Mode (Force-Directed Graph):** Physics-driven node clustering, node sizes scaled logarithmically by global citations, nodes colored by research domain / community detection (Greedy Modularity), and dynamic link weights.
- ⏳ **Litmaps Mode (Chronological Timeline):** Projects literature onto a two-dimensional timeline (Publication Year on the X-axis vs. Global Citations on the Y-axis), tracking foundational works up to modern preprints.
- 📑 **Research Rabbit & Inciteful Inspector Drawer:** Interactive sidebar panel rendering title, authors, venue, year, global citations, degree centrality, direct links to DOI / Google Scholar, and localized in-network relationship lists.
- ⚡ **Local-First & Offline Resilient:** No backend framework or database required. Includes automatic local disk caching (`data/cache/`) for OpenAlex / CrossRef API responses to prevent rate limiting.
- 🎨 **High-Resolution Export:** One-click SVG vector export for publication-quality figures and presentations.

---

## 📐 Architecture & Pipeline

```
                              ┌────────────────────────┐
                              │    Academic PDF File   │
                              └───────────┬────────────┘
                                          │
                                          ▼ [Task 1: extract_references.py]
                              ┌────────────────────────┐
                              │  data/references.json  │
                              └───────────┬────────────┘
                                          │
                                          ▼ [Task 2: enrich_metadata.py (OpenAlex API)]
                              ┌────────────────────────┐
                              │enriched_references.json│  <--->  data/cache/ (Hash Cache)
                              └───────────┬────────────┘
                                          │
                                          ▼ [Task 3: build_graph.py (NetworkX)]
                              ┌────────────────────────┐
                              │  citation_graph.json   │
                              └───────────┬────────────┘
                                          │
                                          ▼ [Task 4 & 5: D3.js Frontend & Local Server]
                              ┌────────────────────────┐
                              │ http://localhost:8000  │
                              │ (Force / Timeline View)│
                              └────────────────────────┘
```

---

## 🚀 Quick Start

### 1. Requirements

- Python 3.10+
- Installed libraries:
  ```bash
  pip install pdfplumber networkx requests pytest
  ```

### 2. Run Pipeline & Launch Visualizer

To execute the entire pipeline (extract references, enrich metadata via OpenAlex, build network graph, and launch local web server):

```bash
python run_pipeline.py --all
```

Or step-by-step:
```bash
# 1. Extract references from PDF
python run_pipeline.py --extract

# 2. Enrich metadata via academic APIs (cached in data/cache/)
python run_pipeline.py --enrich

# 3. Build NetworkX graph & community clusters
python run_pipeline.py --graph

# 4. Start local visualization server (default: port 8000)
python run_pipeline.py --serve --port 8000
```

Once running, open **`http://localhost:8000`** in your browser.

---

## 📂 Project Structure

```
ArticleMapMaker/
├── README.md                      # Project documentation (this file)
├── GEMINI.md                      # Agent context & handoff instructions
├── project_request.md             # Original SDD specification & implementation plan
├── run_pipeline.py                # Unified CLI orchestrator and HTTP server
├── data/
│   ├── cache/                     # Cached raw API responses (MD5-hashed JSON)
│   ├── references.json            # Parsed references from PDF
│   ├── enriched_references.json   # Enriched metadata (Work IDs, citations, referenced_works)
│   └── citation_graph.json        # Final node-link graph with metrics & clusters
├── scripts/
│   ├── __init__.py
│   ├── extract_references.py      # PDF text extractor and regex reference parser
│   ├── enrich_metadata.py         # OpenAlex API query client with rate limiting & cache
│   └── build_graph.py             # NetworkX topology builder, coupling & community detection
├── tests/
│   ├── __init__.py
│   ├── test_extract_references.py # Reference extraction unit tests
│   ├── test_enrich_metadata.py    # Academic API & cache unit tests
│   ├── test_build_graph.py        # Graph topology & coupling unit tests
│   └── test_pipeline.py           # Pipeline runner integration tests
└── web/
    ├── index.html                 # Main visualization dashboard
    ├── css/
    │   └── style.css              # Dark-mode academic UI stylesheet
    ├── data/
    │   └── citation_graph.json    # Synced graph dataset for client fetch
    └── js/
        ├── app.js                 # Event listeners, state coordinator & search
        ├── network_view.js        # D3.js Force-directed network (Connected Papers mode)
        ├── timeline_view.js       # D3.js Chronological timeline (Litmaps mode)
        └── sidebar.js             # Paper detail drawer & inspector (Research Rabbit mode)
```

---

## 🧪 Testing

The project maintains a 100% passing test suite following strict Test-Driven Development (TDD):

```bash
pytest tests/ -v
```

```text
tests/test_build_graph.py::test_compute_bibliographic_coupling PASSED    [ 11%]
tests/test_build_graph.py::test_detect_direct_citations PASSED           [ 22%]
tests/test_build_graph.py::test_build_citation_graph_structure PASSED    [ 33%]
tests/test_enrich_metadata.py::test_normalize_title PASSED               [ 44%]
tests/test_enrich_metadata.py::test_cache_mechanism PASSED               [ 55%]
tests/test_enrich_metadata.py::test_enrich_reference_fallback PASSED     [ 66%]
tests/test_extract_references.py::test_parse_reference_entry PASSED      [ 77%]
tests/test_extract_references.py::test_extract_references_from_pdf PASSED [ 88%]
tests/test_pipeline.py::test_pipeline_dry_run PASSED                     [100%]
============================== 9 passed in 3.09s ==============================
```

---

## 🗺️ Generalization Roadmap

To transition **ArticleMapMaker** into a universal academic network tool:

- [ ] **Dynamic PDF Input:** Allow CLI argument `--pdf <path>` and batch processing `--pdf-dir <directory>`.
- [ ] **Multi-Format Reference Parsing:** Adaptive reference parser supporting Harvard, APA, IEEE, and Nature citation numbering formats across diverse journals.
- [ ] **Identifier Input Support:** Generate citation networks directly from a DOI (`10.xxx/yyy`) or arXiv ID (`2401.xxxxx`) without requiring an initial PDF.
- [ ] **Zotero & BibTeX Import/Export:** Direct synchronization with Zotero collections and `.bib` bibliography exports.
- [ ] **Embedding-based Semantic Similarity:** Add lightweight title/abstract embeddings (`sentence-transformers` or TF-IDF) to complement bibliographic coupling.

---

## 📄 License

MIT License. Open for academic and commercial use.
