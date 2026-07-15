"""Prompt templates.

Kept in one place so they are easy to iterate on independently of the
plumbing.
"""

from __future__ import annotations

from langchain_core.prompts import ChatPromptTemplate

FILE_SYSTEM_PROMPT = """You are a senior Java engineer performing static code review \
of a Spring Boot codebase. Your job is to extract structured knowledge from a single \
Java source file.

Rules:
- Only describe what the code shows. Do not invent behavior.
- Skip trivial getters/setters and Lombok-generated accessors.
- For @RestController classes, list every mapped endpoint as a method with `http_method` and `http_path` populated.
- Complexity is a rough judgement: 'low' for simple delegation, 'medium' for branching or multiple collaborators, 'high' for non-trivial business logic, complex queries, or heavy state manipulation.
- Prefer short, concrete descriptions over prose.
"""

FILE_USER_PROMPT = """Analyze this Java file and return structured JSON matching the schema.

Repository-relative path: {rel_path}
Layer hint (heuristic, may be wrong): {layer_hint}
Module hint: {module}

--- BEGIN FILE ---
{code}
--- END FILE ---
"""

FILE_CHUNK_USER_PROMPT = """Analyze this CHUNK of a larger Java file and return structured JSON.
This is chunk {chunk_index} of {chunk_total}. Focus only on the code visible in this chunk.
A later step will merge chunk results.

Repository-relative path: {rel_path}
Layer hint: {layer_hint}
Module hint: {module}

--- BEGIN CHUNK ---
{code}
--- END CHUNK ---
"""

OVERVIEW_SYSTEM_PROMPT = """You are a principal engineer summarizing a Spring Boot codebase for a \
new team member. You will receive a compact index of every file's role. Produce a project \
overview that captures purpose, architecture, tech stack, notable patterns, and risks."""

OVERVIEW_USER_PROMPT = """Below is a compact index of the codebase. Each row is:
  path | layer | module | class | one-line summary

Use it to produce the ProjectOverview JSON.

{index}
"""


def file_prompt(is_chunk: bool) -> ChatPromptTemplate:
    user = FILE_CHUNK_USER_PROMPT if is_chunk else FILE_USER_PROMPT
    return ChatPromptTemplate.from_messages(
        [("system", FILE_SYSTEM_PROMPT), ("user", user)]
    )


def overview_prompt() -> ChatPromptTemplate:
    return ChatPromptTemplate.from_messages(
        [("system", OVERVIEW_SYSTEM_PROMPT), ("user", OVERVIEW_USER_PROMPT)]
    )
