from article_map_maker.config import PipelineConfig
from article_map_maker.deduplication import PaperRegistry
from article_map_maker.graph_builder import (
    assemble_pointer_graph,
    compute_bibliographic_coupling_inverted,
)
from article_map_maker.models import ExtractedSeed, RawReference


def _assert_pointer_invariants(graph):
    assert graph["schema_version"] == "2.0"
    papers = graph["papers"]
    seeds = graph["seeds"]

    # 1. Referential integrity
    for sid in seeds:
        assert sid in papers
        assert papers[sid]["is_seed"] is True

    for cid, cinfo in graph["clusters"].items():
        for pid in cinfo["paper_ids"]:
            assert pid in papers

    for pid, node in papers.items():
        assert node["id"] == pid
        # 2. Bidirectional cites / cited_by consistency
        for tgt in node["cites"]:
            assert tgt in papers
            assert tgt != pid
            assert pid in papers[tgt]["cited_by"]

        for src in node["cited_by"]:
            assert src in papers
            assert pid in papers[src]["cites"]

        # 3. Seed co-citation consistency
        expected_seeds = sorted(s for s in node["cited_by"] if papers[s]["is_seed"])
        assert node["cited_by_seeds"] == expected_seeds
        assert node["metrics"]["seed_citation_count"] == len(expected_seeds)

        # 4. Symmetric, loop-free coupling pointers
        for coupled in node["coupled_with"]:
            other = coupled["id"]
            weight = coupled["weight"]
            assert other in papers
            assert other != pid
            back = [x for x in papers[other]["coupled_with"] if x["id"] == pid]
            assert len(back) == 1
            assert back[0]["weight"] == weight


def test_inverted_index_coupling_matches_exact_jaccard():
    ref_sets = {
        "A": {"W1", "W2", "W3", "W4"},
        "B": {"W3", "W4", "W5", "W6"},  # Jaccard(A,B) = 2/6 = 0.3333
        "C": {"W9", "W10"},             # Disjoint
    }
    adj = compute_bibliographic_coupling_inverted(ref_sets, threshold=0.1, max_per_paper=10)
    assert len(adj["A"]) == 1
    assert adj["A"][0]["id"] == "B"
    assert abs(adj["A"][0]["weight"] - 0.3333) < 0.001
    assert adj["B"][0]["id"] == "A"
    assert adj["C"] == []


def test_assemble_pointer_graph_enforces_all_invariants_and_dynamic_clusters():
    seed1 = ExtractedSeed(
        source="s1.pdf",
        kind="pdf",
        title="Graph Neural Networks for Molecules",
        authors=["Alice"],
        authors_text="Alice",
        year=2024,
        openalex_id="https://openalex.org/W10",
        concepts=["Graph Neural Networks", "Chemistry"],
        references=[
            RawReference(
                ref_id=1,
                raw_text="Shared Ref",
                title="Message Passing Neural Networks",
                authors="Gilmer J",
                year=2017,
                openalex_id="https://openalex.org/W100",
                citation_count=5000,
                referenced_works=["W900", "W901"],
                concepts=["Graph Neural Networks", "Deep Learning"],
            ),
            RawReference(
                ref_id=2,
                raw_text="Private Ref 1",
                title="Attention in Graphs",
                authors="Velickovic P",
                year=2018,
                openalex_id="https://openalex.org/W101",
                citation_count=8000,
                referenced_works=["W100", "W900", "W901"],
                concepts=["Graph Neural Networks"],
            ),
        ],
    )
    seed2 = ExtractedSeed(
        source="s2.pdf",
        kind="pdf",
        title="Equivariant Molecular Dynamics",
        authors=["Bob"],
        authors_text="Bob",
        year=2025,
        openalex_id="https://openalex.org/W20",
        concepts=["Molecular Dynamics", "Graph Neural Networks"],
        references=[
            RawReference(
                ref_id=1,
                raw_text="Shared Ref",
                title="Message Passing Neural Networks",
                authors="Gilmer J",
                year=2017,
                openalex_id="https://openalex.org/W100",
                citation_count=5000,
                referenced_works=["W900", "W901"],
                concepts=["Graph Neural Networks", "Deep Learning"],
            ),
            # Seed 2 cites Seed 1 directly
            RawReference(
                ref_id=2,
                raw_text="Alice. Graph Neural Networks for Molecules. 2024.",
                title="Graph Neural Networks for Molecules",
                authors="Alice",
                year=2024,
                openalex_id="https://openalex.org/W10",
            ),
        ],
    )

    papers, seed_ids, pairs = PaperRegistry().build_corpus([seed1, seed2])
    cfg = PipelineConfig(online_lookup=False, coupling_threshold=0.05)
    graph = assemble_pointer_graph(papers, seed_ids, pairs, cfg)

    _assert_pointer_invariants(graph)

    stats = graph["meta"]["stats"]
    assert stats["total_seeds"] == 2
    assert stats["total_papers"] == 4
    assert stats["shared_references"] == 1
    assert stats["seed_to_seed_edges"] == 1

    # Shared paper W100 must point back to both seeds
    assert graph["papers"]["W100"]["cited_by_seeds"] == ["W10", "W20"]
    assert graph["papers"]["W100"]["metrics"]["seed_citation_count"] == 2

    # Inter-reference citation: W101 cites W100
    assert "W100" in graph["papers"]["W101"]["cites"]
    assert "W101" in graph["papers"]["W100"]["cited_by"]

    # Dynamic cluster naming must NOT contain hardcoded phonon domain strings
    for cinfo in graph["clusters"].values():
        assert "Phonon" not in cinfo["name"]
        assert cinfo["name"]
