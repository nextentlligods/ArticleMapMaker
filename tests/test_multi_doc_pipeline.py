import json
import pytest

from article_map_maker import PipelineConfig, SeedInput, build_literature_graph, discover_seed_inputs
from article_map_maker.models import ExtractedSeed, RawReference
import run_pipeline


def _mock_pdf_extractor_factory(mapping):
    def _extract(path):
        if path in mapping:
            val = mapping[path]
            if isinstance(val, Exception):
                raise val
            return val
        raise FileNotFoundError(f"Mock missing PDF: {path}")

    return _extract


def test_build_literature_graph_soft_limit_warning_and_hard_limit_error(tmp_path):
    mapping = {}
    inputs = []
    for i in range(1, 5):
        p = f"paper_{i}.pdf"
        inputs.append(p)
        mapping[p] = ExtractedSeed(
            source=p,
            kind="pdf",
            title=f"Sample Paper Number {i}",
            year=2020 + i,
            references=[
                RawReference(
                    ref_id=1,
                    raw_text="Shared Ref",
                    title="Universal Foundational Work",
                    year=2010,
                )
            ],
        )

    out_path = tmp_path / "graph.json"
    cfg = PipelineConfig(
        online_lookup=False,
        fail_fast=False,
        soft_limit=2,
        max_papers=4,
        output_path=str(out_path),
        cache_dir=str(tmp_path / "cache"),
    )
    graph = build_literature_graph(
        inputs,
        config=cfg,
        pdf_extractor=_mock_pdf_extractor_factory(mapping),
    )

    assert out_path.exists()
    assert any("soft_limit" in w for w in graph["meta"]["warnings"])
    assert graph["meta"]["stats"]["total_seeds"] == 4
    assert graph["meta"]["stats"]["shared_references"] == 1

    # Hard cap violation raises ValueError
    cfg_tight = cfg.with_overrides(max_papers=3)
    with pytest.raises(ValueError, match="max_papers"):
        build_literature_graph(
            inputs,
            config=cfg_tight,
            pdf_extractor=_mock_pdf_extractor_factory(mapping),
        )


def test_fail_fast_toggle_controls_error_behavior(tmp_path):
    good = ExtractedSeed(
        source="good.pdf",
        kind="pdf",
        title="Valid Research Paper",
        year=2024,
        references=[RawReference(ref_id=1, raw_text="Ref A", title="Reference Paper A", year=2019)],
    )
    extractor = _mock_pdf_extractor_factory(
        {
            "good.pdf": good,
            "broken.pdf": RuntimeError("Corrupted PDF stream"),
        }
    )

    # fail_fast=False skips broken.pdf and succeeds with recorded failed_inputs
    cfg_lenient = PipelineConfig(
        online_lookup=False,
        fail_fast=False,
        output_path=str(tmp_path / "lenient.json"),
        cache_dir=str(tmp_path / "cache"),
    )
    res = build_literature_graph(["good.pdf", "broken.pdf"], config=cfg_lenient, pdf_extractor=extractor)
    assert res["meta"]["succeeded_inputs"] == 1
    assert len(res["meta"]["failed_inputs"]) == 1
    assert res["meta"]["failed_inputs"][0]["source"] == "broken.pdf"

    # fail_fast=True aborts immediately
    cfg_strict = cfg_lenient.with_overrides(fail_fast=True)
    with pytest.raises(RuntimeError, match="Corrupted PDF stream"):
        build_literature_graph(["good.pdf", "broken.pdf"], config=cfg_strict, pdf_extractor=extractor)


def test_discover_seed_inputs_directory_and_mixed_sources(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.4")
    (tmp_path / "notes.txt").write_text("ignore", encoding="utf-8")
    (sub / "b.pdf").write_bytes(b"%PDF-1.4")

    non_rec = discover_seed_inputs(pdf_dir=str(tmp_path), recursive=False, dois=["10.1000/test"], arxiv_ids=["2401.00001"])
    assert len(non_rec) == 3
    assert [i.kind for i in non_rec] == ["pdf", "doi", "arxiv"]

    rec = discover_seed_inputs(pdf_dir=str(tmp_path), recursive=True)
    assert len(rec) == 2


def test_cli_v2_mode_outputs_json_without_launching_server(tmp_path, monkeypatch):
    pdf1 = tmp_path / "p1.pdf"
    pdf2 = tmp_path / "p2.pdf"
    pdf1.write_bytes(b"%PDF-1.4")
    pdf2.write_bytes(b"%PDF-1.4")
    out_json = tmp_path / "out" / "survey.json"

    served = []
    monkeypatch.setattr(run_pipeline, "start_server", lambda *a, **kw: served.append((a, kw)))
    monkeypatch.setattr(
        "article_map_maker.pipeline.extract_seed_from_pdf",
        lambda p: ExtractedSeed(
            source=p,
            kind="pdf",
            title=f"Title for {p}",
            year=2024,
            references=[RawReference(ref_id=1, raw_text="Common", title="Common Cited Paper", year=2018)],
        ),
    )

    rc = run_pipeline.main(
        ["--pdfs", str(pdf1), str(pdf2), "--offline", "--no-fail-fast", "-o", str(out_json)]
    )
    assert rc == 0
    assert out_json.exists()
    assert served == []  # Strictly decoupled: no web server started

    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["schema_version"] == "2.0"
    assert data["meta"]["stats"]["total_seeds"] == 2
    assert data["meta"]["stats"]["shared_references"] == 1
