# Agent: Frontend Agent

## Identity

| Field | Value |
|---|---|
| **Name** | Frontend Agent |
| **Tool** | GPT-4o |
| **Phase** | Phase 2 — Implementation (Parallel) |
| **Status** | Completed |

## Role

The Frontend Agent implements the HTTP server, REST API routing layer, and the browser-based dashboard UI. It receives all three backend modules as context and wires them together behind a clean API surface.

## Inputs

- Architect Agent's API endpoint spec (10 routes)
- Completed `crawler.py`, `searcher.py`, `file_manager.py` from previous agents
- UI requirements: real-time dashboard, search overlay, terminal log panel

## Outputs

- `main.py` — HTTP server and API routing
- [templates/index.html] — Full dashboard UI

## Technical Brief

You are implementing the frontend and HTTP server layer of a Python web crawler system.
The backend modules (crawler.py, searcher.py, file_manager.py) are already implemented.
Here is the full API spec: [pasted endpoints]

Implement main.py using http.server.BaseHTTPRequestHandler:
- Route GET / POST / DELETE requests to the correct backend calls
- Return JSON for all /api/ endpoints
- Serve templates/index.html for GET /

Implement templates/index.html using vanilla HTML, CSS, and JavaScript only:
- Left sidebar: "Start Crawler" form (URL, depth, hit rate) and "Search Index" form
- Main area: "Running Now" grid with live polling every 2s, "Historical Records" grid
- Right panel: terminal log viewer showing last 50 events
- Search results: split-pane overlay showing (url, origin, depth, frequency)
- Each running job card must show queue depth and back pressure status
- Autocomplete on the search input with 200ms debounce

No frontend frameworks. No external CDNs. Pure HTML/CSS/JS only.


## Output Summary

- `main.py` routing all 10 API endpoints, JSON responses, CORS headers
- `index.html` with sidebar, Running Now grid, Historical Records grid, terminal panel
- Polling via `setInterval` on dashboard data and per-job logs
- Search overlay with pagination (Previous / Next)
- Autocomplete with `setTimeout` debounce
- Job cards: queue size, processed count, word count, status badge

## Human Decisions at Handoff

| Decision | Rationale |
|---|---|
| Changed `setInterval(poll, 1000)` → 2000ms | Reduces unnecessary server load; 2s is still "real-time" for this use case |
| Added `confirm()` dialog to Stop button | Preventing accidental stops was worth the extra click |
| Moved inline styles to `<style>` block | Cleaner HTML; easier to maintain |
| Added "Back Pressure ACTIVE" badge (queue ≥ 80% full) | Makes load state immediately visible without reading numbers |
| Active-state cleanup on Stop | Stopped/completed jobs are removed from the in-memory active registry to prevent stale cards in "Running Now". |
| Dashboard state filtering | Active payload now includes only `running`, `paused`, and `initialized`; terminal states are pruned from memory. |
| Spawn vs history refinement | Re-crawling is allowed for `completed` history, while `stopped` history remains resumable (resume/delete first). |
