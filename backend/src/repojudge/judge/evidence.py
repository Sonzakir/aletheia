"""Exact evidence: cite the lines that demonstrate a finding, not the file header.

design.py emits a default window (1, min(loc, 41)) for the class-level smells: licence, package and imports, which
neither a reader clicking the citation nor the LLM (its snippets are cut from the evidence) can check the claim
against. refine_design_evidence replaces exactly that window with the lines the detector counted:

    promiscuous_controller  the constructor (or fields, or imports) that inject the counted services + route lines
    brain_controller        the most complex methods (where the WMC comes from)
    god_class               the most complex methods
    fat_repository          the import lines of the counted entity types
    brain_repository        the @Query blocks with the most SQL tokens

The first item keeps the detector's `why` verbatim (finding_judge.bad_numbers accepts only numbers found in title,
facts or why), followed by the concrete names. Evidence that a detector already made exact (meddling_service,
layer_leak, every architecture finding) is never touched here; antipatterns.py cites the declaration line through
declaration_evidence() for the file-level architecture findings.

Seeded from Soner's WIP (soner/feat-exact-evidence 5c99381).
"""
from __future__ import annotations

import re

from repojudge.judge.roles import JAVA_TYPE_DECL, QUERY, SQL_TOKENS, route_lines

REFINED_KINDS = {"promiscuous_controller", "brain_controller", "god_class", "fat_repository", "brain_repository"}
DEFAULT_WINDOW = 41          # design.py add(): end = min(loc, start + 40) with start = 1
MAX_ROUTES = 3
MAX_METHODS = 2
MAX_QUERIES = 3
MAX_IMPORTS = 5
MAX_SIGNATURE_LINES = 30

_TS_DECL = re.compile(r"^\s*export\s+(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?"
                      r"(?:class|interface|enum|function\*?|const|let|var|type|namespace)\s+([A-Za-z_$][\w$]*)")
_TS_LOCAL_DECL = re.compile(r"^\s*(?:abstract\s+)?(?:class|interface|enum|function)\s+([A-Za-z_$][\w$]*)")
_HEADER = re.compile(r"^\s*(?:$|//|/\*|\*|\*/|package\s|import\s|export\s+(?:\*|\{[^}]*\})\s+from\s|['\"]use )")


def _lines(snap, path: str) -> list[str]:
    """Split on '\\n' only (str.splitlines also breaks on form feed, \\x85, \\u2028), so line numbers match the parser,
    git blame and GitHub."""
    return snap.blobs[path].decode("utf-8", "replace").split("\n")


def _ev(path: str, start: int, end: int, why: str) -> dict:
    return dict(file=path, start=int(start), end=int(end), why=why)


def _stem(path: str) -> str:
    return path.rsplit("/", 1)[-1].split(".", 1)[0]


def _norm(name: str) -> str:
    """'widget.service' / 'agent-chat-integration' / 'WidgetService' -> comparable lowercase alphanumerics."""
    return re.sub(r"[^0-9a-z]", "", name.lower())


# ---------------------------------------------------------------- declaration line (shared with antipatterns.py)

def declaration_line(snap, path: str) -> int:
    """Line of the type named like the file, else the first type / exported declaration, else the first function,
    else the first line that is not blank, a comment, the package or an import. Never the licence header."""
    lines = _lines(snap, path)
    java = path.endswith(".java")
    pats = (JAVA_TYPE_DECL,) if java else (_TS_DECL, _TS_LOCAL_DECL)
    stem = _norm(path.rsplit("/", 1)[-1].rsplit(".", 1)[0])   # file name without its extension
    found = []
    for i, ln in enumerate(lines, 1):
        for pat in pats:
            m = pat.match(ln)
            if m:
                found.append((i, m.group(1)))
                break
    named = [i for i, name in found if _norm(name) == stem]
    if named:
        return named[0]
    if found:
        return found[0][0]
    fns = (snap.files.get(path).functions if snap.files.get(path) else None) or []
    if fns:
        return min(fn.start for fn in fns)
    in_block = False
    for i, ln in enumerate(lines, 1):
        s = ln.strip()
        if in_block:
            in_block = "*/" not in s
            continue
        if s.startswith("/*") and "*/" not in s:
            in_block = True
            continue
        if not _HEADER.match(ln):
            return i
    return 1


def declaration_evidence(snap, path: str, why: str) -> dict:
    ln = declaration_line(snap, path)
    return _ev(path, ln, ln, why)


# ---------------------------------------------------------------- design findings

def is_default_window(f: dict, snap) -> bool:
    """True only for the design default window: one item (lead file, 1 .. min(loc, 41)) on a refined kind. The loc is
    the one the detector used (snap.classes[path].loc), so the test cannot drift from design.py."""
    ev = f.get("evidence") or []
    if f.get("kind") not in REFINED_KINDS or len(ev) != 1 or not f.get("files"):
        return False
    p = f["files"][0]
    c = snap.classes.get(p)
    return (c is not None and p in snap.blobs and ev[0].get("file") == p and int(ev[0].get("start", 0)) == 1
            and int(ev[0].get("end", 0)) == min(c.loc, DEFAULT_WINDOW))


def refine_design_evidence(findings: list[dict], snap) -> int:
    """Replace the design default window with exact lines (in place). Returns how many findings were refined."""
    n = 0
    for f in findings:
        if not is_default_window(f, snap):
            continue
        p = f["files"][0]
        why = f["evidence"][0].get("why") or ""
        items = _design_items(f, snap, p) or [declaration_evidence(snap, p, "")]
        first = items[0]
        items[0] = dict(first, why=f"{why}; {first['why']}" if first["why"] and why else (why or first["why"]))
        f["evidence"] = dedupe(items)
        n += 1
    return n


def _design_items(f: dict, snap, p: str) -> list[dict]:
    kind, c = f["kind"], snap.classes[p]
    if kind == "promiscuous_controller":
        routes = _route_items(snap, p)
        inject = _injection_items(snap, p, c.services)
        return routes + inject if c.routes > 10 else inject + routes
    if kind in ("brain_controller", "god_class"):
        return _method_items(snap, p)
    if kind == "fat_repository":
        return _import_items(snap, p, c.entities, "imports entity type")
    if kind == "brain_repository":
        return _query_items(snap, p)
    return []


def _route_items(snap, p: str) -> list[dict]:
    lines = _lines(snap, p)
    return [_ev(p, ln, ln, f"endpoint: {lines[ln - 1].strip()[:80]}") for ln in route_lines("\n".join(lines))[:MAX_ROUTES]]


def _injection_items(snap, p: str, services: list[str]) -> list[dict]:
    """Where the counted services come in: constructor signature, else fields of those types, else their imports."""
    names = [s.rsplit(".", 1)[-1] for s in services]
    if not names:
        return []
    lines = _lines(snap, p)
    has = lambda name, text: re.search(rf"\b{re.escape(name)}\b", text) is not None

    def why(verb: str, text: str) -> str:
        """Name only the services these lines really take; the detector counts imports, so say which ones are not."""
        inside = [n for n in names if has(n, text)]
        rest = [n for n in names if n not in inside]
        return f"{verb} {', '.join(inside)}" + (f"; imported, not injected here: {', '.join(rest)}" if rest else "")
    cls = _stem(p)
    ctor = re.compile(rf"^\s*(?:@\w+(?:\([^)]*\))?\s+)*(?:public\s+|protected\s+|private\s+)?{re.escape(cls)}\s*\(")
    for i, ln in enumerate(lines):
        if not ctor.match(ln):
            continue
        end = _paren_end(lines, i)
        sig = "\n".join(lines[i:end + 1])
        if any(has(n, sig) for n in names):
            return [_ev(p, i + 1, end + 1, why("constructor injects", sig))]
    field_re = re.compile(rf"^\s*(?:@\w+(?:\([^)]*\))?\s+)*(?:(?:private|protected|public|final|static)\s+)*"
                          rf"(?:{'|'.join(map(re.escape, names))})\s+\w+\s*[;=]")
    fields = [i + 1 for i, ln in enumerate(lines) if field_re.match(ln)]
    if fields:
        if fields[-1] - fields[0] < MAX_SIGNATURE_LINES:
            block = "\n".join(lines[fields[0] - 1:fields[-1]])
            return [_ev(p, fields[0], fields[-1], why("fields inject", block))]
        return [_ev(p, ln, ln, f"field injects {lines[ln - 1].strip()[:60]}") for ln in fields[:MAX_ROUTES]]
    return _import_items(snap, p, services, "imports service")


def constructor_facts(snap, p: str, services: list[str]) -> dict:
    """What the controller's constructor really takes: ctor_params = its parameters (every constructor-injected
    dependency: services, repositories, Optional<Api>, ...), ctor_services = how many of the counted service types are
    among them (design.py counts service TYPES the class uses, imported or injected). {} without a constructor."""
    if p not in snap.blobs:
        return {}
    lines = _lines(snap, p)
    ctor = re.compile(rf"^\s*(?:@\w+(?:\([^)]*\))?\s+)*(?:public\s+|protected\s+|private\s+)?{re.escape(_stem(p))}\s*\(")
    for i, ln in enumerate(lines):
        if ctor.match(ln):
            sig = "\n".join(lines[i:_paren_end(lines, i) + 1])
            params = constructor_params(sig[sig.index("(") + 1:])
            names = [s.rsplit(".", 1)[-1] for s in services]
            return dict(ctor_params=len(params), ctor_services=sum(1 for n in names if any(re.search(rf"\b{re.escape(n)}\b", q) for q in params)),
                        ctor_start=i + 1, ctor_end=_paren_end(lines, i) + 1)
    return {}


def constructor_params(text: str) -> list[str]:
    """Top-level comma-separated parameters of '<params>) ...' (generics and annotations with commas kept whole)."""
    out, cur, depth = [], "", 0
    for ch in text:
        if ch in "(<[{":
            depth += 1
        elif ch in ")>]}":
            if depth == 0 and ch == ")":
                break
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [q.strip() for q in out if q.strip()]


def _paren_end(lines: list[str], i: int) -> int:
    """0-based last line of the parenthesised parameter list starting on line i (capped)."""
    depth, opened = 0, False
    for j in range(i, min(len(lines), i + MAX_SIGNATURE_LINES)):
        depth += lines[j].count("(") - lines[j].count(")")
        opened = opened or "(" in lines[j]
        if opened and depth <= 0:
            return j
    return i


def _method_items(snap, p: str) -> list[dict]:
    fns = sorted(snap.files[p].functions, key=lambda fn: (-fn.ccn, -fn.nloc, fn.start, fn.name))[:MAX_METHODS]
    return [_ev(p, fn.start, max(fn.start, fn.end), f"method {fn.name.rsplit('::', 1)[-1]} (CCN {fn.ccn})") for fn in fns]


def _import_items(snap, p: str, raws: list[str], why: str) -> list[dict]:
    wanted = set(raws)
    hits = sorted((ln, raw) for raw, ln in snap.files[p].imports if raw in wanted)
    return [_ev(p, ln, ln, f"{why} {raw.rsplit('.', 1)[-1]}") for ln, raw in hits[:MAX_IMPORTS]]


def _query_items(snap, p: str) -> list[dict]:
    text = snap.blobs[p].decode("utf-8", "replace")
    qs = []
    for m in QUERY.finditer(text):
        a = text.count("\n", 0, m.start()) + 1
        b = text.count("\n", 0, m.end()) + 1
        qs.append((-len(SQL_TOKENS.findall(m.group(1))), a, b))
    return [_ev(p, a, b, f"@Query with {-neg} SQL tokens") for neg, a, b in sorted(qs)[:MAX_QUERIES]]


# ---------------------------------------------------------------- merged cards

def dedupe(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for e in items:
        k = (e.get("file"), int(e.get("start", 0)), int(e.get("end", 0)))
        if k not in seen:
            seen.add(k)
            out.append(e)
    return out


def interleave(groups: list[list[dict]]) -> list[dict]:
    """1st item of every group, then the 2nd, ...; deduplicated. The LLM packet takes the first few items, so every
    merged smell is represented before any one of them repeats."""
    out = []
    for i in range(max((len(g) for g in groups), default=0)):
        out += [g[i] for g in groups if i < len(g)]
    return dedupe(out)
