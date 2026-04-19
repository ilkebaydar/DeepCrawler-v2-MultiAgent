# Agent: Search Agent

## Identity

| Field | Value |
|---|---|
| **Name** | Search Agent |
| **Tool** | Claude Sonnet 4.6 |
| **Phase** | Phase 2 — Implementation (Parallel) |
| **Status** | Completed |

## Role

The Search Agent implements the read-only full-text search layer. It must be safe to run concurrently with active crawl writes. It consumes shard files produced by the Crawler Agent and returns ranked results to the API layer.

## Inputs

- Architect Agent's approved PRD
- Module contract for `searcher.py`
- Storage schema: shard files at `storage/<letter>.data`, one JSON record per line
- `file_manager.read_shard(letter)` interface

## Outputs

- `searcher.py` — Ranked search, pagination, and prefix autocomplete

## Technical Brief

You are implementing the search subsystem of a Python web crawler.
Here is the storage format from the Crawler Agent and the API spec from the Architect Agent:
[pasted schema + API spec]

Implement searcher.py with:

search(query, offset=0, limit=20) → list of dicts
  - Determine the correct shard from the first character of the query
  - Read shard lines safely while crawls may be writing (use try/except)
  - Match lines where word == query (or contains query)
  - Rank results: frequency descending, depth ascending
  - Apply offset and limit for pagination

autocomplete(prefix, limit=10) → list of strings
  - Read the shard for the first character of the prefix
  - Return up to `limit` words that start with `prefix`

Return clean Python dicts/lists suitable for JSON serialization.
Use only Python standard library.
```

## Output Summary
- `search()` with pagination and multi-field ranking logic.
- `autocomplete()` with unique word set filtering.
- Shard-specific target selection to avoid unnecessary I/O.
- Concurrent-safe line processing with multiple `try/except` guards.

## Human Decisions at Handoff

| Decision | Rationale |
|---|---|
| Approved `try/except` on each line | Essential for the "Search while Indexing" requirement; prevents one malformed line from crashing the entire search. |
| Ranking Priority | Prioritizing frequency over depth ensures users see the most "content-rich" pages first. |
| Offset/Limit Normalization | Ensured `max(0, int(val))` is used to prevent negative slice errors from API calls. |