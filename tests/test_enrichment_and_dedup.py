from article_map_maker.config import PipelineConfig
from article_map_maker.deduplication import PaperRegistry, compute_canonical_id
from article_map_maker.enrichment import OpenAlexClient
from article_map_maker.models import ExtractedSeed, RawReference


def test_offline_lookup_makes_zero_http_calls(tmp_path):
    calls = []

    def fake_http(url):
        calls.append(url)
        return {}

    cfg = PipelineConfig(online_lookup=False, cache_dir=str(tmp_path / "cache"))
    client = OpenAlexClient(cfg, http_get_json=fake_http)

    seed = ExtractedSeed(
        source="a.pdf",
        kind="pdf",
        title="Offline Test Paper",
        doi="10.1234/offline.1",
        references=[
            RawReference(ref_id=1, raw_text="Ref one", title="Some Reference Paper", doi="10.1234/ref.1")
        ],
    )
    client.enrich_seed(seed)
    client.enrich_references_across_seeds([seed])
    assert calls == []


def test_batch_doi_lookup_and_caching(tmp_path):
    calls = []

    def fake_http(url):
        calls.append(url)
        return {
            "results": [
                {
                    "id": "https://openalex.org/W100",
                    "doi": "https://doi.org/10.1000/abc",
                    "title": "Batch Paper A",
                    "publication_year": 2021,
                    "cited_by_count": 42,
                    "referenced_works": ["https://openalex.org/W200"],
                    "concepts": [{"display_name": "Machine Learning"}],
                    "authorships": [{"author": {"display_name": "Alice Smith"}}],
                    "primary_location": {"source": {"display_name": "Nature"}},
                }
            ]
        }

    cfg = PipelineConfig(
        online_lookup=True,
        cache_dir=str(tmp_path / "cache"),
        request_delay_sec=0.0,
    )
    client = OpenAlexClient(cfg, http_get_json=fake_http)

    # First call hits fake_http once
    res1 = client.fetch_batch_by_dois(["10.1000/abc", "https://doi.org/10.1000/ABC."])
    assert "10.1000/abc" in res1
    assert res1["10.1000/abc"]["citation_count"] == 42
    assert len(calls) == 1

    # Second call served entirely from MD5 disk cache
    res2 = client.fetch_batch_by_dois(["10.1000/abc"])
    assert res2["10.1000/abc"]["short_id"] == "W100"
    assert len(calls) == 1


def test_cross_seed_deduplication_and_seed_to_seed_merge():
    seed_a = ExtractedSeed(
        source="paper_a.pdf",
        kind="pdf",
        title="Foundational Neural Force Fields",
        authors=["Alice Smith"],
        authors_text="Alice Smith",
        year=2023,
        doi="10.1000/seed-a",
        openalex_id="https://openalex.org/W1001",
        references=[
            RawReference(
                ref_id=1,
                raw_text="Shared Classic Paper",
                title="Shared Classic Method for Lattice Dynamics",
                authors="Kohn W",
                year=1965,
                doi="10.1000/classic",
            )
        ],
    )
    seed_b = ExtractedSeed(
        source="paper_b.pdf",
        kind="pdf",
        title="Follow-up Benchmark on Neural Force Fields",
        authors=["Bob Chen"],
        authors_text="Bob Chen",
        year=2025,
        doi="10.1000/seed-b",
        references=[
            # Same classic paper matched via normalized title + year even without DOI
            RawReference(
                ref_id=1,
                raw_text="Shared Classic Method",
                title="Shared Classic Method for Lattice Dynamics!",
                authors="Kohn W, Sham LJ",
                year=1965,
                openalex_id="https://openalex.org/W9000",
            ),
            # Seed B directly cites Seed A!
            RawReference(
                ref_id=2,
                raw_text="Alice Smith. Foundational Neural Force Fields. 2023.",
                title="Foundational Neural Force Fields",
                authors="Alice Smith",
                year=2023,
                doi="10.1000/seed-a",
            ),
        ],
    )

    registry = PaperRegistry()
    papers, seed_ids, pairs = registry.build_corpus([seed_a, seed_b])

    # Only 3 canonical entities total: Seed A, Seed B, and Shared Classic (promoted to W9000)
    assert len(papers) == 3
    assert len(seed_ids) == 2
    assert "W1001" in seed_ids
    assert "W9000" in papers
    assert papers["W1001"].is_seed is True
    assert papers["W9000"].is_seed is False

    # Both seeds cite W9000, and Seed B cites Seed A (W1001)
    assert ("W1001", "W9000") in pairs
    seed_b_id = [s for s in seed_ids if s != "W1001"][0]
    assert (seed_b_id, "W9000") in pairs
    assert (seed_b_id, "W1001") in pairs


def test_canonical_id_priority_cascade():
    assert compute_canonical_id(openalex_id="https://openalex.org/W555", doi="10.1/x", title="Test") == "W555"
    assert compute_canonical_id(doi="https://doi.org/10.1000/Test.", title="Test") == "doi:10.1000/test"
    cid = compute_canonical_id(title="A Completely Offline Paper Title", year=2020)
    assert cid.startswith("local:")
