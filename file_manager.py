import json
import os
import string
import threading
from typing import Any, Dict, List


class FileManager:
    def __init__(self, storage_dir: str = "storage", logs_dir: str = "logs") -> None:
        self.storage_dir = storage_dir
        self.logs_dir = logs_dir
        self.shard_locks = {letter: threading.Lock() for letter in string.ascii_lowercase}
        self.log_lock = threading.Lock()

        os.makedirs(self.storage_dir, exist_ok=True)
        os.makedirs(self.logs_dir, exist_ok=True)

    def append_word_entry(self, entry: Dict[str, Any]) -> None:
        word = str(entry.get("word", "")).strip().lower()
        if not word:
            return

        letter = word[0]
        if letter not in self.shard_locks:
            return

        shard_path = os.path.join(self.storage_dir, f"{letter}.data")
        serialized = json.dumps(entry, ensure_ascii=False)
        with self.shard_locks[letter]:
            with open(shard_path, "a", encoding="utf-8") as shard_file:
                shard_file.write(serialized + "\n")

    def read_shard(self, letter: str) -> List[Dict[str, Any]]:
        normalized = (letter or "").strip().lower()[:1]
        if normalized not in self.shard_locks:
            return []

        shard_path = os.path.join(self.storage_dir, f"{normalized}.data")
        if not os.path.exists(shard_path):
            return []

        entries: List[Dict[str, Any]] = []
        with self.shard_locks[normalized]:
            with open(shard_path, "r", encoding="utf-8") as shard_file:
                for line in shard_file:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return entries

    def write_job_log(self, crawler_id: str, payload: Dict[str, Any]) -> None:
        final_path = os.path.join(self.logs_dir, f"{crawler_id}.data")
        tmp_path = f"{final_path}.tmp"

        with self.log_lock:
            with open(tmp_path, "w", encoding="utf-8") as tmp_file:
                json.dump(payload, tmp_file, ensure_ascii=False, indent=2)
            os.replace(tmp_path, final_path)

    def read_job_log(self, crawler_id: str) -> Dict[str, Any]:
        log_path = os.path.join(self.logs_dir, f"{crawler_id}.data")
        if not os.path.exists(log_path):
            return {}

        with open(log_path, "r", encoding="utf-8") as log_file:
            return json.load(log_file)

    def delete_job_log(self, crawler_id: str) -> None:
        log_path = os.path.join(self.logs_dir, f"{crawler_id}.data")
        if os.path.exists(log_path):
            os.remove(log_path)

    def list_job_logs(self) -> List[str]:
        logs: List[str] = []
        for file_name in os.listdir(self.logs_dir):
            if file_name.endswith(".data"):
                logs.append(file_name[:-5])
        return sorted(logs)
