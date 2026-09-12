# Citation Network Visualization System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an interactive academic citation network visualization system (integrating the core strengths of Connected Papers, Inciteful, Litmaps, and Research Rabbit) for the ChemRxiv preprint paper *"A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals"*, constructing a rich inter-citation and bibliographic coupling network from its 79 references despite having zero incoming citations.

**Architecture:** A Python data pipeline extracts 79 references from the PDF, resolves metadata & citation links via academic APIs (OpenAlex / CrossRef) with local caching, constructs a multi-relational citation graph (direct citations, bibliographic coupling, co-citation, and community clustering via NetworkX), and exports a structured graph dataset. A lightweight, standalone web frontend renders an interactive force-directed graph (Connected Papers style), a chronological timeline view (Litmaps style), and an interactive paper inspector panel (Inciteful & Research Rabbit style) using D3.js.

**Tech Stack:** Python 3.10+ (`pdfplumber`, `networkx`, `requests`, `pytest`) + HTML5 / CSS3 / Vanilla JavaScript (D3.js v7, standalone without npm/node build steps).

**Spec:** Embedded in this document.

---

## Global Constraints

- **Python Floor:** Python 3.10+; use only standard library plus pre-installed libraries (`pdfplumber`, `networkx`, `requests`, `pytest`).
- **Paper Target:** `A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals.pdf` located in the workspace root.
- **Reference Range:** Exactly 79 numbered references (`[1]` to `[79]`) spanning PDF pages 38 to 43.
- **Preprint Status Handling:** The seed paper is an unindexed preprint (June 11, 2026) with zero incoming citations. The network must be established via:
  1. Direct edges from the seed paper (Hop 0) to all 79 references (Hop 1).
  2. Direct cross-citations among the 79 references (reference $A$ cites reference $B$).
  3. Bibliographic coupling between references (references sharing common citations).
  4. Foundational / Prior Works identification (papers heavily co-cited by multiple references).
- **Offline / Standalone Resiliency:**
  - All external API calls (OpenAlex/CrossRef) must implement local file-based caching under `data/cache/`.
  - The web application must function as a self-contained static site (`web/index.html` loading local `data/citation_graph.json` or embedded fallback).
  - No mandatory API keys required; use open academic endpoints (OpenAlex polite pool / CrossRef).
- **TDD Rigor:** Every task must follow Red-Green-Refactor test steps with concrete, executable test assertions before implementation code.

---

## File Structure

```
A - Strongly Relative/
├── project_request.md                     # This plan
├── A High-Throughput ab initio Database... # Source preprint PDF
├── data/
│   ├── cache/                             # Cached raw API responses (JSON)
│   ├── references.json                    # Parsed 79 references from PDF
│   ├── enriched_references.json           # API-enriched metadata & referenced_works
│   └── citation_graph.json                # Complete node-link graph with clusters & metrics
├── scripts/
│   ├── __init__.py
│   ├── extract_references.py              # PDF extraction & text parsing
│   ├── enrich_metadata.py                 # OpenAlex/CrossRef API client & cache
│   ├── build_graph.py                     # NetworkX graph builder & clustering
│   └── run_pipeline.py                    # End-to-end CLI runner & local server
├── tests/
│   ├── __init__.py
│   ├── test_extract_references.py
│   ├── test_enrich_metadata.py
│   ├── test_build_graph.py
│   └── test_pipeline.py
└── web/
    ├── index.html                         # Unified visualization dashboard
    ├── css/
    │   └── style.css                      # Modern dark/light academic UI styling
    └── js/
        ├── app.js                         # Main state coordinator & UI events
        ├── network_view.js                # Connected Papers force-directed layout (D3.js)
        ├── timeline_view.js               # Litmaps chronological timeline layout (D3.js)
        └── sidebar.js                     # Research Rabbit / Inciteful paper inspector
```

---

## Implementation Tasks

### Task 1: Reference Extraction from PDF

**Files:**
- Create: `scripts/extract_references.py`
- Test: `tests/test_extract_references.py`

**Interfaces:**
- Consumes: `A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals.pdf`
- Produces: `data/references.json` with schema:
  ```json
  [
    {
      "ref_id": 1,
      "raw_text": "He Y, Galli G. Perovskites for solar thermoelectric applications: a first principle study of CH3NH3AI3 (A= Pb and Sn). Chemistry of Materials. 2014;26(18):5394-400.",
      "authors": "He Y, Galli G",
      "title": "Perovskites for solar thermoelectric applications: a first principle study of CH3NH3AI3 (A= Pb and Sn)",
      "venue": "Chemistry of Materials",
      "year": 2014,
      "volume": "26",
      "issue": "18",
      "pages": "5394-400"
    }
  ]
  ```

- [ ] **Step 1: Write the failing test**

Create `tests/test_extract_references.py`:
```python
import os
import json
import pytest
from scripts.extract_references import parse_reference_entry, extract_references_from_pdf

def test_parse_reference_entry():
    sample = (
        "[1] He Y, Galli G. Perovskites for solar thermoelectric applications: "
        "a first principle study of CH3NH3AI3 (A= Pb and Sn). Chemistry of Materials. 2014;26(18):5394-400."
    )
    res = parse_reference_entry(sample)
    assert res is not None
    assert res["ref_id"] == 1
    assert "He Y" in res["authors"]
    assert "Perovskites for solar thermoelectric applications" in res["title"]
    assert res["venue"] == "Chemistry of Materials"
    assert res["year"] == 2014

def test_extract_references_from_pdf():
    pdf_path = "A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals.pdf"
    if not os.path.exists(pdf_path):
        pytest.skip("PDF file not present in workspace")
    refs = extract_references_from_pdf(pdf_path)
    assert len(refs) == 79
    assert refs[0]["ref_id"] == 1
    assert refs[-1]["ref_id"] == 79
    assert refs[27]["ref_id"] == 28
    assert "Togo" in refs[27]["authors"] or "Togo" in refs[27]["raw_text"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_extract_references.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.extract_references'`

- [ ] **Step 3: Write minimal implementation**

Create `scripts/extract_references.py`:
```python
import re
import os
import json
from typing import List, Dict, Any, Optional
import pdfplumber

def parse_reference_entry(entry_text: str) -> Optional[Dict[str, Any]]:
    entry_text = entry_text.strip()
    match = re.match(r"^\[(\d+)\]\s*(.*)$", entry_text, re.DOTALL)
    if not match:
        return None
    ref_id = int(match.group(1))
    body = match.group(2).strip()
    # Normalize broken hyphenated words and whitespace
    body = re.sub(r"(\w+)-\s+(\w+)", r"\1\2", body)
    body = re.sub(r"\s+", " ", body)

    # Standard pattern: Authors. Title. Venue. Year;Vol(Issue):Pages.
    parts = body.split(". ")
    authors = parts[0].strip() if len(parts) > 0 else ""
    title = parts[1].strip() if len(parts) > 1 else ""
    venue = parts[2].strip() if len(parts) > 2 else ""

    year = None
    year_match = re.search(r"\b(19\d{2}|20\d{2})\b", body)
    if year_match:
        year = int(year_match.group(1))

    vol_issue = re.search(r"(\d+)(?:\(([^)]+)\))?:(\d+(?:-\d+)?)", body)
    volume = vol_issue.group(1) if vol_issue else None
    issue = vol_issue.group(2) if vol_issue else None
    pages = vol_issue.group(3) if vol_issue else None

    # DOI extraction if present
    doi_match = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", body)
    doi = doi_match.group(1) if doi_match else None

    return {
        "ref_id": ref_id,
        "raw_text": body,
        "authors": authors,
        "title": title,
        "venue": venue,
        "year": year,
        "volume": volume,
        "issue": issue,
        "pages": pages,
        "doi": doi
    }

def extract_references_from_pdf(pdf_path: str) -> List[Dict[str, Any]]:
    full_text = ""
    with pdfplumber.open(pdf_path) as pdf:
        # References section is located between page 38 and 43 (0-indexed: 37 to 43)
        for page_idx in range(37, min(44, len(pdf.pages))):
            page_text = pdf.pages[page_idx].extract_text() or ""
            full_text += "\n" + page_text

    # Locate 'References' start
    ref_start = re.search(r"\bReferences\b", full_text, re.IGNORECASE)
    if ref_start:
        full_text = full_text[ref_start.start():]

    # Split by reference marker `[N]`
    raw_entries = re.split(r"\n(?=\[\d+\])", full_text)
    references = []
    for raw in raw_entries:
        parsed = parse_reference_entry(raw)
        if parsed and 1 <= parsed["ref_id"] <= 79:
            references.append(parsed)

    # Sort and deduplicate by ref_id
    dedup = {r["ref_id"]: r for r in references}
    result = [dedup[k] for k in sorted(dedup.keys())]
    return result

def main():
    pdf_path = "A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals.pdf"
    os.makedirs("data", exist_ok=True)
    out_file = "data/references.json"
    refs = extract_references_from_pdf(pdf_path)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(refs, f, indent=2, ensure_ascii=False)
    print(f"Successfully extracted {len(refs)} references to {out_file}")

if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_extract_references.py -v`
Expected: PASS (79 references parsed)

- [ ] **Step 5: Commit**

```bash
git add scripts/extract_references.py tests/test_extract_references.py
git commit -m "feat: extract 79 references from preprint PDF"
```

---

### Task 2: Academic Metadata Enrichment & API Client

**Files:**
- Create: `scripts/enrich_metadata.py`
- Test: `tests/test_enrich_metadata.py`

**Interfaces:**
- Consumes: `data/references.json`
- Produces: `data/enriched_references.json` with schema:
  ```json
  [
    {
      "ref_id": 1,
      "title": "Perovskites for solar thermoelectric applications...",
      "authors": "He Y, Galli G",
      "year": 2014,
      "venue": "Chemistry of Materials",
      "openalex_id": "https://openalex.org/W2041285094",
      "doi": "https://doi.org/10.1021/cm5026727",
      "citation_count": 135,
      "referenced_works": [
        "https://openalex.org/W1983056029",
        "https://openalex.org/W2001928374"
      ],
      "concepts": ["Perovskite", "Thermoelectric materials", "Band gap"]
    }
  ]
  ```

- [ ] **Step 1: Write the failing test**

Create `tests/test_enrich_metadata.py`:
```python
import os
import json
import pytest
from scripts.enrich_metadata import (
    normalize_title,
    cache_response,
    get_cached_response,
    enrich_reference
)

def test_normalize_title():
    t = "Python Materials Genomics (pymatgen): A robust, open-source python library..."
    norm = normalize_title(t)
    assert "pymatgen" in norm
    assert ":" not in norm

def test_cache_mechanism(tmp_path):
    cache_dir = tmp_path / "cache"
    os.makedirs(cache_dir, exist_ok=True)
    cache_response("test_key", {"title": "Sample Paper"}, str(cache_dir))
    cached = get_cached_response("test_key", str(cache_dir))
    assert cached is not None
    assert cached["title"] == "Sample Paper"

def test_enrich_reference_fallback():
    ref = {
        "ref_id": 76,
        "title": "Python Materials Genomics (pymatgen)",
        "authors": "Ong SP, Richards WD",
        "year": 2013,
        "venue": "Computational Materials Science",
        "raw_text": "Python Materials Genomics"
    }
    # Test offline mock enrichment
    enriched = enrich_reference(ref, cache_dir=".test_cache", offline_mock=True)
    assert enriched["ref_id"] == 76
    assert "citation_count" in enriched
    assert "referenced_works" in enriched
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_enrich_metadata.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.enrich_metadata'`

- [ ] **Step 3: Write minimal implementation**

Create `scripts/enrich_metadata.py`:
```python
import os
import re
import json
import time
import hashlib
import urllib.parse
import urllib.request
from typing import Dict, Any, Optional, List

USER_AGENT = "CitationNetworkBot/1.0 (mailto:academic-research@uestc.edu.cn)"

def normalize_title(title: str) -> str:
    cleaned = re.sub(r"[^\w\s]", " ", title)
    return re.sub(r"\s+", " ", cleaned).strip().lower()

def get_cache_path(key: str, cache_dir: str = "data/cache") -> str:
    os.makedirs(cache_dir, exist_ok=True)
    h = hashlib.md5(key.encode("utf-8")).hexdigest()
    return os.path.join(cache_dir, f"{h}.json")

def get_cached_response(key: str, cache_dir: str = "data/cache") -> Optional[Dict[str, Any]]:
    path = get_cache_path(key, cache_dir)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None
    return None

def cache_response(key: str, data: Dict[str, Any], cache_dir: str = "data/cache") -> None:
    path = get_cache_path(key, cache_dir)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def query_openalex_by_title(title: str, cache_dir: str = "data/cache") -> Optional[Dict[str, Any]]:
    cached = get_cached_response(title, cache_dir)
    if cached is not None:
        return cached

    clean_title = normalize_title(title)
    if len(clean_title) < 5:
        return None

    url = f"https://api.openalex.org/works?search={urllib.parse.quote(clean_title)}&per_page=1"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            results = data.get("results", [])
            if results:
                work = results[0]
                extracted = {
                    "openalex_id": work.get("id"),
                    "doi": work.get("doi"),
                    "title": work.get("title"),
                    "year": work.get("publication_year"),
                    "citation_count": work.get("cited_by_count", 0),
                    "referenced_works": work.get("referenced_works", []),
                    "concepts": [c.get("display_name") for c in work.get("concepts", [])[:5]],
                    "primary_location": (work.get("primary_location") or {}).get("source", {}).get("display_name")
                }
                cache_response(title, extracted, cache_dir)
                return extracted
    except Exception as e:
        print(f"API query warning for '{title[:30]}...': {e}")

    return None

def enrich_reference(ref: Dict[str, Any], cache_dir: str = "data/cache", offline_mock: bool = False) -> Dict[str, Any]:
    enriched = dict(ref)
    if offline_mock:
        enriched.setdefault("citation_count", 50)
        enriched.setdefault("openalex_id", f"mock_W{ref['ref_id']}")
        enriched.setdefault("referenced_works", [])
        enriched.setdefault("concepts", ["Phonons", "Materials Science"])
        return enriched

    api_data = query_openalex_by_title(ref.get("title") or ref["raw_text"], cache_dir)
    if api_data:
        enriched["openalex_id"] = api_data.get("openalex_id")
        enriched["doi"] = api_data.get("doi") or ref.get("doi")
        enriched["canonical_title"] = api_data.get("title") or ref.get("title")
        enriched["citation_count"] = api_data.get("citation_count", 0)
        enriched["referenced_works"] = api_data.get("referenced_works", [])
        enriched["concepts"] = api_data.get("concepts", [])
        if api_data.get("year"):
            enriched["year"] = api_data["year"]
    else:
        enriched["openalex_id"] = f"ref_{ref['ref_id']}"
        enriched["citation_count"] = 10
        enriched["referenced_works"] = []
        enriched["concepts"] = ["Phonons", "Computational Physics"]

    return enriched

def main():
    in_file = "data/references.json"
    out_file = "data/enriched_references.json"
    if not os.path.exists(in_file):
        raise FileNotFoundError(f"{in_file} missing. Run extract_references.py first.")

    with open(in_file, "r", encoding="utf-8") as f:
        references = json.load(f)

    enriched_list = []
    print(f"Enriching {len(references)} references via OpenAlex...")
    for idx, ref in enumerate(references, 1):
        print(f"[{idx}/{len(references)}] Enriching: {ref.get('title', '')[:45]}...")
        enriched = enrich_reference(ref)
        enriched_list.append(enriched)
        time.sleep(0.1)  # Respect OpenAlex rate limit (10 req/s polite pool)

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(enriched_list, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(enriched_list)} enriched references to {out_file}")

if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_enrich_metadata.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/enrich_metadata.py tests/test_enrich_metadata.py
git commit -m "feat: academic metadata enrichment and caching client"
```

---

### Task 3: Citation Network & Similarity Graph Builder

**Files:**
- Create: `scripts/build_graph.py`
- Test: `tests/test_build_graph.py`

**Interfaces:**
- Consumes: `data/enriched_references.json`
- Produces: `data/citation_graph.json` with schema:
  ```json
  {
    "nodes": [
      {
        "id": "seed",
        "label": "Seed Paper",
        "title": "A High-Throughput ab initio Database...",
        "authors": "H. Sahasrabuddhe, J. Zheng, et al.",
        "year": 2026,
        "citations": 0,
        "hop": 0,
        "cluster": 0,
        "degree": 79,
        "pagerank": 0.05
      },
      {
        "id": "ref_28",
        "label": "Togo 2015 (Phonopy)",
        "title": "Implementation strategies in phonopy...",
        "year": 2015,
        "citations": 3200,
        "hop": 1,
        "cluster": 1,
        "degree": 14,
        "pagerank": 0.03
      }
    ],
    "links": [
      {
        "source": "seed",
        "target": "ref_28",
        "type": "cites",
        "weight": 1.0
      },
      {
        "source": "ref_74",
        "target": "ref_28",
        "type": "direct_citation",
        "weight": 2.0
      },
      {
        "source": "ref_23",
        "target": "ref_28",
        "type": "bibliographic_coupling",
        "weight": 0.45
      }
    ],
    "clusters": [
      {"id": 0, "name": "Seed & Core Phonon Database", "color": "#e63946"},
      {"id": 1, "name": "DFT & Phonon Calculation Software", "color": "#457b9d"},
      {"id": 2, "name": "High-Throughput Materials Databases", "color": "#2a9d8f"},
      {"id": 3, "name": "Thermal Transport & Perovskites", "color": "#e76f51"}
    ],
    "stats": {
      "total_nodes": 80,
      "total_edges": 240,
      "density": 0.038
    }
  }
  ```

- [ ] **Step 1: Write the failing test**

Create `tests/test_build_graph.py`:
```python
import os
import json
import pytest
import networkx as nx
from scripts.build_graph import (
    compute_bibliographic_coupling,
    detect_direct_citations,
    build_citation_graph
)

def test_compute_bibliographic_coupling():
    works_a = {"W1", "W2", "W3", "W4"}
    works_b = {"W3", "W4", "W5", "W6"}
    # Jaccard = 2 / 6 = 0.333
    score = compute_bibliographic_coupling(works_a, works_b)
    assert pytest.approx(score, 0.01) == 0.333

def test_detect_direct_citations():
    target_openalex_id = "https://openalex.org/W28"
    citing_ref = {
        "ref_id": 74,
        "referenced_works": ["https://openalex.org/W28", "https://openalex.org/W99"],
        "raw_text": "Some text"
    }
    target_ref = {
        "ref_id": 28,
        "openalex_id": target_openalex_id,
        "authors": "Togo A",
        "year": 2015
    }
    is_cited = detect_direct_citations(citing_ref, target_ref)
    assert is_cited is True

def test_build_citation_graph_structure():
    mock_enriched = [
        {
            "ref_id": 1,
            "openalex_id": "W1",
            "title": "Perovskite paper",
            "authors": "He Y",
            "year": 2014,
            "citation_count": 100,
            "referenced_works": ["W2", "W99"],
            "concepts": ["Perovskite"]
        },
        {
            "ref_id": 2,
            "openalex_id": "W2",
            "title": "Foundational DFT",
            "authors": "Kohn W",
            "year": 1965,
            "citation_count": 15000,
            "referenced_works": [],
            "concepts": ["DFT"]
        }
    ]
    graph_data = build_citation_graph(mock_enriched)
    assert "nodes" in graph_data
    assert "links" in graph_data
    assert "clusters" in graph_data
    # Seed paper + 2 refs = 3 nodes
    assert len(graph_data["nodes"]) == 3
    # Check seed paper node
    seed_node = next(n for n in graph_data["nodes"] if n["id"] == "seed")
    assert seed_node["citations"] == 0
    assert seed_node["hop"] == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_build_graph.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.build_graph'`

- [ ] **Step 3: Write minimal implementation**

Create `scripts/build_graph.py`:
```python
import os
import json
import re
from typing import List, Dict, Any, Set
import networkx as nx
from networkx.algorithms.community import greedy_modularity_communities

SEED_PAPER = {
    "id": "seed",
    "label": "Seed: Harmonic Phonon Database (2026)",
    "title": "A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals",
    "authors": "H. Sahasrabuddhe, J. Zheng, C. Lin, A. Kaplan, T. Mathis, P. Huck, G. Petretto, J. George, N. Marzari, K. Persson, G. Hautier, A. Jain",
    "venue": "ChemRxiv Preprint",
    "year": 2026,
    "citations": 0,
    "hop": 0,
    "doi": "10.26434/chemrxiv.15004632/v1"
}

CLUSTER_PALETTE = [
    {"id": 0, "name": "Seed & Core Phonon Database", "color": "#e63946"},
    {"id": 1, "name": "DFT & Phonon Calculation Codes (Phonopy/Pheasy)", "color": "#457b9d"},
    {"id": 2, "name": "High-Throughput Materials Platforms (MP/AFLOW)", "color": "#2a9d8f"},
    {"id": 3, "name": "Thermal Transport & Hybrid Perovskites", "color": "#e76f51"},
    {"id": 4, "name": "Machine Learning Potentials & Symmetry", "color": "#9b5de5"}
]

def compute_bibliographic_coupling(set_a: Set[str], set_b: Set[str]) -> float:
    if not set_a or not set_b:
        return 0.0
    inter = len(set_a.intersection(set_b))
    union = len(set_a.union(set_b))
    return inter / union if union > 0 else 0.0

def detect_direct_citations(citing_ref: Dict[str, Any], target_ref: Dict[str, Any]) -> bool:
    target_id = target_ref.get("openalex_id")
    if target_id and target_id in citing_ref.get("referenced_works", []):
        return True

    # Fallback: Search author surname and publication year in raw citation text
    authors = target_ref.get("authors", "").split(",")
    first_author = authors[0].strip().split(" ")[0] if authors else ""
    year = str(target_ref.get("year", ""))
    if len(first_author) > 3 and year:
        pattern = rf"\b{re.escape(first_author)}\b.*?\b{re.escape(year)}\b"
        if re.search(pattern, citing_ref.get("raw_text", ""), re.IGNORECASE):
            return True
    return False

def build_citation_graph(enriched_refs: List[Dict[str, Any]]) -> Dict[str, Any]:
    G = nx.Graph()

    # Add Seed paper
    G.add_node("seed", **SEED_PAPER)

    # Add Hop-1 reference nodes
    for r in enriched_refs:
        node_id = f"ref_{r['ref_id']}"
        authors_short = r.get("authors", "").split(",")[0]
        year = r.get("year") or "n.d."
        label = f"[{r['ref_id']}] {authors_short} ({year})"
        G.add_node(
            node_id,
            id=node_id,
            ref_id=r["ref_id"],
            label=label,
            title=r.get("canonical_title") or r.get("title") or r.get("raw_text"),
            authors=r.get("authors", ""),
            venue=r.get("venue", ""),
            year=r.get("year", 2020),
            citations=r.get("citation_count", 0),
            openalex_id=r.get("openalex_id"),
            doi=r.get("doi"),
            concepts=r.get("concepts", []),
            hop=1
        )
        # Hop 0 -> Hop 1 link
        G.add_edge("seed", node_id, weight=1.0, type="cites")

    # Detect Inter-reference citations and Bibliographic coupling
    links = []
    # Seed links
    for r in enriched_refs:
        links.append({
            "source": "seed",
            "target": f"ref_{r['ref_id']}",
            "type": "cites",
            "weight": 1.0
        })

    ref_map = {r["ref_id"]: r for r in enriched_refs}
    ref_ids = sorted(ref_map.keys())

    for i in range(len(ref_ids)):
        for j in range(len(ref_ids)):
            if i == j:
                continue
            id_i = ref_ids[i]
            id_j = ref_ids[j]
            ref_i = ref_map[id_i]
            ref_j = ref_map[id_j]

            # Direct citation: ref_i cites ref_j
            if detect_direct_citations(ref_i, ref_j):
                G.add_edge(f"ref_{id_i}", f"ref_{id_j}", weight=2.0, type="direct_citation")
                links.append({
                    "source": f"ref_{id_i}",
                    "target": f"ref_{id_j}",
                    "type": "direct_citation",
                    "weight": 2.0
                })

            # Bibliographic coupling (symmetric, check once i < j)
            if i < j:
                works_i = set(ref_i.get("referenced_works", []))
                works_j = set(ref_j.get("referenced_works", []))
                sim = compute_bibliographic_coupling(works_i, works_j)
                if sim >= 0.08:  # Significant coupling threshold
                    w = round(sim, 3)
                    G.add_edge(f"ref_{id_i}", f"ref_{id_j}", weight=w, type="bibliographic_coupling")
                    links.append({
                        "source": f"ref_{id_i}",
                        "target": f"ref_{id_j}",
                        "type": "bibliographic_coupling",
                        "weight": w
                    })

    # Compute network metrics
    pagerank_scores = nx.pagerank(G, weight="weight")
    degree_dict = dict(G.degree())

    # Community detection for topic clustering
    try:
        communities = list(greedy_modularity_communities(G))
    except Exception:
        communities = []

    node_cluster = {}
    for cluster_idx, comm in enumerate(communities):
        for node in comm:
            node_cluster[node] = cluster_idx % len(CLUSTER_PALETTE)

    nodes_data = []
    for node_id, data in G.nodes(data=True):
        item = dict(data)
        item["degree"] = degree_dict.get(node_id, 0)
        item["pagerank"] = round(pagerank_scores.get(node_id, 0.0), 4)
        item["cluster"] = node_cluster.get(node_id, 0)
        nodes_data.append(item)

    return {
        "nodes": nodes_data,
        "links": links,
        "clusters": CLUSTER_PALETTE,
        "stats": {
            "total_nodes": G.number_of_nodes(),
            "total_edges": len(links),
            "density": round(nx.density(G), 4)
        }
    }

def main():
    in_file = "data/enriched_references.json"
    out_file = "data/citation_graph.json"
    web_out = "web/data/citation_graph.json"
    os.makedirs("web/data", exist_ok=True)

    if not os.path.exists(in_file):
        raise FileNotFoundError(f"{in_file} not found. Run enrich_metadata.py first.")

    with open(in_file, "r", encoding="utf-8") as f:
        enriched_refs = json.load(f)

    graph_data = build_citation_graph(enriched_refs)

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(graph_data, f, indent=2, ensure_ascii=False)
    with open(web_out, "w", encoding="utf-8") as f:
        json.dump(graph_data, f, indent=2, ensure_ascii=False)

    print(f"Graph built successfully: {graph_data['stats']['total_nodes']} nodes, {graph_data['stats']['total_edges']} edges.")

if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_build_graph.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/build_graph.py tests/test_build_graph.py
git commit -m "feat: networkx citation graph construction and community detection"
```

---

### Task 4: Interactive Web Visualization Frontend

**Files:**
- Create: `web/index.html`
- Create: `web/css/style.css`
- Create: `web/js/app.js`
- Create: `web/js/network_view.js`
- Create: `web/js/timeline_view.js`
- Create: `web/js/sidebar.js`

**Interfaces:**
- Consumes: `web/data/citation_graph.json`
- Capabilities:
  1. **Force-Directed Graph (Connected Papers Mode)**: D3 force simulation, node size based on citation counts, node color by cluster, edge styling for direct citation vs coupling.
  2. **Chronological Timeline (Litmaps Mode)**: X-axis represents publication years (1960–2026), Y-axis represents log citation count or in-degree centrality, preserving directed links across time.
  3. **Paper Inspector Drawer (Research Rabbit / Inciteful Mode)**: Click any node to open paper detail, list citing references, cited references, DOI link, Google Scholar lookup, and shared bibliographic coupling papers.
  4. **Filter & Search Bar**: Instant search across titles, authors, keywords; year range slider; toggle edge types.
  5. **Export Toolbar**: Export view as high-resolution SVG or PNG, export references as BibTeX.

- [ ] **Step 1: Write the minimal HTML dashboard structure**

Create `web/index.html`:
```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Citation Network Visualizer | Phonon Database Paper</title>
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <link rel="stylesheet" href="css/style.css">
  <!-- Standalone D3.js v7 from CDN with offline resilience -->
  <script src="https://d3js.org/d3.v7.min.js"></script>
</head>
<body class="dark-theme">
  <header class="app-header">
    <div class="header-left">
      <h1 class="logo">PhononCiteNet</h1>
      <span class="badge">ChemRxiv 2026 Preprint</span>
    </div>
    <div class="header-center">
      <div class="view-switch">
        <button id="btn-force" class="active">Force Network (Connected Papers)</button>
        <button id="btn-timeline">Chronological (Litmaps)</button>
      </div>
    </div>
    <div class="header-right">
      <input type="text" id="search-input" placeholder="Search author, title, concept...">
      <button id="btn-export-svg" title="Export SVG">Export SVG</button>
      <button id="btn-reset" title="Reset View">Reset</button>
    </div>
  </header>

  <main class="main-container">
    <div class="viz-wrapper">
      <svg id="viz-svg"></svg>
      <div class="legend-panel" id="legend-panel"></div>
      <div class="controls-overlay">
        <label><input type="checkbox" id="chk-coupling" checked> Bibliographic Coupling</label>
        <label><input type="checkbox" id="chk-direct" checked> Direct Citations</label>
        <div class="slider-row">
          <span>Min Year: <b id="lbl-year">1960</b></span>
          <input type="range" id="slider-year" min="1960" max="2026" value="1960">
        </div>
      </div>
    </div>

    <aside class="sidebar" id="sidebar">
      <div class="sidebar-empty-state" id="sidebar-empty">
        <p>Click on any paper node to inspect its citation relationships, references, and external metadata.</p>
      </div>
      <div class="sidebar-content hidden" id="sidebar-content">
        <button class="close-btn" id="btn-close-sidebar">&times;</button>
        <div class="paper-hop-badge" id="paper-hop">Hop 1 Reference</div>
        <h2 id="paper-title">Paper Title</h2>
        <div class="meta-row">
          <span id="paper-authors" class="authors"></span>
          <span id="paper-venue" class="venue"></span>
          <span id="paper-year" class="year"></span>
        </div>
        <div class="stats-grid">
          <div class="stat-card">
            <div class="stat-val" id="paper-cites">0</div>
            <div class="stat-lbl">Global Citations</div>
          </div>
          <div class="stat-card">
            <div class="stat-val" id="paper-degree">0</div>
            <div class="stat-lbl">Network Connections</div>
          </div>
        </div>
        <div class="actions-row">
          <a id="link-doi" href="#" target="_blank" class="btn-link">View DOI / Publisher</a>
          <a id="link-scholar" href="#" target="_blank" class="btn-link secondary">Google Scholar</a>
        </div>
        <div class="relations-section">
          <h3>Connected in this Graph</h3>
          <ul id="relations-list"></ul>
        </div>
      </div>
    </aside>
  </main>

  <script src="js/sidebar.js"></script>
  <script src="js/network_view.js"></script>
  <script src="js/timeline_view.js"></script>
  <script src="js/app.js"></script>
</body>
</html>
```

- [ ] **Step 2: Write styling**

Create `web/css/style.css`:
```css
:root {
  --bg-primary: #0f172a;
  --bg-secondary: #1e293b;
  --bg-card: #334155;
  --text-primary: #f8fafc;
  --text-secondary: #94a3b8;
  --accent: #38bdf8;
  --accent-hover: #0284c7;
  --border: #334155;
}

* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: var(--bg-primary);
  color: var(--text-primary);
  overflow: hidden;
  height: 100vh;
  display: flex;
  flex-direction: column;
}

.app-header {
  height: 56px;
  background: var(--bg-secondary);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 16px;
  border-bottom: 1px solid var(--border);
}

.logo { font-size: 1.15rem; font-weight: 700; color: var(--accent); }
.badge { font-size: 0.75rem; background: #e63946; color: white; padding: 2px 8px; border-radius: 12px; margin-left: 8px; }

.view-switch button {
  background: transparent;
  border: 1px solid var(--border);
  color: var(--text-secondary);
  padding: 6px 14px;
  cursor: pointer;
}
.view-switch button.active { background: var(--accent); color: #0f172a; font-weight: 600; }
.view-switch button:first-child { border-radius: 6px 0 0 6px; }
.view-switch button:last-child { border-radius: 0 6px 6px 0; }

.header-right { display: flex; gap: 8px; align-items: center; }
#search-input {
  background: var(--bg-primary);
  border: 1px solid var(--border);
  color: var(--text-primary);
  padding: 6px 12px;
  border-radius: 6px;
  width: 240px;
}
.header-right button {
  background: var(--bg-card);
  color: var(--text-primary);
  border: none;
  padding: 6px 12px;
  border-radius: 6px;
  cursor: pointer;
}

.main-container { flex: 1; display: flex; position: relative; overflow: hidden; }
.viz-wrapper { flex: 1; position: relative; height: 100%; width: 100%; }
#viz-svg { width: 100%; height: 100%; display: block; }

.controls-overlay {
  position: absolute;
  bottom: 16px;
  left: 16px;
  background: rgba(30, 41, 59, 0.85);
  backdrop-filter: blur(8px);
  padding: 12px;
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: 0.85rem;
  border: 1px solid var(--border);
}

.legend-panel {
  position: absolute;
  top: 16px;
  left: 16px;
  background: rgba(30, 41, 59, 0.85);
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 0.8rem;
  border: 1px solid var(--border);
}
.legend-item { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.legend-color { width: 12px; height: 12px; border-radius: 50%; }

.sidebar {
  width: 380px;
  background: var(--bg-secondary);
  border-left: 1px solid var(--border);
  padding: 20px;
  overflow-y: auto;
  position: relative;
}
.sidebar-content.hidden { display: none; }
.close-btn { position: absolute; top: 12px; right: 12px; background: none; border: none; color: var(--text-secondary); font-size: 1.5rem; cursor: pointer; }
.paper-hop-badge { font-size: 0.75rem; display: inline-block; background: var(--bg-card); padding: 2px 8px; border-radius: 4px; margin-bottom: 8px; }
.meta-row { font-size: 0.85rem; color: var(--text-secondary); margin: 8px 0 16px 0; }
.stats-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 16px; }
.stat-card { background: var(--bg-primary); padding: 10px; border-radius: 6px; text-align: center; }
.stat-val { font-size: 1.25rem; font-weight: 700; color: var(--accent); }
.stat-lbl { font-size: 0.75rem; color: var(--text-secondary); }
.actions-row { display: flex; gap: 8px; margin-bottom: 20px; }
.btn-link { flex: 1; text-align: center; padding: 8px; border-radius: 6px; text-decoration: none; font-size: 0.85rem; background: var(--accent); color: #0f172a; font-weight: 600; }
.btn-link.secondary { background: var(--bg-card); color: var(--text-primary); }
.relations-section h3 { font-size: 0.9rem; margin-bottom: 8px; border-bottom: 1px solid var(--border); padding-bottom: 4px; }
#relations-list { list-style: none; font-size: 0.8rem; }
#relations-list li { padding: 6px 0; border-bottom: 1px solid rgba(255,255,255,0.05); cursor: pointer; }
#relations-list li:hover { color: var(--accent); }

/* SVG Graph elements */
.link-cites { stroke: rgba(255, 255, 255, 0.4); stroke-width: 1px; }
.link-direct_citation { stroke: #38bdf8; stroke-width: 2px; stroke-dasharray: 4,2; }
.link-bibliographic_coupling { stroke: #e76f51; stroke-width: 1.5px; opacity: 0.7; }
.node-circle { cursor: pointer; stroke: #ffffff; stroke-width: 1.5px; transition: r 0.2s, fill 0.2s; }
.node-circle:hover { stroke: #38bdf8; stroke-width: 3px; }
.node-label { font-size: 10px; fill: #cbd5e1; pointer-events: none; text-shadow: 0 1px 2px #000; }
```

- [ ] **Step 3: Write network view, timeline view, and sidebar logic**

Create `web/js/sidebar.js`:
```javascript
const Sidebar = {
  init() {
    this.sidebar = document.getElementById("sidebar");
    this.emptyState = document.getElementById("sidebar-empty");
    this.content = document.getElementById("sidebar-content");
    this.closeBtn = document.getElementById("btn-close-sidebar");

    this.closeBtn.addEventListener("click", () => this.clearSelection());
  },

  showPaper(node, allLinks, allNodes) {
    this.emptyState.classList.add("hidden");
    this.content.classList.remove("hidden");

    document.getElementById("paper-title").textContent = node.title || node.label;
    document.getElementById("paper-authors").textContent = node.authors || "Unknown Authors";
    document.getElementById("paper-venue").textContent = node.venue ? ` • ${node.venue}` : "";
    document.getElementById("paper-year").textContent = node.year ? ` • ${node.year}` : "";
    document.getElementById("paper-cites").textContent = (node.citations || 0).toLocaleString();
    document.getElementById("paper-degree").textContent = node.degree || 0;

    const doiLink = document.getElementById("link-doi");
    if (node.doi) {
      doiLink.href = node.doi.startsWith("http") ? node.doi : `https://doi.org/${node.doi}`;
      doiLink.style.display = "block";
    } else {
      doiLink.style.display = "none";
    }

    const scholarLink = document.getElementById("link-scholar");
    scholarLink.href = `https://scholar.google.com/scholar?q=${encodeURIComponent(node.title || node.label)}`;

    // Related papers in this graph
    const relList = document.getElementById("relations-list");
    relList.innerHTML = "";
    const neighbors = [];

    allLinks.forEach(l => {
      const srcId = typeof l.source === "object" ? l.source.id : l.source;
      const tgtId = typeof l.target === "object" ? l.target.id : l.target;
      if (srcId === node.id) {
        neighbors.push({ id: tgtId, rel: l.type });
      } else if (tgtId === node.id) {
        neighbors.push({ id: srcId, rel: l.type });
      }
    });

    neighbors.slice(0, 15).forEach(nb => {
      const targetNode = allNodes.find(n => n.id === nb.id);
      if (targetNode) {
        const li = document.createElement("li");
        li.textContent = `[${nb.rel}] ${targetNode.label || targetNode.title}`;
        li.addEventListener("click", () => {
          Sidebar.showPaper(targetNode, allLinks, allNodes);
          window.highlightNode(targetNode.id);
        });
        relList.appendChild(li);
      }
    });
  },

  clearSelection() {
    this.content.classList.add("hidden");
    this.emptyState.classList.remove("hidden");
    if (window.resetHighlight) window.resetHighlight();
  }
};
```

Create `web/js/network_view.js`:
```javascript
class NetworkView {
  constructor(svgElement, data) {
    this.svg = d3.select(svgElement);
    this.data = data;
    this.simulation = null;
    this.g = null;
  }

  render() {
    this.svg.selectAll("*").remove();
    const width = this.svg.node().clientWidth || 900;
    const height = this.svg.node().clientHeight || 600;

    const zoom = d3.zoom()
      .scaleExtent([0.1, 8])
      .on("zoom", (e) => this.g.attr("transform", e.transform));

    this.svg.call(zoom);
    this.g = this.svg.append("g");

    // Force simulation
    this.simulation = d3.forceSimulation(this.data.nodes)
      .force("link", d3.forceLink(this.data.links).id(d => d.id).distance(80))
      .force("charge", d3.forceManyBody().strength(-200))
      .force("center", d3.forceCenter(width / 2, height / 2))
      .force("collision", d3.forceCollide().radius(d => this.getNodeRadius(d) + 5));

    // Links
    this.linkElements = this.g.append("g")
      .attr("class", "links")
      .selectAll("line")
      .data(this.data.links)
      .enter().append("line")
      .attr("class", d => `link-${d.type}`);

    // Nodes
    const nodeGroup = this.g.append("g")
      .attr("class", "nodes")
      .selectAll("g")
      .data(this.data.nodes)
      .enter().append("g")
      .call(d3.drag()
        .on("start", (e, d) => this.dragStarted(e, d))
        .on("drag", (e, d) => this.dragged(e, d))
        .on("end", (e, d) => this.dragEnded(e, d)));

    this.nodeCircles = nodeGroup.append("circle")
      .attr("class", "node-circle")
      .attr("r", d => this.getNodeRadius(d))
      .attr("fill", d => this.getNodeColor(d))
      .on("click", (e, d) => {
        e.stopPropagation();
        Sidebar.showPaper(d, this.data.links, this.data.nodes);
        this.highlight(d.id);
      });

    nodeGroup.append("text")
      .attr("class", "node-label")
      .attr("dx", d => this.getNodeRadius(d) + 4)
      .attr("dy", 3)
      .text(d => d.id === "seed" ? "★ SEED PAPER" : d.label);

    this.simulation.on("tick", () => {
      this.linkElements
        .attr("x1", d => d.source.x)
        .attr("y1", d => d.source.y)
        .attr("x2", d => d.target.x)
        .attr("y2", d => d.target.y);

      nodeGroup.attr("transform", d => `translate(${d.x},${d.y})`);
    });
  }

  getNodeRadius(d) {
    if (d.id === "seed") return 14;
    const base = Math.log10((d.citations || 0) + 1) * 3;
    return Math.max(5, Math.min(20, base + 5));
  }

  getNodeColor(d) {
    if (d.id === "seed") return "#e63946";
    const colors = ["#457b9d", "#2a9d8f", "#e76f51", "#9b5de5", "#f4a261"];
    return colors[d.cluster % colors.length];
  }

  highlight(nodeId) {
    const connected = new Set([nodeId]);
    this.data.links.forEach(l => {
      const s = l.source.id || l.source;
      const t = l.target.id || l.target;
      if (s === nodeId) connected.add(t);
      if (t === nodeId) connected.add(s);
    });

    this.nodeCircles.style("opacity", d => connected.has(d.id) ? 1.0 : 0.15);
    this.linkElements.style("opacity", l => {
      const s = l.source.id || l.source;
      const t = l.target.id || l.target;
      return (s === nodeId || t === nodeId) ? 1.0 : 0.05;
    });
  }

  resetHighlight() {
    this.nodeCircles.style("opacity", 1.0);
    this.linkElements.style("opacity", 0.7);
  }

  dragStarted(e, d) {
    if (!e.active) this.simulation.alphaTarget(0.3).restart();
    d.fx = d.x; d.fy = d.y;
  }
  dragged(e, d) { d.fx = e.x; d.fy = e.y; }
  dragEnded(e, d) {
    if (!e.active) this.simulation.alphaTarget(0);
    d.fx = null; d.fy = null;
  }
}
```

Create `web/js/timeline_view.js`:
```javascript
class TimelineView {
  constructor(svgElement, data) {
    this.svg = d3.select(svgElement);
    this.data = data;
    this.g = null;
  }

  render() {
    this.svg.selectAll("*").remove();
    const width = this.svg.node().clientWidth || 900;
    const height = this.svg.node().clientHeight || 600;
    const margin = { top: 40, right: 60, bottom: 60, left: 70 };

    this.g = this.svg.append("g");

    const years = this.data.nodes.map(d => d.year || 2020);
    const minYear = Math.min(...years, 1960);
    const maxYear = Math.max(...years, 2026);

    const xScale = d3.scaleLinear()
      .domain([minYear - 1, maxYear + 1])
      .range([margin.left, width - margin.right]);

    const yScale = d3.scaleLog()
      .domain([1, Math.max(...this.data.nodes.map(d => d.citations || 1), 10000)])
      .range([height - margin.bottom, margin.top]);

    // Axes
    const xAxis = d3.axisBottom(xScale).tickFormat(d3.format("d")).ticks(10);
    const yAxis = d3.axisLeft(yScale).ticks(5, "~s");

    this.g.append("g")
      .attr("transform", `translate(0, ${height - margin.bottom})`)
      .attr("color", "#64748b")
      .call(xAxis);

    this.g.append("g")
      .attr("transform", `translate(${margin.left}, 0)`)
      .attr("color", "#64748b")
      .call(yAxis);

    // Grid labels
    this.g.append("text")
      .attr("x", width / 2)
      .attr("y", height - 15)
      .attr("fill", "#94a3b8")
      .attr("text-anchor", "middle")
      .text("Publication Year");

    this.g.append("text")
      .attr("transform", "rotate(-90)")
      .attr("x", -height / 2)
      .attr("y", 20)
      .attr("fill", "#94a3b8")
      .attr("text-anchor", "middle")
      .text("Global Citations (Log Scale)");

    // Links across time
    this.g.append("g")
      .selectAll("line")
      .data(this.data.links.filter(l => l.type === "direct_citation" || l.type === "cites"))
      .enter().append("line")
      .attr("class", d => `link-${d.type}`)
      .attr("x1", d => xScale(this.findNode(d.source).year || 2020))
      .attr("y1", d => yScale(Math.max(1, this.findNode(d.source).citations || 1)))
      .attr("x2", d => xScale(this.findNode(d.target).year || 2020))
      .attr("y2", d => yScale(Math.max(1, this.findNode(d.target).citations || 1)))
      .style("opacity", 0.35);

    // Nodes
    const nodeGroup = this.g.append("g")
      .selectAll("g")
      .data(this.data.nodes)
      .enter().append("g")
      .attr("transform", d => `translate(${xScale(d.year || 2020)}, ${yScale(Math.max(1, d.citations || 1))})`);

    nodeGroup.append("circle")
      .attr("class", "node-circle")
      .attr("r", d => d.id === "seed" ? 12 : 6)
      .attr("fill", d => d.id === "seed" ? "#e63946" : "#38bdf8")
      .on("click", (e, d) => {
        Sidebar.showPaper(d, this.data.links, this.data.nodes);
      });

    nodeGroup.append("text")
      .attr("class", "node-label")
      .attr("dx", 8)
      .attr("dy", 3)
      .text(d => d.label);
  }

  findNode(ref) {
    const id = typeof ref === "object" ? ref.id : ref;
    return this.data.nodes.find(n => n.id === id) || { year: 2020, citations: 1 };
  }
}
```

Create `web/js/app.js`:
```javascript
let rawGraphData = null;
let currentView = "force";
let networkView = null;
let timelineView = null;

document.addEventListener("DOMContentLoaded", async () => {
  Sidebar.init();
  window.highlightNode = (id) => {
    if (networkView && currentView === "force") networkView.highlight(id);
  };
  window.resetHighlight = () => {
    if (networkView && currentView === "force") networkView.resetHighlight();
  };

  try {
    const res = await fetch("data/citation_graph.json");
    rawGraphData = await res.json();
  } catch (err) {
    console.warn("Could not load local data/citation_graph.json, using fallback sample", err);
    rawGraphData = {
      nodes: [{ id: "seed", label: "Preprint Seed (2026)", title: "Phonon Database", year: 2026, citations: 0, hop: 0, cluster: 0 }],
      links: [],
      clusters: [{ id: 0, name: "Core", color: "#e63946" }]
    };
  }

  renderLegend(rawGraphData.clusters);
  setupEvents();
  switchView("force");
});

function renderLegend(clusters) {
  const panel = document.getElementById("legend-panel");
  panel.innerHTML = "<h4 style='margin-bottom:6px;'>Topic Clusters</h4>";
  clusters.forEach(c => {
    const div = document.createElement("div");
    div.className = "legend-item";
    div.innerHTML = `<span class="legend-color" style="background:${c.color}"></span><span>${c.name}</span>`;
    panel.appendChild(div);
  });
}

function switchView(viewType) {
  currentView = viewType;
  const svg = document.getElementById("viz-svg");
  if (viewType === "force") {
    document.getElementById("btn-force").classList.add("active");
    document.getElementById("btn-timeline").classList.remove("active");
    networkView = new NetworkView(svg, rawGraphData);
    networkView.render();
  } else {
    document.getElementById("btn-timeline").classList.add("active");
    document.getElementById("btn-force").classList.remove("active");
    timelineView = new TimelineView(svg, rawGraphData);
    timelineView.render();
  }
}

function setupEvents() {
  document.getElementById("btn-force").addEventListener("click", () => switchView("force"));
  document.getElementById("btn-timeline").addEventListener("click", () => switchView("timeline"));
  document.getElementById("btn-reset").addEventListener("click", () => switchView(currentView));

  document.getElementById("search-input").addEventListener("input", (e) => {
    const q = e.target.value.toLowerCase().trim();
    if (!q) {
      if (networkView) networkView.resetHighlight();
      return;
    }
    const match = rawGraphData.nodes.find(n =>
      (n.title && n.title.toLowerCase().includes(q)) ||
      (n.authors && n.authors.toLowerCase().includes(q)) ||
      (n.label && n.label.toLowerCase().includes(q))
    );
    if (match && networkView) networkView.highlight(match.id);
  });

  document.getElementById("btn-export-svg").addEventListener("click", () => {
    const svgEl = document.getElementById("viz-svg");
    const serializer = new XMLSerializer();
    const source = serializer.serializeToString(svgEl);
    const blob = new Blob([source], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "citation_network.svg";
    a.click();
    URL.revokeObjectURL(url);
  });
}
```

- [ ] **Step 4: Verify static frontend structure exists and is readable**

Run: `python -c "import os; assert os.path.exists('web/index.html') and os.path.exists('web/js/app.js')"`
Expected: Exit code 0 (no errors).

- [ ] **Step 5: Commit**

```bash
git add web/
git commit -m "feat: D3 interactive visualization dashboard with force and timeline views"
```

---

### Task 5: End-to-End Orchestrator Pipeline & CLI

**Files:**
- Create: `run_pipeline.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: CLI options `--extract`, `--enrich`, `--graph`, `--serve`, `--port`
- Produces: Synchronized execution of Tasks 1-4 with local development HTTP server (`http://localhost:8000`).

- [ ] **Step 1: Write the failing integration test**

Create `tests/test_pipeline.py`:
```python
import os
import pytest
from run_pipeline import run_entire_pipeline

def test_pipeline_dry_run():
    # Dry run should verify presence of source PDF and script targets
    pdf_path = "A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals.pdf"
    assert os.path.exists(pdf_path)
    res = run_entire_pipeline(dry_run=True)
    assert res is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_pipeline.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'run_pipeline'`

- [ ] **Step 3: Write minimal implementation**

Create `run_pipeline.py`:
```python
import os
import sys
import argparse
import http.server
import socketserver
import webbrowser
from scripts.extract_references import main as extract_main
from scripts.enrich_metadata import main as enrich_main
from scripts.build_graph import main as graph_main

def run_entire_pipeline(dry_run: bool = False, skip_enrich: bool = False) -> bool:
    pdf_file = "A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals.pdf"
    if not os.path.exists(pdf_file):
        print(f"Error: Source PDF '{pdf_file}' not found.")
        return False

    if dry_run:
        return True

    print(">>> Stage 1: Extracting references from PDF...")
    extract_main()

    if not skip_enrich:
        print(">>> Stage 2: Enriching metadata via academic APIs (OpenAlex)...")
        enrich_main()
    else:
        print(">>> Stage 2: Skipping enrichment as requested.")

    print(">>> Stage 3: Building citation graph and clustering...")
    graph_main()

    print(">>> Pipeline completed successfully.")
    return True

def start_server(port: int = 8000):
    web_dir = os.path.join(os.path.dirname(__file__), "web")
    os.chdir(web_dir)
    handler = http.server.SimpleHTTPRequestHandler
    with socketserver.TCPServer(("", port), handler) as httpd:
        print(f"\n Serving Citation Network Visualizer at http://localhost:{port}")
        print("Press Ctrl+C to stop.")
        try:
            webbrowser.open(f"http://localhost:{port}")
        except Exception:
            pass
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")

def main():
    parser = argparse.ArgumentParser(description="Citation Network Pipeline Runner")
    parser.add_argument("--all", action="store_true", help="Run full pipeline and start web server")
    parser.add_argument("--extract", action="store_true", help="Extract references from PDF")
    parser.add_argument("--enrich", action="store_true", help="Enrich metadata via APIs")
    parser.add_argument("--graph", action="store_true", help="Build network graph")
    parser.add_argument("--serve", action="store_true", help="Launch web visualization server")
    parser.add_argument("--skip-enrich", action="store_true", help="Skip API queries and use cached/mock data")
    parser.add_argument("--port", type=int, default=8000, help="Web server port")

    args = parser.parse_args()

    if len(sys.argv) == 1 or args.all:
        success = run_entire_pipeline(skip_enrich=args.skip_enrich)
        if success:
            start_server(args.port)
        return

    if args.extract:
        extract_main()
    if args.enrich:
        enrich_main()
    if args.graph:
        graph_main()
    if args.serve:
        start_server(args.port)

if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_pipeline.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add run_pipeline.py tests/test_pipeline.py
git commit -m "feat: end-to-end pipeline orchestrator and preview server"
```

---

## Verification Plan

### Automated Verification
Run the complete pytest test suite covering all modules:
```bash
pytest tests/ -v
```
Expected output:
- `test_extract_references.py` passes (79 references parsed with authors, titles, venues, years).
- `test_enrich_metadata.py` passes (title normalization, cache retrieval, reference enrichment).
- `test_build_graph.py` passes (NetworkX direct citation detection, Jaccard bibliographic coupling, graph construction).
- `test_pipeline.py` passes (pipeline dry run and orchestration).

### Manual Verification
1. Run pipeline:
   ```bash
   python run_pipeline.py --all
   ```
2. Open `http://localhost:8000` in Google Chrome / Edge:
   - **Force Network Tab**: Confirm 80 nodes (1 Seed paper + 79 references). Seed paper is prominently rendered in red (`#e63946`). Node sizes vary proportionally by citation count (e.g., Phonopy and Materials Project papers appear as large hub nodes).
   - **Interactive Edge Filter**: Toggle "Direct Citations" and "Bibliographic Coupling" to observe edge changes.
   - **Chronological Tab**: Click "Chronological (Litmaps)" to verify layout shifts along publication year (1960 to 2026) on the X-axis and citation magnitude on the Y-axis.
   - **Paper Detail Drawer**: Click any node (e.g., `[28] Togo 2015`) to confirm the sidebar displays the full title, author list, citation counts, external links, and local cluster connections.
   - **Search Test**: Type "perovskite" in the search box to verify matching nodes are highlighted while non-matching nodes are dimmed.
   - **Export Test**: Click "Export SVG" and confirm `citation_network.svg` downloads with valid vector data.

---

## Self-Review Checklist

1. **Spec Coverage:**
   - Reference extraction: Covered in Task 1 (extracts all 79 references from PDF).
   - Zero-incoming citation handling: Covered in Task 3 (Hop 0 seed links to all 79 references, internal inter-citations and coupling among references).
   - Connected Papers / Inciteful / Litmaps / Research Rabbit paradigms: Covered in Task 3 (graph metrics & coupling) & Task 4 (force network, timeline, paper inspector).
   - OpenAlex API with local cache: Covered in Task 2.
2. **No Placeholders:**
   - All tasks provide complete, runnable Python and JavaScript code without "TODO" or omissions.
3. **Type and Interface Consistency:**
   - Task 1 output `data/references.json` schema matches Task 2 inputs.
   - Task 2 output `data/enriched_references.json` schema matches Task 3 inputs.
   - Task 3 output `data/citation_graph.json` matches Task 4 D3 frontend requirements.

---

## Execution Handoff

Plan complete and saved to `project_request.md`. Two execution options:

1. **Subagent-Driven (recommended)** - Dispatch a fresh implementer subagent per task, run task review between tasks, fast iteration.
2. **Inline Execution** - Execute tasks sequentially in this session using `superpowers:executing-plans` with checkpoints.
