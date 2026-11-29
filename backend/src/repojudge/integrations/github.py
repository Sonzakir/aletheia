"""Optional GitHub facts via the `gh` CLI, cached and FROZEN in the output dir (re-runs read the cache, so the
result does not change when someone opens a PR later). Without gh / network everything degrades to empty.

* open PRs and the files they touch  -> "fix it while you're there" (Sae-Lim et al. ICPC 2016; Infer: findings shown
  on the change under review get fixed >70% vs ~0% from batch lists, Distefano et al. CACM 2019)
* PR body + title for decision PRs     -> rationale is QUOTED, never generated (LLM rationale precision ~0.27)
* deliberate trade-off markers in the PR body -> verdict "DECISION (deliberate)" instead of "bad"
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

GH_TIMEOUT_S = 30        # one stuck `gh api` call must not hang the whole judge run
GH_WORKERS = 8           # parallel `gh api` calls (results are stored by key, so order stays deterministic)
PR_JQ = "{title: .title, body: (.body // \"\"), merged_at: .merged_at, labels: [.labels[].name]}"

DELIBERATE = re.compile(r"[^.\n]*\b(intentional(ly)?|on purpose|deliberate(ly)?|trade-?off|for now|temporar(y|ily)|"
                        r"workaround|as a first step|follow-?up)\b[^.\n]*[.\n]", re.I)


def _slug(remote: str) -> str | None:
    m = re.search(r"github\.com[:/]([^/]+/[^/.]+?)(?:\.git)?$", remote.strip())
    return m.group(1) if m else None


def _gh(*args) -> str | None:
    if not shutil.which("gh"):
        return None
    try:
        p = subprocess.run(["gh", *args], capture_output=True, encoding="utf-8", errors="replace", timeout=GH_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return None
    return p.stdout if p.returncode == 0 else None


def run_gh_calls_in_parallel(calls: list[tuple]) -> list[str | None]:
    """Runs each `gh` argument tuple in a thread pool; results come back in the order of `calls`."""
    if not calls:
        return []
    with ThreadPoolExecutor(max_workers=min(GH_WORKERS, len(calls))) as pool:
        return list(pool.map(lambda args: _gh(*args), calls))


class GitHub:
    def __init__(self, repo_dir: str, cache: Path, enabled: bool = True):
        remote = subprocess.run(["git", "-C", repo_dir, "remote", "get-url", "origin"], capture_output=True,
                                encoding="utf-8", errors="replace").stdout
        self.slug = _slug(remote) if enabled else None
        self.path = cache
        self.data = json.loads(cache.read_text()) if cache.exists() else {}
        self.dirty = False

    def save(self):
        if self.dirty:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=1, sort_keys=True))

    def open_pr_files(self, limit: int = 100) -> dict[str, list[int]]:
        """path -> [open PR numbers]. Frozen on first call."""
        if "open_prs" not in self.data:
            if not self.slug:
                return {}
            nums = _gh("api", f"repos/{self.slug}/pulls?state=open&per_page={limit}", "--jq", ".[] | [.number, .title, .created_at] | @json")
            prs = [json.loads(x) for x in (nums or "").splitlines() if x.strip()]
            outs = run_gh_calls_in_parallel([("api", f"repos/{self.slug}/pulls/{n}/files?per_page=100", "--jq", ".[].filename")
                                             for n, _, _ in prs])
            files = {str(n): dict(title=title, created=created[:10], files=(out or "").split())
                     for (n, title, created), out in zip(prs, outs)}
            self.data["open_prs"] = files
            self.dirty = True
        out: dict[str, list[int]] = {}
        for n, d in self.data["open_prs"].items():
            for f in d["files"]:
                out.setdefault(f, []).append(int(n))
        return {k: sorted(v) for k, v in out.items()}

    def pr_titles(self) -> dict[int, dict]:
        return {int(n): dict(title=d["title"], created=d["created"]) for n, d in self.data.get("open_prs", {}).items()}

    def prefetch_prs(self, numbers) -> None:
        """Fetches the bodies of all not-yet-cached PRs in parallel, so later pr() calls read the cache."""
        missing = sorted({int(n) for n in numbers if n and f"pr:{int(n)}" not in self.data})
        if not self.slug or not missing:
            return
        outs = run_gh_calls_in_parallel([("api", f"repos/{self.slug}/pulls/{n}", "--jq", PR_JQ) for n in missing])
        for n, out in zip(missing, outs):
            self.data[f"pr:{n}"] = json.loads(out) if out else None
        self.dirty = True

    def pr(self, number: int | None) -> dict | None:
        if not number:
            return None
        key = f"pr:{number}"
        if key not in self.data:
            if not self.slug:
                return None
            out = _gh("api", f"repos/{self.slug}/pulls/{number}", "--jq", PR_JQ)
            self.data[key] = json.loads(out) if out else None
            self.dirty = True
        d = self.data[key]
        if not d:
            return None
        sentences = [" ".join(m.group(0).split())[:280] for m in DELIBERATE.finditer(d.get("body") or "")]
        return dict(number=number, title=d["title"], merged=(d.get("merged_at") or "")[:10], labels=d.get("labels", []),
                    quote=sentences[0] if sentences else None, deliberate=bool(sentences), marker_sentences=sentences,
                    body_head=" ".join((d.get("body") or "").split())[:400])
