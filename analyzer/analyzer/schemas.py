"""Pydantic schemas for structured LLM output.

Keeping the schema strict and small is how we keep the JSON output
machine-readable and cheap to generate. LangChain's `with_structured_output`
uses these classes directly.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


Layer = Literal[
    "controller",
    "service",
    "repository",
    "assembler",
    "mapper",
    "converter",
    "config",
    "security",
    "filter",
    "exception",
    "dto",
    "entity",
    "util",
    "constant",
    "application",
    "other",
]

Complexity = Literal["low", "medium", "high"]


class MethodInfo(BaseModel):
    """A public/notable method extracted from a class."""

    name: str = Field(description="Method name (identifier only, no parens)")
    signature: str = Field(
        description="Full signature including modifiers, return type, params",
    )
    description: str = Field(
        description="One-to-two-sentence natural-language description of what "
        "the method does. Focus on behavior, not implementation trivia.",
    )
    http_method: Optional[str] = Field(
        default=None,
        description="For controllers only: HTTP verb (GET/POST/PUT/DELETE/etc.)",
    )
    http_path: Optional[str] = Field(
        default=None,
        description="For controllers only: URL path this method serves",
    )
    complexity: Complexity = Field(
        default="low",
        description="Rough judgement based on control flow, branching, "
        "queries, and collaborators used.",
    )


class FileAnalysis(BaseModel):
    """LLM analysis of a single Java file (or of a chunk that will be merged)."""

    file_path: str = Field(description="Repository-relative POSIX path")
    package: str = Field(description="Java package declaration")
    class_name: str = Field(description="Primary top-level class/interface/enum name")
    kind: Literal["class", "interface", "enum", "record", "annotation"] = Field(
        default="class",
        description="Top-level Java type",
    )
    layer: Layer = Field(description="Architectural layer this file belongs to")
    module: str = Field(
        description="Business module (e.g. catalog, rental, common, config)",
    )
    summary: str = Field(
        description="Two-to-four-sentence description of the file's purpose "
        "and role within the module.",
    )
    key_methods: list[MethodInfo] = Field(
        default_factory=list,
        description="Notable methods. Include all controller endpoints. For "
        "services/repositories include public API methods. Skip trivial "
        "getters/setters and Lombok-generated accessors.",
    )
    dependencies: list[str] = Field(
        default_factory=list,
        description="Fully-qualified names of interesting collaborator "
        "classes this file depends on (skip java.* and Lombok).",
    )
    complexity: Complexity = Field(
        default="low",
        description="Overall complexity of the file.",
    )
    notes: list[str] = Field(
        default_factory=list,
        description="Free-form observations: patterns used, potential smells, "
        "security/perf notes. Keep each note short.",
    )


class ModuleSummary(BaseModel):
    """Aggregated view of one business module."""

    name: str
    file_count: int
    layers: dict[str, int] = Field(
        default_factory=dict,
        description="File count per layer within the module",
    )
    responsibilities: list[str] = Field(
        default_factory=list,
        description="What this module is responsible for, in bullet form.",
    )
    endpoints: list[str] = Field(
        default_factory=list,
        description="REST endpoints exposed by this module (METHOD /path)",
    )


class ProjectOverview(BaseModel):
    """Top-level project description synthesized from all file analyses."""

    name: str = "spring-rest-sakila"
    purpose: str = Field(
        description="One-paragraph description of what the project does.",
    )
    tech_stack: list[str] = Field(
        default_factory=list,
        description="Frameworks, libraries, tools that the codebase relies on.",
    )
    architecture: str = Field(
        description="How the code is organized (layers, packaging, patterns).",
    )
    notable_patterns: list[str] = Field(default_factory=list)
    risks_or_smells: list[str] = Field(default_factory=list)


class ProjectAnalysis(BaseModel):
    """Final deliverable: everything the analyzer produced."""

    schema_version: str = "1.0.0"
    generated_at: str
    model: str
    repo_root: str
    file_count: int
    total_lines: int
    overview: ProjectOverview
    modules: list[ModuleSummary]
    files: list[FileAnalysis]
