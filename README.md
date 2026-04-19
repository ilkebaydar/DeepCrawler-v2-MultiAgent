# DeepCrawler v2 — Multi-Agent Web Crawler & Search Engine

A concurrent web crawler and full-text search engine built **entirely with Python's standard library**, designed and implemented through a structured **multi-agent AI workflow**.

This project was developed for the **ITU AI Aided Computer Engineering** course (*"Google in an Afternoon — Project 2"*), instructed by **Asst. Prof. Dr. Yusuf Hüseyin Şahin**.

---

## Multi-Agent Development Process

This project was built using four specialized AI agents, each responsible for a distinct subsystem. The agents collaborated through structured handoffs — each agent's output served as the next agent's input. All architectural decisions were made by the human developer.

| Agent | Tool | Responsibility |
|---|---|---|
| **Architect Agent** | Gemini 3.1 Pro | Analyzed requirements, produced the PRD, defined module boundaries and interfaces |
| **Crawler Agent** | Claude Sonnet 4.6 | Implemented `crawler.py` and `file_manager.py` — crawl logic, backpressure, rate limiting, persistence |
| **Search Agent** | Claude Sonnet 4.6 | Implemented `searcher.py` — concurrent-safe ranked search, autocomplete, pagination |
| **Frontend Agent** | GPT-4o | Implemented `main.py` and [templates/index.html] — HTTP server, API routing, dashboard UI |

See [multi_agent_workflow.md](./multi_agent_workflow.md) for the full breakdown of prompts, agent interactions, and decisions.

---

## What It Does

You give it a URL and a depth. It crawls the web from that URL, indexes every word it finds, and lets you search through everything in real time — even while crawling is still active.

---

## Features

| Feature | Details |
|---|---|
| **Web Crawling** | Follows `<a href>` links recursively up to configurable depth `k` |
| **Back Pressure** | Fixed-capacity queue controls memory; in current single-worker mode, enqueue is non-blocking and excess links may be dropped when full |
| **Rate Limiting** | Configurable requests/sec per crawler thread |
| **Concurrent Jobs** | Multiple independent crawlers run simultaneously |
| **Lifecycle Control** | Pause, Resume, Stop any job from the UI |
| **Persistent Resume** | Stopped jobs save queue + visited set — resume exactly where you left off |
| **Full-Text Search** | Ranked by frequency (desc), tie-broken by depth (asc) |
| **Search During Indexing** | Search reflects live results while crawling is active |
| **Autocomplete** | Live prefix suggestions from the indexed data |
| **Real-Time Dashboard** | Stats: indexed words, queue depth, back pressure status, event logs |
| **Status-Aware Duplicate Policy** | Blocks duplicate active origins; allows fresh crawl after `completed`, requires resume/delete for `stopped` history |

---

## Project Structure

```
crawler-v2/
├── main.py               # HTTP server & API routing
├── crawler.py            # Crawl engine: threading, lifecycle, backpressure, persistence
├── searcher.py           # Search engine: ranking, pagination, autocomplete
├── file_manager.py       # Thread-safe disk I/O: shard writes, atomic log updates
├── templates/
│   └── index.html        # Dashboard UI — vanilla HTML/CSS/JS
├── storage/              # Sharded word index (a.data, b.data, …)
├── logs/                 # One JSON log file per crawler job
├── agents/               # Agent definition files
│   ├── architect_agent.md
│   ├── crawler_agent.md
│   ├── search_agent.md
│   └── frontend_agent.md
├── product_prd.md        # Full product requirements document
├── multi_agent_workflow.md  # Multi-agent process documentation
├── recommendation.md     # Production deployment recommendations
└── README.md
```

---

## How to Run

**Requirements:** Python 3.7+. No `pip install` needed.

```bash
python main.py
```

Open your browser at: **http://localhost:8000**

---

## How to Use

### Start a Crawler
1. In the sidebar under **Start Crawler**, enter a URL (e.g. `https://en.wikipedia.org`).
2. Set depth (`k`), hit rate, and queue size.
3. Click **Start Crawler Job**.

The job appears in **Running Now** and updates in real time. Queue depth and back pressure status are shown live.

### Search
1. Click **Search Index** in the sidebar.
2. Type a keyword — autocomplete suggestions appear immediately.
3. Press Enter or click **Search**.

Results: matching URL, origin, depth, frequency. Paginate with Previous / Next.  
Search works **live during crawling** — results update as new pages are indexed.

### Resume a Stopped Job
1. Stop a running job → state is saved to disk.
2. Restart the server if needed → job appears in **Historical Records** as `stopped`.
3. Click **↺ Resume** → crawl continues from exact checkpoint.

> Jobs with status `completed` cannot be resumed (queue is empty).
> For the same origin URL, `stopped` history must be resumed or deleted before a new spawn; `completed` history can be crawled again.

---

## Storage Design

### Word Index (`storage/`)
Words are bucketed by first character:
```
storage/a.data  →  words starting with 'a'
storage/p.data  →  words starting with 'p'
```
Each line is a JSON record:
```json
{ "word": "python", "current_url": "...", "origin_url": "...", "depth": 1, "frequency": 7 }
```

### Job Logs (`logs/`)
```
logs/1711224000_140234567890.data
```
Stores: status, counters, last 50 events, queue snapshot, visited snapshot (for resume).

---

## Built With

- **Cursor** — Primary IDE / Development Environment
- **Gemini 3.1 Pro** — Architect Agent: system design, PRD, interface definitions
- **Claude Sonnet 4.6** — Crawler Agent + Search Agent: core logic implementation
- **GPT-4o** — Frontend Agent: HTTP server, API routing, dashboard UI
