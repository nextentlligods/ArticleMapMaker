import os
import pytest
from run_pipeline import run_entire_pipeline, resolve_pdf_path

def test_pipeline_dry_run():
    resolved = resolve_pdf_path()
    if not os.path.exists(resolved):
        pytest.skip("Source PDF not found in workspace or sibling directory")
    res = run_entire_pipeline(pdf_path=resolved, dry_run=True)
    assert res is True
