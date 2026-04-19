import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict
from urllib import parse as urllib_parse

from crawler import CrawlerJob
from file_manager import FileManager
from searcher import Searcher


class DeepCrawlerHandler(BaseHTTPRequestHandler):
    file_manager = FileManager()
    searcher = Searcher()
    jobs: Dict[str, CrawlerJob] = {}
    jobs_lock = threading.Lock()

    def do_GET(self) -> None:
        parsed = urllib_parse.urlparse(self.path)
        path = parsed.path

        if path == "/":
            self._serve_index()
            return
        if path == "/api/dashboard":
            self._handle_dashboard()
            return
        if path == "/api/search":
            self._handle_search()
            return
        if path == "/api/autocomplete":
            self._handle_autocomplete()
            return
        if path.startswith("/api/logs/"):
            crawler_id = path[len("/api/logs/") :]
            self._handle_get_log(crawler_id)
            return
        if path.startswith("/api/download/"):
            crawler_id = path[len("/api/download/") :]
            self._handle_download(crawler_id)
            return

        self._write_json(404, {"error": "Not Found"})

    def do_POST(self) -> None:
        parsed = urllib_parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/spawn":
            self._handle_spawn()
            return
        if path.startswith("/api/pause/"):
            crawler_id = path[len("/api/pause/") :]
            self._handle_pause(crawler_id)
            return
        if path.startswith("/api/resume/"):
            crawler_id = path[len("/api/resume/") :]
            self._handle_resume(crawler_id)
            return
        if path.startswith("/api/stop/"):
            crawler_id = path[len("/api/stop/") :]
            self._handle_stop(crawler_id)
            return

        self._write_json(404, {"error": "Not Found"})

    def do_DELETE(self) -> None:
        parsed = urllib_parse.urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/logs/"):
            crawler_id = path[len("/api/logs/") :]
            self._handle_delete_log(crawler_id)
            return
        self._write_json(404, {"error": "Not Found"})

    def _serve_index(self) -> None:
        index_path = os.path.join("templates", "index.html")
        if not os.path.exists(index_path):
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"index.html not found")
            return

        with open(index_path, "rb") as html_file:
            content = html_file.read()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _handle_dashboard(self) -> None:
        with self.jobs_lock:
            running_jobs = []
            finished_ids = []
            for crawler_id, job in self.jobs.items():
                status = job.get_status()
                state = str(status.get("status", ""))
                if state in {"running", "paused", "initialized"}:
                    running_jobs.append(status)
                else:
                    finished_ids.append(crawler_id)
            for crawler_id in finished_ids:
                self.jobs.pop(crawler_id, None)
        history_ids = self.file_manager.list_job_logs()
        history: Dict[str, Dict[str, Any]] = {}
        total_words = 0

        for crawler_id in history_ids:
            log_data = self.file_manager.read_job_log(crawler_id)
            if not log_data:
                continue
            history[crawler_id] = {
                "status": log_data.get("status", "unknown"),
                "origin_url": log_data.get("origin_url", ""),
                "processed": int(log_data.get("processed", 0)),
                "words": int(log_data.get("words", 0)),
            }
            total_words += int(log_data.get("words", 0))

        for status in running_jobs:
            total_words += int(status.get("words", 0))

        self._write_json(
            200,
            {
                "stats": {
                    "indexed_words": total_words,
                    "active_jobs": len(running_jobs),
                    "total_history": len(history),
                },
                "running": running_jobs,
                "history": history,
            },
        )

    def _handle_search(self) -> None:
        params = urllib_parse.parse_qs(urllib_parse.urlparse(self.path).query)
        query = params.get("q", [""])[0]
        offset = int(params.get("offset", ["0"])[0])
        limit = int(params.get("limit", ["20"])[0])
        response_format = params.get("format", ["dict"])[0]

        results = self.searcher.search(query=query, offset=offset, limit=limit)
        payload_results: Any = results
        if response_format == "triple":
            payload_results = [
                [item.get("url", ""), item.get("origin", ""), item.get("depth", 0)]
                for item in results
            ]

        self._write_json(
            200,
            {
                "query": query,
                "offset": offset,
                "limit": limit,
                "count": len(results),
                "result_format": "triple" if response_format == "triple" else "dict",
                "results": payload_results,
            },
        )

    def _handle_autocomplete(self) -> None:
        params = urllib_parse.parse_qs(urllib_parse.urlparse(self.path).query)
        query = params.get("q", [""])[0]
        suggestions = self.searcher.autocomplete(prefix=query, limit=10)
        self._write_json(200, {"query": query, "suggestions": suggestions})

    def _handle_spawn(self) -> None:
        payload = self._read_json_body()
        origin_url = str(payload.get("url", "")).strip()
        max_depth = int(payload.get("depth", 1))
        hit_rate = float(payload.get("hit_rate", 1.0))
        queue_size = int(payload.get("queue_size", 500))

        if not origin_url:
            self._write_json(400, {"error": "url is required"})
            return

        with self.jobs_lock:
            for existing in self.jobs.values():
                if existing.origin_url == origin_url:
                    self._write_json(409, {"error": "URL already active in a crawler job"})
                    return

        for log_id in self.file_manager.list_job_logs():
            log = self.file_manager.read_job_log(log_id)
            if str(log.get("origin_url", "")) != origin_url:
                continue
            if str(log.get("status", "")) == "stopped":
                self._write_json(
                    409,
                    {
                        "error": "URL has a stopped crawl in history. Resume that job or delete its record first.",
                        "crawler_id": log_id,
                    },
                )
                return

        crawler_id = f"{int(time.time())}_{threading.get_ident()}"
        job = CrawlerJob(
            crawler_id=crawler_id,
            origin_url=origin_url,
            max_depth=max_depth,
            hit_rate=hit_rate,
            queue_size=queue_size,
        )
        # Ensure this API layer coordinates with one shared file manager instance.
        job.file_manager = self.file_manager
        job.start()

        with self.jobs_lock:
            self.jobs[crawler_id] = job

        self._write_json(201, {"crawler_id": crawler_id, "status": "running"})

    def _handle_pause(self, crawler_id: str) -> None:
        with self.jobs_lock:
            job = self.jobs.get(crawler_id)
        if not job:
            self._write_json(404, {"error": "Crawler job not found"})
            return

        job.pause()
        self._write_json(200, {"crawler_id": crawler_id, "status": "paused"})

    def _handle_resume(self, crawler_id: str) -> None:
        with self.jobs_lock:
            job = self.jobs.get(crawler_id)

        if job:
            job.resume()
            self._write_json(200, {"crawler_id": crawler_id, "status": "running"})
            return

        checkpoint = self.file_manager.read_job_log(crawler_id)
        if not checkpoint:
            self._write_json(404, {"error": "Crawler job not found"})
            return

        restored = CrawlerJob.from_checkpoint(
            checkpoint_data=checkpoint,
            hit_rate=float(checkpoint.get("hit_rate", 1.0)),
            queue_size=int(checkpoint.get("queue_size", 500)),
        )
        restored.file_manager = self.file_manager
        restored.resume()

        with self.jobs_lock:
            self.jobs[crawler_id] = restored

        self._write_json(200, {"crawler_id": crawler_id, "status": "running"})

    def _handle_stop(self, crawler_id: str) -> None:
        with self.jobs_lock:
            job = self.jobs.pop(crawler_id, None)
        if not job:
            self._write_json(404, {"error": "Crawler job not found"})
            return

        job.stop()
        self._write_json(200, {"crawler_id": crawler_id, "status": "stopped"})

    def _handle_get_log(self, crawler_id: str) -> None:
        with self.jobs_lock:
            job = self.jobs.get(crawler_id)
        if job:
            self._write_json(200, job.checkpoint())
            return

        payload = self.file_manager.read_job_log(crawler_id)
        if not payload:
            self._write_json(404, {"error": "Log not found"})
            return
        self._write_json(200, payload)

    def _handle_delete_log(self, crawler_id: str) -> None:
        with self.jobs_lock:
            job = self.jobs.pop(crawler_id, None)
        if job:
            job.stop()
        self.file_manager.delete_job_log(crawler_id)
        self._write_json(200, {"crawler_id": crawler_id, "deleted": True})

    def _handle_download(self, crawler_id: str) -> None:
        payload = self.file_manager.read_job_log(crawler_id)
        if not payload:
            self._write_json(404, {"error": "Log not found"})
            return

        events = payload.get("events", [])
        body = "\n".join(str(event) for event in events).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header(
            "Content-Disposition",
            f'attachment; filename="{crawler_id}.txt"',
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _write_json(self, status_code: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length <= 0:
            return {}

        raw_body = self.rfile.read(content_length)
        if not raw_body:
            return {}
        try:
            data = json.loads(raw_body.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    server = ThreadingHTTPServer((host, port), DeepCrawlerHandler)
    print(f"DeepCrawler server running at http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    run_server()
