"""Walk the repository and load Java source files.

We deliberately do not use LangChain's directory loader because we want
predictable ordering and a small, transparent surface.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator


# File-name heuristics used only for grouping in the final report.
# The LLM still infers the actual role; this is a cheap prior.
_LAYER_HINTS: tuple[tuple[str, str], ...] = (
    ("Controller", "controller"),
    ("ServiceImpl", "service"),
    ("Service", "service"),
    ("RepositoryImpl", "repository"),
    ("Repository", "repository"),
    ("Assembler", "assembler"),
    ("Mapper", "mapper"),
    ("Converter", "converter"),
    ("Config", "config"),
    ("Filter", "filter"),
    ("Provider", "security"),
    ("Token", "security"),
    ("Exception", "exception"),
    ("Dto", "dto"),
    ("Entity", "entity"),
)


@dataclass(frozen=True)
class JavaFile:
    """A single Java source file plus lightweight metadata."""

    path: Path              # absolute
    rel_path: str           # relative to repo root, POSIX
    package: str            # e.g. com.example.app.services.catalog.controller
    module: str             # e.g. catalog | common | config
    layer_hint: str         # controller/service/repository/... (heuristic)
    content: str

    @property
    def line_count(self) -> int:
        return self.content.count("\n") + 1


def _infer_layer(name: str) -> str:
    for needle, layer in _LAYER_HINTS:
        if needle in name:
            return layer
    return "other"


def _infer_module(rel_path: str) -> str:
    parts = rel_path.split("/")
    try:
        i = parts.index("app")
    except ValueError:
        return "unknown"
    # .../app/services/<module>/... OR .../app/<top>/...
    tail = parts[i + 1 :]
    if not tail:
        return "root"
    if tail[0] == "services" and len(tail) > 1:
        return tail[1]
    return tail[0]


def _extract_package(source: str) -> str:
    for line in source.splitlines():
        line = line.strip()
        if line.startswith("package "):
            return line[len("package ") :].rstrip(";").strip()
    return ""


def iter_java_files(repo_root: Path, java_src: str) -> Iterator[Path]:
    """Yield all .java files under repo_root/java_src in stable order."""
    base = repo_root / java_src
    if not base.exists():
        raise FileNotFoundError(f"Java source root not found: {base}")
    yield from sorted(p for p in base.rglob("*.java") if p.is_file())


def load_java_files(
    repo_root: Path,
    java_src: str,
    max_files: int | None = None,
) -> list[JavaFile]:
    """Load Java files as `JavaFile` objects, capped by `max_files` if set."""
    out: list[JavaFile] = []
    for path in iter_java_files(repo_root, java_src):
        rel = path.relative_to(repo_root).as_posix()
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            content = path.read_text(encoding="utf-8", errors="replace")
        out.append(
            JavaFile(
                path=path,
                rel_path=rel,
                package=_extract_package(content),
                module=_infer_module(rel),
                layer_hint=_infer_layer(path.stem),
                content=content,
            )
        )
        if max_files is not None and len(out) >= max_files:
            break
    return out


def group_by_module(files: Iterable[JavaFile]) -> dict[str, list[JavaFile]]:
    grouped: dict[str, list[JavaFile]] = {}
    for f in files:
        grouped.setdefault(f.module, []).append(f)
    return grouped
