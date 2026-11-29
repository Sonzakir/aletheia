"""Resolve raw import strings to repository files (internal edges only).

TS/JS follows the TypeScript compiler's order when the repo's config files are given (`configs`):
relative path -> `paths` of the file's nearest tsconfig.json (exact key, then longest prefix; `extends`
followed) -> its `baseUrl` -> a workspace package (package.json `name`, `exports`/`module`/`types`/`main`
mapped from build output back to source) -> the old root-tsconfig rules and unique-suffix fallback.
Without `configs` the old rules alone apply (unchanged behaviour).
"""
from __future__ import annotations

import json
import posixpath
import re
from collections import Counter, defaultdict

from repojudge.core.parse import SourceFile

# appended extensions keep the old candidate order for files that were already parsed before
TS_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".mts", ".cts", ".cjs")
ESM_TO_SOURCE = ((".js", ""), (".mjs", ".mts"), (".cjs", ".cts"))  # TS ESM style: import './x.js' -> x.ts
BUILD_DIRS = {"dist", "lib", "build", "out", "esm", "cjs", "types", "es", "umd"}
STRIP_EXTS = (".d.ts", ".d.mts", ".d.cts", ".tsx", ".jsx", ".mts", ".cts", ".mjs", ".cjs", ".ts", ".js")
EXPORT_CONDITIONS = ("types", "import", "module", "default", "require", "node", "browser")
ASSET_EXTS = (".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".json", ".scss", ".sass", ".css",
              ".less", ".styl", ".md", ".html", ".txt", ".woff", ".woff2", ".ttf", ".eot", ".yaml", ".yml",
              ".graphql", ".gql", ".wasm", ".mp3", ".mp4", ".csv", ".xml")
MAX_EXTENDS_DEPTH = 10


def is_asset(raw: str) -> bool:
    """Import of a non-code file (`./icon.svg`, `./x.scss`, `./a.vue?raw`): neither code edge nor resolution miss."""
    return "?" in raw or raw.lower().endswith(ASSET_EXTS)


def split_package(raw: str) -> tuple[str, str]:
    """'@scope/pkg/a/b' -> ('@scope/pkg', 'a/b'); 'pkg/a' -> ('pkg', 'a'); 'pkg' -> ('pkg', '')."""
    parts = raw.split("/")
    n = 2 if raw.startswith("@") else 1
    return "/".join(parts[:n]), "/".join(parts[n:])


def parse_jsonc(text: str | None) -> dict | None:
    """JSON with // and /* */ comments and trailing commas (tsconfig.json); None if unreadable."""
    if not text:
        return None
    try:
        data = json.loads(re.sub(r",(\s*[}\]])", r"\1", _strip_json_comments(text)))
    except (json.JSONDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _norm(path: str) -> str:
    """Repo-relative normalised path; '' for the repo root."""
    p = posixpath.normpath(path) if path else ""
    return "" if p == "." else p


def _strip_json_comments(s: str) -> str:
    """Remove // and /* */ comments outside of strings (JSONC, as in tsconfig.json)."""
    out, i, n, in_str = [], 0, len(s), False
    while i < n:
        c = s[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(s[i + 1])
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
            out.append(c)
        elif s.startswith("//", i):
            j = s.find("\n", i)
            i = n if j < 0 else j
            continue
        elif s.startswith("/*", i):
            j = s.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        else:
            out.append(c)
        i += 1
    return "".join(out)


class Resolver:
    def __init__(self, files: dict[str, SourceFile], tsconfig_text: str | None = None,
                 configs: dict[str, str] | None = None):
        self.files = files
        self.paths = set(files)
        self.configs = dict(configs or {})
        self.rule_hits: Counter = Counter()  # TS/JS import statements resolved per rule (diagnostics)
        self._build_python()
        self._build_java()
        self._build_ts(tsconfig_text)
        self._build_workspace()

    # ---------- python ----------
    def _build_python(self):
        py = [p for p in self.paths if p.endswith(".py")]
        pkg_dirs = {posixpath.dirname(p) for p in py if p.endswith("/__init__.py")}
        # source roots: repo root, src/, lib/, and parents of top-level packages
        roots = {"", "src", "lib"}
        for d in pkg_dirs:
            parent = posixpath.dirname(d)
            if parent not in pkg_dirs:
                roots.add(parent)
        self.py_mod: dict[str, list[str]] = defaultdict(list)
        for p in sorted(py):
            for r in roots:
                if r and not p.startswith(r + "/"):
                    continue
                rel = p[len(r) + 1:] if r else p
                mod = rel[:-3].replace("/", ".")
                if mod.endswith(".__init__"):
                    mod = mod[: -len(".__init__")]
                elif mod == "__init__":
                    continue
                self.py_mod[mod].append(p)

    def _py_lookup(self, mod: str, importer: str) -> str | None:
        cands = self.py_mod.get(mod)
        if not cands:
            return None
        if len(cands) == 1:
            return cands[0]
        # ambiguous: closest to importer, then lexicographic (deterministic)
        def score(c):
            return (-len(posixpath.commonprefix([c, importer])), c)
        return sorted(set(cands), key=score)[0]

    def resolve_python(self, raw: str, importer: str) -> list[str]:
        if "|" not in raw:  # import a.b.c  -> most specific existing module
            parts = raw.split(".")
            for i in range(len(parts), 0, -1):
                hit = self._py_lookup(".".join(parts[:i]), importer)
                if hit:
                    return [hit]
            return self._py_sibling(raw, importer)
        base, names = raw.split("|", 1)
        names = [n for n in names.split(",") if n]
        if base.startswith("."):
            dots = len(base) - len(base.lstrip("."))
            d = posixpath.dirname(importer)
            for _ in range(dots - 1):
                d = posixpath.dirname(d)
            rest = base[dots:]
            target_dir = posixpath.join(d, rest.replace(".", "/")) if rest else d
            out = []
            for n in names:  # from . import mod
                for cand in (f"{target_dir}/{n}.py", f"{target_dir}/{n}/__init__.py"):
                    if cand.lstrip("/") in self.paths:
                        out.append(cand.lstrip("/"))
                        break
            if out:
                return out
            for cand in (f"{target_dir}.py", f"{target_dir}/__init__.py"):
                c = cand.lstrip("/")
                if c in self.paths:
                    return [c]
            return []
        out = []
        for n in names:  # from pkg import submodule
            hit = self._py_lookup(f"{base}.{n}", importer)
            if hit:
                out.append(hit)
        if out:
            return out
        parts = base.split(".")
        for i in range(len(parts), 0, -1):
            hit = self._py_lookup(".".join(parts[:i]), importer)
            if hit:
                return [hit]
        return self._py_sibling(base, importer)

    def _py_sibling(self, mod: str, importer: str) -> list[str]:
        """Script-style import: `import agent` next to agent.py (sys.path = script dir)."""
        d = posixpath.dirname(importer)
        rel = mod.replace(".", "/")
        for cand in (f"{d}/{rel}.py", f"{d}/{rel}/__init__.py"):
            c = cand.lstrip("/")
            if c in self.paths:
                return [c]
        return []

    # ---------- java ----------
    def _build_java(self):
        self.java_cls: dict[str, str] = {}
        self.java_pkg: dict[str, list[str]] = defaultdict(list)
        for p, f in sorted(self.files.items()):
            if f.lang != "java":
                continue
            cls = posixpath.basename(p)[:-5]
            fq = f"{f.package}.{cls}" if f.package else cls
            self.java_cls.setdefault(fq, p)
            self.java_pkg[f.package].append(p)

    def java_same_package(self, f: SourceFile) -> list[tuple[str, int]]:
        """Same-package classes need no import: type names used in `f` that name a sibling class.

        Returns (target file, first line of use). Only top-level classes named like their file;
        a local type that shadows a sibling name would create a false edge (rare, accepted).
        """
        if f.lang != "java" or not f.package:
            return []
        out = []
        for name, line in getattr(f, "type_refs", ()):
            hit = self.java_cls.get(f"{f.package}.{name}")
            if hit and hit != f.path:
                out.append((hit, line))
        return out

    def resolve_java(self, raw: str) -> list[str]:
        if raw.endswith(".*"):
            pkg = raw[:-2]
            if pkg in self.java_pkg:
                return list(self.java_pkg[pkg])
            hit = self.java_cls.get(pkg)  # import static a.B.*
            return [hit] if hit else []
        parts = raw.split(".")
        for i in range(len(parts), 0, -1):  # a.b.C.Inner / a.b.C.method -> a.b.C
            hit = self.java_cls.get(".".join(parts[:i]))
            if hit:
                return [hit]
        return []

    # ---------- ts / js ----------
    def _build_ts_suffix(self):
        """Index TS files by trailing path segments (>= 2), for alias imports we cannot read the config of."""
        self.ts_suffix: dict[str, list[str]] = defaultdict(list)
        for p in sorted(self.paths):
            if not p.endswith(TS_EXTS):
                continue
            stem = p.rsplit(".", 1)[0]
            if stem.endswith("/index"):
                stem = stem[: -len("/index")]
            parts = stem.split("/")
            for i in range(len(parts) - 1):
                if len(parts) - i >= 2:
                    self.ts_suffix["/".join(parts[i:])].append(p)

    def _ts_alias_fallback(self, raw: str) -> str | None:
        """Unresolved bare import `alias/a/b` or `@scope/pkg/a/b`: drop the alias, match a UNIQUE repo
        file ending in `a/b` (needs >= 2 segments so `rxjs/operators` never hits a local operators.ts).
        Angular secondary entry points `@scope/pkg/x` -> unique `.../lib/x/index.ts` (ng-packagr layout).
        Covers aliases from secondary tsconfigs/vitest (Artemis `test/*`, `@tumaet/ui-angular/*`).
        """
        parts = raw.split("/")
        rest = parts[2:] if raw.startswith("@") else parts[1:]
        keys = ["/".join(rest)] if len(rest) >= 2 else []
        if raw.startswith("@") and len(rest) == 1:
            keys.append("lib/" + rest[0])
        for k in keys:
            c = self.ts_suffix.get(k)
            if c and len(c) == 1:
                return c[0]
        return None

    def _build_ts(self, tsconfig_text: str | None):
        self.ts_base = None
        self.ts_paths: list[tuple[str, list[str]]] = []
        self._build_ts_suffix()
        if not tsconfig_text:
            return
        try:
            txt = re.sub(r",(\s*[}\]])", r"\1", _strip_json_comments(tsconfig_text))
            opts = json.loads(txt).get("compilerOptions", {})
        except (json.JSONDecodeError, AttributeError):
            return
        base = opts.get("baseUrl")
        self.ts_base = posixpath.normpath(base) if base else None
        for k, v in sorted((opts.get("paths") or {}).items()):
            self.ts_paths.append((k, list(v)))

    def _ts_try(self, base: str) -> str | None:
        base = posixpath.normpath(base)
        if base.startswith(".."):
            return None
        base = "" if base == "." else base
        cands = [base] + [base + e for e in TS_EXTS] + [f"{base}/index{e}" for e in TS_EXTS]
        for c in cands:
            if c in self.paths:
                return c
        for ext, repl in ESM_TO_SOURCE:  # TS ESM style: import './x.js' -> x.ts, './x.mjs' -> x.mts
            if base.endswith(ext):
                return self._ts_try(base[: -len(ext)] + repl)
        return None

    # ---------- ts / js: workspace packages + per-file tsconfig (only with `configs`) ----------
    def _build_workspace(self):
        """Workspace packages (name -> dir) and the dirs that hold a package.json (package boundaries)."""
        self.pkg_by_name: dict[str, tuple[str, dict]] = {}
        self.pkg_dirs: set[str] = set()
        self._pkg_of_dir: dict[str, str] = {}
        self._cfg_of_dir: dict[str, str | None] = {}
        self._eff: dict[str, dict] = {}
        self._ts_cache: dict = {}
        self.alias_prefixes: set[str] = set()
        manifests = sorted((p for p in self.configs if p.rsplit("/", 1)[-1] == "package.json"),
                           key=lambda p: (p.count("/"), p))
        for p in manifests:
            d = _norm(posixpath.dirname(p))
            self.pkg_dirs.add(d)
            data = parse_jsonc(self.configs[p])
            name = data.get("name") if data else None
            if isinstance(name, str) and name and name not in self.pkg_by_name:
                self.pkg_by_name[name] = (d, data)  # duplicates: shallowest path, then lexicographic
        for p in sorted(self.configs):
            if p.rsplit("/", 1)[-1].startswith(("tsconfig", "jsconfig")):
                data = parse_jsonc(self.configs[p]) or {}
                co = data.get("compilerOptions") if isinstance(data.get("compilerOptions"), dict) else {}
                paths = co.get("paths") if isinstance(co.get("paths"), dict) else {}
                for k, targets in paths.items():
                    prefix = k.split("*", 1)[0] if isinstance(k, str) else ""
                    in_repo = [t for t in (targets if isinstance(targets, list) else [])
                               if isinstance(t, str) and "node_modules" not in t.split("/")]
                    if prefix and in_repo:  # `"@angular/*": ["../../node_modules/@angular/*"]` is external
                        self.alias_prefixes.add(prefix)

    def package_of(self, path: str) -> str:
        """Directory of the nearest package.json above `path` ('' = repo root or no manifest)."""
        d = _norm(posixpath.dirname(path))
        if d in self._pkg_of_dir:
            return self._pkg_of_dir[d]
        walk, out = d, ""
        while True:
            if walk in self.pkg_dirs:
                out = walk
                break
            if not walk:
                break
            walk = _norm(posixpath.dirname(walk))
        self._pkg_of_dir[d] = out
        return out

    def _config_for(self, importer: str) -> str | None:
        """Nearest tsconfig.json (else jsconfig.json) in the importer's directory or above."""
        d = _norm(posixpath.dirname(importer))
        if d in self._cfg_of_dir:
            return self._cfg_of_dir[d]
        walk, out = d, None
        while True:
            for name in ("tsconfig.json", "jsconfig.json"):
                cand = f"{walk}/{name}" if walk else name
                if cand in self.configs:
                    out = cand
                    break
            if out or not walk:
                break
            walk = _norm(posixpath.dirname(walk))
        self._cfg_of_dir[d] = out
        return out

    def _extends_target(self, spec: str, here: str) -> str | None:
        """Config file an `extends` entry points to: relative path or workspace package (+ subpath)."""
        if spec.startswith((".", "/")):
            p = _norm(posixpath.join(here, spec.lstrip("/") if spec.startswith("/") else spec))
            cands = [p, p + ".json", f"{p}/tsconfig.json"]
        else:
            name, sub = split_package(spec)
            if name not in self.pkg_by_name:
                return None  # external base config (e.g. @tsconfig/node20): not in the repo
            d, data = self.pkg_by_name[name]
            if sub:
                p = _norm(posixpath.join(d, sub))
                cands = [p, p + ".json", f"{p}/tsconfig.json"]
            else:
                field = data.get("tsconfig") if isinstance(data.get("tsconfig"), str) else None
                cands = ([_norm(posixpath.join(d, field))] if field else []) + [_norm(posixpath.join(d, "tsconfig.json"))]
        return next((c for c in cands if c in self.configs), None)

    def _chain(self, cfg: str, leaf_dir: str, depth: int, seen: frozenset) -> dict:
        """compilerOptions that matter for resolution, merged along `extends` (later entries and the child
        win). baseUrl is made repo-relative where it is defined; paths keep the dir of the config defining them."""
        if depth > MAX_EXTENDS_DEPTH or cfg in seen:
            return {}
        data = parse_jsonc(self.configs.get(cfg)) or {}
        here = _norm(posixpath.dirname(cfg))
        out: dict = {}
        ext = data.get("extends")
        for e in [ext] if isinstance(ext, str) else ext if isinstance(ext, list) else []:
            if isinstance(e, str) and (target := self._extends_target(e, here)):
                out.update(self._chain(target, leaf_dir, depth + 1, seen | {cfg}))
        co = data.get("compilerOptions") if isinstance(data.get("compilerOptions"), dict) else {}
        base = co.get("baseUrl")
        if isinstance(base, str):
            out["baseUrl"] = (_norm(base.replace("${configDir}", leaf_dir or ".")) if "${configDir}" in base
                              else _norm(posixpath.join(here, base)))
        if isinstance(co.get("paths"), dict):
            out["paths"] = [(k, [t for t in v if isinstance(t, str)]) for k, v in co["paths"].items()
                            if isinstance(k, str) and isinstance(v, list)]
            out["paths_dir"] = here
        return out

    def _effective(self, cfg: str) -> dict:
        if cfg not in self._eff:
            self._eff[cfg] = self._chain(cfg, _norm(posixpath.dirname(cfg)), 0, frozenset())
            self._eff[cfg]["leaf_dir"] = _norm(posixpath.dirname(cfg))
        return self._eff[cfg]

    def _match_paths(self, opts: dict, raw: str) -> str | None:
        """TS `paths`: an exact key first, else the pattern with the longest prefix (one `*`)."""
        paths = opts.get("paths")
        if not paths:
            return None
        chosen, star = None, ""
        for k, targets in paths:
            if "*" not in k and k == raw:
                chosen, star = targets, ""
                break
        if chosen is None:
            best = -1
            for k, targets in paths:
                if k.count("*") != 1:
                    continue
                pre, suf = k.split("*")
                if raw.startswith(pre) and raw.endswith(suf) and len(raw) >= len(pre) + len(suf) and len(pre) > best:
                    best, chosen, star = len(pre), targets, raw[len(pre): len(raw) - len(suf)]
        if chosen is None:
            return None
        base = opts.get("baseUrl")
        root = base if base is not None else opts.get("paths_dir", "")
        for t in chosen:
            t = t.replace("*", star)
            p = (_norm(t.replace("${configDir}", opts.get("leaf_dir") or ".")) if "${configDir}" in t
                 else _norm(posixpath.join(root, t)))
            hit = self._ts_try(p)
            if hit:
                return hit
        return None

    def _to_source(self, pkg_dir: str, target: str) -> str | None:
        """A package.json entry (often build output) -> the repo source file it was built from."""
        t = target[2:] if target.startswith("./") else target.lstrip("/")
        hit = self._ts_try(posixpath.join(pkg_dir, t)) if t else None
        if hit:
            return hit
        parts = [x for x in t.split("/") if x]
        while parts and parts[0] in BUILD_DIRS:
            parts = parts[1:]
        rest = "/".join(parts)
        for ext in STRIP_EXTS:
            if rest.endswith(ext):
                rest = rest[: -len(ext)]
                break
        if not rest:
            return None
        for cand in (posixpath.join(pkg_dir, "src", rest), posixpath.join(pkg_dir, rest)):
            hit = self._ts_try(cand)
            if hit:
                return hit
        return None

    @staticmethod
    def _export_targets(node, out: list):
        """Flatten an `exports` value into candidate strings, preferring source-like conditions."""
        if isinstance(node, str):
            out.append(node)
        elif isinstance(node, list):
            for x in node:
                Resolver._export_targets(x, out)
        elif isinstance(node, dict):
            keys = [k for k in EXPORT_CONDITIONS if k in node] + sorted(k for k in node if k not in EXPORT_CONDITIONS)
            for k in keys:
                Resolver._export_targets(node[k], out)

    def _exports_for(self, exports, sub: str) -> list[str]:
        """Candidate targets of `exports` for subpath '' (= '.') or 'a/b' (= './a/b'), incl. `*` patterns."""
        key = "./" + sub if sub else "."
        if isinstance(exports, (str, list)) or (isinstance(exports, dict) and exports
                                                and not any(k.startswith(".") for k in exports)):
            exports = {".": exports}  # sugar: exports = target or conditions of "."
        if not isinstance(exports, dict):
            return []
        out: list[str] = []
        if key in exports:
            self._export_targets(exports[key], out)
            return out
        best = -1
        chosen, star = None, ""
        for k, v in exports.items():
            if k.count("*") == 1:
                pre, suf = k.split("*")
                if key.startswith(pre) and key.endswith(suf) and len(key) >= len(pre) + len(suf) and len(pre) > best:
                    best, chosen, star = len(pre), v, key[len(pre): len(key) - len(suf)]
        if chosen is not None:
            raw_targets: list[str] = []
            self._export_targets(chosen, raw_targets)
            out = [t.replace("*", star) for t in raw_targets]
        return out

    def _workspace(self, raw: str) -> str | None:
        """Bare import of a workspace package (`n8n-workflow`, `@n8n/db/entities`) -> source file in the repo."""
        name, sub = split_package(raw)
        if name not in self.pkg_by_name:
            return None
        d, data = self.pkg_by_name[name]
        cands: list[str] = []
        if "exports" in data:
            cands += self._exports_for(data["exports"], sub)
        if not sub:
            cands += [data[k] for k in ("module", "types", "typings", "main") if isinstance(data.get(k), str)]
        for c in cands:
            hit = self._to_source(d, c)
            if hit:
                return hit
        if sub:
            return self._to_source(d, sub)
        base = posixpath.basename(name)
        for c in ("src/index", "src/main", f"src/{base}", "index"):
            hit = self._ts_try(posixpath.join(d, c))
            if hit:
                return hit
        return None

    def resolve_ts(self, raw: str, importer: str, count: bool = True) -> list[str]:
        if not self.configs:
            return self._resolve_ts_legacy(raw, importer)  # no config files given: old behaviour
        if is_asset(raw):
            return []
        if raw.startswith("."):
            key = ("rel", posixpath.dirname(importer), raw)
        else:
            key = ("bare", self._config_for(importer), raw)
        if key not in self._ts_cache:
            self._ts_cache[key] = self._resolve_ts_uncached(raw, importer)
        hit, rule = self._ts_cache[key]
        if count:
            self.rule_hits[rule] += 1
        return [hit] if hit else []

    def _resolve_ts_uncached(self, raw: str, importer: str) -> tuple[str | None, str]:
        if raw.startswith("."):
            return self._ts_try(posixpath.join(posixpath.dirname(importer), raw)), "relative"
        cfg = self._config_for(importer)
        if cfg:
            opts = self._effective(cfg)
            hit = self._match_paths(opts, raw)
            if hit:
                return hit, "paths"
            if opts.get("baseUrl") is not None:
                hit = self._ts_try(posixpath.join(opts["baseUrl"], raw))
                if hit:
                    return hit, "baseUrl"
        hit = self._workspace(raw)
        if hit:
            return hit, "workspace"
        old = self._resolve_ts_legacy(raw, importer)
        return (old[0], "legacy") if old else (None, "unresolved")

    def _resolve_ts_legacy(self, raw: str, importer: str) -> list[str]:
        if raw.startswith("."):
            hit = self._ts_try(posixpath.join(posixpath.dirname(importer), raw))
            return [hit] if hit else []
        root = self.ts_base or "."
        for pat, targets in self.ts_paths:
            if pat.endswith("*") and raw.startswith(pat[:-1]):
                rest = raw[len(pat) - 1:]
                for t in targets:
                    hit = self._ts_try(posixpath.join(root, t.replace("*", rest)))
                    if hit:
                        return [hit]
            elif raw == pat:
                for t in targets:
                    hit = self._ts_try(posixpath.join(root, t))
                    if hit:
                        return [hit]
        if self.ts_base:
            hit = self._ts_try(posixpath.join(self.ts_base, raw))
            if hit:
                return [hit]
        hit = self._ts_alias_fallback(raw)
        return [hit] if hit else []

    def resolve(self, f: SourceFile, raw: str, count: bool = True) -> list[str]:
        """Repo files an import of `f` refers to (never `f` itself). count=False: internal lookups
        (re-export following) that must not inflate the per-rule diagnostics."""
        if f.lang == "python":
            out = self.resolve_python(raw, f.path)
        elif f.lang == "java":
            out = self.resolve_java(raw)
        else:
            out = self.resolve_ts(raw, f.path, count)
        return [o for o in out if o != f.path]
