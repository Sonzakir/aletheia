"""Step 3 (decision level) - which software decisions were taken between A and B, and how did they go?

Deterministic, RecovAr-style (Shahbazian et al., ICSA 2018): each structural difference A -> B is linked to the
commit/PR that introduced it; rationale is QUOTED from the PR (github.py), never written by an LLM.
Decision kinds:
    module_birth      a declared module that did not exist at A (new, or extracted from an old module = lineage)
    guard_added       a module-access rule (ArchUnit) that did not exist at A -> the team locked a boundary
    migration         old API -> new API; status completed / finishing / in progress / stalled; locked if a rule
                      (ESLint / ArchUnit / doc rule marked enforced) names the old API
    spreading_module  see antipatterns.spreading_modules (ungoverned new integration surface)
Self-admitted technical debt (TODO/FIXME/HACK/XXX, MAT tags: Guo et al., TOSEM 2021) is counted per module at A and B.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

MIGRATIONS = [  # (id, title, old regex, new regex, path filter, lock regex) - counted at A and B
    ("angular-signals", "Angular decorators -> signal APIs", r"@(Input|Output|ViewChild|ViewChildren|ContentChild|ContentChildren)\(",
     r"=\s*(input|output|viewChild|viewChildren|contentChild|model)(\.required)?\s*[<(]", (".ts",),
     r"prefer-signals|prefer-signal|no-input|@ViewChild|ViewChild\b|signal-based"),
    ("resttemplate-restclient", "Spring RestTemplate -> RestClient", r"\bRestTemplate\b", r"\bRestClient\b", (".java",),
     r"\bRestTemplate\b"),
    ("javax-jakarta", "javax.* -> jakarta.*", r"^import\s+javax\.(persistence|servlet|validation|annotation)\.",
     r"^import\s+jakarta\.(persistence|servlet|validation|annotation)\.", (".java",), r"\bjavax\."),
    ("junit4-junit5", "JUnit 4 -> JUnit 5", r"^import\s+org\.junit\.(Test|Before|After|Assert)\b", r"^import\s+org\.junit\.jupiter\.", (".java",),
     r"org\.junit\.(Test|Before)"),
    ("moment-dayjs", "moment -> dayjs", r"from\s+['\"]moment['\"]", r"from\s+['\"]dayjs['\"]", (".ts",), r"['\"]moment['\"]"),
    ("ngmodule-standalone", "NgModule -> standalone components", r"@NgModule\(", r"standalone:\s*true", (".ts",), r"NgModule"),
]
SATD = re.compile(r"(//|/\*|\*|#)[^\n]*\b(TODO|FIXME|HACK|XXX)\b")


def _count(snap, rx: re.Pattern, exts) -> tuple[int, int]:
    lines = files = 0
    for p, b in snap.blobs.items():
        if snap.roles.get(p) != "prod" or not p.endswith(exts):
            continue
        n = len(rx.findall(b.decode("utf-8", "replace")))
        if n:
            lines += n
            files += 1
    return lines, files


def _locked(snap, rx_lock: str, rule_texts: list[str]) -> list[str]:
    """Rule sources that name the old API: lint config, architecture tests, enforced doc rules (case-sensitive)."""
    rx = re.compile(rx_lock)
    hits = []
    for p, b in snap.blobs.items():
        name = p.rsplit("/", 1)[-1].lower()
        if (name.startswith("eslint") or name.startswith(".eslintrc") or "ArchitectureTest" in p) and rx.search(b.decode("utf-8", "replace")):
            hits.append(p)
    hits += [t for t in rule_texts if rx.search(t)]
    return sorted(set(hits))[:5]


def migrations(sa, sb, enforced_doc_rules: list[str]) -> list[dict]:
    out = []
    for mid, title, old, new, exts, lock in MIGRATIONS:
        ro, rn = re.compile(old, re.M), re.compile(new, re.M)
        oa, ofa = _count(sa, ro, exts)
        ob, ofb = _count(sb, ro, exts)
        na, _ = _count(sa, rn, exts)
        nb, _ = _count(sb, rn, exts)
        if oa + ob == 0 or (nb == 0 and na == 0):
            continue
        if oa == ob and na == nb:
            continue  # nothing happened between A and B
        share_old = ob / max(1, ob + nb)
        if ob == 0:
            status = "completed"
        elif share_old <= 0.05:
            status = "finishing"
        elif ob < oa:
            status = "in progress"
        else:
            status = "stalled"
        locked = _locked(sb, lock, enforced_doc_rules) if status in ("completed", "finishing") else []
        verdict = ("good" if status == "completed" and locked else "good" if status == "completed" else
                   "finish it" if status == "finishing" else "half-done" if status == "in progress" else "stalled")
        out.append(dict(kind="migration", id=f"migration:{mid}", title=title, status=status, verdict=verdict,
                        facts=dict(old_a=oa, old_files_a=ofa, old_b=ob, old_files_b=ofb, new_a=na, new_b=nb,
                                   locked_by=locked)))
    return out


def module_births(sa, sb, hist) -> list[dict]:
    mods_a = Counter(sa.declared[p] for p in sa.prod())
    mods_b = Counter(sb.declared[p] for p in sb.prod())
    by_base_a = defaultdict(set)
    for p in sa.prod():
        by_base_a[p.rsplit("/", 1)[-1]].add(sa.declared[p])
    # git renames A..B: new path -> old path (chains resolved), so renamed+moved classes keep their origin
    back = {}
    for old, new in hist.renames.items():
        if new:
            back[new] = old
    def origin_of(p):
        seen = 0
        while p in back and seen < 20:
            p, seen = back[p], seen + 1
        return sa.declared.get(p)
    first_add = {}
    for c in sorted(hist.commits, key=lambda c: c.date):
        for f in c.files:
            m = sb.declared.get(f)
            if m and m not in mods_a and m not in first_add:
                first_add[m] = c
    out = []
    for m in sorted(set(mods_b) - set(mods_a)):
        if mods_b[m] < 3:
            continue
        files = [p for p in sb.prod() if sb.declared[p] == m]
        origin = Counter()
        for p in files:
            om = origin_of(p)
            if om and om != m:
                origin[om] += 1
                continue
            for om in sorted(by_base_a.get(p.rsplit("/", 1)[-1], ())):
                origin[om] += 1
        moved = sum(origin.values())
        # ties go to the first module name: set order (and so most_common's tie order) depends on PYTHONHASHSEED
        parent, n_parent = min(origin.items(), key=lambda kv: (-kv[1], kv[0])) if origin else (None, 0)
        kind = "extracted" if (n_parent >= 10 or n_parent >= 0.2 * len(files)) and n_parent >= 3 else "new"
        c = first_add.get(m)
        out.append(dict(kind="module_birth", id=f"module:{m}", title=f"{'Extracted' if kind == 'extracted' else 'New'} module {m.split('/', 1)[-1]}"
                        + (f" (from {parent.split('/', 1)[-1]})" if kind == "extracted" else ""),
                        status=kind, verdict="neutral", module=m,
                        facts=dict(files=len(files), loc=sum(sb.files[p].loc for p in files), from_old_classes=moved,
                                   parent=parent, first_commit=c.sha if c else None, first_date=c.date[:10] if c else None,
                                   pr=c.pr if c else None)))
    return out


def guards_added(sa, sb, hist) -> list[dict]:
    pa = {m.package for m in sa.rules.modules}
    out = []
    first = {}
    for c in sorted(hist.commits, key=lambda c: c.date):
        for f in c.files:
            first.setdefault(f, c)
    for m in sb.rules.modules:
        if m.package in pa:
            continue
        c = first.get(m.file)
        out.append(dict(kind="guard_added", id=f"guard:{m.package}", title=f"Boundary locked: {m.package.rsplit('.', 1)[-1]} (module-access rule)",
                        status="added", verdict="good", module=m.package,
                        facts=dict(test=m.file, line=m.line, allowed=m.allowed, exceptions=len(m.ignored),
                                   pr=c.pr if c else None, date=c.date[:10] if c else None)))
    return out


def satd(snap) -> dict:
    per_mod, total, examples = Counter(), 0, []
    for p, b in sorted(snap.blobs.items()):
        if snap.roles.get(p) != "prod":
            continue
        t = b.decode("utf-8", "replace")
        for m in SATD.finditer(t):
            total += 1
            per_mod[snap.declared[p]] += 1
            if len(examples) < 40:
                ln = t.count("\n", 0, m.start()) + 1
                examples.append(dict(file=p, line=ln, text=t[m.start():t.find("\n", m.start())].strip()[:160]))
    return dict(total=total, per_module=dict(per_mod.most_common(15)), examples=examples)


def satd_in(snap, files) -> list[dict]:
    out = []
    for p in files:
        t = snap.blobs.get(p, b"").decode("utf-8", "replace")
        for m in SATD.finditer(t):
            out.append(dict(file=p, line=t.count("\n", 0, m.start()) + 1,
                            text=t[m.start():t.find("\n", m.start())].strip()[:160]))
    return out
