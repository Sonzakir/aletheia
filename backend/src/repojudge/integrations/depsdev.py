"""Transitive Java libraries without a build, from deps.dev (Google Open Source Insights; free, no key).

GET /v3/systems/maven/packages/{group:artifact}/versions/{v}:dependencies returns the resolved dependency graph of
that ONE library (nodes + edges). We use it for each library the build file declares directly, so libraries those
pull in become visible with a "pulled in via" chain.
APPROXIMATE, and said so in the report: deps.dev resolves each library on its own, so the project's own BOM
(e.g. Spring Boot dependency management), version overrides and exclusions are not applied; the real build may pick
other versions. Answers frozen in depsdev_cache.json (re-runs never ask again). Only public coordinates are sent.
"""
from __future__ import annotations

import json
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from repojudge.integrations.osv import http_json

API = "https://api.deps.dev/v3/systems/maven/packages"


class DepsDev:
    def __init__(self, cache: Path, enabled: bool = True, fetch=http_json):
        self.path = Path(cache)
        self.enabled = enabled
        self.fetch = fetch
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.errors: list[str] = []
        self.dirty = False

    def save(self) -> None:
        if self.dirty:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=1, sort_keys=True), encoding="utf-8")

    def graphs(self, roots: list[tuple[str, str]]) -> dict[tuple, list[dict]]:
        """(group:artifact, version) -> [{"name", "version", "via": [name@version, ...]}] of its INDIRECT libraries."""
        todo = sorted({r for r in roots if f"{r[0]}@{r[1]}" not in self.data})
        if todo and self.enabled:
            def one(r):
                url = f"{API}/{urllib.parse.quote(r[0], safe='')}/versions/{urllib.parse.quote(r[1], safe='')}:dependencies"
                try:
                    return r, indirect_with_chains(self.fetch(url))
                except Exception as ex:
                    return r, {"error": type(ex).__name__}
            with ThreadPoolExecutor(max_workers=8) as pool:
                for r, res in pool.map(one, todo):
                    if isinstance(res, dict) and "error" in res:
                        self.errors.append(f"{r[0]}@{r[1]}: {res['error']}")
                        if res["error"] == "HTTPError":       # unknown to deps.dev: remember as empty, do not retry
                            self.data[f"{r[0]}@{r[1]}"] = []
                            self.dirty = True
                    else:
                        self.data[f"{r[0]}@{r[1]}"] = res
                        self.dirty = True
        return {r: self.data[f"{r[0]}@{r[1]}"] for r in roots if f"{r[0]}@{r[1]}" in self.data}

    def missing(self, roots) -> int:
        return sum(1 for r in set(roots) if f"{r[0]}@{r[1]}" not in self.data)


def indirect_with_chains(doc: dict) -> list[dict]:
    """BFS from the SELF node over deps.dev edges; one entry per DIRECT or INDIRECT node (both transitive for the project) with its shortest chain."""
    nodes = doc.get("nodes") or []
    label = [f"{n['versionKey']['name']}@{n['versionKey']['version']}" for n in nodes]
    kids: dict[int, list[int]] = {}
    for e in doc.get("edges") or []:
        kids.setdefault(e["fromNode"], []).append(e["toNode"])
    start = next((i for i, n in enumerate(nodes) if n.get("relation") == "SELF"), 0)
    chain = {start: ()}
    queue = [start]
    while queue:
        nxt = []
        for i in queue:
            for j in sorted(kids.get(i, []), key=lambda k: label[k]):
                if j not in chain:
                    chain[j] = chain[i] + (label[i],)
                    nxt.append(j)
        queue = nxt
    out = []
    for i, n in enumerate(nodes):
        if n.get("relation") in ("DIRECT", "INDIRECT") and i in chain:   # all of them are transitive for the project
            out.append(dict(name=n["versionKey"]["name"], version=n["versionKey"]["version"], via=list(chain[i])[-6:]))
    return sorted(out, key=lambda x: (x["name"], x["version"]))
