"""Security: known vulnerabilities in third-party libraries, A vs B, where they are used, and which PR brought them in.

1. Libraries pinned at A and at B (core.dependencies: lockfiles + build manifests, read from git, no build).
2. Known advisories per (package, version) from OSV.dev (integrations.osv; answers frozen in osv_cache.json).
3. Where a vulnerable library is used: the B files that import it (npm: exact import specifier; Java: package-prefix
   match from group:artifact, labelled heuristic) -> "blast radius" with file:line.
4. Which PR brought the vulnerable version in (or removed it): `git log -S` on the lockfile/manifest entry between A
   and B, confirmed by reading the file before and after that commit. Exposure = days from the later of
   (first advisory published, version in the project) to B, or to the fixing commit.
5. Which of them matter: runtime vs dev-only (lockfile graph; Pashchenko et al., ESEM 2018), "pulled in via" chains,
   known exploitation (CISA KEV) and modelled likelihood (FIRST EPSS); Java libraries pulled in by the directly declared
   ones come from deps.dev (approximate, labelled).
Not a finding in the ranking (finding ids, ranking and hash are unchanged): a separate, deterministic report section.
Limits shown with the result: Java transitive libraries need a build (only direct ones are checked), "vulnerable"
is not "exploitable", and a missing OSV answer (offline) is reported as incomplete, never as "safe".
"""
from __future__ import annotations

import hashlib
import re
import subprocess
from collections import Counter, defaultdict
from datetime import date

from repojudge.core.dependencies import Dependency, manifest_paths, parse_texts, read_dependencies, read_file, unpinned_maven
from repojudge.integrations.osv import severity_rank
from repojudge.judge.origin import BlobReader

PR_REF = re.compile(r"\(#(\d+)\)|[Pp]ull request #(\d+)")
MAX_ITEMS = 25            # vulnerable packages listed in detail (worst first); counts always cover all
MAX_SITES = 6
MAX_FIXED = 15


# ---------- where a library is used

def import_matcher(dep: Dependency):
    """-> (predicate on an import string, is_heuristic)."""
    if dep.ecosystem == "npm":
        return (lambda raw: raw == dep.name or raw.startswith(dep.name + "/")), False
    group, _, artifact = dep.name.partition(":")
    parts = group.split(".")
    rest = artifact.split("-")
    while rest and (rest[0] in parts or any(g.startswith(rest[0]) for g in parts[1:])):
        rest.pop(0)                               # spring-security-web under org.springframework.security -> ["web"]
    prefixes = set()
    if not rest or artifact == parts[-1]:
        prefixes.add(group)                       # com.hazelcast:hazelcast -> com.hazelcast.*
    if rest:
        prefixes.add(f"{group}.{'.'.join(rest)}")
        prefixes.add(f"{group}.{rest[0]}")
        if parts[-1] in ("core", "api", "common"):   # com.fasterxml.jackson.core:jackson-databind -> com.fasterxml.jackson.databind
            prefixes.add(f"{'.'.join(parts[:-1])}.{rest[-1]}")
    return (lambda raw: any(raw == p or raw.startswith(p + ".") for p in prefixes)), True


def usage_of(dep: Dependency, snap) -> dict:
    match, heuristic = import_matcher(dep)
    sites = []
    for p in snap.prod():
        f = snap.files.get(p)
        if not f:
            continue
        for raw, line in f.imports:
            if match(raw):
                sites.append(dict(file=p, start=int(line), end=int(line), why=f"imports {raw}"))
                break
    modules = sorted({snap.declared.get(s["file"], "?") for s in sites})
    return dict(files=len(sites), modules=modules, sites=sorted(sites, key=lambda s: (s["file"], s["start"]))[:MAX_SITES],
                heuristic=heuristic)


# ---------- which PR

class PinHistory:
    """When did a (package, version) start / stop being pinned between A and B?

    The manifests and lockfiles are re-parsed at the commits that touched them (first-parent, oldest first) and the
    change point is found by bisection, so a PR is named only when the exact pinned version appears or disappears in
    the parsed files (no text guessing). Parsed commits are cached: many libraries share the same bisection points.
    A version that came and went several times gets the change point bisection lands on (labelled "around")."""

    def __init__(self, repo: str, a: str, b: str, paths: list[str]):
        self.repo, self.a, self.b, self.paths = repo, a, b, sorted(set(paths))
        self.blobs = BlobReader(repo)
        self.cache: dict[str, set] = {}
        self.by_content: dict[tuple, set] = {}
        self.commits = self._commits() if self.paths else []

    def _commits(self) -> list[dict]:
        out = subprocess.run(["git", "-C", self.repo, "log", "--first-parent", "--reverse", "--format=%H|%cI|%s",
                              f"{self.a}..{self.b}", "--", *self.paths], capture_output=True, encoding="utf-8",
                             errors="replace").stdout
        res = []
        for line in out.splitlines():
            sha, when, subject = line.split("|", 2)
            m = PR_REF.search(subject)
            res.append(dict(sha=sha, short=sha[:8], date=when[:10], pr=int(m.group(1) or m.group(2)) if m else None,
                            title=subject[:120]))
        return res

    def keys_at(self, rev: str) -> set:
        if rev not in self.cache:
            texts = {}
            for p in self.paths:
                data = self.blobs.read(rev, p)
                if data is not None:
                    texts[p] = data
            sig = tuple(sorted((p, hashlib.sha1(t).hexdigest()) for p, t in texts.items()))
            if sig not in self.by_content:          # consecutive commits often share identical files
                self.by_content[sig] = {d.key() for d in parse_texts({p: t.decode("utf-8", "replace") for p, t in texts.items()})}
            self.cache[rev] = self.by_content[sig]
        return self.cache[rev]

    def change_point(self, key: tuple, now_present: bool) -> dict | None:
        """First commit after which `key` is pinned (now_present=True) or no longer pinned (False)."""
        lo, hi = -1, len(self.commits) - 1            # invariant: state at lo != target, at hi == target
        if hi < 0 or (key in self.keys_at(self.commits[hi]["sha"])) != now_present:
            return None
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if (key in self.keys_at(self.commits[mid]["sha"])) == now_present:
                hi = mid
            else:
                lo = mid
        return self.commits[hi]

    def close(self):
        self.blobs.close()


# ---------- assembly

def advisories_for(dep: Dependency, ids: list[str], details: dict) -> list[dict]:
    out = []
    for vid in ids:
        d = details.get(vid)
        if not d or d.get("withdrawn"):
            continue
        out.append(dict(id=vid, cve=d.get("cve"), severity=d.get("severity"), summary=d.get("summary"),
                        published=d.get("published"), fixed=(d.get("fixed") or {}).get(f"{dep.ecosystem}|{dep.name}", []),
                        url=f"https://osv.dev/vulnerability/{vid}"))
    return sorted(out, key=lambda x: (severity_rank(x["severity"]), x["id"]))


def worst(advisories: list[dict]) -> str:
    return min((x["severity"] for x in advisories), key=severity_rank, default="UNKNOWN")


def days_between(d1: str, d2: str) -> int | None:
    try:
        return (date.fromisoformat(d2[:10]) - date.fromisoformat(d1[:10])).days
    except (TypeError, ValueError):
        return None


def exposure(advisories: list[dict], in_since: str, until: str) -> dict:
    """Days the version was in the project while an advisory for it was public. If the first advisory came out only
    after `until` (the fix date), the team was ahead of it: before_public=True, days=0."""
    known = min((x["published"] for x in advisories if x.get("published")), default=None)
    start = max(x for x in (known, in_since) if x) if (known or in_since) else None
    before = bool(known and until and known > until)
    return dict(known_since=known, in_project_since=in_since, before_public=before,
                days=0 if before else (max(0, days_between(start, until) or 0) if start else None))


def vulnerable(deps: list[Dependency], ids: dict, details: dict) -> dict[tuple, list[dict]]:
    out = {}
    for d in deps:
        adv = advisories_for(d, ids.get(d.key(), []), details)
        if adv:
            out[d.key()] = adv
    return out


def counts(vuln: dict[tuple, list[dict]]) -> dict:
    c = Counter(worst(adv) for adv in vuln.values())
    return dict(packages=len(vuln), advisories=sum(len(v) for v in vuln.values()),
                by_severity={k: c[k] for k in ("CRITICAL", "HIGH", "MODERATE", "LOW") if c[k]} | (
                    {"other": sum(v for k, v in c.items() if k not in ("CRITICAL", "HIGH", "MODERATE", "LOW"))}
                    if any(k not in ("CRITICAL", "HIGH", "MODERATE", "LOW") for k in c) else {}))


def expand_java(deps: list[Dependency], depsdev) -> tuple[list[Dependency], set]:
    """Add the libraries each directly declared Java library pulls in (deps.dev, approximate). Returns deps + the keys
    that came from deps.dev (labelled in the report)."""
    if depsdev is None:
        return deps, set()
    roots = {(d.name, d.version): d for d in deps if d.ecosystem == "Maven" and d.direct}
    have = {d.key() for d in deps}
    out, added = list(deps), set()
    for root, kids in sorted(depsdev.graphs(sorted(roots)).items()):
        rd = roots[root]
        for n in kids:
            key = ("Maven", n["name"], n["version"])
            if key in have:
                continue
            have.add(key)
            added.add(key)
            out.append(Dependency("Maven", n["name"], n["version"], rd.file, rd.line, False, rd.scope, tuple(n["via"])))
    return sorted(out, key=lambda d: d.key()), added


def root_of(dep: Dependency) -> Dependency:
    """The library the project itself declares that pulls `dep` in (first element of the chain), or dep itself."""
    if not dep.via:
        return dep
    name, _, version = dep.via[0].rpartition("@")
    return Dependency(dep.ecosystem, name, version, dep.file, dep.line, True, dep.scope, ())


def exploit_badges(advisories: list[dict], signals) -> dict:
    """Adds kev/epss to each advisory; returns the item-level summary (KEV wins, then highest EPSS)."""
    if signals is None:
        return dict(kev=False, kev_added=None, epss=None, epss_percentile=None)
    cves = [x["cve"] for x in advisories if x.get("cve")]
    kev, epss = signals.kev(), signals.epss(cves)
    for x in advisories:
        c = x.get("cve")
        x["kev"] = bool(c and c in kev)
        x["epss"] = (epss.get(c) or {}).get("epss") if c else None
    best = max((epss.get(c) or {} for c in cves), key=lambda e: e.get("epss", -1), default={})
    added = sorted(kev[c] for c in cves if c in kev)
    return dict(kev=bool(added), kev_added=added[0] if added else None, epss=best.get("epss"),
                epss_percentile=best.get("percentile"))


def analyze(repo: str, sa, sb, osv, signals=None, depsdev=None) -> dict:
    deps_a, java_a = expand_java(read_dependencies(repo, sa.sha), depsdev)
    deps_b, java_b = expand_java(read_dependencies(repo, sb.sha), depsdev)
    keys = sorted({d.key() for d in deps_a + deps_b})
    ids = osv.advisory_ids(keys)
    details = osv.details(sorted({i for v in ids.values() for i in v}))
    va, vb = vulnerable(deps_a, ids, details), vulnerable(deps_b, ids, details)
    by_key_a = {d.key(): d for d in deps_a}
    by_key_b = {d.key(): d for d in deps_b}
    names_b = defaultdict(list)
    for d in deps_b:
        names_b[(d.ecosystem, d.name)].append(d.version)
    paths = manifest_paths(repo, sa.sha) + manifest_paths(repo, sb.sha)
    npm_files = [p for p in paths if p.rsplit("/", 1)[-1] in ("pnpm-lock.yaml", "package-lock.json")]
    pins_by_eco = {"npm": PinHistory(repo, sa.sha, sb.sha, npm_files),                # npm: lockfile commits only
                   "Maven": PinHistory(repo, sa.sha, sb.sha, [p for p in paths if p not in npm_files])}
    unpinned_b = unpinned_maven({p: read_file(repo, sb.sha, p) for p in manifest_paths(repo, sb.sha)})
    try:
        candidates = []
        for k, adv in vb.items():
            d = by_key_b[k]
            candidates.append((d, adv, exploit_badges(adv, signals)))
        # order: ships to users first, then known-exploited (KEV), then severity, then likely-exploited (EPSS)
        candidates.sort(key=lambda t: (t[0].scope != "runtime", not t[2]["kev"], severity_rank(worst(t[1])),
                                       -(t[2]["epss"] or 0), t[0].key()))
        items = []
        for d, adv, badge in candidates[:MAX_ITEMS]:
            at_a = d.key() in by_key_a
            root = root_of(d)
            pin_key = root.key() if d.ecosystem == "Maven" and d.via else d.key()   # Java transitive: the root moved it
            intro = None if at_a else pins_by_eco[d.ecosystem].change_point(pin_key, True)
            since = sa.date[:10] if at_a else (intro or {}).get("date")
            usage = usage_of(d, sb)
            items.append(dict(ecosystem=d.ecosystem, name=d.name, version=d.version, file=d.file, line=d.line,
                              direct=d.direct, scope=d.scope, via=list(d.via), via_source="deps.dev (approximate)"
                              if d.key() in java_b else ("lockfile" if d.via else None),
                              severity=worst(adv), advisories=adv[:8], n_advisories=len(adv), **badge,
                              fixed_in=sorted({v for x in adv for v in x["fixed"]})[:4],
                              present_at_a=at_a, introduced_by=intro, exposure=exposure(adv, since, sb.date[:10]),
                              usage=usage, reached_through=(dict(name=root.name, version=root.version, usage=usage_of(root, sb))
                                                            if d.via and not usage["files"] else None)))
        fixed = []
        for key, adv in sorted(va.items(), key=lambda kv: (severity_rank(worst(kv[1])), kv[0])):
            if key in vb:
                continue
            d = by_key_a[key]
            now = sorted(names_b.get((d.ecosystem, d.name), []))
            still = [v for v in now if (d.ecosystem, d.name, v) in vb]
            how = ("upgraded, but the new version is still vulnerable" if still else
                   "upgraded" if now else
                   "version no longer pinned (managed by a BOM/plugin; not checked)" if d.ecosystem == "Maven" and d.name in unpinned_b else
                   "no longer a direct dependency (transitive use not checked)" if d.ecosystem == "Maven" and not depsdev else
                   "removed")
            fixed.append(dict(ecosystem=d.ecosystem, name=d.name, version=d.version, scope=d.scope, severity=worst(adv),
                              n_advisories=len(adv), cves=[x["cve"] for x in adv if x.get("cve")][:4],
                              now=now or None, how=how, verified=how in ("upgraded", "removed"), still_vulnerable=bool(still),
                              _adv=adv, _key=key))
        fixed = sorted(fixed, key=lambda f: (not f["verified"], f["scope"] != "runtime", severity_rank(f["severity"]), f["name"]))
        for f in fixed[:MAX_FIXED]:                       # PR search only for the listed ones (counts need none)
            f["fixed_by"] = pins_by_eco[f["ecosystem"]].change_point(f["_key"], False)
            f["exposure"] = exposure(f["_adv"], sa.date[:10], (f["fixed_by"] or {}).get("date") or sb.date[:10])
        for f in fixed:
            f.pop("_adv"), f.pop("_key")
    finally:
        for ph in pins_by_eco.values():
            ph.close()
    scope_a = {k: by_key_a[k].scope for k in va}
    scope_b = {k: by_key_b[k].scope for k in vb}
    cves = [x["cve"] for it in items for x in it["advisories"] if x.get("cve")]
    missing_java = depsdev.missing([(d.name, d.version) for d in deps_a + deps_b if d.ecosystem == "Maven" and d.direct]) if depsdev else 0
    return dict(
        a=dict(libraries=len(deps_a), runtime=counts({k: v for k, v in va.items() if scope_a[k] == "runtime"}), **counts(va)),
        b=dict(libraries=len(deps_b), runtime=counts({k: v for k, v in vb.items() if scope_b[k] == "runtime"}), **counts(vb)),
        new_since_a=sum(1 for k in vb if k not in by_key_a),
        fixed_since_a=sum(1 for f in fixed if f["verified"]),
        still_vulnerable_since_a=sum(1 for f in fixed if f["still_vulnerable"]),
        unverified_since_a=sum(1 for f in fixed if not f["verified"] and not f["still_vulnerable"]),
        kev_b=sum(1 for it in items if it["kev"]),
        items=items, fixed=fixed[:MAX_FIXED],
        listed_fixed_before_public=sum(1 for f in fixed[:MAX_FIXED] if f.get("exposure", {}).get("before_public")),
        java_transitive=dict(a=len(java_a), b=len(java_b), source="deps.dev" if depsdev else None),
        sources=sorted({d.file for d in deps_b}),
        complete=osv.missing(keys) == 0 and not osv.errors and not missing_java
                 and (signals is None or signals.complete(cves)),
        notes=[n for n in (
            ("Java: libraries pulled in by your direct ones come from deps.dev, resolved per library (approximate: "
             "your BOM/overrides are not applied)." if depsdev else
             "Java: only direct libraries from build files are checked; transitive ones need a Gradle/Maven build.")
            if any(d.ecosystem == "Maven" for d in deps_b) else None,
            (f"{counts(vb)['packages'] - counts({k: v for k, v in vb.items() if scope_b[k] == 'runtime'})['packages']} of "
             f"{counts(vb)['packages']} vulnerable libraries are dev/build-only (tests, tooling): they do not ship to users "
             "(Pashchenko et al., ESEM 2018).") if vb else None,
            "A known-vulnerable library is not automatically exploitable here; 'used by' shows where it is imported. "
            "KEV = exploited in the wild (CISA); EPSS = modelled chance of exploitation in 30 days (FIRST)." if vb else None,
            f"OSV lookup incomplete ({osv.missing(keys)} package versions unanswered); missing answers are not 'safe'."
            if osv.missing(keys) or osv.errors else None,
            f"deps.dev lookup incomplete for {missing_java} Java libraries." if missing_java else None) if n],
        source="OSV.dev + CISA KEV + FIRST EPSS + deps.dev (answers frozen in osv_cache.json, exploit_cache.json, depsdev_cache.json)")


def markdown_lines(sec: dict | None, pr_url=None) -> list[str]:
    if not sec:
        return []

    def sev(c):
        return ", ".join(f"{v} {k.lower()}" for k, v in c["by_severity"].items()) or "none"

    def ref(c):
        if not c:
            return "unknown commit"
        label = f"PR #{c['pr']}" if c.get("pr") else f"commit {c['short']}"
        return (f"[{label}]({pr_url(c['pr'])})" if c.get("pr") and pr_url else label) + f" ({c['date']})"

    a, b = sec["a"], sec["b"]
    L = ["## Security: known vulnerabilities in libraries (OSV.dev)", "",
         f"- **A:** {a['packages']} vulnerable of {a['libraries']} libraries ({sev(a)}); {a['runtime']['packages']} ship to users.",
         f"- **B:** {b['packages']} vulnerable of {b['libraries']} libraries ({sev(b)}); {b['runtime']['packages']} ship to users"
         + (f", {sec['kev_b']} known exploited (CISA KEV)" if sec.get("kev_b") else "") + ".",
         f"- **Change:** {sec['new_since_a']} new, {sec['fixed_since_a']} fixed"
         + (f", {sec['still_vulnerable_since_a']} upgraded but still vulnerable" if sec.get("still_vulnerable_since_a") else "")
         + (f", {sec['unverified_since_a']} not verifiable" if sec.get("unverified_since_a") else "") + ".", ""]
    for it in sec["items"][:10]:
        adv = it["advisories"][0]
        ids = ", ".join(x["cve"] or x["id"] for x in it["advisories"][:3])
        u = it["usage"] or {}
        if u.get("files"):
            where = f"used by {u['files']} file(s) in {', '.join(u['modules'][:4])}" + (" (heuristic match)" if u.get("heuristic") else "")
        elif it.get("reached_through"):
            rt = it["reached_through"]
            ru = rt["usage"] or {}
            where = (f"pulled in via {' -> '.join(it['via'])}" + (f"; {rt['name']} is used by {ru['files']} file(s)" if ru.get("files") else ""))
        else:
            where = "no direct import found in production code"
        tag = ("KEV, " if it.get("kev") else "") + ("" if it["scope"] == "runtime" else f"{it['scope']}-only, ")
        epss = f"; EPSS {it['epss']:.2f}" if it.get("epss") is not None else ""
        origin = "present before A" if it["present_at_a"] else f"brought in by {ref(it['introduced_by'])}"
        days = it["exposure"]["days"]
        L.append(f"- **{tag}{it['severity']}** `{it['name']}@{it['version']}`: {ids} — {adv['summary']}{epss}. "
                 f"Fixed in {', '.join(it['fixed_in']) or 'no fixed version yet'}. {where}; {origin}"
                 + (f"; advisory only published later ({it['exposure']['known_since']})" if it["exposure"].get("before_public")
                    else f"; exposed {days} days" if days is not None else "") + f". (`{it['file']}:{it['line']}`)")
    if sec["fixed"]:
        L.append("")
        L.append("Fixed or changed since A: " + "; ".join(
            f"`{f['name']}@{f['version']}` ({f['severity'].lower()}) {f['how']}" + (f" by {ref(f['fixed_by'])}" if f.get("fixed_by") else "")
            + (" before the advisory was public" if (f.get("exposure") or {}).get("before_public") else
               f", after {f['exposure']['days']} days exposed" if (f.get("exposure") or {}).get("days") else "")
            for f in sec["fixed"][:8]))
    L += [""] + [f"_{n}_" for n in sec["notes"]] + [""]
    return L
