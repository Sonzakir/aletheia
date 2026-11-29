"""Guardrails: for each top-ranked FIX finding (and each finishing, still unlocked migration) a ready-to-merge rule in
the repo's OWN enforcement mechanism, so the problem cannot come back after the fix. Deterministic templates, no LLM.

    Artemis (ArchUnit tests)   controller -> repository / > 3 injected services   -> ArchUnit test class
                               finishing Java migration (old API almost gone)     -> ArchUnit ban with today's last users excepted
    Keycloak (Maven)           transitive-only module import                       -> <dependency> block for the importer's pom.xml
    n8n (turbo boundaries)     undeclared-dependency                               -> package.json dependency line
                               leaves-package                                      -> which relative import to replace
                               both: the .boundaries-baseline.json entries that must NOT be added
No template fits -> no guardrail (never a vague rule). Guardrails only add fields; ids and the result hash are unchanged.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from repojudge.core.rules import _COMMENT
from repojudge.judge import decisions, manifest_rules

GUARDRAIL_TOP = 20          # FIX findings ranked 1..20 get a guardrail (the top-5 cards and the next ones in the table)
MAX_SERVICES = 3            # Aniche et al. EMSE 2018: a controller with > 3 injected services is promiscuous
OUT_DIR = "guardrails"
JAVA_MIGRATION_BANS = {     # migration id -> (ArchUnit target predicate, class set the rule checks, what is banned, test name)
    "resttemplate-restclient": ('haveFullyQualifiedName("org.springframework.web.client.RestTemplate")', "productionClasses",
                                "RestTemplate (use RestClient)", "NoRestTemplate"),
    "javax-jakarta": ('resideInAnyPackage("javax.persistence..", "javax.servlet..", "javax.validation..", "javax.annotation..")',
                      "productionClasses", "javax.* (use jakarta.*)", "NoJavax"),
    "junit4-junit5": ('resideInAPackage("org.junit")', "testClasses", "JUnit 4 (use org.junit.jupiter)", "NoJUnit4"),
}


@dataclass
class Guardrail:
    finding_id: str
    title: str
    mechanism: str              # ArchUnit | pom.xml | package.json | turbo boundaries
    file_name: str              # guardrails/<file_name>
    summary: str                # one line for the card
    witness: str                # the witness the rule locks in
    where: str                  # where to put it
    body: str                   # snippet (Java / XML) or JSON object text
    target_file: str            # file the snippet goes into ("" = no single file)
    insert_after_line: int | None = None   # None + target_file = new file
    insert_text: str = ""       # exact text for the SARIF fix (empty = no machine-applicable fix)

    def render(self) -> str:
        header = [f"Guardrail for finding {self.finding_id}: {self.title}", f"Locks in: {self.witness}",
                  f"Where: {self.where}", f"Summary: {self.summary}"]
        if self.file_name.endswith(".json"):
            return json.dumps({"//": header, **json.loads(self.body)}, indent=2) + "\n"
        if self.file_name.endswith(".xml"):
            return "<!--\n" + "\n".join("  " + h.replace("--", "-") for h in header) + "\n-->\n" + self.body
        return "/*\n" + "\n".join(" * " + h for h in header) + "\n */\n" + self.body

    def to_json(self) -> dict:
        return dict(path=f"{OUT_DIR}/{self.file_name}", summary=self.summary, mechanism=self.mechanism)

    def sarif_fix(self) -> dict | None:
        """SARIF 2.1.0 fix: a new file (ArchUnit test) or an insertion after a manifest line; None if not machine-applicable."""
        if not self.insert_text or not self.target_file:
            return None
        line = (self.insert_after_line or 0) + 1
        return dict(description=dict(text="Lock it in: " + self.summary),
                    artifactChanges=[dict(artifactLocation=dict(uri=self.target_file),
                                          replacements=[dict(deletedRegion=dict(startLine=line, startColumn=1, endLine=line, endColumn=1),
                                                             insertedContent=dict(text=self.insert_text))])])


# ---------------------------------------------------------------- top level

def build_and_write_guardrails(out: Path, result: dict, snap, manifests, repo: str) -> list[Guardrail]:
    """Builds guardrails for the selected findings and migrations, writes guardrails/, attaches `guardrail` fields."""
    layout = find_archunit_layout(snap)
    read_texts = lambda paths: manifest_rules._read_texts(repo, snap.sha, sorted(set(p for p in paths if p)))
    guards = []
    for f in select_guardrail_findings(result):
        g = build_finding_guardrail(f, snap, manifests, layout, read_texts)
        if g:
            f["guardrail"] = g.to_json()
            guards.append(g)
    for m in result["decisions"]["migrations"]:
        g = build_migration_guardrail(m, snap, layout) if is_unlocked_finishing_migration(m) else None
        if g:
            m["guardrail"] = g.to_json()
            guards.append(g)
    write_guardrail_files(Path(out), guards)
    result["guardrails"] = dict(count=len(guards), index=f"{OUT_DIR}/guardrails.md")
    return guards


def select_guardrail_findings(result: dict) -> list[dict]:
    top = set(result["top"])
    return [f for f in result["findings"] if f["verdict"] == "FIX" and (f["id"] in top or (f.get("position") or 99) <= GUARDRAIL_TOP)]


def is_unlocked_finishing_migration(m: dict) -> bool:
    return m["status"] in ("finishing", "completed") and not m["facts"].get("locked_by")


def build_finding_guardrail(f: dict, snap, manifests, layout, read_texts) -> Guardrail | None:
    """read_texts(paths) -> {path: text} at the analysed commit (manifests are not in the snapshot blobs)."""
    kinds = f.get("detectors") or [f["kind"]]
    if "rule_divergence" in kinds and manifests is not None and manifests.is_usable():
        return build_manifest_guardrail(f, _facts_of(f, "rule_divergence"), manifests, read_texts)
    if layout and {"promiscuous_controller", "brain_controller"} & set(kinds):
        return build_controller_archunit_guardrail(f, snap, layout)
    return None


def _facts_of(f: dict, kind: str) -> dict:
    """Merged cards (several detectors on one file) key their facts by detector kind; single findings do not."""
    facts = f.get("facts") or {}
    return facts[kind] if isinstance(facts.get(kind), dict) else facts


def _file_name(fid: str, ext: str) -> str:
    return re.sub(r"[^\w.-]", "-", fid) + ext


def witness_text(f: dict) -> str:
    w = f.get("witnesses") or {}
    if w.get("team"):
        t = w["team"]
        cite = t.get("cite") or {}
        at = f" ({cite['file']}:{cite['start']})" if cite.get("file") else ""
        return f"team rule, {t['type']}: \"{str(t['source'])[:160]}\"{at}"
    if w.get("science"):
        return f"published rule: {w['science']['source'][:160]}"
    return "the finding's grounds"


# ---------------------------------------------------------------- Java / ArchUnit (Artemis)

@dataclass(frozen=True)
class ArchUnitLayout:
    test_root: str          # "src/test/java/"
    base_fqn: str           # de.tum.cit.aet.artemis.shared.architecture.AbstractArchitectureTest
    has_test_classes: bool  # base exposes `testClasses`
    module_packages: tuple  # declared module packages (ArchUnit module-access rules)


_PKG = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.M)


def find_archunit_layout(snap) -> ArchUnitLayout | None:
    """The repo's ArchUnit base class that imports `productionClasses` (Artemis: AbstractArchitectureTest)."""
    if getattr(snap.rules, "source", "") != "declared":
        return None
    for p, b in sorted(snap.blobs.items()):
        if not p.endswith(".java") or "/test/" not in "/" + p:
            continue
        t = b.decode("utf-8", "replace")
        cm = re.search(r"abstract\s+class\s+(\w+)\s*\{", t)
        pm = _PKG.search(t)
        if cm and pm and re.search(r"\bJavaClasses\s+productionClasses\b", t):
            pkg_path = pm.group(1).replace(".", "/") + "/"
            test_root = p[: p.find(pkg_path)] if pkg_path in p else ""
            return ArchUnitLayout(test_root, f"{pm.group(1)}.{cm.group(1)}", bool(re.search(r"\bJavaClasses\s+testClasses\b", t)),
                                  tuple(m.package for m in snap.rules.modules))
    return None


def module_package_of(layout: ArchUnitLayout, pkg: str) -> str:
    for m in sorted(layout.module_packages, key=len, reverse=True):
        if pkg == m or pkg.startswith(m + "."):
            return m
    roots = {m.rsplit(".", 1)[0] for m in layout.module_packages}
    root = next((r for r in sorted(roots, key=len, reverse=True) if pkg.startswith(r + ".")), "")
    return root + "." + pkg[len(root) + 1:].split(".")[0] if root else pkg


def build_controller_archunit_guardrail(f: dict, snap, layout: ArchUnitLayout) -> Guardrail | None:
    p = f["files"][0]
    c, sf = snap.classes.get(p), snap.files.get(p)
    if c is None or sf is None or c.kind != "controller" or not sf.package:
        return None
    cls = p.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    fqn = f"{sf.package}.{cls}"
    tests, parts = [], []
    if c.repositories:
        tests.append(_archunit_no_repository_test(snap, p, sf.package, fqn, cls, c.repositories))
        parts.append("no repository access")
    if len(c.services) > MAX_SERVICES:
        tests.append(_archunit_service_cap_test(fqn, cls))
        parts.append(f"at most {MAX_SERVICES} injected services")
    if not tests:
        return None
    module_pkg = module_package_of(layout, sf.package)
    test_cls = f"{cls}GuardrailArchitectureTest"
    target = f"{layout.test_root}{module_pkg.replace('.', '/')}/architecture/{test_cls}.java"
    body = _archunit_class(f"{module_pkg}.architecture", test_cls, layout.base_fqn, tests)
    scope = tests[0][2]
    return Guardrail(f["id"], f["title"], "ArchUnit", _file_name(f["id"], ".java"),
                     f"ArchUnit test: {cls} has {' and '.join(parts)}", witness_text(f),
                     f"new test {target}{scope}; merge it with the fix (it fails until {cls} delegates to services)", body, target,
                     None, body)


def _archunit_no_repository_test(snap, p: str, pkg: str, fqn: str, cls: str, repositories: list[str]) -> tuple:
    """Module-wide rule when this is the only controller in its package that imports repositories, else scoped to the class."""
    others = sorted(q for q, ci in snap.classes.items() if q != p and ci.kind == "controller" and ci.repositories
                    and snap.files.get(q) is not None and snap.files[q].package == pkg)
    repo_pkgs = sorted({r.rsplit(".", 1)[0] for r in repositories})
    target = '"..repository.."' if all(".repository" in r for r in repo_pkgs) else ", ".join(f'"{r}"' for r in repo_pkgs)
    if others:
        sel, scope = f'haveFullyQualifiedName("{fqn}")', f" (scoped to the class: {len(others)} other controller(s) in {pkg} still use repositories)"
    else:
        sel, scope = f'resideInAPackage("{pkg}..")', f" (whole package {pkg}: no other controller there uses repositories)"
    pred = f"resideInAnyPackage({target})" if "," in target else f"resideInAPackage({target})"
    code = (f"    @Test\n    void {_lower(cls)}ShouldDelegateToServicesNotRepositories() {{\n"
            f"        noClasses().that().{sel}.should().dependOnClassesThat().{pred}\n"
            f"                .because(\"REST controllers delegate to @Service classes ({len(repositories)} repositories imported at the analysed commit)\")\n"
            f"                .check(productionClasses);\n    }}\n")
    return code, {"static:noClasses"}, scope


def _archunit_service_cap_test(fqn: str, cls: str) -> tuple:
    code = (f"    @Test\n    void {_lower(cls)}ShouldInjectAtMost{_words(MAX_SERVICES)}Services() {{\n"
            f"        ArchCondition<JavaClass> injectFewServices = new ArchCondition<>(\"inject at most {MAX_SERVICES} services\") {{\n\n"
            f"            @Override\n            public void check(JavaClass controller, ConditionEvents events) {{\n"
            f"                Set<String> services = controller.getConstructors().stream().flatMap(constructor -> constructor.getRawParameterTypes().stream())\n"
            f"                        .filter(type -> type.getPackageName().contains(\".service\") && type.getSimpleName().endsWith(\"Service\")).map(JavaClass::getName)\n"
            f"                        .collect(Collectors.toSet());\n"
            f"                if (services.size() > {MAX_SERVICES}) {{\n"
            f"                    events.add(SimpleConditionEvent.violated(controller, controller.getName() + \" injects \" + services.size() + \" services: \" + services));\n"
            f"                }}\n            }}\n        }};\n"
            f"        classes().that().haveFullyQualifiedName(\"{fqn}\").should(injectFewServices).check(productionClasses);\n    }}\n")
    return code, {"static:classes", "java.util.Set", "java.util.stream.Collectors", "com.tngtech.archunit.core.domain.JavaClass",
                  "com.tngtech.archunit.lang.ArchCondition", "com.tngtech.archunit.lang.ConditionEvents",
                  "com.tngtech.archunit.lang.SimpleConditionEvent"}, ""


def _archunit_class(pkg: str, name: str, base_fqn: str, tests: list[tuple]) -> str:
    """Imports grouped like the repo's tests: static, java.*, org.*, com.*, then the repo's own package."""
    need = set().union(*(t[1] for t in tests)) | {"org.junit.jupiter.api.Test"} | ({base_fqn} if base_fqn.rsplit(".", 1)[0] != pkg else set())
    static = sorted(f"import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.{n.split(':')[1]};" for n in need if n.startswith("static:"))
    plain = [n for n in need if not n.startswith("static:")]
    prefixes = ("java.", "javax.", "org.", "com.")
    groups = [sorted(n for n in plain if n.startswith(pre)) for pre in prefixes] + [sorted(n for n in plain if not n.startswith(prefixes))]
    blocks = ["\n".join(static)] + ["\n".join(f"import {n};" for n in g) for g in groups if g]
    base = base_fqn.rsplit(".", 1)[1]
    body = "\n".join(t[0] for t in tests)
    return f"package {pkg};\n\n" + "\n\n".join(b for b in blocks if b) + f"\n\nclass {name} extends {base} {{\n\n{body}}}\n"


def _lower(s: str) -> str:
    return s[:1].lower() + s[1:]


def _words(n: int) -> str:
    return {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five"}.get(n, str(n))


def build_migration_guardrail(m: dict, snap, layout: ArchUnitLayout | None) -> Guardrail | None:
    """ArchUnit ban on the old API; the classes that still use it today are excepted by name (the repo's baseline pattern)."""
    mid = m["id"].split(":", 1)[1]
    if layout is None or mid not in JAVA_MIGRATION_BANS:
        return None
    pred, classes, what, name = JAVA_MIGRATION_BANS[mid]
    if classes == "testClasses" and not layout.has_test_classes:
        return None
    remaining = remaining_old_api_users(snap, mid)
    that = (".that()." + ".and().".join(f'doNotHaveFullyQualifiedName("{q}")' for q in remaining)) if remaining else ""
    test = (f"    @Test\n    void shouldNotUseTheOldApiAgain() {{\n"
            f"        noClasses(){that}.should().dependOnClassesThat().{pred}\n"
            f"                .because(\"{m['title']} is {m['status']} ({m['facts']['new_b']} new uses)\").check({classes});\n    }}\n")
    module_pkg = layout.base_fqn.rsplit(".", 1)[0]
    test_cls = f"{name}GuardrailArchitectureTest"
    target = f"{layout.test_root}{module_pkg.replace('.', '/')}/{test_cls}.java"
    body = _archunit_class(module_pkg, test_cls, layout.base_fqn, [(test, {"static:noClasses"}, "")])
    left = f"; {len(remaining)} remaining user(s) excepted by name until migrated" if remaining else "; passes today"
    return Guardrail(m["id"], m["title"], "ArchUnit", _file_name(m["id"], ".java"), f"ArchUnit: ban {what}{left}",
                     f"decision: {m['title']} is {m['status']} ({m['facts']['old_a']} -> {m['facts']['old_b']} old uses) and no rule locks it yet",
                     f"new test {target} (passes today; remove an exception once that class is migrated)", body, target, None, body)


def remaining_old_api_users(snap, mid: str) -> list[str]:
    """Classes that still USE the old API in code (mentions in comments/javadoc are no bytecode dependency)."""
    spec = next(x for x in decisions.MIGRATIONS if x[0] == mid)
    rx = re.compile(spec[2], re.M)
    out = []
    for p, b in sorted(snap.blobs.items()):
        sf = snap.files.get(p)
        if snap.roles.get(p) != "prod" or not p.endswith(spec[4]) or sf is None or not rx.search(_COMMENT.sub(" ", b.decode("utf-8", "replace"))):
            continue
        stem = p.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        out.append(f"{sf.package}.{stem}" if sf.package else stem)
    return out


# ---------------------------------------------------------------- build manifests (Keycloak Maven, n8n turbo boundaries)

def build_manifest_guardrail(f: dict, facts: dict, man, read_texts) -> Guardrail | None:
    rule = str(facts.get("rule", "")).split(":", 1)[0]
    ua = next((u for u in man.units if u.name == facts.get("from_unit")), None)
    ub = next((u for u in man.units if u.name == facts.get("target_module")), None)
    if ua is None or ub is None:
        return None
    if rule == "transitive-only" and man.kind == "maven":
        return build_maven_dependency_guardrail(f, facts, ua, ub, read_texts([ub.manifest, ua.manifest, "pom.xml"]))
    if rule == "undeclared-dependency" and man.kind == "npm":
        return build_npm_dependency_guardrail(f, facts, ua, ub)
    if rule == "leaves-package" and man.kind == "npm":
        return build_npm_leaves_package_guardrail(f, facts, ua, ub)
    return None


def maven_dependency_block(group_id: str, artifact_id: str, needs_version: bool, indent: str = "        ") -> str:
    lines = ["<dependency>", f"    <groupId>{group_id}</groupId>", f"    <artifactId>{artifact_id}</artifactId>"]
    if needs_version:
        lines.append("    <version>${project.version}</version>")
    lines.append("</dependency>")
    return "\n".join(indent + ln for ln in lines) + "\n"


def maven_group_id(pom_text: str) -> str:
    pom = re.sub(r"<parent>.*?</parent>", "", pom_text, flags=re.S)
    pom = re.sub(r"<(dependencies|dependencyManagement|build|profiles)>.*?</\1>", "", pom, flags=re.S)
    own = re.search(r"<groupId>\s*([\w.-]+)\s*</groupId>", pom)
    parent = re.search(r"<parent>.*?<groupId>\s*([\w.-]+)\s*</groupId>", pom_text, flags=re.S)
    return own.group(1) if own else parent.group(1) if parent else ""


def is_version_managed(root_pom: str, artifact_id: str) -> bool:
    dm = re.search(r"<dependencyManagement>(.*?)</dependencyManagement>", root_pom or "", flags=re.S)
    return bool(dm and re.search(rf"<artifactId>\s*{re.escape(artifact_id)}\s*</artifactId>", dm.group(1)))


def project_dependencies_line(pom_text: str) -> tuple[int, str] | None:
    """(line, indentation) of the project's own <dependencies>, skipping those inside dependencyManagement/build/profiles."""
    for m in re.finditer(r"^([ \t]*)<dependencies>", pom_text, flags=re.M):
        before = pom_text[: m.start()]
        if all(before.count(f"<{t}>") == before.count(f"</{t}>") for t in ("dependencyManagement", "build", "profiles")):
            return before.count("\n") + 1, m.group(1)
    return None


def build_maven_dependency_guardrail(f: dict, facts: dict, ua, ub, texts: dict) -> Guardrail | None:
    """texts: pom.xml texts of the importer, the target and the root pom (version management)."""
    gid = maven_group_id(texts.get(ub.manifest, ""))
    if not gid:
        return None
    at = project_dependencies_line(texts.get(ua.manifest, ""))
    indent = (at[1] if at else "    ") + "    "
    block = maven_dependency_block(gid, ub.name, not is_version_managed(texts.get("pom.xml", ""), ub.name), indent)
    has_deps = at is not None
    specs = list(dict.fromkeys(s.split(" -> ", 1)[1] for s in facts.get("specs") or [] if " -> " in s))
    alt = f" Or remove the {facts.get('import_lines', len(specs))} import line(s) of {ub.name} (e.g. {', '.join(specs[:2])})." if specs else ""
    where = (f"{ua.manifest}, inside <dependencies> (after line {at[0]})" if has_deps else f"{ua.manifest}, in a new <dependencies> section")
    body = block if has_deps else "    <dependencies>\n" + block + "    </dependencies>\n"
    return Guardrail(f["id"], f["title"], "pom.xml", _file_name(f["id"], ".xml"),
                     f"pom.xml: declare {gid}:{ub.name} in {ua.manifest}", witness_text(f), where + "." + alt, body, ua.manifest,
                     at[0] if has_deps else None, block if has_deps else "")


def _baseline_entries(facts: dict, rule: str) -> list[str]:
    return [f"{s} [{rule}]" for s in facts.get("specs") or []]


def build_npm_dependency_guardrail(f: dict, facts: dict, ua, ub) -> Guardrail:
    body = {"dependencies": {ub.name: "workspace:*"},
            "must_not_be_added_to_.boundaries-baseline.json": _baseline_entries(facts, "undeclared-dependency")}
    return Guardrail(f["id"], f["title"], "package.json", _file_name(f["id"], ".json"),
                     f"package.json: add \"{ub.name}\": \"workspace:*\" to {ua.manifest}", witness_text(f),
                     f"{ua.manifest} \"dependencies\" (line {ua.deps_line}); do not freeze these imports in .boundaries-baseline.json",
                     json.dumps(body), ua.manifest, ua.deps_line, f'    "{ub.name}": "workspace:*",\n')


def build_npm_leaves_package_guardrail(f: dict, facts: dict, ua, ub) -> Guardrail | None:
    specs = [s.split(" -> ", 1) for s in facts.get("specs") or [] if " -> " in s]
    if not specs:
        return None
    body = {"replace_imports": [{"file": a, "import": spec, "use": ub.name} for a, spec in specs],
            "must_not_be_added_to_.boundaries-baseline.json": _baseline_entries(facts, "leaves-package")}
    if ub.name not in ua.deps:
        body["dependencies"] = {ub.name: "workspace:*"}
    return Guardrail(f["id"], f["title"], "turbo boundaries", _file_name(f["id"], ".json"),
                     f"turbo boundaries: import '{ub.name}' instead of {len(specs)} relative path(s) into it; keep them out of the baseline",
                     witness_text(f), f"the importing files in {ua.root or '/'}"
                     + ("" if ub.name in ua.deps else f", plus the dependency in {ua.manifest}") + "; never add the entries to .boundaries-baseline.json",
                     json.dumps(body), "", None, "")


# ---------------------------------------------------------------- output

def write_guardrail_files(out: Path, guards: list[Guardrail]) -> None:
    d = out / OUT_DIR
    d.mkdir(parents=True, exist_ok=True)
    for g in guards:
        (d / g.file_name).write_text(g.render())
    (d / "guardrails.md").write_text(index_markdown(guards))


def index_markdown(guards: list[Guardrail]) -> str:
    L = ["# Guardrails: lock in each fix", "",
         "One ready-to-merge rule per top-ranked FIX finding (and per finishing, unlocked migration), in the repo's own "
         "enforcement mechanism. Generated from deterministic templates; findings without a fitting template get none.", ""]
    if not guards:
        return "\n".join(L + ["No finding has a fitting template in this run."]) + "\n"
    L += ["| Finding | Mechanism | Rule | File |", "|---|---|---|---|"]
    for g in guards:
        L.append(f"| {g.title.replace('|', '/')} | {g.mechanism} | {g.summary.replace('|', '/')} | [{g.file_name}]({g.file_name}) |")
    return "\n".join(L) + "\n"

