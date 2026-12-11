# GEMINI.md - Agent Handoff & Project Context Guide

> **Target Audience:** AI Coding Agents (Gemini, Antigravity, Claude Code, Codex, etc.) continuing development on this repository.  
> **Repository Root:** `C:\Users\Administrator\Documents\uestcProfiles\ArticleMapMaker`  
> **Current Status:** v2.0 Multi-Document Decoupled Engine complete. All automated tests passing (legacy v1 + v2 suite).

---

## 1. Project Mission & Architecture (v2.0)

**ArticleMapMaker** is a local-first, domain-agnostic **multi-document citation graph engine** cleanly decoupled from an optional zero-build D3.js web viewer:

1. **Core Engine (`article_map_maker/`):**
   - Ingests multiple PDFs (`--pdfs`, `--pdf-dir [--recursive]`) and DOI/arXiv inputs (`--doi`, `--arxiv`) via unified `SeedInput`.
   - Generic backward-scanning reference section detection + multi-format parser (`[1]`, `1.`, `1)`, Author-Year paragraphs) + seed metadata extraction.
   - Configurable via `PipelineConfig` / `config.json` / CLI flags, with explicit booleans `online_lookup: bool` and `fail_fast: bool`.
   - Two-tier limits: Data tier soft warning at `20` / hard cap at `50` (`--max-papers` overridable, lossless JSON output); Web tier defaults to client-side pruning (`300` nodes / `1500` edges, always keeping 100% of seeds).
   - Exports normalized **Pointer-by-ID Adjacency JSON (`schema_version: "2.0"`)** where `papers[id]` embeds bidirectional pointer lists (`cites[]`, `cited_by[]`, `cited_by_seeds[]`, `coupled_with[{id, weight}]`) for O(1) cross-project traversal.
2. **Optional Generic Static Viewer (`web/`):**
   - Pure Vanilla JS + D3.js v7 (zero build tools, zero domain hardcoding).
   - Consumes v2.0 pointer JSON (and legacy v1.0 `{nodes, links}`) via `web/js/graph_adapter.js` with client-side budget pruning, seed scope selector, shared-reference filter, and drag-and-drop / file-picker local JSON loading.
   - Launch optionally via `python run_pipeline.py --serve --input <graph.json> --port 8000`.
3. **Backward Compatibility (`scripts/` & legacy CLI flags):**
   - Existing `scripts/*.py` modules and v1 flags (`--all`, `--extract`, `--enrich`, `--graph`, `--skip-enrich`) remain intact and tested.

---

## 2. Key Design Invariants

1. **Zero-Build Frontend:** Do NOT introduce Webpack, Vite, React, Vue, or npm build dependencies unless explicitly requested.
2. **Data/UI Decoupling:** Running v2 multi-input commands (`--pdfs`, `--pdf-dir`, `--doi`, `--arxiv`) outputs pure JSON only and MUST NOT auto-launch a web server unless `--serve` is explicitly passed.
3. **Pointer Integrity (Schema v2.0):**
   - Every ID in `seeds`, `clusters[*].paper_ids`, `cites`, `cited_by`, `cited_by_seeds`, and `coupled_with` MUST exist in `papers`.
   - `B in papers[A].cites` iff `A in papers[B].cited_by`.
   - `coupled_with` MUST be symmetric and loop-free.
4. **Offline Safety & Windows UTF-8:**
   - When `online_lookup=False`, zero HTTP requests are made.
   - Always maintain UTF-8 console encoding safety (`errors='replace'`) on Windows.
5. **TDD Discipline:** Run `pytest tests/ -v` before completing any task and ensure 100% pass rate.

---

## 3. Reference Documents

- Architecture Specification & Schema v2.0 Contract: `docs/SPEC_MULTI_DOC_ENGINE.md`
- Implementation Ticket Breakdown: `docs/TICKETS_MULTI_DOC_ENGINE.md`
- Sample Configuration: `config.example.json`

---

## 4. Common Commands

```bash
# Run full automated test suite
pytest tests/ -v

# Multi-PDF lossless JSON generation (pure data mode)
python run_pipeline.py --pdfs a.pdf b.pdf -o output/survey.json

# Offline directory scan with config
python run_pipeline.py --pdf-dir ./papers --config config.example.json --offline -o output/survey.json

# Optional generic viewer
python run_pipeline.py --serve --input output/survey.json --port 8000
```
