"""Third-party libraries a repo pins at one commit, read from its manifests and lockfiles via git (no build, no network).

Supported:
    pnpm-lock.yaml (v6-v9)     every resolved npm package (direct + transitive), exact versions
    package-lock.json (v1-v3)  every resolved npm package, exact versions
    build.gradle(.kts)         direct Maven dependencies "group:artifact:version"; $vars from gradle.properties / ext
    pom.xml                    direct <dependency> entries; ${props} from the same pom; test scope skipped
Scope per library ("runtime" ships to users, "dev" = test/build tooling only, "build" = compile-time Java only) and the
"pulled in via" chain from the project's own declaration, read from the lockfile graph (pnpm importers + snapshots,
package-lock `dev` flags + dependency maps). Basis: Pashchenko et al., "Vulnerable Open Source Dependencies:
Counting Those That Matter", ESEM 2018 (dev-only dependencies cannot be exploited in production).
Not covered here (stated in the report): transitive Java libraries (need a build; judge/vulnerabilities adds them
from deps.dev, labelled approximate), yarn.lock, other ecosystems.
Manifests in test, fixture, template, example or documentation folders are skipped: they are not shipped.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass

LOCKFILES = ("pnpm-lock.yaml", "package-lock.json")
MANIFESTS = ("build.gradle", "build.gradle.kts", "pom.xml", "gradle.properties")
SKIP_DIRS = {"test", "tests", "__tests__", "testing", "test-data", "testdata", "fixtures", "fixture", "templates",
             "template", "examples", "example", "samples", "sample", "docs", "doc", "documentation", "node_modules",
             "playwright", "e2e", "cypress", "benchmark", "benchmarks"}
BUILD_ONLY = {"compileOnly", "annotationProcessor", "kapt"}
GRADLE_DEP = re.compile(r"""^\s*(implementation|api|compile|runtimeOnly|compileOnly|annotationProcessor|kapt)\b\s*\(?\s*
                            ["']([\w.\-]+):([\w.\-]+):([^"'\s]+)["']""", re.X)
GRADLE_VAR = re.compile(r"""^\s*(?:def\s+|val\s+|ext\.)?([A-Za-z_][\w.]*)\s*=\s*["']([^"'$]+)["']""")
PROP_LINE = re.compile(r"^\s*([A-Za-z_][\w.\-]*)\s*[=:]\s*(\S+)\s*$")
POM_DEP = re.compile(r"<dependency>(.*?)</dependency>", re.S)
POM_PROPS = re.compile(r"<properties>(.*?)</properties>", re.S)
POM_TAG = re.compile(r"<([\w.\-]+)>\s*([^<\s][^<]*?)\s*</\1>")


@dataclass(frozen=True)
class Dependency:
    ecosystem: str      # "npm" | "Maven" (OSV ecosystem names)
    name: str           # npm package name, or "group:artifact"
    version: str
    file: str           # manifest or lockfile it was read from
    line: int           # 1-based line of the entry in that file
    direct: bool        # declared by the project itself (build file, or a package.json root in the lockfile)
    scope: str = "runtime"          # runtime | dev | build
    via: tuple = ()                 # ("axios@1.6.0", ...) chain from a direct dependency down to this one (exclusive)

    def key(self) -> tuple[str, str, str]:
        return (self.ecosystem, self.name, self.version)


def is_shipped_path(path: str) -> bool:
    return not any(part.lower() in SKIP_DIRS for part in path.split("/")[:-1])


def manifest_paths(repo: str, rev: str) -> list[str]:
    out = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", rev], capture_output=True,
                         encoding="utf-8", errors="replace").stdout.splitlines()
    return sorted(p for p in out if p.rsplit("/", 1)[-1] in LOCKFILES + MANIFESTS and is_shipped_path(p))


def read_file(repo: str, rev: str, path: str) -> str:
    return subprocess.run(["git", "-C", repo, "show", f"{rev}:{path}"], capture_output=True,
                          encoding="utf-8", errors="replace").stdout


# ---------- npm

def split_npm_key(key: str) -> tuple[str, str] | None:
    """'@scope/name@1.2.3(peer@4)' -> ('@scope/name', '1.2.3'); v6 '/name/1.2.3' and '/name@1.2.3' too."""
    key = key.strip().strip("'\"").lstrip("/")
    key = key.split("(", 1)[0]
    at = key.rfind("@")
    if at > 0:
        name, version = key[:at], key[at + 1:]
    else:
        name, _, version = key.rpartition("/")           # pnpm v5/v6 style "name/1.2.3"
    if not name or not re.match(r"^\d", version):
        return None
    return name, version


def pnpm_graph(text: str) -> tuple[dict, dict]:
    """-> (roots {"name@ver": "runtime"|"dev"}, children {"name@ver": ["name@ver", ...]}).
    importers: dependencies/optionalDependencies = runtime roots; devDependencies and package-manager entries = dev
    roots. snapshots (v9) or packages (v6) hold each package's own dependencies; peer suffixes "(...)" are dropped."""
    roots: dict[str, str] = {}
    children: dict[str, list] = {}
    section = group = node = pending = None
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        if indent == 0:
            section, group, node, pending = line.rstrip(":"), None, None, None
            continue
        if section == "importers":
            if indent == 4:
                group = line.rstrip(":")
            elif indent == 6 and group:
                pending = _unquote(line.rstrip(":"))
            elif indent == 8 and pending and line.startswith("version:"):
                ver = _unquote(line.split(":", 1)[1]).split("(", 1)[0]
                if re.match(r"^\d", ver):
                    key = f"{pending}@{ver}"
                    kind = "runtime" if group in ("dependencies", "optionalDependencies") else "dev"
                    if roots.get(key) != "runtime":
                        roots[key] = kind
        elif section in ("snapshots", "packages"):
            if indent == 2:
                nv = split_npm_key(line.rstrip(":"))
                node, group = (f"{nv[0]}@{nv[1]}" if nv else None), None
            elif indent == 4:
                group = line.rstrip(":")
            elif indent == 6 and node and group in ("dependencies", "optionalDependencies") and ":" in line:
                name, _, ver = line.partition(":")
                name, ver = _unquote(name), _unquote(ver).split("(", 1)[0]
                if re.match(r"^\d", ver):
                    kids = children.setdefault(node, [])
                    if f"{name}@{ver}" not in kids:
                        kids.append(f"{name}@{ver}")
    return roots, children


def _unquote(s: str) -> str:
    return s.strip().strip("'").strip('"')


def walk_scopes(roots: dict[str, str], children: dict[str, list]) -> dict[str, tuple[str, tuple]]:
    """BFS from runtime roots first, then dev roots: node -> (scope, via-chain). Shortest chain, deterministic."""
    out: dict[str, tuple[str, tuple]] = {}
    for kind in ("runtime", "dev"):
        queue = [(r, ()) for r in sorted(k for k, v in roots.items() if v == kind) if r not in out]
        for r, _ in queue:
            out[r] = (kind, ())
        while queue:
            nxt = []
            for node, chain in queue:
                for kid in sorted(children.get(node, [])):
                    if kid not in out:
                        out[kid] = (kind, chain + (node,))
                        nxt.append((kid, chain + (node,)))
            queue = nxt
    return out


def parse_pnpm_lock(path: str, text: str) -> list[Dependency]:
    """Entries under the top-level `packages:` key (`  name@version:`), one per resolved version, with scope + chain.
    A package no importer reaches (e.g. the package manager's own bootstrap document) counts as dev tooling."""
    roots, children = pnpm_graph(text)
    scopes = walk_scopes(roots, children)
    out, in_packages = [], False
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue                                 # blank lines separate entries, they do not end the section
        if not line.startswith(" "):
            in_packages = line.rstrip() == "packages:"   # pnpm v9 files can hold 2 YAML documents; both count
            continue
        if in_packages and line.startswith("  ") and not line.startswith("   ") and line.rstrip().endswith(":"):
            nv = split_npm_key(line.rstrip()[:-1])
            if nv:
                key = f"{nv[0]}@{nv[1]}"
                scope, via = scopes.get(key, ("dev" if roots else "runtime", ()))
                out.append(Dependency("npm", nv[0], nv[1], path, i, key in roots, scope, via[-6:]))
    return out


def parse_package_lock(path: str, text: str) -> list[Dependency]:
    try:
        data = json.loads(text)
    except ValueError:
        return []
    lines = text.splitlines()
    out = []
    pkgs = data.get("packages") or {}
    root = pkgs.get("") or {}
    declared = set(root.get("dependencies") or {}) | set(root.get("devDependencies") or {}) | set(root.get("optionalDependencies") or {})
    chains = package_lock_chains(pkgs)
    for key, meta in sorted(pkgs.items()):
        if not key or not isinstance(meta, dict) or not meta.get("version") or meta.get("link"):
            continue
        name = key.rsplit("node_modules/", 1)[-1]
        scope = "dev" if meta.get("dev") or meta.get("devOptional") else "runtime"
        out.append(Dependency("npm", name, str(meta["version"]), path, _line_of(lines, f'"{key}"'),
                              key == f"node_modules/{name}" and name in declared, scope, chains.get(key, ())[-6:]))
    if not out:                                     # lockfileVersion 1: nested "dependencies"
        def walk(deps):
            for name, meta in sorted((deps or {}).items()):
                if isinstance(meta, dict) and meta.get("version") and not str(meta["version"]).startswith(("file:", "git")):
                    out.append(Dependency("npm", name, str(meta["version"]), path, _line_of(lines, f'"{name}"'), False))
                    walk(meta.get("dependencies"))
        walk(data.get("dependencies"))
    return out


def package_lock_chains(pkgs: dict) -> dict[str, tuple]:
    """package-lock v2/v3: BFS over each entry's `dependencies` (node resolution: nearest node_modules upward)."""
    def resolve(parent: str, name: str):
        base = parent
        while True:
            cand = (base + "/" if base else "") + "node_modules/" + name
            if cand in pkgs:
                return cand
            if not base:
                return None
            base = base.rsplit("/node_modules/", 1)[0] if "/node_modules/" in base else ""

    def label(k):
        return f"{k.rsplit('node_modules/', 1)[-1]}@{pkgs[k].get('version')}"

    root = pkgs.get("") or {}
    out: dict[str, tuple] = {}
    queue = []
    for name in sorted(set(root.get("dependencies") or {}) | set(root.get("optionalDependencies") or {})
                       | set(root.get("devDependencies") or {})):
        k = resolve("", name)
        if k and k not in out:
            out[k] = ()
            queue.append(k)
    while queue:
        nxt = []
        for k in queue:
            meta = pkgs.get(k) or {}
            for name in sorted(set(meta.get("dependencies") or {}) | set(meta.get("optionalDependencies") or {})):
                c = resolve(k, name)
                if c and c not in out:
                    out[c] = out[k] + (label(k),)
                    nxt.append(c)
        queue = nxt
    return out


# ---------- Maven (Gradle + pom)

def gradle_vars(texts: dict[str, str]) -> dict[str, str]:
    """Version variables from gradle.properties files and `x = "1.2"` / `ext.x = "1.2"` lines in build files."""
    out = {}
    for path, text in sorted(texts.items()):
        rx = PROP_LINE if path.endswith("gradle.properties") else GRADLE_VAR
        for line in text.splitlines():
            m = rx.match(line)
            if m:
                out.setdefault(m.group(1), m.group(2))
    return out


def resolve_vars(version: str, variables: dict[str, str]) -> str | None:
    def sub(m):
        return variables.get(m.group(1) or m.group(2), "\0")
    v = re.sub(r"\$\{([\w.\-]+)\}|\$([A-Za-z_][\w]*)", sub, version)
    return None if "\0" in v or "$" in v or not re.match(r"^\d", v) else v


def parse_gradle(path: str, text: str, variables: dict[str, str]) -> list[Dependency]:
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        m = GRADLE_DEP.match(line)
        if m:
            v = resolve_vars(m.group(4), variables)
            if v:
                out.append(Dependency("Maven", f"{m.group(2)}:{m.group(3)}", v, path, i, True,
                                      "build" if m.group(1) in BUILD_ONLY else "runtime"))
    return out


def parse_pom(path: str, text: str) -> list[Dependency]:
    props = {}
    for block in POM_PROPS.findall(text):
        props.update({k: v for k, v in POM_TAG.findall(block)})
    out = []
    for m in POM_DEP.finditer(text):
        tags = dict(POM_TAG.findall(m.group(1)))
        if tags.get("scope") == "test" or "artifactId" not in tags or "groupId" not in tags or "version" not in tags:
            continue
        v = resolve_vars(tags["version"], props)
        if v:
            line = text.count("\n", 0, m.start()) + 1
            out.append(Dependency("Maven", f"{tags['groupId']}:{tags['artifactId']}", v, path, line, True,
                                  "build" if tags.get("scope") == "provided" else "runtime"))
    return out


def read_dependencies(repo: str, rev: str) -> list[Dependency]:
    """All pinned third-party libraries at `rev`, deduplicated on (ecosystem, name, version), sorted."""
    return parse_texts({p: read_file(repo, rev, p) for p in manifest_paths(repo, rev)})


def unpinned_maven(texts: dict[str, str]) -> set[str]:
    """'group:artifact' declared in build files WITHOUT a version (managed by a BOM / plugin, e.g. Spring Boot)."""
    out = set()
    for p, t in texts.items():
        if p.rsplit("/", 1)[-1].startswith("build.gradle"):
            out |= set(re.findall(r"""["']([\w.\-]+:[\w.\-]+)["']""", t))
        elif p.endswith("pom.xml"):
            for m in POM_DEP.finditer(t):
                tags = dict(POM_TAG.findall(m.group(1)))
                if "version" not in tags and "groupId" in tags and "artifactId" in tags:
                    out.add(f"{tags['groupId']}:{tags['artifactId']}")
    return out


def parse_texts(texts: dict[str, str]) -> list[Dependency]:
    """Dependencies from already-read manifest texts {path: text} (same rules as read_dependencies)."""
    texts = {p: t for p, t in texts.items() if t}
    variables = gradle_vars({p: t for p, t in texts.items() if "gradle" in p.rsplit("/", 1)[-1]})
    found: list[Dependency] = []
    for p, t in sorted(texts.items()):
        name = p.rsplit("/", 1)[-1]
        if name == "pnpm-lock.yaml":
            found += parse_pnpm_lock(p, t)
        elif name == "package-lock.json":
            found += parse_package_lock(p, t)
        elif name.startswith("build.gradle"):
            found += parse_gradle(p, t, variables)
        elif name == "pom.xml":
            found += parse_pom(p, t)
    best: dict[tuple, Dependency] = {}
    for d in sorted(found, key=lambda d: (d.key(), d.scope != "runtime", not d.direct, d.file, d.line)):
        best.setdefault(d.key(), d)
    return sorted(best.values(), key=lambda d: d.key())


def _line_of(lines: list[str], needle: str) -> int:
    for i, line in enumerate(lines, 1):
        if needle in line:
            return i
    return 1
