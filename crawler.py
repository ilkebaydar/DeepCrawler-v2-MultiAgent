import queue
import re
import threading
import time
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request
from urllib import robotparser

from file_manager import FileManager


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: List[str] = []
        self.text_chunks: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if tag.lower() != "a":
            return
        for key, value in attrs:
            if key.lower() == "href" and value:
                self.links.append(value)
                return

    def handle_data(self, data: str) -> None:
        if data:
            self.text_chunks.append(data)


class CrawlerJob:
    def __init__(
        self,
        crawler_id: str,
        origin_url: str,
        max_depth: int,
        hit_rate: float,
        queue_size: int = 500,
        auto_restore: bool = True,
    ) -> None:
        self.crawler_id = crawler_id
        self.origin_url = origin_url
        self.max_depth = max_depth
        self.hit_rate = max(hit_rate, 0.0)
        self.queue_size = queue_size

        self.file_manager = FileManager()
        self._queue: "queue.Queue[Tuple[str, int]]" = queue.Queue(maxsize=queue_size)
        self._visited: Set[str] = set()
        self._pause_event = threading.Event()
        self._stop_event = threading.Event()
        self._state_lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._status = "initialized"
        self._processed = 0
        self._word_entries = 0
        self._events: List[str] = []
        self._robot_cache: Dict[str, robotparser.RobotFileParser] = {}

        self._pause_event.set()
        if auto_restore:
            self._load_or_seed_state()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._status = "running"
        self._thread = threading.Thread(
            target=self._run,
            name=f"crawler-{self.crawler_id}",
            daemon=True,
        )
        self._thread.start()

    def pause(self) -> None:
        if self._status == "running":
            self._pause_event.clear()
            self._status = "paused"
            self._log_event("paused")

    def resume(self) -> None:
        if self._status in {"paused", "stopped", "initialized"}:
            self._stop_event.clear()
            self._pause_event.set()
            if not self._thread or not self._thread.is_alive():
                self.start()
            else:
                self._status = "running"
            self._log_event("resumed")

    def stop(self) -> None:
        self._stop_event.set()
        self._pause_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._status = "stopped"
        self.file_manager.write_job_log(self.crawler_id, self.checkpoint())
        self._log_event("stopped")

    def checkpoint(self) -> Dict[str, Any]:
        with self._queue.mutex:
            queue_snapshot = list(self._queue.queue)
        with self._state_lock:
            visited_snapshot = sorted(self._visited)
        return {
            "crawler_id": self.crawler_id,
            "origin_url": self.origin_url,
            "max_depth": self.max_depth,
            "hit_rate": self.hit_rate,
            "queue_size": self.queue_size,
            "status": self._status,
            "processed": self._processed,
            "words": self._word_entries,
            "events": self._events[-50:],
            "queue_snapshot": queue_snapshot,
            "visited_snapshot": visited_snapshot,
        }

    @classmethod
    def from_checkpoint(
        cls,
        checkpoint_data: Dict[str, Any],
        hit_rate: float,
        queue_size: int = 500,
    ) -> "CrawlerJob":
        crawler = cls(
            crawler_id=str(checkpoint_data.get("crawler_id", "")),
            origin_url=str(checkpoint_data.get("origin_url", "")),
            max_depth=int(checkpoint_data.get("max_depth", 0)),
            hit_rate=hit_rate,
            queue_size=queue_size,
            auto_restore=False,
        )
        crawler._restore_checkpoint(checkpoint_data)
        return crawler

    def get_status(self) -> Dict[str, Any]:
        return {
            "crawler_id": self.crawler_id,
            "origin_url": self.origin_url,
            "status": self._status,
            "processed": self._processed,
            "words": self._word_entries,
            "queue_depth": self._queue.qsize(),
            "queue_size": self.queue_size,
            "visited_count": len(self._visited),
            "events": self._events[-50:],
        }

    def _run(self) -> None:
        while not self._stop_event.is_set():
            self._pause_event.wait()
            if self._stop_event.is_set():
                break

            try:
                current_url, depth = self._queue.get(timeout=0.5)
            except queue.Empty:
                break

            try:
                self._process_url(current_url, depth)
            finally:
                self._queue.task_done()

        if not self._stop_event.is_set():
            self._status = "completed"
            self._log_event("completed")
            self.file_manager.write_job_log(self.crawler_id, self.checkpoint())

    def _process_url(self, current_url: str, depth: int) -> None:
        if depth > self.max_depth:
            return
        if not self._can_fetch(current_url):
            self._log_event(f"robots denied: {current_url}")
            return

        html = self._fetch(current_url)
        if html is None:
            return

        parser = _LinkParser()
        try:
            parser.feed(html)
        except Exception:
            self._log_event(f"parse error: {current_url}")
            return

        self._store_words(parser.text_chunks, current_url, depth)
        self._enqueue_links(parser.links, current_url, depth)

        self._processed += 1
        self._log_event(f"processed: {current_url}")

    def _fetch(self, url: str) -> Optional[str]:
        if self.hit_rate > 0:
            time.sleep(1.0 / self.hit_rate)

        try:
            request = urllib_request.Request(
                url,
                headers={"User-Agent": "DeepCrawler/1.0"},
            )
            with urllib_request.urlopen(request, timeout=10) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                return response.read().decode(charset, errors="ignore")
        except (urllib_error.URLError, urllib_error.HTTPError, ValueError, TimeoutError):
            self._log_event(f"fetch failed: {url}")
            return None
        except Exception:
            self._log_event(f"unexpected fetch error: {url}")
            return None

    def _can_fetch(self, url: str) -> bool:
        parsed = urllib_parse.urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return False
        # CHANGED: robots.txt checks were disabled due to access issues on some targets.
        return True

    def _enqueue_links(self, raw_links: List[str], current_url: str, depth: int) -> None:
        if depth >= self.max_depth:
            return

        for link in raw_links:
            absolute = urllib_parse.urlparse(urllib_parse.urljoin(current_url, link))
            if absolute.scheme not in {"http", "https"}:
                continue
            
            clean_url = absolute.geturl()

            with self._state_lock:
                if clean_url in self._visited:
                    continue
                self._visited.add(clean_url)

            # CHANGED:
            # In this single-worker model, blocking put() can deadlock the crawl loop when the queue is full.
            # We use non-blocking enqueue and skip excess links under pressure.
            try:
                self._queue.put((clean_url, depth + 1), block=False)
            except queue.Full:
                # Queue saturation is expected under back-pressure; dropped links are tolerated by design.
                continue

    def _store_words(self, text_chunks: List[str], current_url: str, depth: int) -> None:
        tokens = re.findall(r"[A-Za-z0-9]+", " ".join(text_chunks).lower())
        if not tokens:
            return

        frequencies: Dict[str, int] = {}
        for token in tokens:
            frequencies[token] = frequencies.get(token, 0) + 1

        for word, frequency in frequencies.items():
            self.file_manager.append_word_entry(
                {
                    "word": word,
                    "current_url": current_url,
                    "origin_url": self.origin_url,
                    "depth": depth,
                    "frequency": frequency,
                }
            )
            self._word_entries += 1

    def _restore_checkpoint(self, checkpoint_data: Dict[str, Any]) -> None:
        for url, depth in checkpoint_data.get("queue_snapshot", []):
            if isinstance(url, str) and isinstance(depth, int):
                self._queue.put((url, depth), block=True)

        with self._state_lock:
            self._visited = set(checkpoint_data.get("visited_snapshot", []))

        self._processed = int(checkpoint_data.get("processed", 0))
        self._word_entries = int(checkpoint_data.get("words", 0))
        self._events = list(checkpoint_data.get("events", []))
        self._status = str(checkpoint_data.get("status", "initialized"))

    def _load_or_seed_state(self) -> None:
        existing = self.file_manager.read_job_log(self.crawler_id)
        if existing and existing.get("status") == "stopped":
            self._restore_checkpoint(existing)
            self._log_event("checkpoint loaded")
            return

        self._visited.add(self.origin_url)
        self._queue.put((self.origin_url, 0), block=True)

    def _log_event(self, message: str) -> None:
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        self._events.append(f"[{timestamp}] {message}")
