"""`repojudge hub [--port 8781] [--workdir ~/.repojudge/hub]` (docs/HUB.md): a local, password-protected web page to
add git repos, run the full repojudge pipeline on them in the background (commands/hub_jobs.py) and switch between the
finished reports, each with Analyze live (commands/hub_live.py). Accounts: `repojudge hub --add-user NAME`
(commands/hub_auth.py). Binds 127.0.0.1 only; every request is checked (Host header, session cookie, JSON +
X-Repojudge on POST); no CORS headers."""
from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from repojudge.commands import hub_auth as auth
from repojudge.commands.hub_jobs import JobQueue, repo_root, validate_rev
from repojudge.commands.hub_live import Live
from repojudge.core import repo_url
from repojudge.core.registry import Registry
from repojudge.report.render import CSS_FILES, FRONTEND_ENV

MAX_BODY = 64 * 1024
NAV = b'<script src="/hub/nav.js" defer></script>'
PUBLIC_HUB = {"login.html", "login.js", "hub.css", "aletheia.css"}  # what /login needs before a session exists
LOGIN_DELAY = 1.0
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".json": "application/json", ".sarif": "application/json",
         ".md": "text/plain; charset=utf-8", ".txt": "text/plain; charset=utf-8", ".svg": "image/svg+xml",
         ".png": "image/png", ".jpg": "image/jpeg", ".woff2": "font/woff2", ".woff": "font/woff",
         ".ttf": "font/ttf", ".ico": "image/x-icon"}


class HttpError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def frontend_root() -> Path:
    """$REPOJUDGE_FRONTEND_DIR if set, else <repo root>/frontend (as report/render.py frontend_dir)."""
    return Path(os.environ[FRONTEND_ENV]) if os.environ.get(FRONTEND_ENV) else repo_root() / "frontend"


def inside(base: Path, rel: str) -> Path:
    """base/rel if it is an existing file that resolves inside base, else 404 (path traversal guard)."""
    if "\x00" in rel or any(p in ("..", "") for p in rel.replace("\\", "/").split("/")):
        raise HttpError(404, "not found")
    root = base.resolve()
    p = (root / rel).resolve()
    if not p.is_relative_to(root) or not p.is_file():
        raise HttpError(404, "not found")
    return p


def aletheia_css(frontend: Path) -> bytes:
    """The report's own stylesheet (report/render.py: tokens.css + CSS_FILES), so hub pages share its design;
    tokens.css loads fonts/inter-rj.woff2 relative to /hub/, which /hub/fonts/ serves."""
    return "\n".join((frontend / f).read_text(encoding="utf-8") for f in ["tokens.css", *CSS_FILES]).encode("utf-8")


def inject_report(html: bytes, repo_id: str) -> bytes:
    """API base for Analyze live (xray_live.js) at the top of <head>, the hub navigation (nav.js) before </body>."""
    base = ('<script>window.RJ_API_BASE=' + json.dumps(f"/r/{repo_id}/") + ";window.RJ_HUB="
            + json.dumps({"repo": repo_id}) + "</script>").encode("utf-8")
    i = html.lower().find(b"<head>")
    html = html[:i + 6] + base + html[i + 6:] if i >= 0 else base + html
    j = html.lower().rfind(b"</body>")
    return html + NAV if j < 0 else html[:j] + NAV + html[j:]


class App:
    """The state one server serves: workdir, registry, job queue, live X-ray slots, accounts and sessions."""

    def __init__(self, workdir: Path, registry: Registry, queue: JobQueue, allow_local: bool):
        self.workdir, self.registry, self.queue, self.allow_local = workdir, registry, queue, allow_local
        self.frontend = frontend_root()
        self.submit_lock = threading.Lock()  # busy check + registry write + submit as one step (no duplicate jobs)
        self.users = auth.Users(workdir / "users.json")
        self.sessions = auth.Sessions()
        self.live = Live(workdir, queue.busy)
        self._css: bytes | None = None

    def css(self) -> bytes:
        if self._css is None:
            self._css = aletheia_css(self.frontend)
        return self._css

    def out_dir(self, repo_id: str) -> Path:
        if self.registry.get(repo_id) is None:
            raise HttpError(404, "unknown repo")
        return self.workdir / "out" / repo_id

    def repos(self) -> dict:
        entries = [dict(e, has_report=(self.workdir / "out" / e["id"] / "index.html").is_file())
                   for e in self.registry.list()]
        jobs = {e["id"]: j for e in entries if (j := self.queue.latest_for(e["id"]))}
        return {"repos": entries, "jobs": jobs}

    def add_repo(self, body: dict) -> dict:
        try:
            url = repo_url.validate(str(body.get("url") or ""), allow_local=self.allow_local)
            a, b = validate_rev(str(body.get("a") or ""), "A"), validate_rev(str(body.get("b") or ""), "B")
        except ValueError as e:  # RepoUrlError is a ValueError
            raise HttpError(400, str(e)) from e
        rid = repo_url.repo_id(url)
        with self.submit_lock:
            if self.queue.busy(rid):
                raise HttpError(409, "a job for this repo is already queued or running")
            self.registry.upsert(rid, name=repo_url.display_name(url), url=url, a=a, b=b)
            job = self.queue.submit(rid)
        return {"repo": self.registry.get(rid), "job": job}

    def refresh(self, repo_id: str) -> dict:
        self.out_dir(repo_id)
        with self.submit_lock:
            if self.queue.busy(repo_id):
                raise HttpError(409, "a job for this repo is already queued or running")
            return {"job": self.queue.submit(repo_id, refresh=True)}

    def job(self, job_id: str) -> dict:
        job = self.queue.get(job_id)
        if job is None:
            raise HttpError(404, "unknown job")
        return job

    def cancel(self, job_id: str) -> dict:
        self.job(job_id)
        return {"ok": self.queue.cancel(job_id)}


class Handler(BaseHTTPRequestHandler):
    server_version = "repojudge-hub"
    sys_version = ""
    app: App  # set per server in make_server

    def log_message(self, format, *args):  # noqa: A002 - BaseHTTPRequestHandler signature
        pass

    def do_GET(self):
        self.handle_safely(self.route_get)

    def do_POST(self):
        self.handle_safely(self.route_post)

    def handle_safely(self, route) -> None:
        self.extra_headers: list[tuple[str, str]] = []
        try:
            self.check_host()
            route(self.parts())
        except HttpError as e:
            self.send_json(e.status, {"error": str(e)})
        except Exception as e:  # noqa: BLE001 - one bad request must not kill the server
            sys.stderr.write(f"repojudge hub: {type(e).__name__}: {e}\n")
            self.send_json(500, {"error": "internal error"})

    def parts(self) -> list[str]:
        """URL path segments after percent-decoding (the raw path keeps its trailing '' for '/r/<id>/')."""
        return unquote(urlsplit(self.path).path).split("/")[1:]

    def check_host(self) -> None:
        port = self.server.server_address[1]
        if (self.headers.get("Host") or "").lower() not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            raise HttpError(403, "forbidden host")

    def user(self) -> str | None:
        return self.app.sessions.user(auth.cookie_token(self.headers.get("Cookie")))

    def require_user(self, page: bool) -> str:
        """The logged-in user; else a redirect to /login (pages) or 401 (API and files)."""
        u = self.user()
        if u is None:
            if page:
                self.redirect("/login", 302)
                raise _Answered()
            raise HttpError(401, "log in first")
        return u

    # -- GET ----------------------------------------------------------------------------------------------------

    def route_get(self, p: list[str]) -> None:
        app = self.app
        if p == ["login"]:
            if self.user():
                return self.redirect("/", 302)
            return self.send_file(inside(app.frontend / "hub", "login.html"))
        if p == ["api", "login-state"]:
            return self.send_json(200, {"has_users": bool(app.users.names())})
        if p == ["hub", "aletheia.css"]:
            return self.send_bytes(200, app.css(), TYPES[".css"])
        if len(p) >= 3 and p[:2] == ["hub", "fonts"]:
            return self.send_file(inside(app.frontend / "fonts", "/".join(p[2:])))
        if len(p) == 2 and p[0] == "hub" and p[1] in PUBLIC_HUB:
            return self.send_file(inside(app.frontend / "hub", p[1]))
        try:
            self.route_get_private(p)
        except _Answered:
            pass

    def route_get_private(self, p: list[str]) -> None:
        app = self.app
        is_page = p == [""] or (len(p) >= 2 and p[0] == "r" and (len(p) == 2 or p[2:] in ([""], ["index.html"])))
        user = self.require_user(page=is_page)
        if p == [""]:
            self.send_file(inside(app.frontend / "hub", "board.html"))
        elif len(p) >= 2 and p[0] == "hub":
            self.send_file(inside(app.frontend / "hub", "/".join(p[1:])))
        elif p == ["api", "me"]:
            self.send_json(200, {"user": user})
        elif p == ["api", "repos"]:
            self.send_json(200, app.repos())
        elif len(p) == 3 and p[:2] == ["api", "jobs"]:
            self.send_json(200, app.job(p[2]))
        elif len(p) == 2 and p[0] == "r":
            app.out_dir(p[1])
            self.redirect(f"/r/{p[1]}/", 301)
        elif len(p) == 4 and p[0] == "r" and p[2:] == ["api", "health"]:
            app.out_dir(p[1])
            self.send_json(200, app.live.health(p[1]))
        elif len(p) == 5 and p[0] == "r" and p[2:4] == ["api", "jobs"]:
            app.out_dir(p[1])
            self.send_json(*app.live.job(p[1], p[4]))
        elif len(p) >= 3 and p[0] == "r":
            self.send_report_file(p[1], "/".join(p[2:]))
        else:
            raise HttpError(404, "not found")

    def send_report_file(self, repo_id: str, rel: str) -> None:
        out = self.app.out_dir(repo_id)
        if rel in ("", "index.html"):
            path = inside(out, "index.html")
            self.app.live.slot(repo_id)  # start loading Analyze live while the user reads the report
            self.send_bytes(200, inject_report(path.read_bytes(), repo_id), TYPES[".html"])
        elif any(part.startswith(".") or part == "tool_cache" for part in rel.split("/")):
            raise HttpError(404, "not found")
        else:
            self.send_file(inside(out, rel))

    # -- POST ---------------------------------------------------------------------------------------------------

    def route_post(self, p: list[str]) -> None:
        body = self.read_json()
        app = self.app
        if p == ["login"]:
            return self.login(body)
        if p == ["logout"]:
            app.sessions.drop(auth.cookie_token(self.headers.get("Cookie")))
            self.extra_headers.append(("Set-Cookie", auth.clear_cookie()))
            return self.send_json(200, {"ok": True})
        self.require_user(page=False)
        if p == ["api", "repos"]:
            self.send_json(201, app.add_repo(body))
        elif len(p) == 4 and p[:2] == ["api", "repos"] and p[3] == "refresh":
            self.send_json(202, app.refresh(p[2]))
        elif len(p) == 4 and p[:2] == ["api", "jobs"] and p[3] == "cancel":
            self.send_json(200, app.cancel(p[2]))
        elif len(p) == 4 and p[0] == "r" and p[2:] == ["api", "analyze"]:
            app.out_dir(p[1])
            self.send_json(*app.live.analyze(p[1], body.get("query")))
        else:
            raise HttpError(404, "not found")

    def login(self, body: dict) -> None:
        name, password = str(body.get("user") or ""), str(body.get("password") or "")
        if not (name and password and self.app.users.verify(name, password)):
            time.sleep(LOGIN_DELAY)  # slows guessing; one handler thread per request, the others go on
            raise HttpError(401, "wrong user name or password")
        token = self.app.sessions.create(name)
        self.extra_headers.append(("Set-Cookie", auth.session_cookie(token)))
        self.send_json(200, {"user": name})

    def read_json(self) -> dict:
        """The JSON object body; 403 without Content-Type: application/json and X-Repojudge: 1 (CSRF guard).
        The body is read before any refusal: closing with unread data makes Windows send a TCP reset, not the answer."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError as e:
            self.close_connection = True
            raise HttpError(400, "bad Content-Length") from e
        if n < 0 or n > MAX_BODY:
            self.close_connection = True
            raise HttpError(413, "body too large")
        raw = self.rfile.read(n) if n else b""
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json" or self.headers.get("X-Repojudge") != "1":
            raise HttpError(403, "POST needs Content-Type: application/json and X-Repojudge: 1")
        try:
            body = json.loads(raw or b"{}")
        except (ValueError, UnicodeDecodeError) as e:
            raise HttpError(400, "body is not JSON") from e
        if not isinstance(body, dict):
            raise HttpError(400, "body must be a JSON object")
        return body

    # -- responses ----------------------------------------------------------------------------------------------

    def send_json(self, status: int, data) -> None:
        self.send_bytes(status, json.dumps(data).encode("utf-8"), "application/json")

    def send_file(self, path: Path) -> None:
        self.send_bytes(200, path.read_bytes(), TYPES.get(path.suffix.lower(), "application/octet-stream"))

    def redirect(self, location: str, status: int = 301) -> None:
        self.send_response(status)
        self.send_header("Location", location)
        self.common_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send_bytes(self, status: int, data: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.common_headers()
        self.end_headers()
        self.wfile.write(data)

    def common_headers(self) -> None:
        for k, v in getattr(self, "extra_headers", ()):
            self.send_header(k, v)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")


class _Answered(Exception):
    """The response was already sent (a redirect)."""


class Server(ThreadingHTTPServer):
    """No SO_REUSEADDR on Windows (there it lets a second server bind a port in use); exclusive bind instead."""
    allow_reuse_address = os.name != "nt"
    daemon_threads = True

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def server_close(self):
        super().server_close()
        lock = getattr(self, "workdir_lock", None)
        if lock:
            unlock_workdir(lock)
            self.workdir_lock = None


def lock_workdir(workdir: Path):
    """An exclusive lock on <workdir>/hub.lock, so a second server cannot share one registry; SystemExit if held."""
    f = open(workdir / "hub.lock", "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise SystemExit(f"repojudge hub: another server already uses {workdir}") from None
    return f


def unlock_workdir(f) -> None:
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    f.close()


def make_server(workdir: Path, port: int, run_cmd=None, allow_local: bool = False):
    """(server, queue) bound to 127.0.0.1:port (0 = any free port; see server.server_address); the queue is started
    and also reachable as server.queue, the App as server.app."""
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    lock = lock_workdir(workdir)
    registry = Registry(workdir / "registry.json")
    registry.mark_interrupted()
    queue = JobQueue(workdir, registry, run_cmd=run_cmd, allow_local=allow_local)
    app = App(workdir, registry, queue, allow_local)
    handler = type("HubHandler", (Handler,), {"app": app})
    try:
        server = Server(("127.0.0.1", port), handler)
    except OSError:
        unlock_workdir(lock)
        raise
    server.workdir_lock, server.queue, server.app = lock, queue, app
    queue.start()
    return server, queue


def run_hub(a) -> None:
    """CLI entry: --add-user NAME stores an account; else serve until Ctrl+C, then stop the running job."""
    workdir = Path(a.workdir).expanduser()
    if a.add_user:
        return auth.add_user_interactive(workdir, a.add_user)
    server, queue = make_server(workdir, a.port or 8781)
    port = server.server_address[1]
    if not server.app.users.names():
        sys.stderr.write("repojudge hub: no account yet; stop and run `repojudge hub --add-user NAME` first\n")
    sys.stderr.write(f"repojudge hub: http://127.0.0.1:{port}/ (workdir {workdir})\n")
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        sys.stderr.write("repojudge hub: stopping\n")
    finally:
        queue.stop()
        server.server_close()
