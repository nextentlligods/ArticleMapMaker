import json
import pytest

from article_map_maker.config import PipelineConfig, load_config
from article_map_maker.models import SeedInput
from article_map_maker.pdf_parser import (
    clean_doi,
    extract_arxiv_id,
    extract_reference_section_from_pages,
    extract_seed_metadata_from_text,
    parse_reference_entries,
)


def test_config_defaults_and_overrides(tmp_path):
    cfg = PipelineConfig()
    assert cfg.online_lookup is True
    assert cfg.fail_fast is False
    assert cfg.soft_limit == 20
    assert cfg.max_papers == 50
    assert cfg.web_max_nodes == 300
    assert cfg.web_max_edges == 1500

    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps({"online_lookup": False, "fail_fast": True, "max_papers": 12}),
        encoding="utf-8",
    )

    loaded = load_config(str(cfg_file), max_papers=25, online_lookup=None)
    assert loaded.online_lookup is False
    assert loaded.fail_fast is True
    assert loaded.max_papers == 25


def test_config_validation_rejects_invalid_values():
    with pytest.raises(ValueError):
        PipelineConfig(max_papers=0)
    with pytest.raises(ValueError):
        PipelineConfig(coupling_threshold=1.5)
    with pytest.raises(ValueError):
        PipelineConfig.from_dict({"unknown_option": 123})


def test_seed_input_validation():
    s = SeedInput("paper.pdf", kind="PDF")
    assert s.kind == "pdf"
    with pytest.raises(ValueError):
        SeedInput("paper.pdf", kind="bibtex")


def test_extract_reference_section_stops_at_appendix():
    pages = [
        "Title of Paper\nAbstract\nWe cite something in References section below.",
        "2. Methods\nDetails here.",
        "References\n[1] Alice A. First paper. Nature. 2020.\n[2] Bob B. Second paper. Science. 2021.\nAppendix A\nExtra proofs and derivations.",
    ]
    sec = extract_reference_section_from_pages(pages)
    assert "[1] Alice A." in sec
    assert "[2] Bob B." in sec
    assert "Extra proofs" not in sec


def test_parse_bracket_numbered_references():
    section = """
    [1] He Y, Galli G. Perovskites for solar thermoelectric applications. Chemistry of Materials. 2014;26(18):5394-400. doi:10.1021/cm5026766.
    [2] Togo A, Tanaka I. First principles phonon calculations in materials science. Scripta Materialia. 2015;108:1-5. arXiv:1506.08498
    """
    refs = parse_reference_entries(section)
    assert len(refs) == 2
    assert refs[0].ref_id == 1
    assert refs[0].year == 2014
    assert refs[0].doi == "10.1021/cm5026766"
    assert refs[1].ref_id == 2
    assert refs[1].arxiv_id == "1506.08498"


def test_parse_dot_numbered_and_paren_references():
    section = """
    1. Vaswani A, Shazeer N. Attention is all you need. NeurIPS. 2017.
    2. Devlin J, Chang MW. BERT: Pre-training of Deep Bidirectional Transformers. NAACL. 2019.
    """
    refs = parse_reference_entries(section)
    assert len(refs) == 2
    assert refs[0].ref_id == 1
    assert "Attention is all you need" in refs[0].title
    assert refs[1].year == 2019


def test_parse_author_year_unnumbered_references():
    section = """
    Kohn, W., & Sham, L. J. (1965). Self-consistent equations including exchange and correlation effects. Physical Review, 140(4A), A1133.

    Perdew, J. P., Burke, K., & Ernzerhof, M. (1996). Generalized gradient approximation made simple. Physical Review Letters, 77(18), 3865.
    """
    refs = parse_reference_entries(section)
    assert len(refs) == 2
    assert refs[0].year == 1965
    assert "Self-consistent equations" in refs[0].title
    assert refs[1].year == 1996
    assert "Generalized gradient approximation" in refs[1].title


def test_extract_seed_metadata_from_text():
    first_page = """
    arXiv:2401.01234v1 [cond-mat.mtrl-sci] 12 Jan 2024
    Universal Neural Force Fields for Crystal Lattice Dynamics
    Jane Doe, John Smith, Alice Chen
    Department of Physics, Example University
    Abstract
    We present a benchmark study with DOI: 10.1038/s41524-024-00001-x.
    """
    meta = extract_seed_metadata_from_text(first_page, pdf_metadata={}, fallback_name="fallback.pdf")
    assert "Universal Neural Force Fields" in meta["title"]
    assert meta["doi"] == "10.1038/s41524-024-00001-x"
    assert meta["arxiv_id"] == "2401.01234v1"
    assert meta["year"] == 2024
    assert "Jane Doe" in meta["authors"]
    assert clean_doi("https://doi.org/10.1038/s41524-024-00001-x.") == "10.1038/s41524-024-00001-x"
    assert extract_arxiv_id("https://arxiv.org/abs/2305.12345") == "2305.12345"
