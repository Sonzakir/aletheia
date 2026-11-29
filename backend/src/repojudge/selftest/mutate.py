"""Selftest step 1 - plant known design defects and harmless decoys into a copy of commit B (deterministic).

Every operator is tied to one existing detector and picks its location from the seed: random.Random(seed) over
sorted candidate lists, so the same seed gives the same plants. Locations are disjoint: each plant edits a file
in a declared module no other plant edits or imports from.

Defects (the judge must raise them):
    controller_repository  a clean REST controller injects a repository and more services and serves a route
                           straight from the repository                      -> promiscuous_controller
    module_rule_break      a service imports a non-api class of a module guarded by the repo's ArchUnit rule
                                                                             -> rule_divergence
    god_class_growth       a service grows by 10 branchy methods and 3 new dependencies -> god_class
    cycle_edge             a service outside the module tangle imports a service/repository/controller of a
                           tangle module that already reaches it: the new edge pulls its module into the tangle
                                                                             -> package_cycle
Decoys (the judge must stay silent):
    test_import            a TEST file imports a non-api class of a guarded module (rules cover production only)
    comment_only           a comment line added to a file that already carries a smell at B
    file_move              a file that already carries a smell at B moves to a new directory, content unchanged
    api_import             a clean service imports a class from a guarded module's sanctioned `api` package

The mutated commit is built with git plumbing in a throwaway clone (temp index, hash-object, update-index,
write-tree, commit-tree). The source repository, its refs and its worktrees are never written.
"""
from __future__ import annotations

import os
import random
import re
import subprocess
from dataclasses import dataclass, field

import networkx as nx

from repojudge.core.rules import classify_edge, fqn
from repojudge.judge import antipatterns, design

CONTROLLER_SERVICES_AFTER = 4     # promiscuous_controller fires above 3 injected services (Aniche et al. 2018)
GOD_METHODS, GOD_DEPENDENCIES = 10, 3
SELFTEST_AUTHOR = ("repojudge selftest", "selftest@repojudge.invalid")

_IMPORT_LINE = re.compile(r"^import\s+[^\n;]+;[ \t]*$", re.M)
_PACKAGE_LINE = re.compile(r"^package\s+[\w.]+\s*;[ \t]*$", re.M)


@dataclass
class Plant:
    label: str                 # "controller_repository#1"
    operator: str
    is_decoy: bool
    expect: str                # detector kind a defect must raise ("" for decoys)
    file: str                  # path in the mutated commit
    module: str                # declared module of `file`
    note: str                  # what was planted, in plain words
    old_file: str = ""         # file_move only: path at B
    edits: dict = field(default_factory=dict, repr=False)   # path -> new bytes, or None to delete

    def to_json(self) -> dict:
        return dict(label=self.label, operator=self.operator, is_decoy=self.is_decoy, expect=self.expect,
                    file=self.file, module=self.module, note=self.note, old_file=self.old_file)


class SitePicker:
    """Seeded, disjoint choice of plant locations in snapshot B."""

    def __init__(self, snap, seed: int):
        self.snap = snap
        self.rng = random.Random(seed)
        self.edited: set[str] = set()      # modules some plant edits
        self.targeted: set[str] = set()    # modules some plant imports from
        self.smelly = existing_smell_kinds(snap)

    def pick(self, options: list):
        return self.rng.choice(sorted(options)) if options else None

    def claim_edit(self, module: str) -> None:
        self.edited.add(module)

    def claim_target(self, module: str) -> None:
        self.targeted.add(module)

    def is_free(self, path: str) -> bool:
        """Can a plant edit this file? Its module is neither edited nor imported from by another plant."""
        return self.snap.declared.get(path) not in self.edited | self.targeted

    def can_target(self, path: str) -> bool:
        """Can a plant import from this file? Its module is not edited by any plant (shared targets are fine)."""
        return self.can_target_module(self.snap.declared.get(path))

    def can_target_module(self, module: str) -> bool:
        return module not in self.edited

    def server_java(self, path: str) -> bool:
        return self.snap.files[path].lang == "java" and self.snap.declared.get(path, "").startswith("server/")

    def classes_of_kind(self, kind: str) -> list[str]:
        return sorted(p for p, c in self.snap.classes.items() if c.kind == kind and self.server_java(p))


def existing_smell_kinds(snap) -> dict[str, set[str]]:
    """file -> detector kinds already raised at B (design smells + rule divergences, the file-level detectors)."""
    out: dict[str, set[str]] = {}
    for f in design.detect(snap, design.thresholds(snap)) + antipatterns.rule_divergences(snap):
        out.setdefault(f["files"][0], set()).add(f["kind"])
    return out


# ---------------------------------------------------------------- Java text edits

def text_of(snap, path: str) -> str:
    return snap.blobs[path].decode("utf-8", "replace")


def end_of_import_block(text: str) -> int:
    """Offset just after the last import line (or the package line; 0 if neither)."""
    last = None
    for last in _IMPORT_LINE.finditer(text):
        pass
    anchor = last or _PACKAGE_LINE.search(text)
    return anchor.end() if anchor else 0


def insert_after_imports(text: str, block: str) -> str:
    pos = end_of_import_block(text)
    return text[:pos] + block + text[pos:]


def insert_imports(text: str, fqns: list[str]) -> str:
    return insert_after_imports(text, "".join(f"\nimport {q};" for q in fqns))


def insert_members(text: str, members: str) -> str:
    end = text.rstrip().rfind("}")
    return text[:end] + members + text[end:]


def field_line(type_fqn: str) -> str:
    simple = type_fqn.rsplit(".", 1)[-1]
    return f"\n    private {simple} {simple[0].lower() + simple[1:]};\n"


def branchy_method(i: int) -> str:
    """One method with cyclomatic complexity 5 (if, else-if, for, nested if)."""
    return (f"\n    public int computeRule{i}(int value) {{\n"
            f"        if (value > {i}) {{\n            return value - {i};\n        }}\n"
            f"        else if (value < -{i}) {{\n            return value + {i};\n        }}\n"
            f"        for (int i = 0; i < value; i++) {{\n            if (i % {i + 2} == 0) {{\n                return i;\n            }}\n        }}\n"
            f"        return value;\n    }}\n")


def repository_route(repo_fqn: str) -> str:
    simple = repo_fqn.rsplit(".", 1)[-1]
    var = simple[0].lower() + simple[1:]
    return (f"\n    @GetMapping(\"selftest/all\")\n    public Object findAllDirectly() {{\n"
            f"        return {var}.findAll();\n    }}\n")


# ---------------------------------------------------------------- location helpers

def fqn_of(snap, path: str) -> str:
    return fqn(snap.files[path])


def same_module_classes(snap, module: str, kind: str, marker: str, suffix: str) -> list[str]:
    """FQNs of production classes of one role in a module, named the way roles.py recognises them."""
    out = []
    for p, c in snap.classes.items():
        q = fqn_of(snap, p)
        if c.kind == kind and c.module == module and marker in q and q.endswith(suffix):
            out.append(q)
    return sorted(out)


def forbidden_targets(snap) -> dict[str, list[str]]:
    """guarded module package -> production classes other modules may NOT import (not api/domain/dto, not ignored)."""
    out: dict[str, list[str]] = {}
    for m in snap.rules.modules:
        for p, c in snap.classes.items():
            f = snap.files[p]
            if f.lang != "java" or c.kind not in ("service", "repository") or not f.package.startswith(m.package + "."):
                continue
            rel = f.package[len(m.package) + 1:].split(".")[0]
            if rel not in m.allowed and fqn(f) not in m.ignored:
                out.setdefault(m.package, []).append(p)
    return {k: sorted(v) for k, v in sorted(out.items()) if v}


def is_violation(snap, src: str, dst: str) -> bool:
    st, source, _ = classify_edge(snap.rules, snap.files[src], snap.files[dst])
    return st == "violation" and source == "declared"


def pick_forbidden_target(picker: SitePicker, src_module: str) -> str | None:
    usable = lambda p: picker.snap.declared[p] != src_module and picker.can_target(p)
    targets = {k: [p for p in v if usable(p)] for k, v in forbidden_targets(picker.snap).items()}
    pkg = picker.pick([k for k, v in targets.items() if v])
    return picker.pick(targets[pkg]) if pkg else None


# ---------------------------------------------------------------- defect operators

def plant_controller_repository(picker: SitePicker, n: int) -> Plant | None:
    snap = picker.snap
    options = []
    for p in picker.classes_of_kind("controller"):
        c = snap.classes[p]
        if not picker.is_free(p) or p in picker.smelly or c.repositories or c.routes > 10:
            continue
        services = [q for q in same_module_classes(snap, c.module, "service", ".service.", "Service") if q not in c.services]
        repos = same_module_classes(snap, c.module, "repository", ".repository.", "Repository")
        if len(services) >= CONTROLLER_SERVICES_AFTER - len(c.services) and repos:
            options.append(p)
    p = picker.pick(options)
    if p is None:
        return None
    c = snap.classes[p]
    services = [q for q in same_module_classes(snap, c.module, "service", ".service.", "Service") if q not in c.services]
    added = picker.rng.sample(services, CONTROLLER_SERVICES_AFTER - len(c.services))
    repo = picker.pick(same_module_classes(snap, c.module, "repository", ".repository.", "Repository"))
    text = insert_imports(text_of(snap, p), sorted(added + [repo]))
    text = insert_members(text, "".join(field_line(q) for q in sorted(added + [repo])) + repository_route(repo))
    picker.claim_edit(c.module)
    return Plant(f"controller_repository#{n}", "controller_repository", False, "promiscuous_controller", p, c.module,
                 f"controller now injects {repo.rsplit('.', 1)[-1]} and {len(added)} more services and serves a route "
                 f"straight from the repository", edits={p: text.encode()})


def plant_module_rule_break(picker: SitePicker, n: int) -> Plant | None:
    snap = picker.snap
    sources = [p for p in picker.classes_of_kind("service") if picker.is_free(p) and "rule_divergence" not in picker.smelly.get(p, set())]
    src = picker.pick(sources)
    if src is None:
        return None
    dst = pick_forbidden_target(picker, snap.declared[src])
    if dst is None or not is_violation(snap, src, dst):
        return None
    target = fqn_of(snap, dst)
    text = insert_members(insert_imports(text_of(snap, src), [target]), field_line(target))
    picker.claim_edit(snap.declared[src])
    picker.claim_target(snap.declared[dst])
    return Plant(f"module_rule_break#{n}", "module_rule_break", False, "rule_divergence", src, snap.declared[src],
                 f"imports {target} (not in the module's api/domain/dto packages)", edits={src: text.encode()})


def plant_god_class_growth(picker: SitePicker, n: int) -> Plant | None:
    snap = picker.snap
    g = snap.model.file_graph
    options, deps_of = [], {}
    for p in picker.classes_of_kind("service"):
        c = snap.classes[p]
        if not picker.is_free(p) or "god_class" in picker.smelly.get(p, set()) or c.fan_out + GOD_DEPENDENCIES <= 5:
            continue
        succ = set(g.successors(p))
        deps = sorted(fqn_of(snap, q) for q, d in snap.classes.items()
                      if d.module == c.module and q != p and q not in succ and d.kind in ("service", "other") and snap.files[q].lang == "java")
        if len(deps) >= GOD_DEPENDENCIES:
            options.append(p)
            deps_of[p] = deps
    p = picker.pick(options)
    if p is None:
        return None
    deps = sorted(picker.rng.sample(deps_of[p], GOD_DEPENDENCIES))
    text = insert_imports(text_of(snap, p), deps)
    text = insert_members(text, "".join(field_line(q) for q in deps) + "".join(branchy_method(i) for i in range(1, GOD_METHODS + 1)))
    picker.claim_edit(snap.declared[p])
    return Plant(f"god_class_growth#{n}", "god_class_growth", False, "god_class", p, snap.declared[p],
                 f"service grows by {GOD_METHODS} branchy methods (+{GOD_METHODS * 5} WMC) and {GOD_DEPENDENCIES} new dependencies",
                 edits={p: text.encode()})


def unsanctioned_targets(snap, src: str, module: str) -> list[str]:
    """Service/repository/controller classes of `module` that `src` may NOT import silently (not sanctioned,
    not frozen) and that are not a declared rule break (so the plant tests the tangle, not the module rule)."""
    out = []
    for p, c in snap.classes.items():
        if c.module != module or c.kind not in antipatterns.CODE_KINDS or snap.files[p].lang != "java":
            continue
        st, source, _ = classify_edge(snap.rules, snap.files[src], snap.files[p])
        if st in ("violation", "unconstrained") and source != "declared":
            out.append(p)
    return sorted(out)


def plant_cycle_edge(picker: SitePicker, n: int) -> Plant | None:
    snap = picker.snap
    g = antipatterns.module_graph(snap)
    tangle = set(antipatterns.largest_scc(g))
    outside = sorted(x for x in g.nodes if x not in tangle and any(nx.has_path(g, y, x) for y in tangle))
    sources = [p for p in picker.classes_of_kind("service") if snap.declared[p] in outside and picker.is_free(p) and p not in picker.smelly]
    src = picker.pick(sources)
    if src is None:
        return None
    x = snap.declared[src]
    heads = sorted(y for y in tangle if nx.has_path(g, y, x) and picker.can_target_module(y))
    options = [t for y in heads for t in unsanctioned_targets(snap, src, y)]
    dst = picker.pick(options)
    if dst is None:
        return None
    target = fqn_of(snap, dst)
    text = insert_members(insert_imports(text_of(snap, src), [target]), field_line(target))
    picker.claim_edit(x)
    picker.claim_target(snap.declared[dst])
    return Plant(f"cycle_edge#{n}", "cycle_edge", False, "package_cycle", src, x,
                 f"imports {target}; {snap.declared[dst]} already reaches {x}, so {x} joins the {len(tangle)}-module tangle",
                 edits={src: text.encode()})


# ---------------------------------------------------------------- decoys

def plant_test_import(picker: SitePicker, n: int) -> Plant | None:
    snap = picker.snap
    tests = sorted(p for p, r in snap.roles.items() if r == "test" and snap.files[p].lang == "java"
                   and snap.declared.get(p, "").startswith("server/") and picker.is_free(p))
    src = picker.pick(tests)
    if src is None:
        return None
    dst = pick_forbidden_target(picker, snap.declared[src])
    if dst is None:
        return None
    target = fqn_of(snap, dst)
    text = insert_members(insert_imports(text_of(snap, src), [target]), field_line(target))
    picker.claim_edit(snap.declared[src])
    picker.claim_target(snap.declared[dst])
    return Plant(f"test_import#{n}", "test_import", True, "", src, snap.declared[src],
                 f"test file imports {target} (the module rule covers production code only)", edits={src: text.encode()})


def plant_comment_only(picker: SitePicker, n: int) -> Plant | None:
    snap = picker.snap
    p = picker.pick([q for q in picker.smelly if picker.server_java(q) and picker.is_free(q)])
    if p is None:
        return None
    text = insert_after_imports(text_of(snap, p), "\n\n// Readers: the public methods below are the stable entry points of this class.")
    picker.claim_edit(snap.declared[p])
    return Plant(f"comment_only#{n}", "comment_only", True, "", p, snap.declared[p],
                 f"one comment line added; file already has {', '.join(sorted(picker.smelly[p]))} at B", edits={p: text.encode()})


def plant_file_move(picker: SitePicker, n: int) -> Plant | None:
    snap = picker.snap
    p = picker.pick([q for q in picker.smelly if picker.server_java(q) and picker.is_free(q)])
    if p is None:
        return None
    d, name = p.rsplit("/", 1)
    new = f"{d}/relocated/{name}"
    picker.claim_edit(snap.declared[p])
    return Plant(f"file_move#{n}", "file_move", True, "", new, snap.declared[p],
                 f"moved from {d}/ to {d}/relocated/, content unchanged; file has {', '.join(sorted(picker.smelly[p]))} at B",
                 old_file=p, edits={p: None, new: snap.blobs[p]})


def plant_api_import(picker: SitePicker, n: int) -> Plant | None:
    snap = picker.snap
    src = picker.pick([p for p in picker.classes_of_kind("service") if picker.is_free(p) and p not in picker.smelly])
    if src is None:
        return None
    options = [p for p in sanctioned_api_targets(snap, src) if picker.can_target(p) and snap.declared[p] != snap.declared[src]]
    dst = picker.pick(options)
    if dst is None:
        return None
    target = fqn_of(snap, dst)
    text = insert_members(insert_imports(text_of(snap, src), [target]), field_line(target))
    picker.claim_edit(snap.declared[src])
    picker.claim_target(snap.declared[dst])
    return Plant(f"api_import#{n}", "api_import", True, "", src, snap.declared[src],
                 f"imports {target} through the module's sanctioned api package", edits={src: text.encode()})


def sanctioned_api_targets(snap, src: str) -> list[str]:
    """Production classes in the `api` package of a guarded module other than src's (allowed by the module rule)."""
    out = []
    for m in snap.rules.modules:
        if "api" not in m.allowed or snap.files[src].package.startswith(m.package + "."):
            continue
        out += [p for p, f in snap.files.items() if f.lang == "java" and snap.roles.get(p) == "prod"
                and (f.package == m.package + ".api" or f.package.startswith(m.package + ".api."))]
    return sorted(out)


OPERATORS = (plant_controller_repository, plant_module_rule_break, plant_god_class_growth, plant_cycle_edge,
             plant_test_import, plant_comment_only, plant_file_move, plant_api_import)
OPERATOR_NAMES = tuple(op.__name__.removeprefix("plant_") for op in OPERATORS)


def plan_plants(snap, seed: int, instances: int = 1) -> list[Plant]:
    """All plants, operator by operator, `instances` times each; an operator without a free location is skipped."""
    picker = SitePicker(snap, seed)
    plants = []
    for op in OPERATORS:
        for n in range(1, instances + 1):
            plant = op(picker, n)
            if plant is not None:
                plants.append(plant)
    return plants


# ---------------------------------------------------------------- git plumbing (throwaway clone only)

def make_throwaway_clone(repo: str, dest: str) -> None:
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", repo, dest], check=True, capture_output=True)


def _git(clone: str, *args: str, env=None, data: bytes | None = None) -> str:
    return subprocess.run(["git", "-C", clone, *args], check=True, capture_output=True, env=env, input=data).stdout.decode().strip()


def commit_plants_on_base(clone: str, base_sha: str, plants: list[Plant], message: str) -> str:
    """One commit on top of base with every plant's edits; HEAD of the clone points to it. Fixed author and date
    (the base's committer date) -> same plants, same SHA."""
    date = _git(clone, "log", "-1", "--format=%cI", base_sha)
    env = dict(os.environ, GIT_INDEX_FILE=os.path.join(clone, ".git", "selftest-index"),
               GIT_AUTHOR_NAME=SELFTEST_AUTHOR[0], GIT_AUTHOR_EMAIL=SELFTEST_AUTHOR[1], GIT_AUTHOR_DATE=date,
               GIT_COMMITTER_NAME=SELFTEST_AUTHOR[0], GIT_COMMITTER_EMAIL=SELFTEST_AUTHOR[1], GIT_COMMITTER_DATE=date)
    _git(clone, "read-tree", base_sha, env=env)
    for path, data in sorted((p, d) for plant in plants for p, d in plant.edits.items()):
        if data is None:
            _git(clone, "update-index", "--force-remove", path, env=env)
        else:
            blob = _git(clone, "hash-object", "-w", "--stdin", data=data)
            _git(clone, "update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", env=env)
    tree = _git(clone, "write-tree", env=env)
    sha = _git(clone, "commit-tree", tree, "-p", base_sha, "-m", message, env=env)
    _git(clone, "update-ref", "refs/heads/repojudge-selftest", sha)
    _git(clone, "symbolic-ref", "HEAD", "refs/heads/repojudge-selftest")
    return sha
