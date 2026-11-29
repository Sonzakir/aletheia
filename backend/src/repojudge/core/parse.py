"""Stage 2 - Parse (deterministic): read files at a fixed commit, extract imports + functions.

Broad, not precise: tree-sitter for imports (multi-language, error tolerant, no build),
lizard for per-function complexity. No type resolution -> calls/inheritance are not edges.
TS/JS also record the imported names and the file's exports, so the model can follow re-export
barrels (index.ts) to the file that declares a name. `.vue` single-file components are parsed
through their <script> blocks only (everything else is blanked, so lines stay the same).
"""
from __future__ import annotations

import multiprocessing
import os
import re
import subprocess
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

import lizard
from tree_sitter_language_pack import get_parser

LANG_BY_EXT = {
    ".py": "python", ".java": "java",
    ".ts": "typescript", ".mts": "typescript", ".cts": "typescript", ".tsx": "tsx",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".vue": "vue",  # parse dialect; SourceFile.lang is "typescript" (see parse_repo)
}
SKIP_PARTS = {"node_modules", "vendor", "third_party", ".venv", "venv", "__pycache__"}
# build output dirs; skipped only when no `src` segment precedes them, because Java packages
# like src/main/java/.../domain/build/ are real source (Artemis lost BuildStatus.java to this).
OUTPUT_PARTS = {"dist", "build", "target"}
SKIP_SUFFIXES = (".min.js", ".d.ts", ".d.mts", ".d.cts")  # minified bundles, type declarations
MAX_BYTES = 1_000_000  # skip giant generated files
CONFIG_MAX_BYTES = 2_000_000
PARALLEL_MIN_FILES = 200  # files per worker process below which parse_repo stays sequential (spawn costs ~1 s)
CHUNKS_PER_WORKER = 4     # several chunks per worker even out slow files
_SCRIPT = re.compile(rb"<script\b([^>]*)>(.*?)</script\s*>", re.S | re.I)
_TSX_ATTR = re.compile(rb"""\blang\s*=\s*["']?(tsx|jsx)\b""", re.I)


@dataclass
class Function:
    name: str
    start: int
    end: int
    ccn: int
    nloc: int


@dataclass
class SourceFile:
    path: str
    lang: str
    loc: int
    imports: list[tuple[str, int]] = field(default_factory=list)  # (raw import, line)
    package: str = ""  # java package
    functions: list[Function] = field(default_factory=list)
    # java only: capitalised type names used in the file (first line each). Same-package classes
    # need no import, so the resolver turns these into edges when they name a sibling class.
    type_refs: list[tuple[str, int]] = field(default_factory=list)
    # tree-sitter ERROR / missing nodes in this file (0 = clean parse); a parse-quality figure
    parse_errors: int = 0
    # ts/js only: (raw import, line) -> imported names, for named imports (`import {a, b as c}` -> ("a", "b"),
    # default -> "default"). Absent = the whole module (namespace, side-effect, dynamic, require).
    import_names: dict = field(default_factory=dict)
    # ts/js only: what this file exports (None for other languages)
    exports: TsExports | None = None


@dataclass
class TsExports:
    """Exports of one TS/JS file, for following re-export barrels."""
    local: frozenset = frozenset()                # names declared (or re-exported without a source) here
    named: dict = field(default_factory=dict)     # exported name -> (raw source, original name; "*" = namespace)
    star: tuple = ()                              # `export * from <raw>` sources, in source order


def lang_of(path: str) -> str | None:
    dirs = path.split("/")[:-1]
    if any(p in SKIP_PARTS for p in dirs):
        return None
    for i, p in enumerate(dirs):
        if p in OUTPUT_PARTS and "src" not in dirs[:i]:
            return None
    if path.endswith(SKIP_SUFFIXES):
        return None
    dot = path.rfind(".")
    return LANG_BY_EXT.get(path[dot:]) if dot >= 0 else None


def mask_vue(src: bytes) -> tuple[bytes, str]:
    """Keep only the <script> blocks of a .vue file; every other byte except newlines becomes a space,
    so line numbers and byte offsets are those of the original file. Returns (masked, grammar)."""
    out = bytearray(re.sub(rb"[^\n]", b" ", src))
    grammar = "typescript"
    for m in _SCRIPT.finditer(src):
        s, e = m.start(2), m.end(2)
        out[s:e] = src[s:e]
        if _TSX_ATTR.search(m.group(1)):
            grammar = "tsx"
    return bytes(out), grammar


def is_config(path: str) -> bool:
    """package.json, tsconfig*.json, jsconfig*.json (inputs of TS/JS module resolution)."""
    if any(p in SKIP_PARTS for p in path.split("/")[:-1]):
        return False
    name = path.rsplit("/", 1)[-1]
    return name == "package.json" or (name.endswith(".json") and name.startswith(("tsconfig", "jsconfig")))


def read_configs(repo: str, rev: str) -> dict[str, str]:
    """Module-resolution config files at `rev` (path -> text), read from git objects like read_blobs."""
    ls = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "-l", rev],
                        check=True, capture_output=True, encoding="utf-8", errors="replace").stdout
    wanted = []
    for line in ls.splitlines():
        meta, path = line.split("\t", 1)
        _mode, typ, sha, size = meta.split()
        if typ == "blob" and is_config(path) and size.isdigit() and int(size) <= CONFIG_MAX_BYTES:
            wanted.append((path, sha))
    wanted.sort()
    if not wanted:
        return {}
    proc = subprocess.run(["git", "-C", repo, "cat-file", "--batch"],
                          input="".join(f"{sha}\n" for _, sha in wanted).encode(),
                          check=True, capture_output=True)
    data, out, pos = proc.stdout, {}, 0
    for path, _sha in wanted:
        nl = data.index(b"\n", pos)
        size = int(data[pos:nl].split()[2])
        out[path] = data[nl + 1: nl + 1 + size].decode("utf-8", "replace")
        pos = nl + 1 + size + 1
    return out


def read_blobs(repo: str, rev: str) -> dict[str, bytes]:
    """All source blobs at `rev` (not the working tree -> reproducible)."""
    ls = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "-l", rev],
                        check=True, capture_output=True, encoding="utf-8", errors="replace").stdout
    wanted = []
    for line in ls.splitlines():
        meta, path = line.split("\t", 1)
        _mode, typ, sha, size = meta.split()
        if typ == "blob" and lang_of(path) and size.isdigit() and int(size) <= MAX_BYTES:
            wanted.append((path, sha))
    wanted.sort()
    if not wanted:
        return {}
    proc = subprocess.run(["git", "-C", repo, "cat-file", "--batch"],
                          input="".join(f"{sha}\n" for _, sha in wanted).encode(),
                          check=True, capture_output=True)
    data, out, pos = proc.stdout, {}, 0
    for path, _sha in wanted:
        nl = data.index(b"\n", pos)
        size = int(data[pos:nl].split()[2])
        out[path] = data[nl + 1: nl + 1 + size]
        pos = nl + 1 + size + 1
    return out


def _text(node, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode("utf-8", "replace")


def _walk(node):
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(reversed(n.children))


@dataclass
class Scan:
    """Everything one tree-sitter pass extracts from a file."""
    imports: list
    package: str
    errors: int
    import_names: dict
    exports: TsExports | None


def extract_imports(lang: str, src: bytes, refs: dict | None = None) -> tuple[list[tuple[str, int]], str]:
    """Imports + java package. If `refs` is given (java), fill it with capitalised type names -> first line."""
    s = scan_source(lang, src, refs)
    return s.imports, s.package


def _ts_import_names(n, src: bytes) -> tuple | None:
    """Names imported by one `import ... from` statement; None = the whole module."""
    clause = next((c for c in n.named_children if c.type == "import_clause"), None)
    if clause is None:
        return None  # side-effect import, `import x = require(...)`
    names = []
    for c in clause.named_children:
        if c.type == "identifier":
            names.append("default")
        elif c.type == "namespace_import":
            return None
        elif c.type == "named_imports":
            for spec in c.named_children:
                if spec.type == "import_specifier" and (nm := spec.child_by_field_name("name")) is not None:
                    names.append(_text(nm, src).strip("'\""))
    return tuple(sorted(set(names))) or None


def _decl_names(d, src: bytes) -> list[str]:
    """Names a top-level declaration introduces (`export <declaration>`)."""
    t = d.type
    if t == "ambient_declaration":  # export declare const|function|class ...
        return [x for c in d.named_children for x in _decl_names(c, src)]
    if t in ("lexical_declaration", "variable_declaration"):
        out = []
        for v in d.named_children:
            if v.type == "variable_declarator" and (nm := v.child_by_field_name("name")) is not None:
                if nm.type == "identifier":
                    out.append(_text(nm, src))
                else:  # destructuring: export const { a, b: c } = x
                    out += [_text(x, src) for x in _walk(nm)
                            if x.type in ("identifier", "shorthand_property_identifier_pattern")]
        return out
    nm = d.child_by_field_name("name")
    if nm is None:
        return []
    if nm.type == "nested_identifier":  # namespace A.B -> A
        nm = nm.named_children[0] if nm.named_children else nm
    return [_text(nm, src)]


def _ts_exports(root, src: bytes) -> TsExports:
    """Top-level exports. `declare module 'x' { ... }` blocks are not the file's own exports."""
    local, named, star = set(), {}, []
    for n in root.named_children:
        if n.type == "expression_statement" and n.named_children and n.named_children[0].type == "export_assignment":
            local.add("default")  # some grammars wrap `export =`
            continue
        if n.type != "export_statement":
            continue
        src_node = n.child_by_field_name("source")
        raw = _text(src_node, src).strip("'\"`") if src_node is not None else None
        kids = n.children
        if any(c.type == "default" for c in kids) or any(c.type == "=" for c in kids):
            local.add("default")  # export default ..., export = x
            continue
        clause = next((c for c in n.named_children if c.type == "export_clause"), None)
        ns = next((c for c in n.named_children if c.type == "namespace_export"), None)
        decl = n.child_by_field_name("declaration")
        if raw is not None:
            if clause is not None:
                for spec in clause.named_children:
                    if spec.type != "export_specifier" or (nm := spec.child_by_field_name("name")) is None:
                        continue
                    alias = spec.child_by_field_name("alias")
                    orig = _text(nm, src).strip("'\"")
                    named[_text(alias, src).strip("'\"") if alias is not None else orig] = (raw, orig)
            elif ns is not None:
                ids = [c for c in ns.named_children if c.type in ("identifier", "string")]
                if ids:
                    named[_text(ids[-1], src).strip("'\"")] = (raw, "*")
            else:
                star.append(raw)  # export * from 'x'
        elif clause is not None:
            for spec in clause.named_children:
                if spec.type == "export_specifier" and (nm := spec.child_by_field_name("name")) is not None:
                    alias = spec.child_by_field_name("alias")
                    local.add(_text(alias if alias is not None else nm, src).strip("'\""))
        elif decl is not None:
            local.update(_decl_names(decl, src))
    return TsExports(frozenset(local), named, tuple(star))


def scan_source(lang: str, src: bytes, refs: dict | None = None) -> Scan:
    """One tree-sitter pass: imports, java package, parse errors, ts/js import names + exports."""
    grammar = lang
    if lang == "vue":
        src, grammar = mask_vue(src)
    tree = get_parser(grammar).parse(src)
    imports: list[tuple[str, int]] = []
    package = ""
    errors = 0
    imp_names: dict = {}
    ts_like = lang not in ("python", "java")
    for n in _walk(tree.root_node):
        if n.type == "ERROR" or n.is_missing:
            errors += 1
        line = n.start_point[0] + 1
        if lang == "python":
            if n.type == "import_statement":
                for c in n.named_children:
                    name = c.child_by_field_name("name") if c.type == "aliased_import" else c
                    if name is not None and name.type == "dotted_name":
                        imports.append((_text(name, src), line))
            elif n.type == "import_from_statement":
                mod = n.child_by_field_name("module_name")
                if mod is None:
                    continue
                base = _text(mod, src)
                names = [c for c in n.children_by_field_name("name")]
                subs = []
                for c in names:
                    nm = c.child_by_field_name("name") if c.type == "aliased_import" else c
                    if nm is not None:
                        subs.append(_text(nm, src))
                # encode "from X import a, b" as X|a,b ; resolver decides module vs symbol
                imports.append((base + "|" + ",".join(subs), line))
        elif lang == "java":
            if refs is not None:
                t = n.type
                if t == "type_identifier" or (t in ("field_access", "method_invocation")
                                               and (o := n.child_by_field_name("object")) is not None
                                               and o.type == "identifier"):
                    node = n if t == "type_identifier" else o
                    name = _text(node, src)
                    if name[:1].isupper() and name not in refs:
                        refs[name] = node.start_point[0] + 1
            if n.type == "package_declaration":
                for c in n.named_children:
                    if c.type in ("scoped_identifier", "identifier"):
                        package = _text(c, src)
            elif n.type == "import_declaration":
                txt = _text(n, src).removeprefix("import").strip().rstrip(";").strip()
                txt = txt.removeprefix("static").strip().replace(" ", "")
                imports.append((txt, line))
        else:  # typescript / tsx / javascript / vue
            if n.type in ("import_statement", "export_statement"):
                s = n.child_by_field_name("source")
                if s is not None:
                    raw = _text(s, src).strip("'\"`")
                    imports.append((raw, line))
                    if n.type == "import_statement":
                        got = _ts_import_names(n, src)
                    else:  # export {a, b as c} from 'x' imports a, b; export * (as ns) imports the module
                        clause = next((c for c in n.named_children if c.type == "export_clause"), None)
                        got = tuple(sorted({_text(nm, src).strip("'\"") for spec in clause.named_children
                                            if spec.type == "export_specifier"
                                            and (nm := spec.child_by_field_name("name")) is not None})) \
                            if clause is not None else None
                        got = got or None
                    key = (raw, line)
                    if key in imp_names:  # two statements, same source, same line: union; whole module wins
                        prev = imp_names[key]
                        imp_names[key] = None if prev is None or got is None else tuple(sorted({*prev, *got}))
                    else:
                        imp_names[key] = got
            elif n.type == "call_expression":
                fn = n.child_by_field_name("function")
                args = n.child_by_field_name("arguments")
                if fn is not None and args is not None and _text(fn, src) in ("require", "import"):
                    strs = [a for a in args.named_children if a.type == "string"]
                    if strs:
                        raw = _text(strs[0], src).strip("'\"`")
                        imports.append((raw, line))
                        imp_names[(raw, line)] = None
    if not ts_like:
        return Scan(imports, package, errors, {}, None)
    named_only = {k: v for k, v in imp_names.items() if v is not None}
    return Scan(imports, package, errors, named_only, _ts_exports(tree.root_node, src))


def extract_functions(path: str, src: bytes) -> list[Function]:
    name = path
    if path.endswith(".vue"):  # lizard has no Vue reader: give it the script blocks as TypeScript
        src, grammar = mask_vue(src)
        name = path + (".tsx" if grammar == "tsx" else ".ts")
    info = lizard.analyze_file.analyze_source_code(name, src.decode("utf-8", "replace"))
    return [Function(f.name, f.start_line, f.end_line, f.cyclomatic_complexity, f.nloc)
            for f in info.function_list]


def parse_file(path: str, src: bytes) -> SourceFile:
    """One blob -> SourceFile (pure: the result depends only on path and bytes)."""
    lang = lang_of(path)
    refs: dict | None = {} if lang == "java" else None
    s = scan_source(lang, src, refs)
    return SourceFile(path=path, lang="typescript" if lang == "vue" else lang,
                      loc=src.count(b"\n") + (0 if src.endswith(b"\n") or not src else 1),
                      imports=s.imports, package=s.package,
                      type_refs=sorted(refs.items(), key=lambda x: (x[1], x[0])) if refs else [],
                      functions=extract_functions(path, src),
                      parse_errors=s.errors, import_names=s.import_names, exports=s.exports)


def parse_workers(n_files: int) -> int:
    """Worker processes for n files: 1 below PARALLEL_MIN_FILES per worker, at most os.cpu_count().
    REPOJUDGE_PARSE_WORKERS overrides the cap (1 = sequential)."""
    cap = int(os.environ.get("REPOJUDGE_PARSE_WORKERS") or os.cpu_count() or 1)
    return max(1, min(cap, n_files // PARALLEL_MIN_FILES))


def _parse_chunk(items: list[tuple[str, bytes]]) -> list[SourceFile]:
    return [parse_file(p, s) for p, s in items]


def parse_many(items: list[tuple[str, bytes]], workers: int | None = None) -> list[SourceFile]:
    """[(path, bytes)] -> [SourceFile] in input order (paths may repeat, e.g. one path at several commits).
    Parsing is CPU-bound (tree-sitter + lizard), so many files are split into contiguous chunks parsed in worker
    processes and concatenated in input order -> the same list as a sequential parse."""
    n = parse_workers(len(items)) if workers is None else max(1, workers)
    if n == 1 or len(items) < 2:
        return _parse_chunk(items)
    size = -(-len(items) // (n * CHUNKS_PER_WORKER))
    chunks = [items[i:i + size] for i in range(0, len(items), size)]
    out: list[SourceFile] = []
    # spawn, not fork: forking a process with a large heap is slow (macOS) and unsafe once threads exist
    with ProcessPoolExecutor(max_workers=min(n, len(chunks)), mp_context=multiprocessing.get_context("spawn")) as pool:
        for part in pool.map(_parse_chunk, chunks):
            out += part
    return out


def parse_repo(repo: str, rev: str, blobs: dict[str, bytes] | None = None,
               workers: int | None = None) -> dict[str, SourceFile]:
    """Every source blob at `rev` (or the given blobs) -> path -> SourceFile, in blob order (see parse_many)."""
    blobs = read_blobs(repo, rev) if blobs is None else blobs
    return dict(zip(blobs, parse_many(list(blobs.items()), workers)))
