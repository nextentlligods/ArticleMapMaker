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
