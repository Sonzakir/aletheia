"""Deterministic module passports: purpose evidence, contracts, history and change journeys."""
from __future__ import annotations

import json
import re
from bisect import bisect_right
from collections import Counter, defaultdict
from functools import lru_cache

from repojudge.core.rules import classify_edge
from repojudge.judge import docs, manifest_rules
from repojudge.judge.manifest_rules import Manifests, build_unit_lookup
from repojudge.judge.roles import JAVA_TYPE_DECL, route_lines

COMMON_NAMES = {"core", "config", "demo", "text", "exam", "api", "common", "shared", "util", "utils", "web", "model"}
MAX_SENTENCE = 300
MAX_SENTENCES = 20
MAX_DOORS = 25
MAX_JOURNEYS = 10
MAX_HOPS = 12
TS_LANGS = ("typescript", "tsx")

_FENCE = re.compile(r"^\s*(```|~~~)")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s")
_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_LINK_ONLY = re.compile(r"^(?:[-*+]\s+)?(?:!?\[[^\]]*\]\([^)]*\)[\s,;|·-]*)+$")
_LINK_REFERENCE = re.compile(r"^\[[^\]]*\]:\s")   # [id]: url, and the [//]: # (comment) idiom
_MARKDOWN_PREFIX = re.compile(r"^\s*(?:>\s*)*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+)?")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[\"'`*_(\[]?[A-Z0-9])")
_BACKTICK = re.compile(r"`([^`\n]+)`")
_MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")

_CODE_TOKEN = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|`(?:[^`\\]|\\.)*`|/\*.*?\*/|//[^\n]*', re.S)
_TS_TYPE_DECL = re.compile(r"^\s*export\s+(?:default\s+)?(?:abstract\s+)?(?:class|interface|enum)\s+\w+")
_SPRING_CONTROLLER = re.compile(r"@(RestController|Controller)\b")
_SPRING_METHOD = re.compile(r"@(Get|Post|Put|Delete|Patch|Request)Mapping\b")
_REQUEST_METHOD = re.compile(r"RequestMethod\.(GET|POST|PUT|DELETE|PATCH)\b")
_JAXRS_IMPORT = re.compile(r"^\s*import\s+(?:jakarta|javax)\.ws\.rs\.", re.M)
_JAXRS_VERB = re.compile(r"^\s*@(GET|POST|PUT|DELETE|PATCH)\b(?!\s*\()")
_TS_CONTROLLER = re.compile(r"@RestController\s*\(")
_TS_METHOD = re.compile(r"^\s*@(Get|Post|Put|Patch|Delete)\s*(?=\()")
_NAMED_ROUTE = re.compile(r"\b(?:path|value)\s*=\s*")
_OTHER_ATTRIBUTE = re.compile(r"\w+\s*=(?!=)")
_ROUTE_TERM = re.compile(r"""\s*(?:(["'`])(.*?)\1|([A-Za-z_][\w.]*))""", re.S)
_CONCAT = re.compile(r"\s*\+")
_PATH_VARIABLE_REGEX = re.compile(r"\{(\w+):[^/]*\}")
_MEMBER_START = re.compile(r"^\s*(?:public|protected|private|static|final|abstract|synchronized|default)\b")


def build_module_passports(repo: str, sa, sb, births: list[dict], manifests: Manifests,
                           findings: list[dict], show_authors: bool = False) -> list[dict]:
    """Build one sorted, JSON-ready passport per declared server module or manifest package."""
    ownership = build_module_ownership(sa, sb, manifests)
    doc_blobs = docs._doc_blobs(repo, sb.sha)  # docs.py has no public reader; doc_rules() keeps only rule sentences
    evidence = dict(
        governance=parse_governance_feature_table(doc_blobs),
        sentences=build_doc_sentences(doc_blobs),
        descriptions=read_manifest_descriptions(repo, sb.sha, manifests) if ownership["source"] == "manifest" else {},
        rules=find_rule_of_each_module(sb, ownership),
        edges=build_module_edges(sb, ownership["b"]),
        births={d["module"]: d for d in births},
        files_a=Counter(ownership["a"].get(p) for p in sa.prod()),
    )
    files_by_module = group_files_by_module(sb.prod(), ownership["b"])
    passports = [build_passport(sb, module, files_by_module.get(module, []), ownership, manifests, evidence,
                                findings, show_authors) for module in ownership["modules"]]
    return sorted(passports, key=lambda p: p["module"])


def build_passport(sb, module: str, files: list[str], ownership: dict, manifests: Manifests, evidence: dict,
                   findings: list[dict], show_authors: bool) -> dict:
    """One passport: the packet (LLM input, never a person's name) plus display-only fields."""
    governance = find_governance_row(module, evidence["governance"])
    alias = governance["feature"] if governance else None
    doors = find_front_doors(sb, files)
    edges = edge_facts(module, evidence["edges"])
    map_module = find_map_module(sb, module, files, ownership)
    packet = dict(
        module=module,
        manifest_description=evidence["descriptions"].get(module),
        governance={k: governance[k] for k in ("file", "line", "feature")} if governance else None,
        doc_sentences=find_doc_sentences(evidence["sentences"], module, alias),
        front_doors=doors[:MAX_DOORS],
        classes=class_facts(sb, files),
        edges=edges,
        contract=build_contract(module, ownership, manifests, evidence["rules"]),
        birth=build_birth(module, files, ownership, evidence["births"]),
        files=dict(a=evidence["files_a"].get(module, 0), b=len(files)),
        change_journeys=build_change_journeys(sb, doors, ownership["b"]),
    )
    return dict(module=module, map_module=map_module, packet=packet, purpose=None, rung="none", quote=None,
                maintainer=governance["maintainer"] if governance and show_authors else None,
                findings=find_module_findings(findings, set(files), {module, map_module}),
                size=dict(files=len(files), loc=sum(sb.files[p].loc for p in files)),
                imported_by=edges["imported_by"])


def group_files_by_module(paths: list[str], owner: dict[str, str]) -> dict[str, list[str]]:
    grouped = defaultdict(list)
    for path in sorted(paths):
        if owner.get(path):
            grouped[owner[path]].append(path)
    return grouped


# ---- ownership: declared server modules (ArchUnit) or manifest build units -----------------------------------------

def build_module_ownership(sa, sb, manifests: Manifests) -> dict:
    """Artemis has an npm workspace for its web client, but its ArchUnit tests declare the server modules that govern
    the judged architecture. Repositories without such tests (Keycloak/n8n) use their build units."""
    if is_manifest_ownership(sb, manifests):
        return build_manifest_ownership(sa, sb, manifests)
    return build_declared_ownership(sa, sb)


def is_manifest_ownership(sb, manifests: Manifests) -> bool:
    return manifests.is_usable() and not has_declared_server_modules(sb)


def has_declared_server_modules(sb) -> bool:
    return sb.rules.source == "declared" and len(find_server_modules(sb)) >= 3


def find_server_modules(snap) -> list[str]:
    return sorted({m for p, m in snap.declared.items() if snap.roles.get(p) == "prod" and m.startswith("server/")})


def build_manifest_ownership(sa, sb, manifests: Manifests) -> dict:
    unit_of = build_unit_lookup(manifests.units)
    own_b = {p: u.name for p in sb.prod() if (u := unit_of(p)) is not None}
    own_a = {p: u.name for p in sa.prod() if (u := unit_of(p)) is not None}
    return dict(source="manifest", a=own_a, b=own_b, modules=sorted(set(own_b.values())))


def build_declared_ownership(sa, sb) -> dict:
    server = find_server_modules(sb)
    modules = server if len(server) >= 3 else sorted({sb.declared[p] for p in sb.prod()})
    return dict(source="declared", a={p: sa.declared[p] for p in sa.prod()}, b={p: sb.declared[p] for p in sb.prod()},
                modules=modules)


def find_map_module(sb, module: str, files: list[str], ownership: dict) -> str:
    """The declared/folder module the Judge map and findings use; for a build unit its most common declared module."""
    if ownership["source"] == "declared":
        return module
    counts = Counter(sb.declared[p] for p in files if p in sb.declared)
    return min(counts, key=lambda m: (-counts[m], m)) if counts else module


# ---- governance: only the Feature / Module table; maintainers never enter the packet ------------------------------

def parse_governance_feature_table(doc_blobs: dict[str, str]) -> list[dict]:
    rows = []
    for path, text in sorted(doc_blobs.items()):
        if "governance" in path.lower():
            rows += read_feature_table_rows(path, text)
    return rows


def read_feature_table_rows(path: str, text: str) -> list[dict]:
    """Rows of every markdown table whose header row names a module ("Feature / Module"); Role/Goal tables are skipped."""
    rows, in_table, is_module_table = [], False, False
    for line_no, raw in enumerate(text.split("\n"), 1):
        if not raw.lstrip().startswith("|"):
            in_table = False
            continue
        cells = split_table_cells(raw)
        if not in_table:
            in_table, is_module_table = True, any("module" in c.lower() for c in cells)
            continue
        if is_module_table and cells[0] and not is_separator_row(cells):
            rows.append(dict(feature=cells[0], maintainer=read_maintainer(cells), file=path, line=line_no))
    return rows


def split_table_cells(raw: str) -> list[str]:
    return [c.strip() for c in raw.strip().strip("|").split("|")]


def is_separator_row(cells: list[str]) -> bool:
    return all(set(c) <= {"-", ":", " "} for c in cells)


def read_maintainer(cells: list[str]) -> str | None:
    if len(cells) < 2:
        return None
    return _MARKDOWN_LINK.sub(r"\1", cells[1]).strip() or None


def find_governance_row(module: str, rows: list[dict]) -> dict | None:
    name = re.sub(r"[^a-z0-9]", "", module_short_name(module).lower())
    singular = name.removesuffix("s")
    candidates = [r for r in rows if singular == re.sub(r"[^a-z0-9]", "", r["feature"].lower()).removesuffix("s") or
                  singular in {w.removesuffix("s") for w in re.findall(r"[a-z0-9]+", r["feature"].lower())}]
    if not candidates:
        candidates = [r for r in rows if name and name in re.sub(r"[^a-z0-9]", "", r["feature"].lower())]
    return min(candidates, key=lambda r: (len(r["feature"]), r["file"], r["line"])) if candidates else None


def module_short_name(module: str) -> str:
    return module.split("/", 1)[-1]


# ---- doc sentences: wrapped lines joined into paragraphs, then split on sentence ends ------------------------------

def build_doc_sentences(doc_blobs: dict[str, str]) -> list[dict]:
    """Every prose sentence of the docs as {file, line, text}, in (file, line) order."""
    sentences = []
    for path, text in sorted(doc_blobs.items()):
        for paragraph in read_paragraphs(blank_front_matter(text)):
            sentences += split_paragraph_sentences(path, paragraph)
    return sentences


def blank_front_matter(text: str) -> str:
    """A leading '---' block (MDX/Jekyll metadata) becomes empty lines, so line numbers stay."""
    if not text.startswith("---\n"):
        return text
    end = text.find("\n---", 4)
    return text if end < 0 else "\n" * text.count("\n", 0, end + 4) + text[end + 4:]


def read_paragraphs(text: str) -> list[list[tuple[int, str]]]:
    """Paragraphs as (line, text) pieces; blank lines, headings, list items, table rows and code fences end one."""
    paragraphs, current, in_fence = [], [], False
    for line_no, raw in enumerate(text.split("\n"), 1):
        kind = classify_doc_line(raw, in_fence)
        in_fence = in_fence != (kind == "fence")
        if kind != "prose" and current:
            paragraphs.append(current)
            current = []
        if kind in ("prose", "heading", "list"):
            current.append((line_no, strip_markdown_prefix(raw)))
        if kind == "heading":
            paragraphs.append(current)
            current = []
    if current:
        paragraphs.append(current)
    return paragraphs


def classify_doc_line(raw: str, in_fence: bool) -> str:
    stripped = raw.strip()
    if _FENCE.match(raw):
        return "fence"
    if in_fence:
        return "code"
    if not stripped:
        return "blank"
    if stripped.startswith("|"):
        return "table"
    if stripped.startswith(("<", ":::", "import ", "export ")):
        return "markup"
    if _LINK_ONLY.match(stripped) or _LINK_REFERENCE.match(stripped):
        return "link"
    if _HEADING.match(raw):
        return "heading"
    if _LIST_ITEM.match(raw):
        return "list"
    return "prose"


def strip_markdown_prefix(raw: str) -> str:
    return re.sub(r"\s+", " ", _MARKDOWN_PREFIX.sub("", raw, count=1)).strip()


def split_paragraph_sentences(path: str, pieces: list[tuple[int, str]]) -> list[dict]:
    """Sentences of one paragraph; `line` is the line the sentence starts on; text capped at MAX_SENTENCE chars."""
    starts, text = [], ""
    for _, piece in pieces:
        text += " " if text else ""
        starts.append(len(text))
        text += piece
    bounds = [(m.start(), m.end()) for m in _SENTENCE_END.finditer(text)] + [(len(text), len(text))]
    sentences, begin = [], 0
    for end, next_begin in bounds:
        sentence = text[begin:end].strip()
        if len(sentence) >= 20:
            line = pieces[bisect_right(starts, begin) - 1][0]
            sentences.append(dict(file=path, line=line, text=sentence[:MAX_SENTENCE]))
        begin = next_begin
    return sentences


def find_doc_sentences(sentences: list[dict], module: str, alias: str | None, limit: int = MAX_SENTENCES) -> list[dict]:
    """Up to `limit` sentences naming the module, defining ones kept first; returned in (file, line) order."""
    found = [s for s in sentences if is_sentence_naming_module(s["text"], module, alias)]
    kept = sorted(found, key=lambda s: (not is_defining_sentence(s, module, alias), s["file"], s["line"]))[:limit]
    return sorted(kept, key=lambda s: (s["file"], s["line"]))


def is_defining_sentence(sentence: dict, module: str, alias: str | None) -> bool:
    """Opens with the module's name or alias ("Deimos is ..."), or sits in a doc file named after the module."""
    names = {module_short_name(module).lower()} | ({alias.lower()} if alias else set())
    opening = sentence["text"].lower().lstrip("*_`\"' ")
    stem = sentence["file"].rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
    return any(opening.startswith(n) for n in names) or module_short_name(module).lower() in re.split(r"[^a-z0-9]+", stem)


def is_sentence_naming_module(text: str, module: str, alias: str | None = None) -> bool:
    """A sentence names a module by its name or governance alias; a common word (core, config, ...) counts only
    with a path (`artemis/<m>/`, `x/<m>/y`), a backtick token `<m>` / `<m>/...`, or the governance alias."""
    name = module_short_name(module).lower()
    low = text.lower()
    if not has_name_mention(low, name, alias):
        return False
    if name not in COMMON_NAMES:
        return True
    return has_path_mention(low, name) or has_backtick_mention(text, name, module) or has_alias_mention(low, name, alias)


def has_name_mention(low: str, name: str, alias: str | None) -> bool:
    variants = {name, name.replace("-", " ")} | ({alias.lower()} if alias else set())
    return any(v and v in low and build_word_pattern(v).search(low) for v in variants)


@lru_cache(maxsize=4096)
def build_word_pattern(word: str) -> re.Pattern:
    return re.compile(rf"(?<![\w-]){re.escape(word)}(?![\w-])")


def has_path_mention(low: str, name: str) -> bool:
    tokens = (t.strip("`'\"()[]{}<>,;:.") for t in low.split())
    return any(f"/{name}/" in t or t.endswith(f"artemis/{name}") for t in tokens)


def has_backtick_mention(text: str, name: str, module: str) -> bool:
    allowed = {name, module.lower()}
    tokens = (t.strip().lower() for t in _BACKTICK.findall(text))
    return any(t in allowed or any(t.startswith(a + "/") for a in allowed) for t in tokens)


def has_alias_mention(low: str, name: str, alias: str | None) -> bool:
    return bool(alias) and alias.lower() != name and build_word_pattern(alias.lower()).search(low) is not None


# ---- manifest descriptions (rung 1) --------------------------------------------------------------------------------

def read_manifest_descriptions(repo: str, sha: str, manifests: Manifests) -> dict[str, dict]:
    texts = manifest_rules._read_texts(repo, sha, [u.manifest for u in manifests.units])  # one batched git cat-file
    if manifests.kind == "npm":
        return read_npm_descriptions(manifests.units, texts)
    return read_maven_descriptions(manifests.units, texts)


def read_npm_descriptions(units: list, texts: dict[str, str]) -> dict[str, dict]:
    out = {}
    for unit in units:
        text = texts.get(unit.manifest, "")
        try:
            description = json.loads(text).get("description")
        except (json.JSONDecodeError, AttributeError):
            description = None
        if isinstance(description, str) and is_informative_description(description, unit.name):
            out[unit.name] = dict(text=description.strip(), file=unit.manifest, line=find_line_of(text, '"description"'))
    return out


def read_maven_descriptions(units: list, texts: dict[str, str]) -> dict[str, dict]:
    out = {}
    for unit in units:
        text = texts.get(unit.manifest, "")
        m = re.search(r"<description>\s*([^<]+?)\s*</description>", text, re.S)
        description = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
        if is_informative_description(description, unit.name):
            out[unit.name] = dict(text=description, file=unit.manifest, line=find_line_of(text, "<description>"))
    return out


def is_informative_description(description: str, unit_name: str) -> bool:
    return bool(description.strip()) and normalize_artifact(description) != normalize_artifact(unit_name)


def find_line_of(text: str, needle: str) -> int:
    return text.count("\n", 0, max(text.find(needle), 0)) + 1


def normalize_artifact(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower()).removesuffix("module").removesuffix("package")


# ---- edges and contract ---------------------------------------------------------------------------------------------

def build_module_edges(sb, owner: dict[str, str]) -> dict:
    """(module a, module b) -> import lines, importing files and rule breaks, over all production imports.
    Not antipatterns.module_graph: that graph keeps only imports into service/repository/controller classes, drops
    sanctioned ones, keys on declared modules (not build units) and has no files or lines per edge."""
    edges = defaultdict(lambda: dict(lines=0, files=set(), breaks=[]))
    for (src, dst), lines in sorted(sb.model.edge_lines.items()):
        a, b = owner.get(src), owner.get(dst)
        if not a or not b or a == b or sb.roles.get(src) != "prod" or sb.roles.get(dst) != "prod":
            continue
        row = edges[(a, b)]
        row["lines"] += len(lines)
        row["files"].add(src)
        status, source, detail = classify_edge(sb.rules, sb.model.files[src], sb.model.files[dst])
        if status == "violation":
            row["breaks"].append(dict(file=src, line=min(lines), target=dst, source=source, detail=detail))
    return edges


def edge_facts(module: str, edges: dict) -> dict:
    outgoing = [dict(module=b, lines=d["lines"], files=len(d["files"]), rule_breaks=d["breaks"][:8])
                for (a, b), d in edges.items() if a == module]
    incoming = [dict(module=a, lines=d["lines"], files=len(d["files"])) for (a, b), d in edges.items() if b == module]
    key = lambda d: (-d["lines"], d["module"])
    return dict(out=sorted(outgoing, key=key), incoming=sorted(incoming, key=key), imported_by=len(incoming))


def find_rule_of_each_module(sb, ownership: dict) -> dict:
    """module -> the ArchUnit ModuleRule whose package holds most of the module's java files (declared ownership only)."""
    if ownership["source"] != "declared" or not sb.rules.modules:
        return {}
    rule_of_package, votes = {}, defaultdict(Counter)
    for path, module in ownership["b"].items():
        source = sb.files.get(path)
        if source is None or source.lang != "java" or not source.package:
            continue
        if source.package not in rule_of_package:
            rule_of_package[source.package] = next((r for r in sb.rules.modules if is_in_package(source.package, r.package)), None)
        rule = rule_of_package[source.package]
        if rule is not None:
            votes[rule.package][module] += 1
    by_package = {r.package: r for r in sb.rules.modules}
    return {min(c, key=lambda m: (-c[m], m)): by_package[package] for package, c in sorted(votes.items())}


def is_in_package(package: str, base: str) -> bool:
    return package == base or package.startswith(base + ".")


def build_contract(module: str, ownership: dict, manifests: Manifests, rules: dict) -> dict:
    """Same source as the ownership: build-unit dependencies, or the team's ArchUnit module rules."""
    if ownership["source"] == "manifest":
        return build_manifest_contract(module, ownership, manifests)
    return build_declared_contract(module, ownership, rules)


def build_manifest_contract(module: str, ownership: dict, manifests: Manifests) -> dict:
    unit = next((u for u in manifests.units if u.name == module), None)
    may = sorted(unit.deps) if unit else []
    return dict(source=manifests.kind, may_use=may, must_not_use=sorted(set(ownership["modules"]) - set(may) - {module}),
                declared_at=dict(file=unit.manifest, line=unit.deps_line) if unit else None)


def build_declared_contract(module: str, ownership: dict, rules: dict) -> dict:
    """may_use: the sub-packages the rule opens across modules; must_not_use: the other modules whose own ArchUnit rule
    closes everything else."""
    rule = rules.get(module)
    if rule is None:
        return dict(source="convention", may_use=[], must_not_use=[])
    guarded = sorted(m for m in rules if m != module and m in ownership["modules"] and module_short_name(m) not in rule.allowed)
    return dict(source="declared", may_use=list(rule.allowed), must_not_use=guarded,
                meaning=f"cross-module access only through the {', '.join(rule.allowed)} sub-packages",
                ignored=list(rule.ignored), declared_at=dict(file=rule.file, line=rule.line))


# ---- birth and classes ----------------------------------------------------------------------------------------------

def build_birth(module: str, files: list[str], ownership: dict, births: dict[str, dict]) -> dict:
    d = births.get(module)
    if d:
        return dict(status=d["status"], parent=d["facts"].get("parent"), first_date=d["facts"].get("first_date"),
                    first_commit=d["facts"].get("first_commit"), pr=d["facts"].get("pr"))
    existed = any(m == module for m in ownership["a"].values())
    return dict(status="existed" if existed else "new", parent=None, first_date=None, first_commit=None, pr=None)


def class_facts(sb, files: list[str]) -> dict:
    entities = [p for p in files if p in sb.classes and sb.classes[p].kind == "entity"][:20]
    top = sorted((p for p in files if p in sb.classes), key=lambda p: (-sb.classes[p].fan_in, p))[:5]
    return dict(entities=[dict(name=basename(p), file=p, line=find_declaration_line_of_file(sb, p)) for p in entities],
                top_fan_in=[dict(name=basename(p), file=p, line=find_declaration_line_of_file(sb, p),
                                 fan_in=sb.classes[p].fan_in) for p in top])


def find_declaration_line_of_file(sb, path: str) -> int:
    blob = getattr(sb, "blobs", {}).get(path)
    if blob is None:
        return 1
    return find_type_declaration_line(blob.decode("utf-8", "replace").split("\n")) or 1


def find_type_declaration_line(lines: list[str]) -> int:
    """1-based line of the first real type declaration (comment lines start with * or //, so never match); 0 if none."""
    return next((i for i, ln in enumerate(lines, 1) if JAVA_TYPE_DECL.match(ln) or _TS_TYPE_DECL.match(ln)), 0)


# ---- front doors: Spring, JAX-RS (Keycloak) and TypeScript decorators (n8n) ----------------------------------------

def find_front_doors(sb, files: list[str]) -> list[dict]:
    """Every endpoint declared in the module's files, sorted by (path, method, file, line)."""
    doors = [door for path in files for door in find_file_front_doors(sb, path)]
    return sorted(doors, key=lambda d: (d["path"], d["method"], d["file"], d["line"]))


def find_file_front_doors(sb, path: str) -> list[dict]:
    source, blob = sb.files.get(path), sb.blobs.get(path)
    if source is None or blob is None or source.lang not in ("java",) + TS_LANGS:
        return []
    text = blob.decode("utf-8", "replace")
    if not has_route_marker(text):
        return []
    code = blank_comments(text)
    for is_style, find_routes in ROUTE_STYLES:
        routes = find_routes(path, code) if is_style(sb, path, code) else []
        if routes:
            return routes
    return []


def has_route_marker(text: str) -> bool:
    return "Mapping" in text or "@Path" in text or "@RestController" in text


def blank_comments(text: str) -> str:
    """Comments become spaces (newlines kept, so line numbers stay); string literals stay as they are."""
    return _CODE_TOKEN.sub(lambda m: m.group(0) if m.group(0)[0] in "\"'`" else re.sub(r"[^\n]", " ", m.group(0)), text)


def is_spring_controller(sb, path: str, code: str) -> bool:
    info = sb.classes.get(path)
    return sb.files[path].lang == "java" and ((info is not None and info.kind == "controller") or
                                              _SPRING_CONTROLLER.search(code) is not None)


def is_jaxrs_resource(sb, path: str, code: str) -> bool:
    return sb.files[path].lang == "java" and _JAXRS_IMPORT.search(code) is not None and \
        any(_JAXRS_VERB.match(line) for line in code.split("\n"))


def is_ts_rest_controller(sb, path: str, code: str) -> bool:
    return sb.files[path].lang in TS_LANGS and _TS_CONTROLLER.search(code) is not None


def find_spring_routes(path: str, code: str) -> list[dict]:
    """@RequestMapping on the class = base path; @Get/Post/Put/Delete/Patch/RequestMapping on a method = endpoint."""
    lines = code.split("\n")
    declaration = find_type_declaration_line(lines)
    base = read_annotation_route("\n".join(lines[:declaration]), "@RequestMapping")
    doors = []
    for line_no in route_lines(code):
        window = "\n".join(lines[line_no - 1: line_no + 5])
        m = _SPRING_METHOD.search(window)
        if not m:
            continue
        args = read_parenthesised(window, m.end())
        method = read_request_method(args) if m.group(1) == "Request" else m.group(1).upper()
        doors.append(make_door(method, join_route(base, parse_route_argument(args)), path, line_no))
    return doors


def read_request_method(args: str) -> str:
    m = _REQUEST_METHOD.search(args)
    return m.group(1) if m else "ANY"


def find_jaxrs_routes(path: str, code: str) -> list[dict]:
    """@Path on the class = base path; @GET/@POST/... on a method = endpoint, joined with that method's own @Path."""
    lines = code.split("\n")
    declaration = find_type_declaration_line(lines)
    base = read_annotation_route("\n".join(lines[:declaration]), "@Path")
    doors = []
    for index in range(declaration, len(lines)):
        m = _JAXRS_VERB.match(lines[index])
        if m:
            own = read_annotation_route(read_annotation_block(lines, index, declaration), "@Path")
            doors.append(make_door(m.group(1), join_route(base, own), path, index + 1))
    return doors


def read_annotation_block(lines: list[str], index: int, declaration: int) -> str:
    """The annotation lines around lines[index], from the previous member's end down to the method signature."""
    top = index
    while top - 1 >= declaration and lines[top - 1].strip() and not lines[top - 1].rstrip().endswith(("}", ";", "{")):
        top -= 1
    bottom = index
    while bottom + 1 < len(lines) and lines[bottom + 1].strip() and not _MEMBER_START.match(lines[bottom + 1]) \
            and not lines[bottom + 1].rstrip().endswith(("{", ";")):
        bottom += 1
    return "\n".join(lines[top: bottom + 1])


def find_ts_decorator_routes(path: str, code: str) -> list[dict]:
    """@RestController('/x') on the class = base path; @Get('/y') / @Post / @Put / @Patch / @Delete = endpoint."""
    lines = code.split("\n")
    base = read_annotation_route(code, "@RestController")
    doors = []
    for index, line in enumerate(lines):
        m = _TS_METHOD.match(line)
        if m:
            window = "\n".join(lines[index: index + 6])
            route = parse_route_argument(read_parenthesised(window, m.end()))
            doors.append(make_door(m.group(1).upper(), join_route(base, route), path, index + 1))
    return doors


def read_annotation_route(text: str, annotation: str) -> str:
    m = re.search(re.escape(annotation) + r"(?=\s*\()", text)
    return parse_route_argument(read_parenthesised(text, m.end())) if m else ""


def read_parenthesised(text: str, pos: int) -> str:
    """Inside of the parenthesis that opens at or right after `pos` ('' when none follows)."""
    rest = text[pos:]
    if not rest.lstrip().startswith("("):
        return ""
    start = pos + rest.index("(") + 1
    depth = 1
    for i in range(start, min(len(text), start + 2000)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if depth == 0:
            return text[start:i]
    return text[start:start + 2000]


def parse_route_argument(args: str) -> str:
    """Route of ("x"), (path = "x"), (value = "x") or ({"a", "b"}) (first entry); "a/" + X + "/b" -> "a/{X}/b";
    a path variable's regex is dropped ({login:...} -> {login}); '' when no route argument is given."""
    named = _NAMED_ROUTE.search(args)
    expr = (args[named.end():] if named else args).lstrip().removeprefix("{")
    if not named and _OTHER_ATTRIBUTE.match(expr):
        return ""
    parts, pos = [], 0
    while (term := _ROUTE_TERM.match(expr, pos)) is not None:
        parts.append(term.group(2) if term.group(1) else "{" + term.group(3).rsplit(".", 1)[-1] + "}")
        plus = _CONCAT.match(expr, term.end())
        if plus is None:
            break
        pos = plus.end()
    return _PATH_VARIABLE_REGEX.sub(r"{\1}", "".join(parts))


def make_door(method: str, route: str, path: str, line: int) -> dict:
    return dict(method=method, path=route, controller=basename(path), file=path, line=line)


def join_route(base: str, path: str) -> str:
    return "/".join(x.strip("/") for x in (base, path) if x.strip("/")) or "/"


ROUTE_STYLES = ((is_spring_controller, find_spring_routes), (is_jaxrs_resource, find_jaxrs_routes),
                (is_ts_rest_controller, find_ts_decorator_routes))


# ---- change journeys: one per controller file, two import hops, grouped by module ---------------------------------

def build_change_journeys(sb, doors: list[dict], owner: dict[str, str], limit: int = MAX_JOURNEYS) -> list[dict]:
    """One journey per controller file (most endpoints first): where a task enters and which modules it crosses."""
    by_file = defaultdict(list)
    for door in doors:
        by_file[door["file"]].append(door)
    journeys = [build_controller_journey(sb, path, file_doors, owner) for path, file_doors in sorted(by_file.items())]
    return sorted(journeys, key=lambda j: (-len(j["endpoints"]), j["file"]))[:limit]


def build_controller_journey(sb, path: str, doors: list[dict], owner: dict[str, str]) -> dict:
    endpoints = sorted(doors, key=lambda d: (d["line"], d["path"], d["method"]))
    first = endpoints[0]
    return dict(controller=first["controller"], file=path,
                endpoint={k: first[k] for k in ("method", "path", "file", "line", "controller")},
                endpoints=[{k: d[k] for k in ("method", "path", "file", "line")} for d in endpoints],
                modules=group_hops_by_module(find_two_hop_imports(sb, path, owner)))


def find_two_hop_imports(sb, start: str, owner: dict[str, str]) -> list[dict]:
    graph = sb.model.file_graph
    first = [d for d in sorted(graph.successors(start)) if sb.roles.get(d) == "prod"] if start in graph else []
    hops = [journey_hop(sb, start, dst, 1, owner) for dst in first]
    for middle in first:
        if middle in graph:
            hops += [journey_hop(sb, middle, dst, 2, owner) for dst in sorted(graph.successors(middle))
                     if sb.roles.get(dst) == "prod"]
    return list({(h["depth"], h["from_file"], h["to_file"]): h for h in hops}.values())


def group_hops_by_module(hops: list[dict]) -> list[dict]:
    grouped = defaultdict(list)
    for h in sorted(hops, key=lambda x: (x["depth"], str(x["module"]), x["from_file"], x["to_file"])):
        grouped[h["module"]].append(h)
    return [dict(module=m, hops=hs[:MAX_HOPS]) for m, hs in sorted(grouped.items(), key=lambda kv: str(kv[0]))]


def journey_hop(sb, src: str, dst: str, depth: int, owner: dict[str, str]) -> dict:
    return dict(depth=depth, module=owner.get(dst, sb.declared.get(dst)), from_file=src, to_file=dst,
                file=src, line=min(sb.model.edge_lines.get((src, dst), [1])))


# ---- findings -------------------------------------------------------------------------------------------------------

def find_module_findings(findings: list[dict], files: set[str], names: set[str]) -> list[dict]:
    """Findings whose main file lies in this module, or whose `module` is this module / its map module."""
    mine = [f for f in findings if read_finding_location(f)[0] in files or f.get("module") in names]
    return sorted((compact_finding(f) for f in mine),
                  key=lambda f: (f["position"] is None, f["position"] or 0, str(f["id"])))


def read_finding_location(f: dict) -> tuple[str | None, int | None]:
    """(file, line) of a finding: its first evidence item, else its first file."""
    evidence = f.get("evidence") or []
    if evidence and evidence[0].get("file"):
        return evidence[0]["file"], evidence[0].get("start")
    files = f.get("files") or []
    return (files[0], None) if files else (None, None)


def compact_finding(f: dict) -> dict:
    file, line = read_finding_location(f)
    return dict({k: f.get(k) for k in ("id", "title", "position", "verdict")}, file=file, line=line)


def basename(path: str) -> str:
    return path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
