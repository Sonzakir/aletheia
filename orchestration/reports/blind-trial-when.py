"""First commit after T0 where a regex-checkable design smell disappears from a file (follows renames).
usage: python when.py <repo> <T0> <B> <path_at_B> <kind>"""
import re
import subprocess
import sys

from repojudge.judge.roles import HTTP_TYPES, PERSISTENCE_API, ROUTE

repo, t0, b, path, kind = sys.argv[1:6]
g = lambda *a: subprocess.run(["git", "-C", repo, *a], capture_output=True, encoding="utf-8", errors="replace").stdout
log = g("log", "--follow", "--name-only", "--format=@@%H %cI %s", f"{t0}..{b}", "--", path)
commits, cur = [], None
for line in log.splitlines():
    if line.startswith("@@"):
        cur = line[2:]
    elif line.strip() and cur:
        commits.append((cur, line.strip()))
        cur = None
commits.reverse()                      # oldest first
test = {"layer_leak": lambda t: bool(HTTP_TYPES.search(t)), "meddling_service": lambda t: bool(PERSISTENCE_API.search(t)),
        "promiscuous_controller_routes": lambda t: len(ROUTE.findall(t)) > 10}[kind]
for head, p in commits:
    sha = head.split()[0]
    t = g("show", f"{sha}:{p}")
    if t and not test(t):
        print("first clean:", head[:120], p)
        break
else:
    print("never clean in", len(commits), "commits")
