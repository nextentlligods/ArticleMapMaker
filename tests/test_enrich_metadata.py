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
