"""Background jobs of `repojudge hub` (docs/HUB.md): one worker thread runs a FIFO queue of jobs; a job clones or
fetches a repo (git objects only, nothing of the clone is ever run), resolves A and B to shas and runs
`python -m repojudge analyze` then `judge` on it, with stdout + stderr in <workdir>/logs/<job_id>.log."""
from __future__ import annotations

import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import repojudge
from repojudge.core import repo_url
from repojudge.core.registry import Registry

TAIL_LINES = 30
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REV_RE = re.compile(r"^[A-Za-z0-9._/~^@{}:-]{1,200}$")
PCT_RE = re.compile(r"(?:Receiving|Resolving) objects:\s+(\d{1,3})%")
DECISIVE_RE = re.compile(r"Error|fatal:|Permission denied|error:")
REDACTIONS = (
    (re.compile(r"(\b\w*(?:_KEY|_TOKEN|_SECRET)\b[\"']?\s*[=:]\s*[\"']?)[^\s\"',]+", re.I), r"\1***"),
    (re.compile(r"(Authorization:\s*).*", re.I), r"\1***"),
    (re.compile(r"(\b[a-z][a-z0-9+.-]*://)[^/\s@]+@", re.I), r"\1***@"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"), "sk-***"),
    (re.compile(r"\b(ghp|gho|ghu|ghs|ghr|github_pat|glpat)[-_][A-Za-z0-9_-]{8,}"), r"\1_***"),
    (re.compile(r"\bAIza[A-Za-z0-9_-]{20,}"), "AIza***"),
    (re.compile(r"(\bBearer\s+)\S+", re.I), r"\1***"),
    (re.compile(r"\b[\w.-]+:[^\s/@]+@(?=[\w.-]+[/:])"), "***@"),
)
ACTIVE = ("queued", "running")
PUBLIC = ("id", "repo_id", "stage", "state", "queued_at", "started", "finished", "elapsed", "estimate",
          "clone_pct", "position", "error", "log_tail", "steps")
# (key, label, core): a failed core step fails the job; any other step is recorded as a warning and the job goes on,
# so the report still gets everything that did run. The How it works tab stays illustrative (its own mock replay),
# so robust / selftest / fix-audit, which only feed that tab, are not run.
STEPS = (("clone", "Clone or fetch", True), ("analyze", "Analyze", True), ("drift", "Before/after snapshots", False),
         ("judge", "Judge", True), ("drift_judge", "Before/after verdict", False), ("render", "Build report", True))
DRIFT_FROM = "2023-03-01"  # analysis/drift.py DEFAULT_FROM
# The re-render runs via -c, not `-m repojudge.commands.hub_rerender`: on Windows the parser's worker processes re-run a
# main *file*, which puts commands/ first on sys.path, and commands/bisect.py then shadows the stdlib bisect module.
RERENDER = "import sys; from repojudge.commands.hub_rerender import main; main(sys.argv[1:])"


def plan_steps() -> list[dict]:
    """The steps of one job, all pending."""
    return [{"key": k, "label": lbl, "state": "pending", "seconds": None, "error": None} for k, lbl, _ in STEPS]


class JobFailed(Exception):
    """A job stage failed; the message is the short user-facing error."""


class JobCancelled(Exception):
    """The job was cancelled while it ran."""


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def repo_root() -> Path:
    """The repojudge checkout (the folder with pyproject.toml above the package), so subprocesses read .env and
    repojudge.toml as on the CLI; falls back to the current directory for an installed package."""
    for p in Path(repojudge.__file__).resolve().parents:
        if (p / "pyproject.toml").is_file():
            return p
    return Path.cwd()


def job_env() -> dict:
    """Server env + PYTHONUTF8=1 + git that never prompts (a missing key fails fast instead of hanging)."""
    env = dict(os.environ, PYTHONUTF8="1", GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1",
               GCM_INTERACTIVE="never", GIT_ASKPASS="", SSH_ASKPASS="", SSH_ASKPASS_REQUIRE="never")
    if "GIT_SSH_COMMAND" not in env and not user_ssh_command():  # keep the user's core.sshCommand (agent setup)
        env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes"
    return env


_SSH_CMD: list[str] = []


def user_ssh_command() -> str:
    """The user's global `git config core.sshCommand` (read once), '' if unset."""
    if not _SSH_CMD:
        r = subprocess.run(["git", "config", "--global", "--get", "core.sshCommand"], capture_output=True, text=True)
        _SSH_CMD.append(r.stdout.strip())
    return _SSH_CMD[0]


def rm_tree(p: Path) -> None:
    """Delete a folder, also git's read-only object files on Windows; JobFailed if something stays."""
    def make_writable(func, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)
    if p.exists():
        shutil.rmtree(p, onexc=make_writable)
    if p.exists():
        raise JobFailed(f"cannot delete {p}; delete it by hand")


def validate_rev(rev: str | None, label: str) -> str:
    """'' or a plain revision / YYYY-MM-DD; raises ValueError for anything that could read as a git option."""
    rev = (rev or "").strip()
    if rev and (rev.startswith("-") or not REV_RE.match(rev)):
        raise ValueError(f"{label}: not a valid revision or YYYY-MM-DD date")
    if DATE_RE.match(rev):
        try:
            date.fromisoformat(rev)
        except ValueError as e:
            raise ValueError(f"{label}: {rev} is not a real date") from e
    return rev


def redact(line: str) -> str:
    for pattern, repl in REDACTIONS:
        line = pattern.sub(repl, line)
    return line


def read_tail(path: Path, n: int = TAIL_LINES, start: int = 0) -> list[str]:
    """The last n non-empty lines of a log after byte offset start (\\r progress updates count as lines), redacted."""
    try:
        with open(path, "rb") as f:
            f.seek(max(start, f.seek(0, 2) - 65536))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return []
    lines = [s.rstrip() for s in re.split(r"[\r\n]+", text) if s.strip()]
    return [redact(s) for s in lines[-n:]]


def decisive_error(path: Path, fallback: str, start: int = 0) -> str:
    """The shortest decisive line of a failed step (log after byte offset start): the last line naming an error,
    else the last line."""
    lines = read_tail(path, 200, start)
    hits = [s for s in lines if DECISIVE_RE.search(s)]
    line = (hits or lines or [fallback])[-1].strip()
    return line[:300]


def year_ago() -> str:
    t = date.today()
    return (t.replace(year=t.year - 1) if (t.month, t.day) != (2, 29) else t.replace(year=t.year - 1, day=28)).isoformat()


def git(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, env=job_env(), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def resolve_rev(clone: Path, rev: str, label: str) -> str:
    """sha of a YYYY-MM-DD (last commit before the end of that day) or of any rev, in the clone."""
    if DATE_RE.match(rev):
        sha = git("-C", str(clone), "rev-list", "-1", f"--before={rev}T23:59:59", "HEAD").stdout.strip()
        if not sha:
            raise JobFailed(f"{label} ({rev}) is before the first commit")
        return sha
    r = git("-C", str(clone), "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
    if r.returncode or not r.stdout.strip():
        raise JobFailed(f"{label} ({rev}) is not a commit in this repository")
    return r.stdout.strip()


def root_commit(clone: Path, rev: str) -> str:
    """The oldest root commit reachable from rev."""
    return git("-C", str(clone), "rev-list", "--max-parents=0", rev).stdout.split()[-1]


def drift_from(clone: Path, b_sha: str) -> str | None:
    """First drift snapshot: 2023-03-01, or the day after the first commit of a younger repo; None when that is not
    before B's commit day (too little history for a before/after)."""
    first = git("-C", str(clone), "log", "-1", "--format=%cs", root_commit(clone, b_sha)).stdout.strip()
    b_day = git("-C", str(clone), "log", "-1", "--format=%cs", b_sha).stdout.strip()
    if not first or not b_day:
        return None
    frm = max(DRIFT_FROM, (date.fromisoformat(first) + timedelta(days=1)).isoformat())
    return frm if frm < b_day else None


def kill_tree(proc: subprocess.Popen) -> None:
    """Kill a process and all its children (Windows: taskkill /T /F; elsewhere: its own process group)."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            proc.kill()


class JobQueue:
    """Single-worker FIFO of analyze + judge jobs; job state lives in memory, repo status in the registry."""

    def __init__(self, workdir: Path, registry: Registry, run_cmd=None, allow_local: bool = False):
        self.workdir, self.registry, self.allow_local = Path(workdir), registry, allow_local
        self.run_cmd = run_cmd or self.popen_run
        self.jobs: dict[str, dict] = {}
        self.latest: dict[str, str] = {}
        self.pending: deque[str] = deque()
        self.cond = threading.Condition()
        self.proc: subprocess.Popen | None = None
        self.current: str | None = None
        self.stopping = False
        self.counter = 0
        self.thread: threading.Thread | None = None

    # -- public API ---------------------------------------------------------------------------------------------

    def start(self) -> None:
        self.thread = threading.Thread(target=self.work_forever, name="repojudge-hub-jobs", daemon=True)
        self.thread.start()

    def submit(self, repo_id: str, refresh: bool = False) -> dict:
        entry = self.registry.get(repo_id)
        if entry is None:
            raise KeyError(repo_id)
        with self.cond:
            job = self.new_job(repo_id, refresh, (entry.get("last_run") or {}).get("ok_seconds"), plan_steps())
            self.pending.append(job["id"])
            self.cond.notify()
        self.registry.upsert(repo_id, status="queued", job_id=job["id"])
        return self.get(job["id"])

    def get(self, job_id: str) -> dict | None:
        with self.cond:
            job = self.jobs.get(job_id)
            if job is None:
                return None
            snap = {k: job[k] for k in PUBLIC if k in job}
            snap["steps"] = [dict(s) for s in job["steps"]]
            snap["position"] = self.position(job_id)
            snap["elapsed"] = self.elapsed(job)
        snap["log_tail"] = read_tail(self.log_path(job_id))
        return snap

    def latest_for(self, repo_id: str) -> dict | None:
        """The current or last job of a repo (this server run only)."""
        job_id = self.latest.get(repo_id)
        return self.get(job_id) if job_id else None

    def busy(self, repo_id: str) -> bool:
        with self.cond:
            job = self.jobs.get(self.latest.get(repo_id, ""))
            return bool(job and job["state"] in ACTIVE)

    def cancel(self, job_id: str) -> bool:
        with self.cond:
            job = self.jobs.get(job_id)
            if job is None or job["state"] not in ACTIVE:
                return False
            if job["state"] == "queued":
                self.pending.remove(job_id)
                self.finish(job, "cancelled", None)
                queued_repo = job["repo_id"]
            else:
                job["cancel"], queued_repo = True, None
                proc = self.proc
        if queued_repo:
            self.registry.upsert(queued_repo, status="cancelled")
        elif proc is not None:
            kill_tree(proc)
        return True

    def stop(self) -> None:
        with self.cond:
            self.stopping = True
            current = self.current
            self.cond.notify_all()
        if current:
            self.cancel(current)
        if self.thread:
            self.thread.join(timeout=10)

    # -- bookkeeping (callers hold self.cond) ---------------------------------------------------------------------

    def new_job(self, repo_id: str, refresh: bool, estimate, steps: list[dict] | None = None) -> dict:
        self.counter += 1
        job_id = f"j-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{self.counter}"
        job = {"id": job_id, "repo_id": repo_id, "stage": "queued", "state": "queued", "queued_at": utc_now(),
               "started": None, "finished": None, "estimate": estimate, "clone_pct": 0, "error": None,
               "refresh": refresh, "cancel": False, "t0": None, "t1": None, "steps": steps or plan_steps()}
        self.jobs[job_id], self.latest[repo_id] = job, job_id
        return job

    def position(self, job_id: str) -> int | None:
        if job_id == self.current:
            return 0
        return self.pending.index(job_id) + 1 if job_id in self.pending else None

    @staticmethod
    def elapsed(job: dict) -> float | None:
        if job["t0"] is None:
            return None
        return round((job["t1"] or time.monotonic()) - job["t0"], 1)

    @staticmethod
    def finish(job: dict, state: str, error: str | None) -> None:
        job.update(state=state, stage=state, error=error, finished=utc_now(), t1=time.monotonic())
        for s in job.get("steps", ()):
            if s["state"] in ("pending", "running"):
                s["state"] = "failed" if s["state"] == "running" and state == "failed" else "skipped"

    def log_path(self, job_id: str) -> Path:
        return self.workdir / "logs" / f"{job_id}.log"

    # -- worker -------------------------------------------------------------------------------------------------

    def work_forever(self) -> None:
        while True:
            with self.cond:
                while not self.pending and not self.stopping:
                    self.cond.wait()
                if self.stopping:
                    return
                job = self.jobs[self.pending.popleft()]
                self.current = job["id"]
                job.update(state="running", started=utc_now(), t0=time.monotonic())
            try:
                self.run_job(job)
            finally:
                with self.cond:
                    self.current = None

    def run_job(self, job: dict) -> None:
        """Run one job to its end state and record it in the job and the registry."""
        repo_id = job["repo_id"]
        self.registry.update_run(repo_id, started=job["started"], finished=None, seconds=None, error=None)
        log_file = self.log_path(job["id"])
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, "a", encoding="utf-8", errors="replace", buffering=1) as log:
            try:
                self.run_stages(job, log)
                state, error = "done", None
            except JobCancelled:
                state, error = "cancelled", None
            except JobFailed as e:
                state, error = "failed", str(e)
            except Exception as e:  # noqa: BLE001 - a worker bug must not kill the queue
                state, error = "failed", redact(f"{type(e).__name__}: {e}")
                log.write(f"internal error: {error}\n")
        self.record_end(job, state, error)

    def record_end(self, job: dict, state: str, error: str | None) -> None:
        with self.cond:
            self.finish(job, state, error)
            seconds = self.elapsed(job)
        out = self.workdir / "out" / job["repo_id"]
        run = {"finished": job["finished"], "seconds": seconds, "error": error}
        if state == "done":
            run["ok_seconds"] = seconds
        self.registry.update_run(job["repo_id"], **run)
        self.registry.upsert(job["repo_id"], status=state, has_report=(out / "index.html").is_file())

    def run_stages(self, job: dict, log) -> None:
        """clone/fetch -> analyze -> drift -> judge -> drift-judge -> re-render: the commands behind the report's
        tabs (Before/after needs drift.json + the drift verdict; the re-render puts the verdict into index.html)."""
        entry = self.registry.get(job["repo_id"]) or {}
        clone = self.workdir / "repos" / job["repo_id"]
        out = self.workdir / "out" / job["repo_id"]
        self.step(job, "clone", log, lambda: self.clone_or_fetch(job, entry.get("url", ""), clone, log))
        a_sha, b_sha = self.resolve_a_b(clone, entry)
        self.registry.update_run(job["repo_id"], a_sha=a_sha, b_sha=b_sha)
        out.mkdir(parents=True, exist_ok=True)
        c, o, rj = str(clone), str(out), [sys.executable, "-m", "repojudge"]
        frm = drift_from(clone, b_sha)
        commands = {
            "analyze": rj + ["analyze", c, "--rev", b_sha, "--out", o],
            "drift": rj + ["drift", c, "--from", frm, "--to", b_sha, "--out", o] if frm else None,
            "judge": rj + ["judge", c, "--a", a_sha, "--b", b_sha, "--out", o],
            "drift_judge": rj + ["drift-judge", c, "--out", o],
            "render": [sys.executable, "-c", RERENDER, o, c],
        }
        for s in job["steps"][1:]:
            argv = commands[s["key"]]
            if argv is None:
                self.skip_step(job, s["key"], "history too short for snapshots")
                continue
            self.step(job, s["key"], log, lambda argv=argv, s=s: self.run_step(job, argv, log, s["label"]))

    def resolve_a_b(self, clone: Path, entry: dict) -> tuple[str, str]:
        """A and B as shas; an empty A is 12 months before today, or the first commit of a younger repo."""
        a = validate_rev(entry.get("a"), "A")
        try:
            a_sha = resolve_rev(clone, a or year_ago(), "A")
        except JobFailed:
            if a:
                raise
            a_sha = root_commit(clone, "HEAD")
        return a_sha, resolve_rev(clone, validate_rev(entry.get("b"), "B") or "HEAD", "B")

    def step(self, job: dict, key: str, log, run) -> None:
        """Run one step: core steps raise on failure, the others become a warning in the step and the log."""
        s = next(x for x in job["steps"] if x["key"] == key)
        core = next(c for k, _, c in STEPS if k == key)
        self.set_stage(job, key)
        with self.cond:
            s["state"] = "running"
        t0 = time.monotonic()
        try:
            run()
            state, error = "done", None
        except JobFailed as e:
            if core:
                with self.cond:
                    s.update(state="failed", error=str(e), seconds=round(time.monotonic() - t0, 1))
                raise
            state, error = "failed", str(e)
            log.write(f"warning: step {s['label']} failed, the report is built without it: {e}\n")
        with self.cond:
            s.update(state=state, error=error, seconds=round(time.monotonic() - t0, 1))

    def skip_step(self, job: dict, key: str, why: str) -> None:
        with self.cond:
            s = next(x for x in job["steps"] if x["key"] == key)
            s.update(state="skipped", error=why)

    def set_stage(self, job: dict, stage: str) -> None:
        with self.cond:
            if job["cancel"]:
                raise JobCancelled()
            job["stage"] = stage
        self.registry.upsert(job["repo_id"], status="running")

    def check_cancel(self, job: dict) -> None:
        with self.cond:
            if job["cancel"]:
                raise JobCancelled()

    # -- steps --------------------------------------------------------------------------------------------------

    def clone_or_fetch(self, job: dict, url: str, clone: Path, log) -> None:
        """git clone --no-checkout (into <id>.tmp, renamed when complete) or fetch an existing clone."""
        try:
            url = repo_url.validate(url, allow_local=self.allow_local)
        except repo_url.RepoUrlError as e:
            raise JobFailed(str(e)) from e
        if (clone / ".git" / "HEAD").is_file():  # local branches too, so HEAD / branch names / dates see new commits
            self.run_git(job, ["git", "-C", str(clone), "fetch", "--prune", "--progress", "--update-head-ok", "origin",
                               "+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*"], log, "git fetch")
        else:
            tmp = clone.with_name(clone.name + ".tmp")
            rm_tree(tmp)
            rm_tree(clone)
            tmp.parent.mkdir(parents=True, exist_ok=True)
            self.run_git(job, ["git", "clone", "--no-checkout", "--progress", "--", url, str(tmp)], log, "git clone")
            os.replace(tmp, clone)
        with self.cond:
            job["clone_pct"] = 100

    def run_git(self, job: dict, argv: list[str], log, label: str) -> None:
        """Run git with stderr parsed for progress percentages (clone_pct); progress updates are not logged."""
        log.write(redact(f"$ {' '.join(argv)}") + "\n")
        log.flush()
        start = log.tell()
        proc = self.spawn(argv, log, subprocess.PIPE, None)
        try:
            self.pump_progress(job, proc, log)
            rc = proc.wait()
        finally:
            self.forget(proc)
        self.check_cancel(job)
        if rc:
            raise JobFailed(decisive_error(self.log_path(job["id"]), f"{label} failed (exit {rc})", start))

    def pump_progress(self, job: dict, proc: subprocess.Popen, log) -> None:
        buf = ""
        while chunk := proc.stderr.read1(4096):
            *parts, buf = re.split(r"(\r|\n)", buf + chunk.decode("utf-8", "replace"))
            self.consume_progress(job, parts, log)
        if buf.strip():
            log.write(buf + "\n")

    def consume_progress(self, job: dict, parts: list[str], log) -> None:
        """parts = [text, sep, text, sep, ...]: '\\r'-ended updates only move clone_pct, '\\n'-ended lines are logged."""
        for text, sep in zip(parts[::2], parts[1::2]):
            if m := PCT_RE.search(text):
                with self.cond:
                    job["clone_pct"] = min(100, int(m.group(1)))
            if sep == "\n" and text.strip():
                log.write(text + "\n")

    def run_step(self, job: dict, argv: list[str], log, label: str) -> None:
        log.write(f"$ repojudge {' '.join(argv[3:])}\n")
        log.flush()
        start = log.tell()
        rc = self.run_cmd(argv, log, job_env(), repo_root())
        log.flush()
        self.check_cancel(job)
        if rc:
            raise JobFailed(decisive_error(self.log_path(job["id"]), f"{label} failed (exit {rc})", start))

    def popen_run(self, argv: list[str], log, env: dict, cwd: Path) -> int:
        """Default run_cmd: one process, stdout + stderr into the log; kept in self.proc so cancel can kill it."""
        proc = self.spawn(argv, log, subprocess.STDOUT, cwd, env)
        try:
            return proc.wait()
        finally:
            self.forget(proc)

    def spawn(self, argv: list[str], log, stderr, cwd: Path | None, env: dict | None = None) -> subprocess.Popen:
        extra = {} if os.name == "nt" else {"start_new_session": True}
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=stderr, cwd=cwd,
                                env=env or job_env(), **extra)
        with self.cond:
            self.proc = proc
            cancelled = self.current is not None and self.jobs[self.current]["cancel"]
        if cancelled:
            kill_tree(proc)
        return proc

    def forget(self, proc: subprocess.Popen) -> None:
        with self.cond:
            if self.proc is proc:
                self.proc = None
