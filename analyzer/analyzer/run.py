"""End-to-end orchestration.

Usage (from analyzer/ dir):
    python -m analyzer.run                 # analyze the whole repo
    ANALYZER_MAX_FILES=5 python -m analyzer.run   # smoke-test on 5 files
"""

from __future__ import annotations

import warnings

# LangChain's `with_structured_output` wraps parsed responses in a way that
# Pydantic v2's serializer flags as unexpected. The output is correct;
# the warning is cosmetic noise, so silence it.
warnings.filterwarnings("ignore", category=UserWarning, module="pydantic")

from datetime import datetime, timezone
from pathlib import Path

from .aggregator import build_project_overview, summarize_modules
from .code_loader import load_java_files
from .config import settings
from .extractor import analyze_files
from .schemas import ProjectAnalysis
from .writer import write_analysis


def analyze_repository() -> ProjectAnalysis:
    print(f"Repo root:   {settings.repo_root}")
    print(f"Java source: {settings.java_source_root}")
    print(f"Model:       {settings.model}")

    files = load_java_files(
        settings.repo_root,
        settings.java_source_root,
        max_files=settings.max_files,
    )
    print(f"Discovered {len(files)} Java files")

    file_analyses = analyze_files(files)
    modules = summarize_modules(file_analyses)
    overview = build_project_overview(file_analyses)

    analysis = ProjectAnalysis(
        generated_at=datetime.now(timezone.utc).isoformat(),
        model=settings.model,
        repo_root=str(settings.repo_root),
        file_count=len(file_analyses),
        total_lines=sum(f.line_count for f in files),
        overview=overview,
        modules=modules,
        files=file_analyses,
    )

    out_path = (
        settings.output_path
        if settings.output_path.is_absolute()
        else Path.cwd() / settings.output_path
    )
    write_analysis(analysis, out_path)
    print(f"Wrote {out_path}")
    return analysis


if __name__ == "__main__":
    analyze_repository()
