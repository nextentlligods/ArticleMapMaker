import os
import pytest
from run_pipeline import run_entire_pipeline

def test_pipeline_dry_run():
    # Dry run should verify presence of source PDF and script targets
    pdf_path = "A High-Throughput ab initio Database of Harmonic Phonon Properties for Inorganic Crystals.pdf"
    assert os.path.exists(pdf_path)
    res = run_entire_pipeline(dry_run=True)
    assert res is True
