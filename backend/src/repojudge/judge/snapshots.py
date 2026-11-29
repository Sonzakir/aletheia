"""Step 1 - read the code at two commits A and B (deterministic).

A snapshot = blobs + parsed files + repojudge model + declared rules + DECLARED module partition
(DEC-001: the repo's own modules are the architecture) + class roles (Spring / Angular).
"""
from __future__ import annotations

import re
import subprocess
from collections import Counter
from dataclasses import dataclass, field

from repojudge.analysis.analyze import role as file_role
from repojudge.core.model import Model, build_model
from repojudge.core.parse import SourceFile, parse_repo, read_blobs, read_configs
from repojudge.core.rules import RuleSet, detect_rules
from repojudge.judge.roles import ClassInfo, class_infos


def git(repo: str, *args: str, check: bool = True) -> str:
    return subprocess.run(["git", "-C", repo, *args], check=check, capture_output=True,
                          encoding="utf-8", errors="replace").stdout


def resolve_rev(repo: str, spec: str) -> str:
    """'YYYY-MM-DD' -> last commit before that date on HEAD's first-parent line; else rev-parse."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", spec):
        sha = git(repo, "rev-list", "-1", "--first-parent", f"--before={spec} 00:00:00 +0000", "HEAD").strip()
        if not sha:
            raise SystemExit(f"no commit before {spec}")
        return sha
    return git(repo, "rev-parse", spec).strip()


@dataclass
class Snapshot:
    spec: str
    sha: str
    date: str
    blobs: dict
    files: dict[str, SourceFile]
    model: Model
    rules: RuleSet
    declared: dict[str, str]                   # path -> declared module ("server/exam", "client/exam", ...)
    roles: dict[str, str]                      # path -> prod | test | aux
    classes: dict[str, ClassInfo] = field(default_factory=dict)  # path -> role-aware class facts

    def prod(self):
        return sorted(p for p, r in self.roles.items() if r == "prod")


def _java_root(files: dict[str, SourceFile]) -> str:
    """Longest package prefix shared by >= 60% of production java files (e.g. de.tum.cit.aet.artemis)."""
    pk = [f.package for p, f in files.items() if f.lang == "java" and f.package and file_role(p) == "prod"]
    if not pk:
        return ""
    root: list[str] = []
    for depth in range(1, 8):
        c = Counter(".".join(x.split(".")[:depth]) for x in pk if len(x.split(".")) >= depth)
        if not c:
            break
        top, n = c.most_common(1)[0]
        if n / len(pk) < 0.6:
            break
        root = top.split(".")
    return ".".join(root)


_TS_ROOTS = (re.compile(r"^(?:.*/)?src/main/webapp/app/([^/]+)/"), re.compile(r"^(?:.*/)?src/app/([^/]+)/"),
             re.compile(r"^packages/(@[^/]+/[^/]+)/"), re.compile(r"^packages/(?:frontend/|cli/)?([^/@][^/]*)/"))


def declared_partition(files: dict[str, SourceFile], model: Model) -> dict[str, str]:
    """Java: next package segment after the shared root (Artemis: de.tum.cit.aet.artemis.<module>).
    TS: Angular app folder or workspace package. Fallback: repojudge's adaptive module."""
    root = _java_root(files)
    out = {}
    for p, f in files.items():
        mod = None
        if f.lang == "java" and root and f.package.startswith(root + "."):
            mod = "server/" + f.package[len(root) + 1:].split(".")[0]
        elif f.lang in ("typescript", "tsx", "javascript"):
            for rx in _TS_ROOTS:
                m = rx.match(p)
                if m:
                    mod = "client/" + m.group(1)
                    break
        out[p] = mod or model.module_of.get(p, "(root)")
    return out


def java_root(files: dict[str, SourceFile]) -> str:
    """Public name of the shared java package root (judge/intent_provenance.py maps paths with it)."""
    return _java_root(files)


def ts_module_match(path: str) -> tuple[str, int] | None:
    """Declared TS module of a path by folder convention (same rules as declared_partition) and where the module
    folder ends in the path; None when no convention fits."""
    for rx in _TS_ROOTS:
        m = rx.match(path)
        if m:
            return "client/" + m.group(1), m.end()
    return None


def load_snapshot(repo: str, spec: str) -> Snapshot:
    sha = resolve_rev(repo, spec)
    date = git(repo, "log", "-1", "--format=%cI", sha).strip()
    blobs = read_blobs(repo, sha)
    files = parse_repo(repo, sha, blobs)
    ts = subprocess.run(["git", "-C", repo, "show", f"{sha}:tsconfig.json"], capture_output=True,
                        encoding="utf-8", errors="replace")
    model = build_model(files, ts.stdout if ts.returncode == 0 else None, configs=read_configs(repo, sha))
    rules = detect_rules(blobs, files)
    roles = {p: file_role(p) for p in files}
    declared = declared_partition(files, model)
    snap = Snapshot(spec, sha, date, blobs, files, model, rules, declared, roles)
    snap.classes = class_infos(snap)
    return snap


def declared_edges(snap: Snapshot, kinds: set[str] | None = None) -> Counter:
    """(module a, module b) -> import lines, production files only. kinds: restrict to target class roles."""
    c = Counter()
    for (a, b), lines in snap.model.edge_lines.items():
        if snap.roles.get(a) != "prod" or snap.roles.get(b) != "prod":
            continue
        ma, mb = snap.declared[a], snap.declared[b]
        if ma == mb:
            continue
        if kinds and snap.classes.get(b) and snap.classes[b].kind not in kinds:
            continue
        c[(ma, mb)] += len(lines)
    return c
