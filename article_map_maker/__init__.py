"""ArticleMapMaker v2.0 — Multi-Document Decoupled Literature Graph Engine."""

from .config import PipelineConfig, load_config
from .deduplication import PaperRegistry, compute_canonical_id
from .enrichment import OpenAlexClient, normalize_title, short_openalex_id
from .graph_builder import assemble_pointer_graph, compute_bibliographic_coupling_inverted
from .models import CanonicalPaper, ExtractedSeed, RawReference, SeedInput
from .pdf_parser import extract_seed_from_pdf
from .pipeline import build_literature_graph, discover_seed_inputs
from .server import create_viewer_server, serve_viewer

__all__ = [
    "CanonicalPaper",
    "ExtractedSeed",
    "OpenAlexClient",
    "PaperRegistry",
    "PipelineConfig",
    "RawReference",
    "SeedInput",
    "assemble_pointer_graph",
    "build_literature_graph",
    "compute_bibliographic_coupling_inverted",
    "compute_canonical_id",
    "create_viewer_server",
    "discover_seed_inputs",
    "extract_seed_from_pdf",
    "load_config",
    "normalize_title",
    "serve_viewer",
    "short_openalex_id",
]
