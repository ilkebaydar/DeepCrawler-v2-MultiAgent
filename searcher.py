import json
from typing import Dict, List, Set

from file_manager import FileManager


class Searcher:
    def __init__(self, storage_dir: str = "storage") -> None:
        self.file_manager = FileManager(storage_dir=storage_dir)

    def search(self, query: str, offset: int = 0, limit: int = 20) -> List[Dict]:
        needle = (query or "").strip().lower()
        if not needle:
            return []

        shard = needle[0]
        if not shard.isalpha():
            return []

        safe_offset = max(0, int(offset))
        safe_limit = max(0, int(limit))
        if safe_limit == 0:
            return []

        try:
            entries = self.file_manager.read_shard(shard)
        except IOError:
            return []

        results: List[Dict] = []
        for entry in entries:
            try:
                if isinstance(entry, str):
                    entry = json.loads(entry)

                word = str(entry.get("word", "")).lower()
                if not word or needle not in word:
                    continue

                results.append(
                    {
                        "url": str(entry.get("current_url", "")),
                        "origin": str(entry.get("origin_url", "")),
                        "depth": int(entry.get("depth", 0)),
                        "frequency": int(entry.get("frequency", 0)),
                    }
                )
            except (json.JSONDecodeError, IOError, TypeError, ValueError):
                continue

        ranked = sorted(results, key=lambda item: (-item["frequency"], item["depth"]))
        return ranked[safe_offset : safe_offset + safe_limit]

    def autocomplete(self, prefix: str, limit: int = 10) -> List[str]:
        needle = (prefix or "").strip().lower()
        if not needle:
            return []

        shard = needle[0]
        if not shard.isalpha():
            return []

        safe_limit = max(0, int(limit))
        if safe_limit == 0:
            return []

        try:
            entries = self.file_manager.read_shard(shard)
        except IOError:
            return []

        matches: Set[str] = set()
        for entry in entries:
            try:
                if isinstance(entry, str):
                    entry = json.loads(entry)

                word = str(entry.get("word", "")).lower()
                if word.startswith(needle):
                    matches.add(word)
            except (json.JSONDecodeError, IOError, TypeError, ValueError):
                continue

        return sorted(matches)[:safe_limit]


class SearchEngine(Searcher):
    pass
