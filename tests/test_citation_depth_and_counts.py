import json
import pytest

from article_map_maker import OpenAlexClient, PipelineConfig, build_literature_graph
from article_map_maker.models import ExtractedSeed, RawReference
import run_pipeline


def _make_mock_openalex_http(works_by_short_id):
    calls = []

    def fake_http(url):
        calls.append(url)
        results = []
        for sid, work in works_by_short_id.items():
            if sid in url:
                results.append(work)
        if "/works/https" in url:
            for sid, work in works_by_short_id.items():
                if work.get("doi") and work["doi"].split("doi.org/")[-1] in url:
                    return work
            return {}
        return {"results": results}

    return fake_http, calls


def _sample_works_db():
    return {
        "W100": {
            "id": "https://openalex.org/W100",
            "doi": "https://doi.org/10.1000/hop1",
            "title": "Hop 1 Paper",
            "publication_year": 2020,
            "cited_by_count": 321,
            "referenced_works": ["https://openalex.org/W200", "https://openalex.org/W201"],
            "concepts": [{"display_name": "Physics"}],
            "authorships": [{"author": {"display_name": "Author Hop1"}}],
            "primary_location": {"source": {"display_name": "PRL"}},
        },
        "W200": {
            "id": "https://openalex.org/W200",
            "doi": "https://doi.org/10.1000/hop2a",
            "title": "Hop 2 Paper A",
            "publication_year": 2015,
            "cited_by_count": 1500,
            "referenced_works": ["https://openalex.org/W300", "https://openalex.org/W100"],
            "concepts": [{"display_name": "Physics"}],
            "authorships": [{"author": {"display_name": "Author Hop2A"}}],
            "primary_location": {"source": {"display_name": "Nature"}},
        },
        "W201": {
            "id": "https://openalex.org/W201",
            "doi": "https://doi.org/10.1000/hop2b",
            "title": "Hop 2 Paper B",
            "publication_year": 2016,
            "cited_by_count": 450,
            "referenced_works": ["https://openalex.org/W300"],
            "concepts": [{"display_name": "Materials"}],
            "authorships": [{"author": {"display_name": "Author Hop2B"}}],
            "primary_location": {"source": {"display_name": "Science"}},
        },
        "W300": {
            "id": "https://openalex.org/W300",
            "doi": "https://doi.org/10.1000/hop3",
            "title": "Hop 3 Foundational Paper",
            "publication_year": 1995,
            "cited_by_count": 12000,
            "referenced_works": [],
            "concepts": [{"display_name": "Physics"}],
            "authorships": [{"author": {"display_name": "Author Hop3"}}],
            "primary_location": {"source": {"display_name": "RevModPhys"}},
        },
    }


def _make_seed():
    return ExtractedSeed(
        source="seed.pdf",
        kind="pdf",
        title="Seed Paper 2026",
        authors=["Seed Author"],
        authors_text="Seed Author",
        year=2026,
        openalex_id="https://openalex.org/W1",
        citation_count=7,
        references=[
            RawReference(
                ref_id=1,
                raw_text="Hop 1 Paper",
                title="Hop 1 Paper",
                authors="Author Hop1",
                year=2020,
                doi="10.1000/hop1",
                openalex_id="https://openalex.org/W100",
                citation_count=321,
                referenced_works=["W200", "W201"],
            )
        ],
    )


def test_config_validates_citation_depth():
    assert PipelineConfig().citation_depth == 1
    assert PipelineConfig(citation_depth=3, max_expanded_papers=200).citation_depth == 3
    with pytest.raises(ValueError, match="citation_depth"):
        PipelineConfig(citation_depth=0)
    with pytest.raises(ValueError, match="citation_depth"):
        PipelineConfig(citation_depth=True)


def test_multihop_citation_depth_1_2_3_and_top_level_citation_counts(tmp_path):
    works_db = _sample_works_db()

    # Depth 1: only Seed (W1) + Hop 1 (W100)
    fake_http1, _ = _make_mock_openalex_http(works_db)
    cfg1 = PipelineConfig(
        online_lookup=True,
        citation_depth=1,
        request_delay_sec=0.0,
        cache_dir=str(tmp_path / "cache1"),
        output_path=str(tmp_path / "g1.json"),
    )
    g1 = build_literature_graph(
        ["seed.pdf"],
        config=cfg1,
        client=OpenAlexClient(cfg1, http_get_json=fake_http1),
        pdf_extractor=lambda _: _make_seed(),
    )
    assert set(g1["papers"].keys()) == {"W1", "W100"}
    assert g1["meta"]["stats"]["max_hop"] == 1
    assert g1["papers"]["W100"]["citation_count"] == 321
    assert g1["papers"]["W100"]["in_graph_cited_by_count"] == 1
    assert g1["papers"]["W1"]["citation_count"] == 7
    assert g1["papers"]["W1"]["in_graph_cited_by_count"] == 0

    # Depth 2: adds W200 and W201 (hop=2), NOT W300
    fake_http2, _ = _make_mock_openalex_http(works_db)
    cfg2 = PipelineConfig(
        online_lookup=True,
        citation_depth=2,
        request_delay_sec=0.0,
        cache_dir=str(tmp_path / "cache2"),
        output_path=str(tmp_path / "g2.json"),
    )
    g2 = build_literature_graph(
        ["seed.pdf"],
        config=cfg2,
        client=OpenAlexClient(cfg2, http_get_json=fake_http2),
        pdf_extractor=lambda _: _make_seed(),
    )
    assert set(g2["papers"].keys()) == {"W1", "W100", "W200", "W201"}
    assert g2["meta"]["stats"]["max_hop"] == 2
    assert g2["meta"]["stats"]["papers_by_hop"] == {"0": 1, "1": 1, "2": 2}
    assert g2["papers"]["W200"]["hop"] == 2
    assert g2["papers"]["W200"]["citation_count"] == 1500
    assert g2["papers"]["W200"]["in_graph_cited_by_count"] == 1
    assert "W200" in g2["papers"]["W100"]["cites"]
    assert "W100" in g2["papers"]["W200"]["cited_by"]

    # Depth 3: adds W300 (hop=3), cited by BOTH W200 and W201 => in_graph_cited_by_count == 2
    fake_http3, _ = _make_mock_openalex_http(works_db)
    cfg3 = PipelineConfig(
        online_lookup=True,
        citation_depth=3,
        request_delay_sec=0.0,
        cache_dir=str(tmp_path / "cache3"),
        output_path=str(tmp_path / "g3.json"),
    )
    g3 = build_literature_graph(
        ["seed.pdf"],
        config=cfg3,
        client=OpenAlexClient(cfg3, http_get_json=fake_http3),
        pdf_extractor=lambda _: _make_seed(),
    )
    assert set(g3["papers"].keys()) == {"W1", "W100", "W200", "W201", "W300"}
    assert g3["meta"]["stats"]["max_hop"] == 3
    assert g3["meta"]["stats"]["papers_by_hop"] == {"0": 1, "1": 1, "2": 2, "3": 1}
    assert g3["papers"]["W300"]["hop"] == 3
    assert g3["papers"]["W300"]["citation_count"] == 12000
    assert g3["papers"]["W300"]["in_graph_cited_by_count"] == 2
    assert g3["papers"]["W300"]["metrics"]["citations"] == 12000
    assert g3["papers"]["W300"]["metrics"]["in_degree"] == 2


def test_max_expanded_papers_cap_and_offline_depth_safety(tmp_path):
    works_db = _sample_works_db()

    # Cap expansion to 1 new paper
    fake_http, _ = _make_mock_openalex_http(works_db)
    cfg_cap = PipelineConfig(
        online_lookup=True,
        citation_depth=3,
        max_expanded_papers=1,
        request_delay_sec=0.0,
        cache_dir=str(tmp_path / "cache_cap"),
        output_path=str(tmp_path / "g_cap.json"),
    )
    g_cap = build_literature_graph(
        ["seed.pdf"],
        config=cfg_cap,
        client=OpenAlexClient(cfg_cap, http_get_json=fake_http),
        pdf_extractor=lambda _: _make_seed(),
    )
    assert len(g_cap["papers"]) == 3  # W1 + W100 + 1 expanded hop-2 paper
    assert any("max_expanded_papers" in w for w in g_cap["meta"]["warnings"])

    # Offline mode with depth=2 must make ZERO HTTP calls and warn gracefully
    fake_http_off, calls_off = _make_mock_openalex_http(works_db)
    cfg_off = PipelineConfig(
        online_lookup=False,
        citation_depth=2,
        cache_dir=str(tmp_path / "cache_off"),
        output_path=str(tmp_path / "g_off.json"),
    )
    g_off = build_literature_graph(
        ["seed.pdf"],
        config=cfg_off,
        client=OpenAlexClient(cfg_off, http_get_json=fake_http_off),
        pdf_extractor=lambda _: _make_seed(),
    )
    assert calls_off == []
    assert any("online_lookup=False" in w for w in g_off["meta"]["warnings"])


def test_cli_depth_and_max_expanded_flags(tmp_path, monkeypatch):
    pdf1 = tmp_path / "s.pdf"
    pdf1.write_bytes(b"%PDF-1.4")
    out_json = tmp_path / "out.json"

    monkeypatch.setattr(
        "article_map_maker.pipeline.extract_seed_from_pdf",
        lambda _: _make_seed(),
    )
    rc = run_pipeline.main(
        ["--pdfs", str(pdf1), "--offline", "--depth", "2", "--max-expanded-papers", "150", "-o", str(out_json)]
    )
    assert rc == 0
    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["meta"]["config"]["citation_depth"] == 2
    assert data["meta"]["config"]["max_expanded_papers"] == 150
    assert "citation_count" in data["papers"]["W100"]
    assert "in_graph_cited_by_count" in data["papers"]["W100"]
