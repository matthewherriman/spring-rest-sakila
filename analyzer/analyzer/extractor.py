"""Per-file extraction.

Given a `JavaFile`, produce a `FileAnalysis`. Handles chunking transparently:
if the file fits, one LLM call; if not, one call per chunk plus a lightweight
merge step that stays on our side (no extra LLM call needed for merging
because the chunk schemas are identical).
"""

from __future__ import annotations

from typing import Iterable

from .chunker import Chunk, chunk_file
from .code_loader import JavaFile
from .config import settings
from .llm_client import build_chat_model, invoke_with_retry, structured
from .prompts import file_prompt
from .schemas import FileAnalysis, MethodInfo


def _dedupe_methods(methods: Iterable[MethodInfo]) -> list[MethodInfo]:
    """Deduplicate methods by (name, signature); keep first occurrence."""
    seen: set[tuple[str, str]] = set()
    out: list[MethodInfo] = []
    for m in methods:
        key = (m.name, m.signature)
        if key in seen:
            continue
        seen.add(key)
        out.append(m)
    return out


def _merge_chunk_results(chunks: list[FileAnalysis]) -> FileAnalysis:
    """Merge per-chunk analyses of the same file into one."""
    if not chunks:
        raise ValueError("Cannot merge zero chunk results")
    if len(chunks) == 1:
        return chunks[0]

    head = chunks[0]
    all_methods = _dedupe_methods(m for c in chunks for m in c.key_methods)
    deps = list(dict.fromkeys(d for c in chunks for d in c.dependencies))
    notes = list(dict.fromkeys(n for c in chunks for n in c.notes))

    # Complexity: take the max
    order = {"low": 0, "medium": 1, "high": 2}
    max_complexity = max(chunks, key=lambda c: order[c.complexity]).complexity

    # Summary: prefer the first non-empty
    summary = next((c.summary for c in chunks if c.summary), head.summary)

    return FileAnalysis(
        file_path=head.file_path,
        package=head.package,
        class_name=head.class_name,
        kind=head.kind,
        layer=head.layer,
        module=head.module,
        summary=summary,
        key_methods=all_methods,
        dependencies=deps,
        complexity=max_complexity,
        notes=notes,
    )


def analyze_file(file: JavaFile) -> FileAnalysis:
    """Run the LLM on a single Java file and return a FileAnalysis."""
    chunks = chunk_file(
        file,
        max_tokens=settings.max_tokens_per_chunk,
        overlap_tokens=settings.chunk_overlap_tokens,
    )
    is_chunk = len(chunks) > 1

    model = structured(build_chat_model(), FileAnalysis)
    prompt = file_prompt(is_chunk=is_chunk)
    chain = prompt | model

    results: list[FileAnalysis] = []
    for c in chunks:
        inputs = {
            "rel_path": file.rel_path,
            "layer_hint": file.layer_hint,
            "module": file.module,
            "code": c.text,
        }
        if is_chunk:
            inputs["chunk_index"] = c.index + 1
            inputs["chunk_total"] = c.total
        result = invoke_with_retry(chain, inputs)
        # Ensure the LLM didn't rename the path
        result.file_path = file.rel_path
        results.append(result)

    return _merge_chunk_results(results)


def analyze_files(files: list[JavaFile]) -> list[FileAnalysis]:
    """Analyze each file sequentially. Sequential keeps token budgets and
    error handling simple; a threaded/async version is a straight upgrade."""
    out: list[FileAnalysis] = []
    for i, f in enumerate(files, start=1):
        print(f"[{i}/{len(files)}] {f.rel_path}", flush=True)
        out.append(analyze_file(f))
    return out


def analyze_chunk(chunk: Chunk) -> FileAnalysis:
    """Public helper for testing single-chunk extraction."""
    model = structured(build_chat_model(), FileAnalysis)
    prompt = file_prompt(is_chunk=chunk.total > 1)
    chain = prompt | model
    inputs = {
        "rel_path": chunk.file.rel_path,
        "layer_hint": chunk.file.layer_hint,
        "module": chunk.file.module,
        "code": chunk.text,
        "chunk_index": chunk.index + 1,
        "chunk_total": chunk.total,
    }
    result = invoke_with_retry(chain, inputs)
    result.file_path = chunk.file.rel_path
    return result
