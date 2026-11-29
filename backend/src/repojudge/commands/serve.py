"""`repojudge serve <repo> --out DIR`: Analyze live. A local server (127.0.0.1 only) behind the report in DIR: the
page posts a PR number or a commit sha, the server runs the PR X-ray static analysis on that one change
(judge/pr_xray.py analyze_one_change: Eclipse JDT call graph + PMD + Semgrep team rules) and the page polls progress.

Routes: GET / and static files of DIR, GET /api/health, POST /api/analyze {query}, GET /api/jobs/<id>.
One job at a time; a second request while one runs is refused. Results are cached in memory and in DIR/tool_cache
per (commit sha, B sha, tool versions): a repeat click answers at once. Input is validated with strict regexes and
only ever reaches git as one argument of an argument list (no shell).
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import subprocess
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from repojudge.integrations.callgraph import CallGraph, build_call_graph
from repojudge.integrations.external_tools import ToolCache, read_tool_version
from repojudge.integrations.sarif_tools import read_installed_versions
from repojudge.judge.pr_xray import (VERSION, BlastRadius, ModuleContext, XrayTargetError, analyze_one_change,
                                     count_changed_files_by_extension, read_commit_meta)
from repojudge.judge.snapshots import load_snapshot, resolve_rev
from repojudge.report.judge_view import slim_pr_xray_item

PR_RE = re.compile(r"^#?\s*(\d{1,6})$")
SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
MAX_BODY = 4096
STAGES = [("resolve", "Resolve"), ("diff", "Diff"), ("parse_before", "Parse before"), ("parse_after", "Parse after"),
          ("calls", "Calls & cycles"), ("endpoints", "Endpoints"), ("pmd", "PMD"), ("semgrep", "Semgrep")]
MERGED_INTO = {"cycles": "calls"}           # progress keys shown inside another step
PARALLEL = {"parse_before": "parse_after"}  # both sides parse at once
HINT = "Type a PR number (#14360) or a commit sha (7 to 40 hex characters)."


# ---------------------------------------------------------------- entry point

def run_serve_command(a) -> None:
    app = load_live_app_and_log(a.repo, a.out, a.b)
    jobs = LiveJobs(app.analyze)
    app.warm = [jobs.submit_or_queue_warm(q) for q in parse_warm_list(a.warm)]
    jobs.start_worker()
    server = build_http_server(app, jobs, a.port)
    log(f"Analyze live: http://127.0.0.1:{a.port}/  (Ctrl+C stops)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def parse_warm_list(text: str | None) -> list[str]:
    return [q.strip() for q in (text or "").split(",") if q.strip()]


def log(msg: str) -> None:
    print(f"[serve {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- input: PR number or commit sha (pure + git)

def parse_query(query) -> tuple[str, str]:
    """('pr', '14360') or ('commit', 'abc1234'); XrayTargetError(bad_input) for anything else."""
    q = query.strip() if isinstance(query, str) else ""
    if 0 < len(q) <= 64:
        if m := PR_RE.match(q):
            return "pr", str(int(m.group(1)))
        if SHA_RE.match(q):
            return "commit", q.lower()
    raise XrayTargetError("bad_input", "That is not a PR number or a commit sha.", HINT)


def resolve_target_to_commit(repo: str, b_sha: str, kind: str, value: str) -> str:
    """Full sha of the PR's squash commit on B's first-parent history, or of the commit; XrayTargetError(not_found)."""
    if kind == "pr":
        out = git_out(repo, "log", "--first-parent", "--format=%H%x1f%s", f"--grep=(#{value})$", b_sha)
        for line in out.splitlines():
            sha, _, subject = line.partition("\x1f")
            if subject.rstrip().endswith(f"(#{value})"):
                return sha
        raise XrayTargetError("not_found", f"PR #{value} not found in this repo's history.",
                              "Only merged PRs on the main line up to B are known; try one of the examples.")
    sha = git_out(repo, "rev-parse", "--verify", "--quiet", f"{value}^{{commit}}").strip()
    if not sha:
        raise XrayTargetError("not_found", f"Commit {value} not found in this repository.", HINT)
    return sha


def git_out(repo: str, *args: str) -> str:
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, encoding="utf-8", errors="replace")
    return r.stdout if r.returncode == 0 else ""


# ---------------------------------------------------------------- the loaded repo at B

class LiveApp:
    """Snapshot + full call graph at B (loaded once), shared module context and blast radius, result cache."""

    def __init__(self, repo: str, out: Path, sb, graph_b: CallGraph, cache: ToolCache, versions: dict[str, str]):
        self.repo, self.out, self.sb, self.graph_b, self.cache = repo, out, sb, graph_b, cache
        self.ctx, self.blast = ModuleContext(repo, sb, cache), BlastRadius(graph_b, sb)
        self.versions = dict(versions, callgraph=read_tool_version("callgraph"), xray=VERSION)
        self.results: dict[str, dict] = {}
        self.warm: list = []

    def health(self) -> dict:
        return dict(ok=self.graph_b.is_ran(), repo=Path(self.repo).name, b_sha=self.sb.sha, b_date=self.sb.date,
                    graph=dict(methods=len(self.graph_b.methods), edges=len(self.graph_b.edges), status=self.graph_b.status),
                    tools=self.versions, warm=[dict(query=j.query, state=j.state, job=j.id) for j in self.warm])

    def analyze(self, job: "Job") -> dict:
        kind, value = parse_query(job.query)
        sha = resolve_target_to_commit(self.repo, self.sb.sha, kind, value)
        job.report("resolve", dict(text=f"{'PR #' + value if kind == 'pr' else 'commit'} = {sha[:10]}"))
        key = self.result_key(sha)
        hit = self.results.get(key) or self.load_cached_result(key)
        if hit:
            job.mark_all_stages_cached()
            return dict(hit, from_cache=True)
        t0 = time.time()
        item = analyze_one_change(self.repo, self.sb, self.graph_b, sha, self.cache, job.report,
                                  meta=read_commit_meta(self.repo, sha), ctx=self.ctx, blast=self.blast)
        result = self.build_change_result_or_raise(item, sha, round(time.time() - t0, 1))
        self.save_result(key, result)
        return dict(result, from_cache=False)

    def build_change_result_or_raise(self, item: dict, sha: str, seconds: float) -> dict:
        name = f"PR #{item['pr']}" if item.get("pr") else f"Commit {sha[:10]}"
        if item["status"] == "no Java change":
            exts = count_changed_files_by_extension(self.repo, item["parent"], sha)
            what = ", ".join(f"{n} {e}" for e, n in list(exts.items())[:4]) or "no files"
            raise XrayTargetError("no_java_change", f"{name} changed no Java file, so there is no call graph to compare.",
                                  f"It changed {sum(exts.values())} files ({what}). Try a PR that touches the server.")
        if item["status"] != "ran" and not item["status"].startswith("no changed Java file exists at B"):
            raise XrayTargetError("parse_failed", f"{name} could not be parsed: {item['status']}.")
        return dict(kind="change", sha=sha, parent=item.get("parent"), pr=item.get("pr"), subject=item.get("subject"),
                    date=item.get("date"), seconds=seconds, item=slim_pr_xray_item(item), b_sha=self.sb.sha)

    def result_key(self, sha: str) -> str:
        return hashlib.sha1(json.dumps([sha, self.sb.sha, self.versions], sort_keys=True).encode()).hexdigest()[:16]

    def load_cached_result(self, key: str) -> dict | None:
        p = self.out / "tool_cache" / f"live-xray-{key}.json"
        if not p.exists():
            return None
        self.results[key] = json.loads(p.read_text())
        return self.results[key]

    def save_result(self, key: str, result: dict) -> None:
        self.results[key] = result
        (self.out / "tool_cache").mkdir(parents=True, exist_ok=True)
        (self.out / "tool_cache" / f"live-xray-{key}.json").write_text(json.dumps(result, sort_keys=True))


def load_live_app_and_log(repo: str, out: str, b_spec: str) -> LiveApp:
    outp = Path(out).resolve()
    b = read_b_sha_from_judge_json(outp) or resolve_rev(repo, b_spec)
    t0 = time.time()
    sb = load_snapshot(repo, b)
    log(f"snapshot at B {sb.sha[:10]}: {len(sb.files)} files in {time.time() - t0:.1f} s")
    cache = ToolCache(outp / "tool_cache")
    t0 = time.time()
    graph_b = build_call_graph(repo, sb.sha, cache, sb.declared)
    log(f"call graph at B: {graph_b.status}, {len(graph_b.methods)} methods, {len(graph_b.edges)} edges in {time.time() - t0:.1f} s")
    return LiveApp(repo, outp, sb, graph_b, cache, read_installed_versions())


def read_b_sha_from_judge_json(outp: Path) -> str | None:
    p = outp / "judge.json"
    try:
        return json.loads(p.read_text())["b"]["sha"] if p.exists() else None
    except (ValueError, KeyError, TypeError):
        return None


# ---------------------------------------------------------------- jobs: one at a time

class Job:
    def __init__(self, query: str):
        self.id, self.query, self.state = secrets.token_hex(6), query, "queued"
        self.stages = [dict(key=k, label=lbl, state="pending", ms=None, text="") for k, lbl in STAGES]
        self.result = self.error = None
        self.created, self.started, self.finished = time.time(), None, None
        self.last_event = None
        self.lock = threading.Lock()

    def start(self) -> None:
        with self.lock:
            self.state, self.started = "running", time.time()
            self.last_event = self.started
            self.mark_next_stages_running()

    def report(self, key: str, detail: dict | None = None) -> None:
        """progress callback: stage `key` is done (ms from detail or since the last event)."""
        detail, now = detail or {}, time.time()
        with self.lock:
            target = MERGED_INTO.get(key, key)
            stage = next((s for s in self.stages if s["key"] == target), None)
            if stage is None:
                return
            if target != key:
                stage["text"] = (stage["text"] + " · " if stage["text"] else "") + detail.get("text", "")
                return
            stage["state"], stage["text"] = "done", detail.get("text", "")
            stage["ms"] = detail.get("ms", int((now - self.last_event) * 1000))
            self.last_event = now
            self.mark_next_stages_running()

    def mark_next_stages_running(self) -> None:
        nxt = next((s for s in self.stages if s["state"] in ("pending", "running")), None)
        if nxt:
            nxt["state"] = "running"
            other = next((s for s in self.stages if s["key"] == PARALLEL.get(nxt["key"])), None)
            if other and other["state"] == "pending":
                other["state"] = "running"

    def mark_all_stages_cached(self) -> None:
        with self.lock:
            for s in self.stages:
                if s["state"] != "done":
                    s["state"], s["ms"], s["text"] = "done", 0, "cached"

    def finish(self, result: dict | None, error: dict | None) -> None:
        with self.lock:
            self.result, self.error, self.finished = result, error, time.time()
            self.state = "error" if error else "done"
            for s in self.stages:
                if s["state"] != "done":
                    s["state"] = "skipped" if not error else ("failed" if s["state"] == "running" else "skipped")

    def as_dict(self) -> dict:
        with self.lock:
            end = self.finished or time.time()
            return dict(id=self.id, query=self.query, state=self.state, stages=[dict(s) for s in self.stages],
                        result=self.result, error=self.error,
                        elapsed=round(end - (self.started or self.created), 2))


class LiveJobs:
    """One worker thread, one job at a time. submit() refuses while a job is queued or running (busy), except the
    same query, which returns the job already under way. Warm queries queue up behind each other at start."""

    def __init__(self, analyze):
        self.analyze, self.jobs, self.pending = analyze, {}, []
        self.lock, self.wake = threading.Lock(), threading.Event()

    def submit(self, query: str) -> "Job":
        parse_query(query)                                       # bad input fails before a job exists
        with self.lock:
            busy = [j for j in self.jobs.values() if j.state in ("queued", "running")]
            same = next((j for j in busy if j.query.strip() == query.strip()), None)
            if same:
                return same
            if busy:
                raise XrayTargetError("busy", "Another analysis is running.", "Wait a few seconds and click Analyze again.")
            return self.enqueue(query)

    def submit_or_queue_warm(self, query: str) -> "Job":
        with self.lock:
            return self.enqueue(query)

    def enqueue(self, query: str) -> "Job":
        job = Job(query)
        self.jobs[job.id] = job
        self.pending.append(job)
        self.drop_old_jobs()
        self.wake.set()
        return job

    def drop_old_jobs(self) -> None:
        done = [j for j in self.jobs.values() if j.state in ("done", "error")]
        for j in sorted(done, key=lambda j: j.created)[:-50]:
            self.jobs.pop(j.id, None)

    def get(self, job_id: str) -> "Job | None":
        return self.jobs.get(job_id)

    def start_worker(self) -> None:
        threading.Thread(target=self.run_forever, name="analyze-live", daemon=True).start()

    def run_forever(self) -> None:
        while True:
            if not self.run_next_job():
                self.wake.wait(1.0)
                self.wake.clear()

    def run_next_job(self) -> bool:
        with self.lock:
            job = self.pending.pop(0) if self.pending else None
        if job is None:
            return False
        job.start()
        try:
            job.finish(self.analyze(job), None)
            log(f"job {job.id} {job.query!r}: done in {job.as_dict()['elapsed']} s")
        except XrayTargetError as e:
            job.finish(None, e.as_dict())
            log(f"job {job.id} {job.query!r}: {e.code}: {e.message}")
        except Exception:                                        # never a stack trace to the page
            log(f"job {job.id} {job.query!r} failed:\n{traceback.format_exc()}")
            job.finish(None, dict(code="internal", message="The analysis failed on the server.",
                                  hint="The server log has the details; try another PR.", choices=[]))
        return True


# ---------------------------------------------------------------- HTTP

def build_http_server(app: LiveApp, jobs: LiveJobs, port: int) -> ThreadingHTTPServer:
    handler = type("LiveHandler", (LiveHandler,), dict(app=app, jobs=jobs, port=port))
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


class LiveHandler(BaseHTTPRequestHandler):
    app: LiveApp
    jobs: LiveJobs
    port: int
    server_version = "repojudge-live"

    def log_message(self, fmt: str, *args) -> None:
        if not self.path.startswith("/api/jobs/"):
            log(f"{self.command} {self.path.split('?')[0]} {args[1] if len(args) > 1 else ''}")

    def is_local_host(self) -> bool:
        """DNS-rebinding guard: only 127.0.0.1 / localhost on our port."""
        host = self.headers.get("Host", "")
        return host in (f"127.0.0.1:{self.port}", f"localhost:{self.port}")

    def do_GET(self) -> None:
        if not self.is_local_host():
            return self.send_json(403, dict(error=dict(code="forbidden", message="Local requests only.")))
        path = urlsplit(self.path).path
        if path == "/api/health":
            return self.send_json(200, self.app.health())
        if m := re.fullmatch(r"/api/jobs/([0-9a-f]{12})", path):
            job = self.jobs.get(m.group(1))
            return self.send_json(200, job.as_dict()) if job else self.send_json(404, dict(error=dict(code="not_found", message="No such job.")))
        return self.send_static_file(path)

    def do_POST(self) -> None:
        if not self.is_local_host() or urlsplit(self.path).path != "/api/analyze":
            return self.send_json(404, dict(error=dict(code="not_found", message="Unknown route.")))
        try:
            query = self.read_query_from_json_body()
            job = self.jobs.submit(query)
        except XrayTargetError as e:
            return self.send_json(409 if e.code == "busy" else 400, dict(error=e.as_dict()))
        return self.send_json(202, dict(job=job.id))

    def read_query_from_json_body(self) -> str:
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= MAX_BODY or "application/json" not in self.headers.get("Content-Type", ""):
            raise XrayTargetError("bad_input", "Send a small JSON body {\"query\": ...}.", HINT)
        try:
            body = json.loads(self.rfile.read(n))
        except ValueError:
            raise XrayTargetError("bad_input", "The request body is not JSON.", HINT) from None
        return body.get("query") if isinstance(body, dict) else None

    def send_json(self, code: int, data: dict) -> None:
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def send_static_file(self, path: str) -> None:
        f = resolve_static_path(self.app.out, path)
        if f is None:
            return self.send_json(404, dict(error=dict(code="not_found", message="Not found.")))
        raw = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(f.suffix, "application/octet-stream"))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".json": "application/json",
                 ".md": "text/markdown; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2"}


def resolve_static_path(out: Path, path: str) -> Path | None:
    """A file inside `out` (index.html for /), never outside it, never a hidden file, never the tool cache."""
    rel = path.lstrip("/") or "index.html"
    if any(part.startswith(".") or part == "tool_cache" for part in Path(rel).parts):
        return None
    f = (out / rel).resolve()
    return f if f.is_file() and f.is_relative_to(out.resolve()) and f.suffix in CONTENT_TYPES else None
