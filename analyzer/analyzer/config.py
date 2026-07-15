"""Runtime configuration.

Everything tunable lives here. Values are read once from environment
variables so the rest of the code can stay pure.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:  # optional: allow running without python-dotenv installed
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover
    pass


@dataclass(frozen=True)
class Settings:
    """Immutable analyzer settings."""

    # LLM
    model: str = os.getenv("ANALYZER_MODEL", "gpt-4o-mini")
    temperature: float = float(os.getenv("ANALYZER_TEMPERATURE", "0"))
    request_timeout_s: int = int(os.getenv("ANALYZER_REQUEST_TIMEOUT", "60"))

    # Token / chunking
    # gpt-4o-mini has a 128k context window; we stay well under that per call.
    max_tokens_per_chunk: int = int(os.getenv("ANALYZER_MAX_TOKENS_PER_CHUNK", "6000"))
    chunk_overlap_tokens: int = int(os.getenv("ANALYZER_CHUNK_OVERLAP", "200"))

    # Filesystem
    repo_root: Path = Path(os.getenv("ANALYZER_REPO_ROOT", "..")).resolve()
    java_source_root: str = os.getenv("ANALYZER_JAVA_SRC", "src/main/java")
    output_path: Path = Path(os.getenv("ANALYZER_OUTPUT", "output/analysis.json"))

    # Behavior
    dry_run: bool = os.getenv("ANALYZER_DRY_RUN", "false").lower() == "true"
    max_files: int | None = (
        int(os.getenv("ANALYZER_MAX_FILES")) if os.getenv("ANALYZER_MAX_FILES") else None
    )


settings = Settings()
