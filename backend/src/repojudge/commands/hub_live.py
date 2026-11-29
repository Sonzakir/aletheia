"""Analyze live (commands/serve.py, PR / commit X-ray on demand) for every repo of `repojudge hub`: one LiveApp +
LiveJobs per repo, loaded in the background on first use (snapshot B + Java call graph take a while), mounted under
/r/<id>/api/{health,analyze,jobs/<job>}. The report's xray_live.js reaches them through window.RJ_API_BASE."""
from __future__ import annotations

import re
import sys
import threading
from pathlib import Path

from repojudge.commands import serve as live
from repojudge.judge.pr_xray import XrayTargetError

JOB_RE = re.compile(r"^[0-9a-f]{12}$")


class LiveSlot:
    """One repo's live X-ray: state 'loading' | 'ready' | 'failed' (+ reason)."""

    def __init__(self, clone: Path, out: Path):
        self.clone, self.out = clone, out
        self.state, self.reason, self.app, self.jobs, self.mtime = "loading", None, None, None, None
        threading.Thread(target=self.load, name=f"live-{out.name}", daemon=True).start()

    def load(self) -> None:
        try:
            app = live.load_live_app_and_log(str(self.clone), str(self.out), "HEAD")
            jobs = live.LiveJobs(app.analyze)
            jobs.start_worker()
            self.app, self.jobs, self.state = app, jobs, "ready"
        except BaseException as e:  # noqa: BLE001 - SystemExit from git helpers too; the page shows 'not available'
            self.state, self.reason = "failed", f"{type(e).__name__}: {e}"
            sys.stderr.write(f"repojudge hub: analyze live for {self.out.name} failed: {self.reason}\n")

    def health(self) -> dict:
        if self.state != "ready":
            return dict(ok=False, state=self.state, reason=self.reason)
        return dict(self.app.health(), state="ready")


class Live:
    """All slots of one hub; busy(repo_id) says the hub's own job for that repo runs (then no live X-ray)."""

    def __init__(self, workdir: Path, busy):
        self.workdir, self.busy, self.slots, self.lock = Path(workdir), busy, {}, threading.Lock()

    def slot(self, repo_id: str, create: bool = True) -> LiveSlot | None:
        judge = self.workdir / "out" / repo_id / "judge.json"
        try:
            mtime = judge.stat().st_mtime
        except OSError:
            mtime = None
        with self.lock:
            s = self.slots.get(repo_id)
            if s is not None and s.mtime != mtime and s.state != "loading":  # a new hub run: B may have moved
                self.slots.pop(repo_id)
                s = None
            if s is None and create and mtime is not None:
                s = self.slots[repo_id] = LiveSlot(self.workdir / "repos" / repo_id, self.workdir / "out" / repo_id)
                s.mtime = mtime
            return s

    def health(self, repo_id: str) -> dict:
        if self.busy(repo_id):
            return dict(ok=False, state="busy", reason="the hub is analyzing this repo")
        s = self.slot(repo_id)
        return s.health() if s else dict(ok=False, state="no_report", reason="no judge.json yet")

    def analyze(self, repo_id: str, query) -> tuple[int, dict]:
        """(status, body) like commands/serve.py POST /api/analyze."""
        s = self.slot(repo_id, create=False)
        if self.busy(repo_id) or s is None or s.state != "ready":
            return 409, dict(error=dict(code="busy", message="Analyze live is not ready for this repo yet.",
                                        hint="Wait until the hub job is done and reload the report.", choices=[]))
        try:
            job = s.jobs.submit(query if isinstance(query, str) else "")
        except XrayTargetError as e:
            return (409 if e.code == "busy" else 400), dict(error=e.as_dict())
        return 202, dict(job=job.id)

    def job(self, repo_id: str, job_id: str) -> tuple[int, dict]:
        s = self.slot(repo_id, create=False)
        job = s.jobs.get(job_id) if s and s.jobs and JOB_RE.match(job_id) else None
        if job is None:
            return 404, dict(error=dict(code="not_found", message="No such job."))
        return 200, job.as_dict()
