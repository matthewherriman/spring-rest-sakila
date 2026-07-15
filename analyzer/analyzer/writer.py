"""Serialize the final analysis to JSON on disk."""

from __future__ import annotations

import json
from pathlib import Path

from .schemas import ProjectAnalysis


def write_analysis(analysis: ProjectAnalysis, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(analysis.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
