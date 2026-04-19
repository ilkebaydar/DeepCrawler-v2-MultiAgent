# Agent: Architect Agent

## Identity

| Field | Value |
|---|---|
| **Name** | Architect Agent |
| **Tool** | Gemini 3.1 Pro |
| **Phase** | Phase 1 — System Design |
| **Status** | Completed |

## Role

The Architect Agent is responsible for translating raw project requirements into a complete technical design. It operates before any code is written and produces the artifacts that all other agents build against. It has no coding responsibilities — its sole output is design documentation and interface contracts.

## Inputs

- Raw project requirements (provided by human orchestrator)
- Constraints: Python standard library only, localhost deployment, no external frameworks
- Functional spec: `index(origin, k)`, `search(query)` → `[(url, origin, depth)]`

## Outputs

- [product_prd.md] — Full product requirements document
- Module interface contracts for `crawler.py`, `searcher.py`, `file_manager.py`, `main.py`
- Per-agent task briefs (inputs, outputs, and interface expectations for each downstream agent)

## Technical Brief

You are a senior software architect. I need you to design a concurrent web crawler 
and search engine using Python's standard library only (no Scrapy, BeautifulSoup, 
or Selenium). The system must support:

- index(origin, k): crawl from origin URL up to depth k, never visiting the same page twice
- search(query) → [(url, origin, depth)]: return ranked results, works while indexing is active
- Back pressure via a fixed-capacity queue
- Rate limiting (configurable requests/sec)
- Persistent resume after interruption
- Real-time web dashboard

Produce:
1. A full PRD covering storage design, API endpoints, concurrency model, and non-functional requirements
2. A module breakdown with clear input/output interfaces between modules
3. A brief for each implementing agent describing exactly what they need to build

Do not write any code. Focus entirely on design and documentation.


## Output Summary

- Proposed shard-by-first-letter storage: [storage/a.data], [storage/b.data], …
- Each shard line: `{ word, current_url, origin_url, depth, frequency }`
- Thread-per-job concurrency model with `threading.Event` lifecycle flags
- Fixed-capacity `queue.Queue` for back pressure
- Atomic `.tmp` → rename write pattern for job logs
- API endpoint spec (10 routes across GET / POST / DELETE)
- Four module contracts with explicit function signatures

## Human Decisions at Handoff

| Decision | Rationale |
|---|---|
| Accepted shard-by-first-letter storage | Simple, deterministic, O(1) shard lookup |
| Changed default queue size 200 → 500 | More headroom for deep crawls |
| Added per-shard read/write locks (agent proposed single global lock) | Finer granularity reduces contention between search and crawl |
| Approved thread-per-job over asyncio | Standard library only; `threading.Event` gives clean lifecycle control |
