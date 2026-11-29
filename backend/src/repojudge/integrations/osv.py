"""Known vulnerabilities from OSV.dev (Google's open vulnerability database; free, no key).

Two calls: POST /v1/querybatch (which advisory ids affect a package version; up to 1000 queries per call) and
GET /v1/vulns/{id} (summary, CVE aliases, severity, fixed versions, publish date).
Answers are FROZEN in a cache file in the output dir (like github_cache.json): a re-run reads the cache and never asks
again, so the result does not change when OSV publishes a new advisory tomorrow (robustness). Delete the file to refresh.
Offline (enabled=False) or on a network error, only cached answers are used and the report says the lookup is incomplete.
Only public package names and versions are sent; nothing about the analysed repo.
"""
from __future__ import annotations

import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

API = "https://api.osv.dev/v1"
BATCH = 1000
SEVERITY_ORDER = ("CRITICAL", "HIGH", "MODERATE", "MEDIUM", "LOW", "UNKNOWN")


def http_json(url: str, body: dict | None = None, timeout: float = 30) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET",
                                 headers={"Content-Type": "application/json", "User-Agent": "repojudge"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def query_key(ecosystem: str, name: str, version: str) -> str:
    return f"{ecosystem}|{name}|{version}"


class OSV:
    def __init__(self, cache: Path, enabled: bool = True, fetch=http_json):
        self.path = Path(cache)
        self.enabled = enabled
        self.fetch = fetch
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.data.setdefault("queries", {})
        self.data.setdefault("vulns", {})
        self.errors: list[str] = []
        self.dirty = False

    def save(self) -> None:
        if self.dirty:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=1, sort_keys=True), encoding="utf-8")

    def advisory_ids(self, keys: list[tuple[str, str, str]]) -> dict[tuple, list[str]]:
        """(ecosystem, name, version) -> sorted advisory ids. Unknown keys are asked once, then frozen."""
        todo = sorted({k for k in keys if query_key(*k) not in self.data["queries"]})
        if todo and self.enabled:
            for i in range(0, len(todo), BATCH):
                chunk = todo[i:i + BATCH]
                try:
                    res = self.fetch(f"{API}/querybatch", {"queries": [
                        {"package": {"ecosystem": e, "name": n}, "version": v} for e, n, v in chunk]})
                except Exception as ex:          # network down, rate limit: keep going with what we have
                    self.errors.append(f"querybatch: {type(ex).__name__}")
                    break
                for k, r in zip(chunk, res.get("results") or []):
                    if r.get("next_page_token"):
                        self.errors.append(f"truncated advisory list for {k[1]}@{k[2]}")
                    self.data["queries"][query_key(*k)] = sorted(v["id"] for v in r.get("vulns") or [])
                self.dirty = True
        return {k: self.data["queries"].get(query_key(*k), []) for k in keys if query_key(*k) in self.data["queries"]}

    def missing(self, keys) -> int:
        return sum(1 for k in set(keys) if query_key(*k) not in self.data["queries"])

    def details(self, ids: list[str]) -> dict[str, dict]:
        todo = sorted({i for i in ids if i not in self.data["vulns"]})
        if todo and self.enabled:
            def one(vid):
                try:
                    return vid, slim(self.fetch(f"{API}/vulns/{vid}"))
                except Exception as ex:
                    return vid, {"error": type(ex).__name__}
            with ThreadPoolExecutor(max_workers=8) as pool:
                for vid, d in pool.map(one, todo):
                    if "error" in d:
                        self.errors.append(f"vuln {vid}: {d['error']}")
                    else:
                        self.data["vulns"][vid] = d
                        self.dirty = True
        return {i: self.data["vulns"][i] for i in ids if i in self.data["vulns"]}


def slim(v: dict) -> dict:
    """Keep only what the report needs (the cache stays small and reviewable)."""
    aliases = sorted(v.get("aliases") or [])
    fixed = {}
    for a in v.get("affected") or []:
        pkg = (a.get("package") or {})
        key = f"{pkg.get('ecosystem')}|{pkg.get('name')}"
        for r in a.get("ranges") or []:
            for e in r.get("events") or []:
                if "fixed" in e:
                    fixed.setdefault(key, [])
                    if e["fixed"] not in fixed[key]:
                        fixed[key].append(e["fixed"])
    sev = str((v.get("database_specific") or {}).get("severity") or "").upper()
    sev = "MODERATE" if sev == "MEDIUM" else sev
    cvss = next((s.get("score") for s in v.get("severity") or [] if str(s.get("type", "")).startswith("CVSS")), None)
    return dict(id=v.get("id"), aliases=aliases, cve=next((a for a in aliases if a.startswith("CVE-")), None),
                summary=(v.get("summary") or (v.get("details") or "")[:160]).strip(), published=(v.get("published") or "")[:10],
                severity=sev if sev in SEVERITY_ORDER else ("UNKNOWN" if not cvss else "UNRATED"), cvss=cvss,
                fixed=fixed, withdrawn=bool(v.get("withdrawn")))


def severity_rank(sev: str) -> int:
    s = "MODERATE" if sev == "MEDIUM" else sev
    return {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2, "LOW": 3}.get(s, 4)
