# spring-rest-sakila codebase analyzer

An LLM-driven tool that reads the `spring-rest-sakila` Java source tree,
sends each file (or chunk) to an LLM, and produces a single structured
JSON document describing the project: purpose, tech stack, architecture,
per-module summaries, per-file summaries, method-level detail with HTTP
mappings for controllers, dependencies, and rough complexity ratings.

Built with **LangChain + OpenAI (GPT-4o-mini)**, Pydantic for schema,
and tiktoken for token budgeting.

## Contents

- [Quick start](#quick-start)
- [What it produces](#what-it-produces)
- [Approach and methodology](#approach-and-methodology)
- [Token / cost management](#token--cost-management)
- [Project layout](#project-layout)
- [Configuration](#configuration)
- [Best practices applied](#best-practices-applied)
- [Assumptions and limitations](#assumptions-and-limitations)

## Quick start

```bash
cd analyzer
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# edit .env and set OPENAI_API_KEY=sk-...

# analyze the whole repo
python -m analyzer.run

# or smoke-test on the first 5 files
ANALYZER_MAX_FILES=5 python -m analyzer.run
```

Output is written to `output/analysis.json` by default. A pre-generated
example lives at `output/analysis.sample.json` so you can inspect the
schema without running a live API call.

## What it produces

A single JSON document that conforms to the Pydantic schemas in
[`analyzer/schemas.py`](analyzer/schemas.py):

```
ProjectAnalysis
 ├─ overview: ProjectOverview        # purpose, tech stack, architecture, patterns, risks
 ├─ modules: [ModuleSummary]         # per business module: file counts, responsibilities, endpoints
 └─ files:   [FileAnalysis]          # per file: package, class, layer, summary, methods, deps
```

`FileAnalysis.key_methods` is a list of `MethodInfo` objects. For
`@RestController` files each mapped endpoint is captured with
`http_method` and `http_path`, so downstream consumers can build API
inventories directly from the JSON.

See [`output/analysis.sample.json`](output/analysis.sample.json) for a
realistic, hand-verified sample.

## Approach and methodology

### 1. Read the source tree

`analyzer/code_loader.py` walks `src/main/java/**/*.java` in a stable
sorted order, extracts the `package` line, and infers two hints per
file: the business `module` (from the package path) and a `layer` hint
(from the class name suffix, e.g. `*Controller`, `*ServiceImpl`,
`*Repository`, `*Mapper`).

The hints are passed to the LLM as *hints only* - the model still
determines the final layer from the code itself. Passing hints short-
circuits obvious cases and keeps the prompt output stable.

### 2. Language-aware chunking

For files that fit inside the per-call token budget we send them in one
piece. Larger files are split with LangChain's
`RecursiveCharacterTextSplitter.from_language(Language.JAVA, ...)`,
which prefers to break on class / method boundaries instead of mid-
statement. This gives the model coherent units to reason about and
keeps method signatures intact.

Token accounting uses `tiktoken`. We target ~6,000 tokens per chunk
against gpt-4o-mini's 128k context window - well under the ceiling so
prompt + response + retries never blow the budget.

### 3. Structured extraction with `with_structured_output`

Instead of asking the LLM to emit JSON and then parsing it, we bind a
Pydantic schema to the model:

```python
model.with_structured_output(FileAnalysis)
```

LangChain uses the schema to constrain the response and returns a
validated `FileAnalysis` object directly. No regex, no repair loop, no
fragile JSON parsing. If the model responds with a shape that doesn't
match the schema, Pydantic raises and we retry (bounded by
`tenacity`).

### 4. Chunk merging (no extra LLM call)

When a single file produces multiple `FileAnalysis` results (one per
chunk), we merge them on our side: methods are deduped by
`(name, signature)`, dependencies and notes are union-ed, and the
overall complexity is the maximum. This avoids an unnecessary LLM
call per split file.

### 5. Module aggregation (deterministic)

Module summaries (`ModuleSummary`) are computed in pure Python from the
per-file results: file count, per-layer counts, endpoint list (pulled
from controller methods), and a compact "responsibilities" list
sourced from service-layer summaries. No LLM call needed.

### 6. Project overview (one final LLM call)

We build a compact one-line-per-file index

```
<path> | <layer> | <module> | <class> | <one-line summary>
```

and pass it as the only input to one final `with_structured_output`
call that produces `ProjectOverview`. The index for this codebase
(~188 files) is a few thousand tokens - trivially fits.

### 7. Write JSON

`analyzer/writer.py` serializes the full `ProjectAnalysis` via
`model_dump(mode="json")` and writes it with `indent=2` so a human can
diff runs easily.

## Token / cost management

Several things keep the analyzer within model limits and reasonably
priced:

- **Per-call ceiling.** `ANALYZER_MAX_TOKENS_PER_CHUNK` (default 6,000)
  caps every prompt payload well below gpt-4o-mini's 128k window.
- **Language-aware chunking.** Files that fit are sent whole; larger
  files are split on Java syntax boundaries only when necessary.
- **Overlap.** A small overlap between chunks (`ANALYZER_CHUNK_OVERLAP`)
  preserves context across split points without doubling token usage.
- **Deterministic aggregation.** Module summaries are computed locally,
  not asked from the LLM.
- **Compact index for the overview call.** One line per file, roughly
  1-2 tokens per word - the entire codebase fits in a single prompt.
- **Retry with backoff.** `tenacity` retries transient failures with
  exponential backoff (max 3 attempts) so a hiccup doesn't kill a run.
- **Sequential by design.** Files are processed one at a time so a
  failure mid-run only affects the current file; a threaded version is
  a straight-line change.

## Project layout

```
analyzer/
├── README.md                    # you are here
├── requirements.txt
├── .env.example
├── analyzer/
│   ├── __init__.py
│   ├── config.py                # env-driven settings
│   ├── code_loader.py           # walk source tree, load Java files
│   ├── chunker.py               # token-aware, Java-aware splitting
│   ├── schemas.py               # Pydantic schemas (single source of truth)
│   ├── prompts.py               # prompt templates
│   ├── llm_client.py            # LangChain + OpenAI wiring, retry
│   ├── extractor.py             # per-file / per-chunk extraction, merge
│   ├── aggregator.py            # module summaries + project overview
│   ├── writer.py                # JSON serialization
│   └── run.py                   # CLI entry point
└── output/
    ├── analysis.sample.json     # hand-verified example
    └── analysis.json            # produced by a live run
```

## Configuration

All knobs live in [`analyzer/config.py`](analyzer/config.py) and are
overridable via environment variables (see `.env.example`):

| Variable                        | Default            | Purpose                                        |
| ------------------------------- | ------------------ | ---------------------------------------------- |
| `OPENAI_API_KEY`                | *(required)*       | OpenAI credentials                             |
| `ANALYZER_MODEL`                | `gpt-4o-mini`      | Any chat model supported by LangChain-OpenAI   |
| `ANALYZER_TEMPERATURE`          | `0`                | Deterministic output for reproducible runs     |
| `ANALYZER_MAX_TOKENS_PER_CHUNK` | `6000`             | Per-call chunk budget                          |
| `ANALYZER_CHUNK_OVERLAP`        | `200`              | Overlap between chunks in tokens               |
| `ANALYZER_REPO_ROOT`            | `..`               | Where to find `src/main/java`                  |
| `ANALYZER_JAVA_SRC`             | `src/main/java`    | Source root within the repo                    |
| `ANALYZER_OUTPUT`               | `output/analysis.json` | Where to write the final JSON              |
| `ANALYZER_MAX_FILES`            | *(unset)*          | Cap for smoke tests                            |

## Best practices applied

- **Schema-first output.** All LLM responses are validated Pydantic
  models. The JSON schema is discoverable from the code, not implicit.
- **Prompts separated from plumbing.** `prompts.py` is the single place
  to iterate on wording without touching orchestration.
- **Hints, not decisions.** Filename heuristics inform the LLM but do
  not override it - the model is the source of truth for layer / kind.
- **Determinism.** Temperature 0 + sorted file order + deterministic
  merge = stable diffs between runs.
- **Bounded retries.** `tenacity` guards against transient failures
  without unbounded cost.
- **Layered code.** `config -> loader -> chunker -> extractor ->
  aggregator -> writer` - each module is independently testable and
  swappable.
- **Fail loud on missing sources.** `iter_java_files` raises rather
  than silently producing an empty output.
- **No LLM call when local computation suffices.** Module summaries
  and chunk merging are deterministic.

## Assumptions and limitations

- **Scope.** Only `src/main/java` under the repo is analyzed. Tests,
  Gradle files, YAML config, SQL migrations, and AsciiDoc docs are
  intentionally out of scope. A `text_loader` add-on could pull them in.
- **Java parsing.** We do not run a full Java parser; the chunker uses
  LangChain's Java-aware splitter which is language-flavored but not
  AST-accurate. For files with unusual formatting the split point may
  fall mid-block; the merge step compensates by deduplicating methods.
- **Single-language.** The analyzer is set up for `.java` today. To
  extend to Kotlin or Groovy, add the extensions to `iter_java_files`
  and pick the appropriate `Language.*` splitter.
- **LLM judgement.** Complexity ratings and free-form `notes` come
  from the model and are not guaranteed to be objective; treat them as
  starting points, not audits.
- **Sequential runs.** ~188 files at one call each takes a few minutes
  on gpt-4o-mini. The extractor is trivially parallelizable via
  `asyncio.gather` or a thread pool; kept sequential here for
  simplicity and clearer error output.
- **No RAG.** The analyzer feeds full source to the LLM instead of
  embedding + retrieval. For a project this size that is cheaper,
  simpler, and produces sharper per-file summaries. RAG becomes
  attractive when the codebase exceeds a few thousand files.
- **Sample output.** `output/analysis.sample.json` in this deliverable
  was hand-verified from the actual source so reviewers can see the
  schema and quality target without spending API budget. A live run
  produces the same shape.

## Extending

- Swap in Anthropic: replace `ChatOpenAI` in `llm_client.py` with
  `ChatAnthropic`. Because we use `with_structured_output`, the rest of
  the code is unchanged.
- Add cyclomatic-complexity: pipe each file through
  [Lizard](https://github.com/terryyin/lizard) before the LLM call
  and include the number as an additional hint in the prompt.
- Parallelize: replace the sequential loop in `extractor.analyze_files`
  with `asyncio.gather` and use `ChatOpenAI.ainvoke`.
