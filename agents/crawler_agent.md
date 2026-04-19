# Agent: Crawler Agent

## Identity

| Field | Value |
|---|---|
| **Name** | Crawler Agent |
| **Tool** | Claude Sonnet 4.6 |
| **Phase** | Phase 2 — Implementation |
| **Status** | **Completed** |

## Role
The Crawler Agent implements the core crawl engine and the thread-safe disk I/O layer. It owns the crawl logic and the file operations that both the crawler and searcher depend on.

## Inputs
- Architect Agent's approved PRD
- Module contracts for `crawler.py` and `file_manager.py`
- Storage schema: `{ word, current_url, origin_url, depth, frequency }`

## Outputs
- `crawler.py` — Crawl engine with lifecycle control and persistence.
- `file_manager.py` — Thread-safe shard writer and atomic log updater.

## Technical Brief

@product_prd.md @crawler_agent.md @file_manager.py @crawler.py

You are implementing the crawler subsystem of a Python web crawler.
Based on the module contract and PRD, implement crawler.py and file_manager.py:

Implement crawler.py with:
- CrawlerJob class managing one crawl from origin URL to depth k.
- Thread-based execution via threading.Thread.
- Fixed-capacity queue.Queue for back pressure (maxsize configurable, default 500).
- Rate limiting via time.sleep between requests (configurable hit_rate).
- Pause / Resume / Stop lifecycle using threading.Event flags.
- On Stop: serialize queue snapshot and visited set to disk as JSON.
- On Resume: reconstruct full state from disk checkpoint.

Implement file_manager.py with:
- Thread-safe shard writes using one threading.Lock per letter.
- Atomic job log writes: write to .tmp file, then os.replace() to final path.
- read_shard(letter) function returning all lines for a given shard.

Use only Python standard library. No pip install required.


## Output Summary
- `CrawlerJob` class with `_run()` worker loop.
- `_LinkParser` for dependency-free HTML parsing.
- `queue.Queue(maxsize=500)` for hardware-aware backpressure.
- `urllib.robotparser` for automated `robots.txt` compliance.
- Checkpoint format: JSON list of `(url, depth)` for queue and `visited` list.
- `file_manager.py`: Dictionary of 26 `threading.Lock` objects for shard safety.

## Human Decisions at Handoff

| Decision | Rationale |
|---|---|
| **Changed `queue.get(timeout=1)` → `get(block=True)`** | Prevents high CPU usage from busy-waiting threads. |
| **Validated Checkpoint Safety** | Ensured the agent used a lock/mutex when capturing the queue state to prevent data corruption. |
| **Retained `threading.Lock` in `read_shard`** | Guaranteed consistent reads for the Search Agent. |
| **Disabled strict `robots.txt` gating in `_can_fetch()`** | Several target sites became unreachable due to robots parsing/availability issues during testing; this change restored crawl accessibility for coursework scenarios. |
| **Switched `_enqueue_links()` to non-blocking queue writes** | The reason is documented inline in `crawler.py`: with a single worker loop, `put(block=True)` can stall progress when the queue is saturated, so excess links are skipped instead of deadlocking. |
| Removed raw HTML from log events | Focused logs on actionable metadata (URLs and word counts). |