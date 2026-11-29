"""PR text for Said vs. Did: batched GraphQL through `gh`, intent sections only, FROZEN in the output folder.

* One GraphQL query asks for up to BATCH pull requests at once (title, body, merge date, closing issues); a few
  batches run in parallel. This replaces one REST call per PR (400-500 s on Artemis).
* Only the author's intent is kept: the Summary / Motivation / Description / Context sections (and their
  sub-sections). Checklists, test steps, review progress, screenshots and bot summaries are dropped. A body
  without such headings is kept whole, minus checkboxes and HTML comments.
* `pr_texts.json` in the output folder freezes what was fetched, so re-runs read the same text. Only a PR that GitHub
  said does not exist (a per-PR NOT_FOUND error) is frozen as missing. A failed call (no reply, `repository: null`,
  an auth / permission / RATE_LIMITED error, even with partial data) is retried with backoff and never frozen.
  With --no-gh nothing is fetched: cached rows are served, the rest is "unavailable".
* Every frozen row carries its fetch time (`fetched_at`, UTC). A cache written for another repo (its `slug`) is
  ignored on load, never mixed in. `prs_merged_after` flags PRs GitHub says were merged after B (a wrong PR mapping).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BATCH = 30
WORKERS = 4
RETRIES = 2                 # a failed call is retried twice, after BACKOFF_S seconds
BACKOFF_S = (2.0, 6.0)
TIMEOUT_S = 60
ALIAS = re.compile(r"p\d+")
FIELDS = "number title body mergedAt closingIssuesReferences(first:5){nodes{number title}}"
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
INTENT = re.compile(r"^(summary|description|motivation(\s+and\s+context)?|context|background|why|what|changes?|"
                    r"proposed\s+changes?|overview)\b", re.I)
DROP = re.compile(r"(checklist|steps?\s+for\s+testing|testserver|review\s+progress|code\s+review|manual\s+tests?|"
                  r"test\s+coverage|screenshots?|summary\s+by\s+coderabbit|how\s+to\s+test|test\s+plan|testing)", re.I)
CHECKBOX = re.compile(r"^\s*[-*]\s*\[[ xX]\]")


# ---------------------------------------------------------------- sections

def extract_intent_sections(body: str | None) -> tuple[str, str]:
    """(kept text, how) where how = "sections" (intent headings found) or "whole body" or "empty"."""
    lines = re.sub(r"<!--.*?-->", "", body or "", flags=re.S).replace("\r", "").splitlines()
    if not any(line.strip() for line in lines):
        return "", "empty"
    has_intent = any(is_intent_heading(line) for line in lines)
    kept = keep_intent_lines(lines, has_intent)
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
    return text, "sections" if has_intent else "whole body"


def is_intent_heading(line: str) -> bool:
    m = HEADING.match(line)
    title = clean_heading(m.group(2)) if m else ""
    return bool(m) and bool(INTENT.match(title)) and not DROP.search(title)


def clean_heading(title: str) -> str:
    return re.sub(r"[*_`:]", "", title).strip()


def keep_intent_lines(lines: list[str], has_intent: bool) -> list[str]:
    """Walk the headings: keep an intent section with its deeper sub-headings; stop at a same/higher-level
    heading that is not intent; always drop template sections and checkboxes."""
    kept, keeping, level = [], not has_intent, None
    for line in lines:
        m = HEADING.match(line)
        if m:
            depth, title = len(m.group(1)), clean_heading(m.group(2))
            if DROP.search(title):
                keeping, level = False, None
            elif is_intent_heading(line):
                keeping, level = True, depth
            elif level is None or depth <= level:
                keeping, level = not has_intent, None
            if keeping:
                kept.append(line.rstrip())
            continue
        if keeping and not CHECKBOX.match(line):
            kept.append(line.rstrip())
    return kept


# ---------------------------------------------------------------- GraphQL

def build_query(slug: str, numbers: list[int]) -> str:
    owner, name = slug.split("/", 1)
    aliases = " ".join(f"p{n}:pullRequest(number:{n}){{{FIELDS}}}" for n in numbers)
    return f'query{{repository(owner:"{owner}",name:"{name}"){{{aliases}}}}}'


def run_gh_graphql(query: str) -> str | None:
    """stdout of `gh api graphql`; gh exits 1 on partial errors (e.g. one number is an issue) but still prints data."""
    if not shutil.which("gh"):
        return None
    try:
        p = subprocess.run(["gh", "api", "graphql", "-f", f"query={query}"], capture_output=True, encoding="utf-8",
                           errors="replace", timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return None
    return p.stdout or None


def parse_response(raw: str | None, numbers: list[int]) -> dict | None:
    """{"rows": number -> row, "answered": numbers GitHub answered (a row, or NOT_FOUND for that PR)}; None when the
    call failed: no JSON, `repository: null`, or any error other than a per-PR NOT_FOUND (auth, permission,
    RATE_LIMITED, ...), even when the reply carries partial data."""
    try:
        reply = json.loads(raw or "")
    except json.JSONDecodeError:
        return None
    if not isinstance(reply, dict):
        return None
    data, errors = reply.get("data"), reply.get("errors") or []
    repo = data.get("repository") if isinstance(data, dict) else None
    if not isinstance(repo, dict) or has_call_error(errors):
        return None
    rows = {int(v["number"]): build_row(v) for v in repo.values() if isinstance(v, dict) and v.get("number")}
    missing = {int(e["path"][1][1:]) for e in errors if is_not_found_error(e)}
    return dict(rows=rows, answered=sorted(n for n in numbers if n in rows or n in missing))


def is_not_found_error(error) -> bool:
    """GitHub's answer for a number that is not a PR: NOT_FOUND on exactly one alias (path repository.pNNN)."""
    path = error.get("path") if isinstance(error, dict) else None
    return (isinstance(error, dict) and error.get("type") == "NOT_FOUND" and isinstance(path, list) and len(path) == 2
            and path[0] == "repository" and bool(ALIAS.fullmatch(str(path[1]))))


def has_call_error(errors) -> bool:
    return not isinstance(errors, list) or any(not is_not_found_error(e) for e in errors)


def build_row(value: dict) -> dict:
    text, how = extract_intent_sections(value.get("body"))
    refs = (value.get("closingIssuesReferences") or {}).get("nodes") or []
    return dict(number=int(value["number"]), title=value.get("title") or "", intent_text=text, kept=how,
                body_chars=len(value.get("body") or ""), merged=(value.get("mergedAt") or "")[:10],
                closing_issues=sorted((dict(number=int(x["number"]), title=x.get("title") or "") for x in refs if x),
                                      key=lambda x: x["number"]))


def fetch_batch(slug: str, numbers: list[int], runner=run_gh_graphql, sleep=time.sleep) -> dict:
    """One batch; a failed call is retried RETRIES times with backoff. Returns rows, calls, failed calls and the
    numbers GitHub answered (only those may be frozen; a batch whose every call failed answers nothing)."""
    calls = failed = 0
    for attempt in range(RETRIES + 1):
        calls += 1
        got = parse_response(runner(build_query(slug, numbers)), numbers)
        if got is not None:
            return dict(rows=got["rows"], calls=calls, failed=failed, answered=got["answered"])
        failed += 1
        if attempt < RETRIES:
            sleep(BACKOFF_S[min(attempt, len(BACKOFF_S) - 1)])
    return dict(rows={}, calls=calls, failed=failed, answered=[])


def fetch_pr_texts(slug: str, numbers, runner=run_gh_graphql, workers: int = WORKERS,
                   sleep=time.sleep) -> tuple[dict[int, dict], dict]:
    """All requested PRs in batches of BATCH, `workers` batches at a time. Returns rows and fetch stats
    (`answered` = the numbers GitHub answered, so a missing row there is truly missing)."""
    wanted = sorted({int(n) for n in numbers if n})
    batches = [wanted[i:i + BATCH] for i in range(0, len(wanted), BATCH)]
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = list(pool.map(lambda chunk: fetch_batch(slug, chunk, runner, sleep), batches))
    rows = {n: r for res in results for n, r in res["rows"].items()}
    stats = dict(requested=len(wanted), returned=len(rows), calls=sum(r["calls"] for r in results),
                 failed_calls=sum(r["failed"] for r in results), seconds=round(time.time() - t0, 1), batch=BATCH,
                 answered=sorted(n for r in results for n in r["answered"]))
    return rows, stats


# ---------------------------------------------------------------- frozen cache

class PrTextCache:
    """`pr_texts.json` in the output folder: number -> row, or None when GitHub returned nothing for it."""

    def __init__(self, path: Path, slug: str | None, runner=run_gh_graphql, sleep=time.sleep, expected_slug: str | None = None):
        self.path, self.slug, self.runner, self.sleep = path, slug, runner, sleep
        self.stats: dict = dict(requested=0, returned=0, calls=0, failed_calls=0, seconds=0.0, cached=0)
        self.rows: dict[str, dict | None] = self.read_rows_of_this_repo(slug or expected_slug)

    def read_rows_of_this_repo(self, slug: str | None) -> dict[str, dict | None]:
        """The frozen rows, or none when the file was written for another repo (stats["slug_mismatch"])."""
        frozen = json.loads(self.path.read_text()) if self.path.exists() else {}
        stored = frozen.get("slug")
        if stored and slug and stored.lower() != slug.lower():
            self.stats["slug_mismatch"] = stored
            return {}
        return frozen.get("prs", {})

    def texts(self, numbers) -> dict[int, dict]:
        """Rows for the asked PRs: cached ones, then (with gh) a fetch of the missing ones, frozen afterwards."""
        wanted = sorted({int(n) for n in numbers if n})
        missing = [n for n in wanted if str(n) not in self.rows]
        self.stats["cached"] = len(wanted) - len(missing)
        if missing and self.slug:
            fetched, stats = fetch_pr_texts(self.slug, missing, self.runner, sleep=self.sleep)
            answered = stats.pop("answered")
            self.stats.update(stats, cached=len(wanted) - len(missing))
            if answered:
                self.freeze(answered, fetched)
        return {n: self.rows[str(n)] for n in wanted if self.rows.get(str(n))}

    def freeze(self, answered: list[int], fetched: dict[int, dict]) -> None:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for n in answered:
            row = fetched.get(n)
            self.rows[str(n)] = dict(row, fetched_at=now) if row else None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(dict(version=1, slug=self.slug, prs=self.rows), indent=1, sort_keys=True))

    def status(self, n_wanted: int, n_have: int) -> str:
        if self.stats.get("slug_mismatch") and not n_have:
            return f"PR text unavailable (the frozen cache is for {self.stats['slug_mismatch']}, not this repo; ignored)"
        if n_wanted and not n_have:
            return "PR text unavailable (no gh / --no-gh and no cache)"
        if self.stats.get("calls"):
            return f"PR text: {self.stats['returned']} fetched in {self.stats['calls']} GraphQL calls ({self.stats['seconds']} s), {self.stats['cached']} cached"
        return f"PR text: {n_have} of {n_wanted} from the frozen cache"


def prs_merged_after(rows: dict[int, dict], b_date: str | None) -> list[int]:
    """PRs whose GitHub merge date is after B's commit date: their text cannot describe a change between A and B."""
    day = (b_date or "")[:10]
    return sorted(n for n, r in rows.items() if day and r and (r.get("merged") or "") > day)
