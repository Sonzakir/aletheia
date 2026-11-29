"""Login for `repojudge hub` (docs/HUB.md): accounts in <workdir>/users.json (PBKDF2-SHA256, random salt; created only
from the terminal with `repojudge hub --add-user NAME`), sessions as random tokens in memory (HttpOnly, SameSite=Strict
cookie, 12 h). The page never creates accounts."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

ITERATIONS = 600_000
SESSION_SECONDS = 12 * 3600
COOKIE = "rj_hub"
NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,40}$")
MIN_PASSWORD = 8


def hash_password(password: str, salt: bytes | None = None, iterations: int = ITERATIONS) -> dict:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return {"algo": "pbkdf2_sha256", "iterations": iterations, "salt": salt.hex(), "hash": digest.hex()}


def check_password(password: str, rec: dict) -> bool:
    try:
        want = hash_password(password, bytes.fromhex(rec["salt"]), int(rec["iterations"]))["hash"]
    except (KeyError, ValueError, TypeError):
        return False
    return hmac.compare_digest(want, rec.get("hash", ""))


class Users:
    """<workdir>/users.json: {"users": {name: {algo, iterations, salt, hash}}}; written atomically."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data["users"] if isinstance(data.get("users"), dict) else {}
        except (OSError, ValueError, AttributeError):
            return {}

    def names(self) -> list[str]:
        return sorted(self.load())

    def set_password(self, name: str, password: str, iterations: int = ITERATIONS) -> None:
        if not NAME_RE.match(name):
            raise ValueError("user name: 1-40 characters of A-Z a-z 0-9 . _ -")
        if len(password) < MIN_PASSWORD:
            raise ValueError(f"password: at least {MIN_PASSWORD} characters")
        users = self.load()
        users[name] = hash_password(password, iterations=iterations)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"users": users}, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)

    def verify(self, name: str, password: str) -> bool:
        rec = self.load().get(name)
        if rec is None:  # same work for unknown names: no timing hint which names exist
            check_password(password, hash_password("x", iterations=ITERATIONS))
            return False
        return check_password(password, rec)


class Sessions:
    """token -> (user, expiry); in memory, so a server restart logs everyone out."""

    def __init__(self, seconds: int = SESSION_SECONDS):
        self.seconds, self.items, self.lock = seconds, {}, threading.Lock()

    def create(self, user: str) -> str:
        token = secrets.token_urlsafe(32)
        with self.lock:
            self.items[token] = (user, time.time() + self.seconds)
        return token

    def user(self, token: str | None) -> str | None:
        if not token:
            return None
        with self.lock:
            item = self.items.get(token)
            if item and item[1] > time.time():
                return item[0]
            self.items.pop(token, None)
        return None

    def drop(self, token: str | None) -> None:
        with self.lock:
            self.items.pop(token or "", None)


def cookie_token(header: str | None) -> str | None:
    for part in (header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE and v:
            return v
    return None


def session_cookie(token: str, seconds: int = SESSION_SECONDS) -> str:
    return f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={seconds}"


def clear_cookie() -> str:
    return f"{COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"


def add_user_interactive(workdir: Path, name: str) -> None:
    """`repojudge hub --add-user NAME`: ask the password twice in the terminal, store its hash."""
    import getpass
    p1 = getpass.getpass(f"password for {name}: ")
    if p1 != getpass.getpass("again: "):
        raise SystemExit("passwords differ; nothing stored")
    try:
        Users(Path(workdir) / "users.json").set_password(name, p1)
    except ValueError as e:
        raise SystemExit(str(e)) from None
    print(f"user {name} stored in {Path(workdir) / 'users.json'}")
