"""Dependency rules: which imports does the repo ITSELF forbid? (deterministic, no LLM)

rule_source = "declared": parsed from the repo's own architecture tests (ArchUnit module-access pattern:
    `class XApiArchitectureTest extends <Base>` with `getModulePackage()` returning `<ROOT> + ".x"`, where
    <Base> checks `resideInAnyPackage(getModuleApiSubpackage(), ...)` and honours `getIgnoredClasses()`).
    Other modules may import module X only via its allowed sub-packages (Artemis: api, domain, dto).
rule_source = "convention" (no declared rule covers the edge): Spring-style layers
    web/controller/rest/resource (3) -> service (2) -> repository/dao (1); importing a HIGHER layer is a violation.

rule_status per file import edge:
    sanctioned    allowed by the rule (declared allowed package, or downward/same layer)
    frozen        explicitly excepted by the repo (ArchUnit ignore list) - tolerated debt, not a break
    violation     forbidden by the rule
    unconstrained no rule speaks about this edge
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

LAYERS = {"web": 3, "rest": 3, "controller": 3, "controllers": 3, "resource": 3, "resources": 3,
          "service": 2, "services": 2, "repository": 1, "repositories": 1, "repo": 1, "dao": 1}
STATUSES = ("violation", "frozen", "sanctioned", "unconstrained")

_STR_CONST = re.compile(r"\bString\s+(\w+)\s*=\s*\"([\w.]+)\"\s*;")
_EXTENDS = re.compile(r"\bclass\s+(\w+)\s+extends\s+(\w+)")
_MODPKG = re.compile(r"getModulePackage\s*\(\s*\)\s*\{\s*return\s+(?:(\w+)\s*\+\s*)?\"([\w.]*)\"\s*;", re.S)
_SUBPKG = re.compile(r"String\s+(\w+)\s*\(\s*\)\s*\{\s*return\s+getModulePackage\s*\(\s*\)\s*\+\s*\"\.([\w.]+?)\.\.\"\s*;", re.S)
_ALLOWED_CALL = re.compile(r"resideInAnyPackage\s*\(([^;]*?getModule\w+Subpackage\s*\(\s*\)[^;]*?)\)\s*\.test", re.S)
_IGNORED = re.compile(r"getIgnoredClasses\s*\(\s*\)\s*\{(.*?)\n\s{4}\}", re.S)
_CLASS_LIT = re.compile(r"([\w.]+)\.class\b")


@dataclass
class ModuleRule:
    package: str                     # de.tum.cit.aet.artemis.iris
    allowed: list[str]               # sub-packages other modules may use: ["api", "domain", "dto"]
    ignored: list[str]               # FQNs explicitly excepted
    file: str                        # test that declares it
    line: int


@dataclass
class RuleSet:
    source: str                      # "declared" | "convention"
    modules: list[ModuleRule] = field(default_factory=list)
    base_file: str = ""
    base_line: int = 0

    def to_json(self) -> dict:
        return dict(rule_source=self.source, base=dict(file=self.base_file, line=self.base_line) if self.base_file else None,
                    convention="layers web/controller/rest/resource > service > repository/dao; "
                               "a lower layer must not import a higher one",
                    modules=[dict(package=m.package, allowed=m.allowed, ignored=m.ignored,
                                  declared_at=dict(file=m.file, line=m.line)) for m in self.modules])


def _line(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def detect_rules(blobs: dict[str, bytes], files) -> RuleSet:
    """Find module-access ArchUnit tests in `blobs` (all .java under a test dir). Empty -> convention."""
    texts = {p: b.decode("utf-8", "replace") for p, b in sorted(blobs.items())
             if p.endswith(".java") and "/test/" in "/" + p}
    consts = {}
    for t in texts.values():
        for name, val in _STR_CONST.findall(t):
            consts.setdefault(name, val)
    bases = {}  # base class name -> (path, allowed sub-packages, line)
    for p, t in texts.items():
        m = _ALLOWED_CALL.search(t)
        if not m or "getIgnoredClasses" not in t:
            continue
        sub = dict(_SUBPKG.findall(t))
        allowed = [sub[n] for n in re.findall(r"(getModule\w+Subpackage)\s*\(", m.group(1)) if n in sub]
        cm = re.search(r"abstract\s+class\s+(\w+)", t)
        if allowed and cm:
            bases[cm.group(1)] = (p, allowed, _line(t, m.start()))
    rs = RuleSet("convention")
    if not bases:
        return rs
    rs.source = "declared"
    bp = sorted(bases.values())[0]
    rs.base_file, rs.base_line = bp[0], bp[2]
    for p, t in texts.items():
        em = _EXTENDS.search(t)
        if not em or em.group(2) not in bases:
            continue
        mm = _MODPKG.search(t)
        if not mm:
            continue
        pkg = (consts.get(mm.group(1), "") if mm.group(1) else "") + mm.group(2)
        imports = {raw.rsplit(".", 1)[-1]: raw for raw, _ in (files[p].imports if p in files else [])}
        ignored = []
        im = _IGNORED.search(t)
        if im:
            for lit in _CLASS_LIT.findall(im.group(1)):
                ignored.append(lit if "." in lit else imports.get(lit, lit))
        rs.modules.append(ModuleRule(pkg, bases[em.group(2)][1], sorted(set(ignored)), p, _line(t, mm.start())))
    rs.modules.sort(key=lambda m: m.package)
    return rs


def fqn(f) -> str:
    stem = f.path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return f"{f.package}.{stem}" if f.package else stem


def _layer(path: str) -> int:
    for part in path.lower().split("/")[:-1]:
        if part in LAYERS:  # outermost layer-named dir wins: programming/web/repository/ is web (git repos)
            return LAYERS[part]
    return 0


_COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)


def doc_only(src_text: str, simple: str) -> bool:
    """Imported name used only in comments/javadoc ({@link X}) -> no bytecode dependency, ArchUnit can't see it."""
    code = "\n".join(ln for ln in _COMMENT.sub(" ", src_text).splitlines() if not ln.lstrip().startswith("import "))
    return re.search(rf"\b{re.escape(simple)}\b", code) is None


def _in(pkg: str, base: str) -> bool:
    return pkg == base or pkg.startswith(base + ".")


def classify_edge(rs: RuleSet, src, dst) -> tuple[str, str, dict]:
    """(status, rule_source, detail) for one file import edge src -> dst (SourceFile objects)."""
    if src.lang == "java" and dst.lang == "java" and src.package and dst.package:
        for m in rs.modules:
            if _in(dst.package, m.package) and not _in(src.package, m.package):
                rel = dst.package[len(m.package) + 1:] if dst.package != m.package else ""
                target_pkg = rel.split(".")[0] if rel else "(root)"
                d = dict(target_module=m.package, target_package=dst.package, target_subpackage=target_pkg,
                         allowed=list(m.allowed))
                if any(_in(dst.package, f"{m.package}.{a}") for a in m.allowed):
                    return "sanctioned", "declared", d
                if fqn(dst) in m.ignored:
                    return "frozen", "declared", d
                return "violation", "declared", d
    ls, ld = _layer(src.path), _layer(dst.path)
    if ls and ld:
        if ls < ld:
            return "violation", "convention", dict(src_layer=ls, dst_layer=ld)
        return "sanctioned", "convention", dict(src_layer=ls, dst_layer=ld)
    return "unconstrained", "convention", {}


def classify_edges(model, rs: RuleSet, roles: dict, blobs: dict | None = None) -> dict:
    """(src, dst) -> (status, source, detail) for production edges that cross a repojudge module OR a
    declared module boundary (declared modules are Java packages, not necessarily repojudge modules).
    Declared violations get detail['doc_only'] when the imported name is only used in comments."""
    out = {}
    for (a, b) in sorted(model.edge_lines):
        if roles[a] != "prod" or roles[b] != "prod":
            continue
        st = classify_edge(rs, model.files[a], model.files[b])
        if st[1] == "declared" or model.module_of[a] != model.module_of[b]:
            if st[0] == "violation" and st[1] == "declared" and blobs and a in blobs:
                simple = b.rsplit("/", 1)[-1].rsplit(".", 1)[0]
                st[2]["doc_only"] = doc_only(blobs[a].decode("utf-8", "replace"), simple)
            out[(a, b)] = st
    return out


def summarize(model, ce: dict) -> dict:
    """Edge counts by status and largest module-level SCC on all vs violation-only edges."""
    import networkx as nx
    from collections import Counter

    def scc_sizes(edges):
        g = nx.DiGraph()
        g.add_edges_from((model.module_of[a], model.module_of[b]) for a, b in edges
                         if model.module_of[a] != model.module_of[b])
        return sorted((len(c) for c in nx.strongly_connected_components(g)), reverse=True)

    files_by, lines_by = Counter(), Counter()
    for e, (s, src, _) in ce.items():
        files_by[f"{src}:{s}"] += 1
        lines_by[f"{src}:{s}"] += len(model.edge_lines[e])
    sel = {"all": lambda s: True,
           "not_sanctioned": lambda s: s[0] in ("violation", "unconstrained"),
           "violation": lambda s: s[0] == "violation",
           "declared_violation": lambda s: s[0] == "violation" and s[1] == "declared"}
    scc = {}
    for k, f in sel.items():
        sizes = scc_sizes([e for e, s in ce.items() if f(s)])
        scc[k] = dict(largest=sizes[0] if sizes else 0, n_cycles=sum(1 for x in sizes if x > 1))
    return dict(file_edges=dict(sorted(files_by.items())), import_lines=dict(sorted(lines_by.items())), scc=scc)
