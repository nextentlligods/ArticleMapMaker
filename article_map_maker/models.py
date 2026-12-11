from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


VALID_INPUT_KINDS = {"pdf", "doi", "arxiv"}


@dataclass
class SeedInput:
    """Represents a single user-provided literature source."""

    source: str
    kind: str = "pdf"
    label: Optional[str] = None

    def __post_init__(self) -> None:
        self.kind = (self.kind or "pdf").strip().lower()
        if self.kind not in VALID_INPUT_KINDS:
            raise ValueError(
                f"Unsupported SeedInput kind '{self.kind}'. Expected one of {sorted(VALID_INPUT_KINDS)}."
            )
        if not self.source or not self.source.strip():
            raise ValueError("SeedInput source must be a non-empty string")
        self.source = self.source.strip()


@dataclass
class RawReference:
    """A parsed bibliographic reference extracted from a seed document or API."""

    ref_id: int
    raw_text: str
    authors: str = ""
    title: str = ""
    venue: str = ""
    year: Optional[int] = None
    volume: Optional[str] = None
    issue: Optional[str] = None
    pages: Optional[str] = None
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    openalex_id: Optional[str] = None
    citation_count: int = 0
    referenced_works: List[str] = field(default_factory=list)
    concepts: List[str] = field(default_factory=list)


@dataclass
class ExtractedSeed:
    """Seed paper metadata and its extracted raw references."""

    source: str
    kind: str
    title: str
    authors: List[str] = field(default_factory=list)
    authors_text: str = ""
    year: Optional[int] = None
    venue: str = ""
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    openalex_id: Optional[str] = None
    citation_count: int = 0
    concepts: List[str] = field(default_factory=list)
    referenced_works: List[str] = field(default_factory=list)
    references: List[RawReference] = field(default_factory=list)


@dataclass
class CanonicalPaper:
    """Deduplicated canonical entity inside the unified citation graph."""

    canonical_id: str
    is_seed: bool = False
    hop: int = 1
    source_files: List[str] = field(default_factory=list)
    title: str = ""
    authors: List[str] = field(default_factory=list)
    authors_text: str = ""
    venue: str = ""
    year: Optional[int] = None
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    openalex_id: Optional[str] = None
    citation_count: int = 0
    concepts: List[str] = field(default_factory=list)
    referenced_works: List[str] = field(default_factory=list)
    raw_texts: List[str] = field(default_factory=list)
    local_ref_ids: List[int] = field(default_factory=list)
