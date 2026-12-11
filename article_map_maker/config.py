from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from typing import Any, Dict, Optional


@dataclass
class PipelineConfig:
    """Configuration for the multi-document literature graph engine."""

    online_lookup: bool = True
    fail_fast: bool = False
    citation_depth: int = 1
    max_expanded_papers: int = 500
    max_refs_per_expansion: int = 50
    soft_limit: int = 20
    max_papers: int = 50
    coupling_threshold: float = 0.05
    max_coupled_per_paper: int = 20
    cache_dir: str = "data/cache"
    output_path: str = "output/literature_graph.json"
    request_delay_sec: float = 0.05
    openalex_batch_size: int = 50
    web_max_nodes: int = 300
    web_max_edges: int = 1500

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if not isinstance(self.online_lookup, bool):
            raise ValueError("online_lookup must be a boolean")
        if not isinstance(self.fail_fast, bool):
            raise ValueError("fail_fast must be a boolean")
        if isinstance(self.citation_depth, bool) or not isinstance(self.citation_depth, int) or self.citation_depth < 1:
            raise ValueError("citation_depth must be an integer >= 1")
        if self.max_expanded_papers < 0:
            raise ValueError("max_expanded_papers must be >= 0")
        if self.max_refs_per_expansion < 1:
            raise ValueError("max_refs_per_expansion must be >= 1")
        if self.soft_limit < 1:
            raise ValueError("soft_limit must be >= 1")
        if self.max_papers < 1:
            raise ValueError("max_papers must be >= 1")
        if not (0.0 <= self.coupling_threshold <= 1.0):
            raise ValueError("coupling_threshold must be between 0.0 and 1.0")
        if self.max_coupled_per_paper < 0:
            raise ValueError("max_coupled_per_paper must be >= 0")
        if self.request_delay_sec < 0:
            raise ValueError("request_delay_sec must be >= 0")
        if self.openalex_batch_size < 1:
            raise ValueError("openalex_batch_size must be >= 1")
        if self.web_max_nodes < 1:
            raise ValueError("web_max_nodes must be >= 1")
        if self.web_max_edges < 0:
            raise ValueError("web_max_edges must be >= 0")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PipelineConfig":
        if not isinstance(data, dict):
            raise ValueError("Config data must be a JSON object/dict")
        valid_fields = {f.name for f in fields(cls)}
        unknown = sorted(set(data.keys()) - valid_fields)
        if unknown:
            raise ValueError(f"Unknown configuration keys: {', '.join(unknown)}")
        return cls(**data)

    def with_overrides(self, **overrides: Any) -> "PipelineConfig":
        merged = self.to_dict()
        for key, value in overrides.items():
            if value is not None:
                merged[key] = value
        return self.from_dict(merged)


def load_config(config_path: Optional[str] = None, **overrides: Any) -> PipelineConfig:
    """Load PipelineConfig from optional JSON file and apply non-None overrides."""
    if config_path:
        if not os.path.exists(config_path):
            raise FileNotFoundError(f"Config file not found: {config_path}")
        with open(config_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        base = PipelineConfig.from_dict(raw)
    else:
        base = PipelineConfig()
    return base.with_overrides(**overrides)
