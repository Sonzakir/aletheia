"""registry.json of `repojudge hub`: one entry per added repo, thread-safe, written atomically."""
from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

STATUSES = ("queued", "running", "cloning", "analyzing", "judging", "done", "failed", "cancelled", "interrupted")
_ACTIVE = ("queued", "running", "cloning", "analyzing", "judging")


def _now() -> str:
    """Current time as ISO8601 UTC with 'Z', whole seconds."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Registry:
    """Repo entries keyed by id, stored in `path` (normally <workdir>/registry.json)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._repos: dict[str, dict] = self._load()

    def _load(self) -> dict[str, dict]:
        """Entries from disk; a missing or corrupt file is an empty registry."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            repos = data.get("repos", {})
            return {k: v for k, v in repos.items() if isinstance(v, dict)} if isinstance(repos, dict) else {}
        except (OSError, ValueError, AttributeError):
            return {}

    def _save(self) -> None:
        """Write to a temp file in the same folder, then os.replace (atomic, also on Windows). Caller holds the lock."""
        fd, tmp = tempfile.mkstemp(prefix=".registry-", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                json.dump({"repos": self._repos}, f, indent=1, sort_keys=True)
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def _view(self, entry: dict) -> dict:
        """A copy of `entry` with has_report = <workdir>/out/<id>/index.html exists."""
        out = copy.deepcopy(entry)
        out["has_report"] = (self.path.parent / "out" / entry["id"] / "index.html").is_file()
        return out

    def list(self) -> list[dict]:
        """All entries, sorted by name (case-insensitive)."""
        with self._lock:
            entries = sorted(self._repos.values(), key=lambda e: (str(e.get("name") or e["id"]).lower(), e["id"]))
            return [self._view(e) for e in entries]

    def get(self, repo_id: str) -> dict | None:
        """The entry, or None."""
        with self._lock:
            entry = self._repos.get(repo_id)
            return self._view(entry) if entry else None

    def upsert(self, repo_id: str, **fields) -> dict:
        """Create the entry or merge `fields` into it; sets created (first time) and updated."""
        with self._lock:
            now = _now()
            entry = self._repos.setdefault(repo_id, {"id": repo_id, "created": now})
            entry.update(fields)
            entry["id"] = repo_id
            entry["updated"] = now
            self._save()
            return self._view(entry)

    def update_run(self, repo_id: str, **fields) -> dict:
        """Merge `fields` into entry["last_run"]; KeyError if the repo is unknown."""
        with self._lock:
            entry = self._repos[repo_id]
            run = entry.get("last_run")
            entry["last_run"] = {**(run if isinstance(run, dict) else {}), **fields}
            entry["updated"] = _now()
            self._save()
            return self._view(entry)

    def mark_interrupted(self) -> int:
        """On server start: queued/cloning/analyzing/judging -> 'interrupted'. Returns how many changed."""
        with self._lock:
            hit = [e for e in self._repos.values() if e.get("status") in _ACTIVE]
            if hit:
                now = _now()
                for e in hit:
                    e["status"] = "interrupted"
                    e["updated"] = now
                self._save()
            return len(hit)
