import os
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
        alt = os.path.join("..", "任务", "A - Strongly Relative", pdf_path)
        if os.path.exists(alt):
            pdf_path = alt
        else:
            pytest.skip("PDF file not present in workspace or sibling folder")
    refs = extract_references_from_pdf(pdf_path)
    assert len(refs) == 79
    assert refs[0]["ref_id"] == 1
    assert refs[-1]["ref_id"] == 79
    assert refs[27]["ref_id"] == 28
    assert "Togo" in refs[27]["authors"] or "Togo" in refs[27]["raw_text"]
