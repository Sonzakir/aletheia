"""Git repository URLs for `repojudge hub`: validate what a user typed and derive a stable, filesystem-safe id."""
from __future__ import annotations

import os
import re
from urllib.parse import urlsplit

_SCP = re.compile(r"^[A-Za-z0-9._-]+@(?P<host>[A-Za-z0-9][A-Za-z0-9.-]*):(?P<path>[^/].*|/.+)$")
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")
_MAX_ID = 80


class RepoUrlError(ValueError):
    """A URL the server refuses; the message is short and shown to the user."""


def _hosted(url: str) -> tuple[str, str] | None:
    """(host, path) for an https://, ssh:// or scp-like URL, else None."""
    m = _SCP.match(url)
    if m:
        return m["host"], m["path"]
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme in ("https", "ssh") and host and host[0].isalnum() and parts.path.strip("/"):
        return host, parts.path
    return None


def validate(url: str, allow_local: bool = False) -> str:
    """Strip whitespace; return the URL if allowed, else raise RepoUrlError with a short user-facing message.
    Allowed: https://host/path, ssh://[user@]host[:port]/path, scp-like user@host:path (git@github.com:o/r.git).
    allow_local=True (tests only) additionally accepts an existing local directory path."""
    url = (url or "").strip()
    if not url:
        raise RepoUrlError("URL is empty")
    if url.startswith("-"):
        raise RepoUrlError("URL must not start with '-'")
    if any(ord(c) < 32 or ord(c) == 127 for c in url):
        raise RepoUrlError("URL contains control characters")
    if allow_local and os.path.isdir(url):
        return url
    if any(c.isspace() for c in url):
        raise RepoUrlError("URL contains whitespace")
    if "::" in url:
        raise RepoUrlError("git transport syntax ('::') is not allowed")
    hosted = _hosted(url)
    if hosted is None:
        raise RepoUrlError("use an https://, ssh:// or user@host:path URL")
    if hosted[1].lstrip("/").startswith("-"):
        raise RepoUrlError("repository path must not start with '-'")
    if url.lower().startswith("https://") and "@" in urlsplit(url).netloc:
        raise RepoUrlError("no credentials in the URL: use your git credential helper or ssh")
    return url


def _parts(path: str) -> list[str]:
    """Non-empty path segments with a trailing '.git' dropped."""
    parts = [p for p in path.replace("\\", "/").split("/") if p]
    if parts and parts[-1].endswith(".git"):
        parts[-1] = parts[-1][:-4]
    return [p for p in parts if p]


def repo_id(url: str) -> str:
    """Stable, filesystem-safe id: '<host>-<path parts>' with '.git' dropped, lowercased host, chars outside
    [A-Za-z0-9._-] replaced by '-', max 80 chars. https and scp-like URLs of one repo give the same id.
    A local path -> 'local-<last folder name>'."""
    url = url.strip()
    hosted = _hosted(url)
    if hosted:
        raw = "-".join([hosted[0].lower(), *_parts(hosted[1])])
    else:
        raw = "local-" + (os.path.basename(os.path.normpath(url)) or "repo")
    return _UNSAFE.sub("-", raw)[:_MAX_ID].rstrip(".-") or "repo"


def display_name(url: str) -> str:
    """'owner/name' for hosted URLs, the folder name for local paths."""
    url = url.strip()
    hosted = _hosted(url)
    if hosted:
        parts = _parts(hosted[1])
        return "/".join(parts[-2:]) if parts else hosted[0]
    return os.path.basename(os.path.normpath(url)) or url
