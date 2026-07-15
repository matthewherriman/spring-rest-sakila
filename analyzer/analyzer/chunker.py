"""Token-aware, Java-aware chunking.

Wraps LangChain's language-aware splitter so callers work in tokens, not
characters. Files smaller than the budget are returned untouched.
"""

from __future__ import annotations

from dataclasses import dataclass

import tiktoken
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from .code_loader import JavaFile


# gpt-4o-mini uses the o200k_base encoding. If we can't load it (offline
# tiktoken cache), we fall back to cl100k_base, which is close enough for
# budgeting.
def _get_encoding() -> tiktoken.Encoding:
    for name in ("o200k_base", "cl100k_base"):
        try:
            return tiktoken.get_encoding(name)
        except Exception:  # pragma: no cover
            continue
    raise RuntimeError("No tiktoken encoding available")


_ENC = _get_encoding()


def count_tokens(text: str) -> int:
    return len(_ENC.encode(text, disallowed_special=()))


@dataclass(frozen=True)
class Chunk:
    """One piece of a file that fits within the token budget."""

    file: JavaFile
    index: int          # 0-based position within the file
    total: int          # total chunks for this file
    text: str
    tokens: int


def _splitter(max_tokens: int, overlap_tokens: int) -> RecursiveCharacterTextSplitter:
    # ~4 chars/token is the standard rule-of-thumb for English/code mix.
    # We give ourselves headroom by using 3.5.
    chars_per_token = 3.5
    return RecursiveCharacterTextSplitter.from_language(
        language=Language.JAVA,
        chunk_size=int(max_tokens * chars_per_token),
        chunk_overlap=int(overlap_tokens * chars_per_token),
    )


def chunk_file(file: JavaFile, max_tokens: int, overlap_tokens: int) -> list[Chunk]:
    """Split a Java file into token-bounded chunks that respect Java syntax."""
    if count_tokens(file.content) <= max_tokens:
        return [
            Chunk(
                file=file,
                index=0,
                total=1,
                text=file.content,
                tokens=count_tokens(file.content),
            )
        ]

    splitter = _splitter(max_tokens, overlap_tokens)
    parts = splitter.split_text(file.content)
    chunks: list[Chunk] = []
    for i, part in enumerate(parts):
        chunks.append(
            Chunk(
                file=file,
                index=i,
                total=len(parts),
                text=part,
                tokens=count_tokens(part),
            )
        )
    return chunks
