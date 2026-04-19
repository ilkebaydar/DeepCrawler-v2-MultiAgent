# Multi-Agent Workflow — DeepCrawler v2

This document explains how the DeepCrawler v2 system was designed and implemented using a multi-agent AI workflow. It covers agent definitions, prompts, outputs, handoffs, and the decisions I made as the human orchestrator.

---

## Workflow Overview

```
┌─────────────────────────────────────────────────────────┐
│                  HUMAN ORCHESTRATOR                     │
│     Reviews outputs, resolves conflicts, makes          │
│     architectural decisions at each handoff             │
└───────────────────┬─────────────────────────────────────┘
                    │
         ┌──────────▼──────────┐
         │   Architect Agent   │  Phase 1
         │  (Gemini 3.1 Pro)   │
         │  PRD + Interfaces   │
         └──────────┬──────────┘
                    │ Approved PRD + module contracts
          ┌─────────┼──────────┐
          ▼         ▼          ▼
   ┌──────────┐ ┌──────────┐ ┌──────────────┐
   │ Crawler  │ │  Search  │ │  Frontend    │  Phase 2
   │  Agent   │ │  Agent   │ │    Agent     │  (Parallel)
   │(C. 4.6)  │ │(C. 4.6)  │ │  (GPT-4o)    │
   └──────────┘ └──────────┘ └──────────────┘
          │         │          │
          └─────────┼──────────┘
                    │ All modules complete
         ┌──────────▼──────────┐
         │  Final Human Review │  Phase 3
         │  (Manual Testing)   │
         └─────────────────────┘
```

---

## Agent Definitions

### Agent 1 — Architect Agent
**Tool:** Gemini 3.1 Pro  
**Role:** System designer and project orchestrator  
**Inputs:** Project requirements document  
**Outputs:** PRD ([product_prd.md]), module interface contracts, agent task briefs

**Prompt given:**
```
You are a senior software architect. I need you to design a concurrent web crawler 
and search engine using Python's standard library only (no Scrapy, BeautifulSoup, 
or Selenium). The system must support:
- index(origin, k): crawl from origin URL up to depth k, never visiting the same page twice
- search(query) → [(url, origin, depth)]: return ranked results, works while indexing is active
- Back pressure via a fixed-capacity queue
- Rate limiting (configurable requests/sec)
- Persistent resume after interruption
- Real-time web dashboard

Produce: (1) a full PRD, (2) a module breakdown with clear interfaces between modules,
(3) a brief for each implementing agent describing exactly what they need to build.
Do not write any code yet.
```

**Output summary:**  
- PRD with storage schema, API design, concurrency model
- Four module contracts: `crawler.py`, `searcher.py`, `file_manager.py`, `main.py`
- Per-agent task briefs with input/output interface specifications

**My decisions at this handoff:**
- Accepted the shard-by-first-letter storage design
- Changed default queue size from 200 to 500 (more headroom for deep crawls)
- Added the requirement for per-shard read/write locks (agent had proposed a single global lock)
- Approved the thread-per-job model over an async approach (simpler, standard library only)

---

### Agent 2 — Crawler Agent
**Tool:** Claude Sonnet 4.6  
**Role:** Core crawl engine and disk persistence layer  
**Inputs:** Architect Agent's PRD + crawler module contract  
**Outputs:** `crawler.py`, `file_manager.py`

**Prompt given:**
```
@product_prd.md @crawler_agent.md @file_manager.py @crawler.py

Act as the Crawler Agent. Based on the technical requirements in the PRD and the 
Crawler Agent's identity, implement the logic for file_manager.py and crawler.py.

Key Requirements:
- Use threading.Thread and queue.Queue(maxsize=500).
- Implement pause/resume/stop with threading.Event.
- Ensure back-pressure blocks the producer (initial requirement).
- Implement checkpointing to JSON for queue/visited sets.
- Strictly use Python standard library.
```

**Output summary:** - `CrawlerJob` class with thread-based execution and lifecycle control (`start`, `pause`, `resume`, `stop`).
- `_LinkParser` using standard `html.parser.HTMLParser` for safe link and text extraction.
- `queue.Queue(maxsize=500)` with blocking `put` for backpressure.
- `urllib.robotparser` integration for automated compliance check.
- JSON-based checkpoint system for queue and visited set persistence.

**My decisions at this handoff:**
- Agent used `queue.get(timeout=1)` in the worker loop — I changed to `get(block=True)` to avoid busy-waiting.
- **Approved Checkpoint Logic:** Validated the use of `queue.mutex` to take a thread-safe snapshot of the frontier during stops.
- **Added `urllib.robotparser` check:** The agent initially omitted it; I insisted on its inclusion for basic crawl etiquette.
- **Adjusted `_can_fetch` behavior after testing:** I later relaxed strict robots gating because some targets became effectively unreachable due to robots retrieval/parsing issues; for this coursework run, accessibility took priority over strict enforcement.
- **Adjusted `_enqueue_links` strategy:** I switched to non-blocking queue writes (drop-on-full) because the single-worker flow can deadlock with blocking `put()` under full-queue pressure; rationale is documented directly in code comments.
- **Retained `threading.Lock` in `read_shard`:** Kept locking for reads to ensure the searcher never reads a partial JSON line.
- Removed raw HTML from log events to save disk space and focus on metadata.
---

### Agent 3 — Search Agent
**Tool:** Claude Sonnet 4.6  
**Role:** Full-text search and autocomplete engine  
**Inputs:** Architect Agent's PRD + searcher module contract + `file_manager.py` interface  
**Outputs:** `searcher.py`

**Prompt given:**
```
@product_prd.md @search_agent.md @file_manager.py @searcher.py

Act as the Search Agent (Claude Sonnet 4.6 persona). Implement the Searcher 
class in searcher.py based on the contract in @search_agent.md.

Implementation Details:
- Use FileManager.read_shard(letter) for concurrent-safe reads.
- Identify and scan ONLY the relevant shard file (O(1) lookup).
- Rank by frequency (desc) then depth (asc).
- Implement 200ms debounced autocomplete.
```

**Output summary:** - `Searcher` class with O(1) shard lookup based on query's first character.
- `search()` method with pagination support (`offset`, `limit`) and concurrent-safe reading.
- Ranking: Frequency descending ($-\text{frequency}$), Depth ascending ($\text{depth}$).
- `autocomplete()` providing unique prefix matches from the relevant shard.
- Robust exception handling for `JSONDecodeError` to handle partially written lines from active crawlers.

**My decisions at this handoff:**
- **Accepted Substring Match:** The agent used `needle in word` for search, which I approved as it allows finding "apple" within "pineapple," increasing search recall.
- **Strict Prefix for Autocomplete:** Confirmed that autocomplete should only use `startswith()`, as per standard UI expectations.
- **SearchEngine Alias:** The agent added a `SearchEngine(Searcher)` alias for backward compatibility; I kept it to ensure any future architectural changes don't break the main wiring.
---

### Agent 4 — Frontend Agent
**Tool:** GPT-4o  
**Role:** HTTP server, REST API, and browser dashboard  
**Inputs:** Architect Agent's API spec + all three implemented modules  
**Outputs:** `main.py`, [templates/index.html]

**Prompt given:**
```
@product_prd.md @frontend_agent.md @crawler.py @searcher.py @file_manager.py @main.py

Act as the Frontend Agent (GPT-4o persona). Implement the HTTP Server and 
API layer in main.py and the dashboard in templates/index.html.

Wiring Requirements:
- Use ThreadingHTTPServer for multi-client support.
- Implement all 10 routes from the PRD.
- Create a vanilla JS dashboard with 2000ms polling.
- Add visual "BACK PRESSURE" badge and Terminal Panel for log streaming.
```

**Output summary:** - `main.py` using `ThreadingHTTPServer` to keep the API responsive under load.
- Full-stack dashboard in `index.html` with 2000ms polling heartbeat.
- Red "BACK PRESSURE" badge logic triggered when queue capacity $\ge 80\%$.
- 200ms debounced autocomplete to minimize redundant file-system I/O.

**My decisions at this handoff:**
- **Polling Interval:** Relaxed the rate from 1000ms to 2000ms to ensure stability on localhost.
- **URL Conflict Check:** Added a validation step in `/api/spawn` to check both active jobs and historical logs.
- **Confirm Dialog:** Added a JS `confirm()` dialog to the stop button to prevent accidental data loss.
- **Active-State Cleanup on Stop:** Updated backend state management so stopped/completed jobs are removed from the in-memory active registry; this prevents stale cards from remaining in the "Running Now" view.
- **Dashboard State Filtering:** Enforced status-based filtering (`running`, `paused`, `initialized`) when building active job payloads, and auto-pruned terminal states from memory.
- **Spawn vs History Rule Refinement:** Allowed re-spawning URLs that only have `completed` history, while keeping `stopped` records resumable (returning a conflict with guidance to resume or delete first).

---

## Agent Communication & Handoff Summary

| From | To | Artifact Passed |
|---|---|---|
| Human → Architect Agent | — | Raw project requirements |
| Architect Agent → Human | Review | PRD + module contracts |
| Human → Crawler Agent | Approved PRD | Crawler + file_manager contract |
| Human → Search Agent | Approved PRD | Searcher contract + storage schema |
| Human → Frontend Agent | Approved PRD + all modules | API spec + assembled codebase |
| All Agents → Human | Final review | All source files (manual testing) |

---

## Key Design Decisions (Human)

| Decision | Rationale |
|---|---|
| **Thread-per-job** | Best for lifecycle control (Pause/Resume) using standard library `threading.Event`. |
| **Shard by first letter** | Drastically reduces lock contention; search only reads 1/26th of the database. |
| **Fixed-capacity queue** | Human-orchestrated runtime adjustment: in the current single-worker setup, enqueue uses non-blocking writes with drop-on-full to avoid deadlock while still bounding memory. |
| **Persistent Job State** | Uses JSON checkpoints allowing crawls to survive server restarts. |
| **Read-Side Shard Locking** | Ensures 100% data integrity for the Searcher during active writes. |
| **Atomic Rename Pattern** | Uses `.tmp` → `os.replace` to prevent corrupted logs during unexpected crashes. |

---

## Reflection

The multi-agent approach enforced a clear separation of concerns that made the codebase easier to reason about and debug. The Architect Agent's interface contracts acted as the single source of truth that all other agents built against. The main friction was at handoffs: agents occasionally made assumptions about data formats that differed from what the previous agent had produced, requiring human review and correction at each stage.

## Post-Implementation Alignment (Human Orchestrator)

After manual testing and integration updates, I aligned `product_prd.md` with the project's current runtime behavior to keep the documentation authoritative.

- **Spawn/History Rule Alignment:** Updated uniqueness rules to be status-aware (`stopped` must be resumed/deleted first, `completed` can be re-crawled).
- **Backpressure Behavior Alignment:** Documented the current non-blocking enqueue strategy with drop-on-full behavior in the single-worker model.
- **Robots Runtime Policy Alignment:** Clarified that strict `robots.txt` denial is currently relaxed in runtime due to real-world accessibility issues observed during testing.

This alignment ensures the PRD reflects implemented behavior instead of an outdated pre-integration assumption set.