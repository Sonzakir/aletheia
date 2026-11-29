"""Drift - compare snapshots of one repo over time (bonus: 'better or worse after AI?').

Deterministic, git only. For each date we analyze the commit that was HEAD's first-parent
tip just before that date (git rev-list -1 --first-parent --before=DATE HEAD), reading blobs
at that commit (no checkout) and history only from that commit backwards inside a fixed
trailing window (WINDOW_MONTHS) -> no future leakage, comparable churn/hotspot numbers.

STABLE MODULE NAMES (without them a diff is meaningless): the module partition is defined
ONCE, on the HEAD snapshot (model.module_of). Every older file is mapped to a HEAD module by,
in order:
  1. exact   - same path exists at HEAD -> its HEAD module
  2. rename  - git rename detection old->HEAD (git diff -M -l0) -> module of the HEAD path
  3. dirvote - majority (>=50%) HEAD module of already-mapped files in the same directory
               (nearest ancestor dir that has votes). Catches deleted siblings of moved dirs.
  4. prefix  - longest HEAD module name that is a directory prefix of the file
  5. removed - 'removed:<top-level dir>' (code whose home no longer exists at HEAD)
Counts per rule are reported in snapshot['mapping'] so the reader can judge the mapping.

AI is NOT detected. We report proxies only (see AI_PROXY_DOC) and their limits.
"""
from __future__ import annotations

import calendar
import gzip
import hashlib
import json
import os
import posixpath
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import networkx as nx

from repojudge.analysis.analyze import analyze, role as file_role
from repojudge.analysis.timeline import timeline_snaps, weekly_series
from repojudge.core.history import read_history
from repojudge.core.model import build_model
from repojudge.core.parse import parse_many, parse_repo, read_blobs, read_configs
from repojudge.core.rules import detect_rules

AI_MARKER = "2025-03-01"
DEFAULT_FROM, DEFAULT_SNAPSHOTS = "2023-03-01", 9   # 24 months before the marker; K snapshots A..B
DIRS_FILE = "drift_dirs.json.gz"  # per snapshot: directories (HEAD identity) + dir-level imports, for the report
WINDOW_MONTHS = 6
TOP_HOTSPOTS = 10
LARGE_COMMIT_LINES = 500
SRC_PATHSPEC = ["*.py", "*.java", "*.ts", "*.tsx", "*.js", "*.jsx", "*.mjs", "*.mts", "*.cts", "*.cjs", "*.vue"]

AI_TOOLS = r"(copilot|claude|cursor|chatgpt|openai|gpt-?4|gemini|codex|devin|aider|windsurf|codeium|tabnine)"
AI_TRAILER_RE = re.compile(r"^\s*co-authored-by:[^\n]*" + AI_TOOLS + r"|generated (with|by) [^\n]{0,40}" + AI_TOOLS,
                           re.I | re.M)
AI_AUTHOR_RE = re.compile(r"copilot|claude|devin|cursor(agent|-agent|\[bot\])|codex", re.I)
AI_PROXY_DOC = [
    "We cannot detect AI-generated code. All AI numbers are proxies.",
    "ai_trailer_commits: commit messages with a Co-authored-by / 'Generated with' line naming an AI tool "
    "(Copilot, Claude, Cursor, ...). Lower bound: most AI-assisted commits carry no trailer; squash merges may drop it.",
    "ai_author_commits: commits whose author name/email names an AI agent (e.g. Copilot coding agent).",
    "commit size (median / p90 lines, large_commit_share >= 500 lines): AI may produce bigger commits, "
    "but so do refactors, generated code and squash merges.",
    "Before/after compares time periods; many things changed besides AI (team, roadmap, framework upgrades).",
    "Drift is not automatically bad: new modules/edges can be healthy growth.",
]
MAPPING_DOC = __doc__.split("STABLE MODULE NAMES", 1)[1].split("AI is NOT", 1)[0].strip()


def _git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, encoding="utf-8", errors="replace").stdout


def _gitdate(d: str) -> str:
    # explicit time + zone: a bare date makes git use the *current* time of day (non-deterministic)
    return f"{d} 00:00:00 +0000"


def shift_months(d: str, n: int) -> str:
    y, m, day = map(int, d.split("-"))
    k = (m - 1) + n
    y, m = y + k // 12, k % 12 + 1
    return date(y, m, min(day, calendar.monthrange(y, m)[1])).isoformat()


def select_snapshots(repo: str, dates: list[str], marker: str = AI_MARKER, window_months: int = WINDOW_MONTHS) -> list[dict]:
    """Resolve dates -> commits. Always includes the marker date and HEAD.

    Dates before the first commit or after HEAD are dropped. Two dates may resolve to the same
    commit (quiet period); both are kept because their history windows differ.
    """
    head = _git(repo, "rev-parse", "HEAD").strip()
    head_date = _git(repo, "log", "-1", "--format=%cI", head).strip()[:10]
    dated = sorted({d for d in dates if d != "HEAD"} | {marker})
    for d in dated:
        date.fromisoformat(d)  # validate
    snaps = []
    for d in dated + ["HEAD"]:
        if d == "HEAD":
            sha, label = head, head_date
        else:
            if d >= head_date:
                continue
            sha = _git(repo, "rev-list", "-1", "--first-parent", f"--before={_gitdate(d)}", "HEAD").strip()
            label = d
        if not sha:
            continue
        cdate = _git(repo, "log", "-1", "--format=%cI", sha).strip()
        snaps.append(dict(date=label, sha=sha, commit_date=cdate, window_since=shift_months(label, -window_months)))
    return snaps


# ---------------------------------------------------------------- parsing with reuse
class _Parser:
    """Parsed files per snapshot; an unchanged (path, content) pair is parsed once for all snapshots.

    prepare() collects every distinct pair of all snapshots first and parses them in one parallel batch
    (core.parse.parse_many, worker processes), so files_at() only looks results up. Parsing is pure, so this gives
    the same files as parsing snapshot by snapshot."""

    def __init__(self, repo: str, workers: int | None = None):
        self.repo, self.workers, self.cache, self.blobs = repo, workers, {}, {}

    def prepare(self, shas: list[str]) -> None:
        todo: dict[tuple, bytes] = {}
        for sha in dict.fromkeys(shas):
            for p, b in read_blobs(self.repo, sha).items():
                key = (p, hashlib.sha1(b).digest())
                if key not in self.cache and key not in todo:
                    todo[key] = b
        items = [(p, b) for (p, _), b in todo.items()]
        for key, f in zip(todo, parse_many(items, self.workers)):
            self.cache[key] = f

    def files_at(self, sha: str):
        blobs = self.blobs = read_blobs(self.repo, sha)
        key = {p: hashlib.sha1(b).digest() for p, b in blobs.items()}
        todo = {p: b for p, b in blobs.items() if (p, key[p]) not in self.cache}
        if todo:
            for p, f in parse_repo(self.repo, sha, todo, self.workers).items():
                self.cache[(p, key[p])] = f
        return {p: self.cache[(p, key[p])] for p in sorted(blobs)}


def _tsconfig(repo: str, sha: str) -> str | None:
    r = subprocess.run(["git", "-C", repo, "show", f"{sha}:tsconfig.json"], capture_output=True, encoding="utf-8", errors="replace")
    return r.stdout if r.returncode == 0 else None


# ---------------------------------------------------------------- stable module mapping
def _renames(repo: str, old: str, new: str) -> dict[str, str]:
    out = _git(repo, "diff", "-M", "-l0", "--name-status", "-z", "--diff-filter=R", old, new, "--", *SRC_PATHSPEC)
    parts, ren, i = out.split("\0"), {}, 0
    while i + 2 < len(parts):
        if parts[i].startswith("R"):
            ren[parts[i + 1]] = parts[i + 2]
            i += 3
        else:
            i += 1
    return ren


def _ancestors(path: str) -> list[str]:
    d, out = posixpath.dirname(path), []
    while d:
        out.append(d)
        d = posixpath.dirname(d)
    return out  # deepest first, root ("") excluded


def map_modules(paths: list[str], head_module_of: dict[str, str], renames: dict[str, str]) -> dict[str, tuple]:
    """path -> (stable module, identity path at HEAD or own path, rule)."""
    res: dict[str, tuple] = {}
    votes: dict[str, Counter] = defaultdict(Counter)
    for p in paths:
        if p in head_module_of:
            res[p] = (head_module_of[p], p, "exact")
        elif renames.get(p) in head_module_of:
            res[p] = (head_module_of[renames[p]], renames[p], "rename")
        else:
            continue
        for d in _ancestors(p):
            votes[d][res[p][0]] += 1
    head_mods = sorted(set(head_module_of.values()), key=lambda m: (-len(m), m))
    for p in paths:
        if p in res:
            continue
        for d in _ancestors(p):
            if votes.get(d):
                m, n = sorted(votes[d].items(), key=lambda x: (-x[1], x[0]))[0]
                if 2 * n >= sum(votes[d].values()):
                    res[p] = (m, p, "dirvote")
                break
        if p in res:
            continue
        dn = posixpath.dirname(p)
        for m in head_mods:
            if (m == "(root)" and not dn) or (m != "(root)" and (dn == m or dn.startswith(m + "/"))):
                res[p] = (m, p, "prefix")
                break
        else:
            res[p] = ("removed:" + (p.split("/")[0] if dn else "(root)"), p, "removed")
    return res


# ---------------------------------------------------------------- per-snapshot metrics
def _window_commits(repo: str, sha: str, since: str) -> list[dict]:
    out = _git(repo, "log", sha, "--no-merges", f"--since={_gitdate(since)}", "--numstat",
               "--format=%x1e%H%x1f%an%x1f%ae%x1f%B%x1f")
    commits = []
    for rec in out.split("\x1e")[1:]:
        h, an, ae, body, rest = (rec.split("\x1f", 4) + [""] * 5)[:5]
        lines = 0
        for ln in rest.splitlines():
            parts = ln.split("\t")
            if len(parts) == 3:
                lines += sum(int(x) for x in parts[:2] if x.isdigit())
        commits.append(dict(sha=h, lines=lines, trailer=bool(AI_TRAILER_RE.search(body)),
                            author=bool(AI_AUTHOR_RE.search(an + " " + ae))))
    return commits


def _pctl(vals: list[int], q: float) -> int:
    if not vals:
        return 0
    s = sorted(vals)
    return s[min(len(s) - 1, int(q * len(s)))]


def _r(x, k=4):
    return round(x, k) if x is not None else None


def top_hotspots(files: dict, hist, mapping: dict) -> list[dict]:
    """Production files ranked by churn x complexity (tests, templates, scripts and generated code are not where the
    product decays, and they crowded out real hotspots), each pointing at its most complex function."""
    hs = []
    for p, f in files.items():
        if file_role(p) != "prod":
            continue
        ccn = sum(fn.ccn for fn in f.functions)
        if hist.churn.get(p, 0) and ccn:
            worst = max(f.functions, key=lambda fn: (fn.ccn, -fn.start))  # most complex function = where to look
            hs.append((hist.churn[p] * ccn, p, ccn, worst))
    hs.sort(key=lambda x: (-x[0], x[1]))
    return [dict(file=p, line=w.start, end=w.end, function=w.name, function_ccn=w.ccn, score=float(v), churn=hist.churn[p],
                 ccn=ccn, module=mapping[p][0], head_path=mapping[p][1])
            for v, p, ccn, w in hs[:TOP_HOTSPOTS]]


def _snapshot(snap: dict, files: dict, model, hist, result, mapping: dict, wc: list[dict]) -> dict:
    loc, nf = Counter(), Counter()
    for p, f in files.items():
        loc[mapping[p][0]] += f.loc
        nf[mapping[p][0]] += 1
    ew = Counter()
    for a, b in model.file_graph.edges():
        ma, mb = mapping[a][0], mapping[b][0]
        if ma != mb:
            ew[(ma, mb)] += 1
    g = nx.DiGraph()
    g.add_nodes_from(sorted(loc))
    g.add_edges_from(sorted(ew))
    cycles = sorted(sorted(c) for c in nx.strongly_connected_components(g) if len(c) > 1)
    modules = {m: dict(loc=loc[m], n_files=nf[m], fan_in=g.in_degree(m), fan_out=g.out_degree(m)) for m in sorted(loc)}

    top = top_hotspots(files, hist, mapping)

    total_loc = sum(loc.values())
    cyc_loc = sum(loc[m] for c in cycles for m in c)
    changed_ccn = [fn.ccn for p, f in files.items() if hist.commits.get(p, 0) for fn in f.functions]
    churn = sum(hist.churn.get(p, 0) for p in files)
    sizes = [c["lines"] for c in wc]
    n_tr, n_au = sum(c["trailer"] for c in wc), sum(c["author"] for c in wc)
    n_ai = sum(c["trailer"] or c["author"] for c in wc)
    ind = dict(
        n_modules=len(loc), cross_module_edges=len(ew), cross_module_import_weight=sum(ew.values()),
        cross_module_edges_per_module=_r(len(ew) / len(loc)) if loc else None,
        n_cycles=len(cycles), loc_in_cycles_share=_r(cyc_loc / total_loc) if total_loc else None,
        mean_ccn_in_changed_files=_r(sum(changed_ccn) / len(changed_ccn)) if changed_ccn else None,
        churn_lines_window=churn, churn_per_kloc=_r(churn / (total_loc / 1000)) if total_loc else None,
        commits_in_window=len(wc), commit_lines_median=_pctl(sizes, 0.5), commit_lines_p90=_pctl(sizes, 0.9),
        large_commit_share=_r(sum(s >= LARGE_COMMIT_LINES for s in sizes) / len(sizes)) if sizes else None,
        ai_trailer_commits=n_tr, ai_author_commits=n_au, ai_proxy_commits=n_ai,
        ai_proxy_share=_r(n_ai / len(wc)) if wc else None,
    )
    fs = result.get("findings") or []
    return dict(date=snap["date"], sha=snap["sha"], commit_date=snap["commit_date"], window_since=snap["window_since"],
                loc=total_loc, n_files=len(files), modules=modules,
                findings=len(fs), by_kind=dict(sorted(Counter(f["kind"] for f in fs).items())),
                edges=[[a, b, w] for (a, b), w in sorted(ew.items())], cycles=cycles, top_hotspots=top,
                scores=result.get("scores") or None, indicators=ind,
                mapping=dict(sorted(Counter(v[2] for v in mapping.values()).items())))


def dir_view(files: dict, model, mapping: dict) -> dict:
    """Directories of the HEAD identity paths (with module, LOC) and the imports between them: the report maps each
    directory onto today's display domain, so old snapshots draw on today's map."""
    key = {p: (posixpath.dirname(mapping[p][1]), mapping[p][0]) for p in files}
    loc = Counter()
    for p, f in files.items():
        loc[key[p]] += f.loc
    dirs = sorted(loc)
    idx = {k: i for i, k in enumerate(dirs)}
    ew = Counter()
    for a, b in model.file_graph.edges():
        if key[a] != key[b]:
            ew[(idx[key[a]], idx[key[b]])] += 1
    return dict(dirs=[[d, m, loc[(d, m)]] for d, m in dirs], edges=[[a, b, w] for (a, b), w in sorted(ew.items())])


# ---------------------------------------------------------------- changes
def _sgn(n: int) -> str:
    return f"+{n}" if n >= 0 else str(n)


def _present(s: dict) -> set:
    """modules with files in this snapshot (every snapshot lists the same module set; absent ones have n_files 0)"""
    return {m for m, v in s["modules"].items() if v.get("n_files")}


def verdict(new_mods: int, new_edges: int, new_cycles: int, grown: int, resolved: int, dloc: float,
            share_a, share_b) -> tuple[str, str]:
    """growth = the code got bigger without more tangle; decay = more or bigger cycles, or a larger share of the
    code inside cycles; mixed = both signals. Presentation rule over the numbers above, not a new measurement."""
    tangle_up = new_cycles > 0 or grown > 0 or (share_a is not None and share_b is not None and share_b > share_a + 0.01)
    tangle_down = resolved > 0 or (share_a is not None and share_b is not None and share_b < share_a - 0.01)
    if tangle_up and not tangle_down:
        return "decay", "more of the code is tangled in cycles" + ("" if not (new_cycles or grown) else
                                                                   f" ({new_cycles} new, {grown} grown cycle(s))")
    if tangle_up:
        return "mixed", f"tangle both up and down: {new_cycles} new, {grown} grown, {resolved} resolved cycle(s)"
    return "growth", (f"growth, not decay: {_sgn(new_mods)} modules, {_sgn(new_edges)} dependencies, LOC "
                      f"{'+' if dloc >= 0 else ''}{dloc:.1f}%, no cycle got bigger")


def compare(a: dict, b: dict, kind: str = "consecutive") -> dict:
    ma, mb = _present(a), _present(b)
    ea, eb = {(x, y) for x, y, _ in a["edges"]}, {(x, y) for x, y, _ in b["edges"]}
    ca, cb = [set(c) for c in a["cycles"]], [set(c) for c in b["cycles"]]
    new_c = [sorted(c) for c in cb if not any(o <= c for o in ca)]
    grown = [sorted(c) for c in cb if any(o < c for o in ca)]
    resolved = [sorted(c) for c in ca if not any(c <= n for n in cb)]
    ida = {h["head_path"] for h in a["top_hotspots"]}
    emerging = [dict(file=h["file"], line=h.get("line"), function=h.get("function"), score=h["score"])
                for h in b["top_hotspots"] if h["head_path"] not in ida]
    new_e, rem_e = sorted(eb - ea), sorted(ea - eb)
    dloc = (b["loc"] - a["loc"]) / a["loc"] * 100 if a["loc"] else 0.0
    summary = (f"{_sgn(len(mb) - len(ma))} modules ({len(mb - ma)} new, {len(ma - mb)} removed), "
               f"{_sgn(len(eb) - len(ea))} cross-module edges ({len(new_e)} new, {len(rem_e)} removed), "
               f"{len(new_c)} new cycle(s), {len(grown)} grown, {len(resolved)} resolved, "
               f"LOC {'+' if dloc >= 0 else ''}{dloc:.1f}%, {len(emerging)} emerging hotspot(s)")
    sa, sb = a.get("indicators", {}).get("loc_in_cycles_share"), b.get("indicators", {}).get("loc_in_cycles_share")
    vk, vwhy = verdict(len(mb - ma), len(new_e), len(new_c), len(grown), len(resolved), dloc, sa, sb)
    return {"from": a["date"], "to": b["date"], "kind": kind, "verdict": vk, "verdict_why": vwhy,
            "new_modules": sorted(mb - ma), "removed_modules": sorted(ma - mb),
            "new_edges": [list(e) for e in new_e], "removed_edges": [list(e) for e in rem_e],
            "new_cycles": new_c, "grown_cycles": grown, "resolved_cycles": resolved,
            "emerging_hotspots": emerging, "summary": summary}


def ai_era(snaps: list[dict], marker: str = AI_MARKER) -> dict:
    before = [s for s in snaps if s["date"] <= marker]
    after = [s for s in snaps if s["date"] > marker]
    keys = sorted(snaps[0]["indicators"]) if snaps else []

    def mean(group, k):
        v = [s["indicators"][k] for s in group if s["indicators"][k] is not None]
        return _r(sum(v) / len(v)) if v else None

    cmp = {}
    for k in keys:
        b, a = mean(before, k), mean(after, k)
        cmp[k] = dict(before=b, after=a, delta=_r(a - b) if a is not None and b is not None else None)
    return dict(marker=marker, before_snapshots=[s["date"] for s in before], after_snapshots=[s["date"] for s in after],
                indicators=cmp, proxy_notes=AI_PROXY_DOC)


# ---------------------------------------------------------------- driver
def drift_workers(workers: int | None = None) -> int:
    return max(1, workers if workers is not None else (os.cpu_count() or 1))


def _timed(fn, *args):
    t = time.time()
    return fn(*args), round(time.time() - t, 1)


def _git_facts(repo: str, snap: dict, head_sha: str) -> dict:
    """Everything a snapshot reads from git besides its blobs (pure reads; run in a thread per snapshot)."""
    sha = snap["sha"]
    return dict(tsconfig=_tsconfig(repo, sha), configs=read_configs(repo, sha),
                hist=read_history(repo, sha, _gitdate(snap["window_since"])),
                renames={} if sha == head_sha else _renames(repo, sha, head_sha),
                window=_window_commits(repo, sha, snap["window_since"]))


def run_drift(repo: str, dates: list[str] | None = None, out: str | None = None, depth: int | None = None,
              marker: str = AI_MARKER, quiet: bool = False, window_months: int = WINDOW_MONTHS,
              frm: str = DEFAULT_FROM, to: str = "HEAD", k: int = DEFAULT_SNAPSHOTS, workers: int | None = None) -> dict:
    """dates given: those dates (+ marker, HEAD), as before. Otherwise k snapshots evenly spaced from `frm` to `to`
    (dates or revs), incl. the marker when inside; plus the weekly line-change series between them.
    workers: git threads and parse processes (default os.cpu_count(); 1 = fully sequential, same drift.json)."""
    t0 = time.time()
    repo = str(Path(repo).resolve())
    if dates:
        snaps = select_snapshots(repo, dates, marker, window_months)
    else:
        snaps = timeline_snaps(repo, frm, to, k, marker, lambda d: shift_months(d, -window_months))
    head_sha = snaps[-1]["sha"]
    n = drift_workers(workers)
    timings = {}
    with ThreadPoolExecutor(max_workers=n) as pool:  # git reads run in git processes: threads overlap them
        t = time.time()
        git = [pool.submit(_git_facts, repo, s, head_sha) for s in snaps]
        weekly = pool.submit(_timed, weekly_series, repo, snaps[0]["sha"], head_sha, snaps[0]["date"], snaps[-1]["date"])
        parser = _Parser(repo, workers)  # None: core.parse.parse_workers (sequential for small repos)
        parser.prepare([head_sha] + [s["sha"] for s in snaps])  # CPU: one parallel parse of every distinct file
        timings["parse"] = round(time.time() - t, 1)
        facts = [f.result() for f in git]
        timings["git"] = round(time.time() - t, 1)
        weekly_doc, timings["weekly"] = weekly.result()

    def analyze_at(s, g):
        files = parser.files_at(s["sha"])
        model = build_model(files, g["tsconfig"], depth, configs=g["configs"])
        rules = detect_rules(parser.blobs, files)  # same detectors as `repojudge analyze` (declared rules too)
        return files, model, g["hist"], analyze(model, g["hist"], rules, parser.blobs)

    t = time.time()
    head = analyze_at(snaps[-1], facts[-1])
    head_module_of = head[1].module_of
    timings[snaps[-1]["date"]] = round(time.time() - t, 1)
    results, dirs = [], {}
    for s, g in zip(snaps, facts):  # the same order and the same pure inputs as the sequential build
        t = time.time()
        is_head = s is snaps[-1]
        files, model, hist, result = head if is_head else analyze_at(s, g)
        mapping = map_modules(sorted(files), head_module_of, g["renames"])
        results.append(_snapshot(s, files, model, hist, result, mapping, g["window"]))
        dirs[s["date"]] = dir_view(files, model, mapping)
        if not is_head:
            timings[s["date"]] = round(time.time() - t, 1)
        if not quiet:
            r = results[-1]
            print(f"  {s['date']} {s['sha'][:10]}: {r['n_files']} files, {r['loc']} LOC, {len(r['modules'])} modules, "
                  f"{len(r['edges'])} edges, {len(r['cycles'])} cycles  [{time.time() - t:.1f}s]", file=sys.stderr)
    names = sorted({m for r in results for m in r["modules"]})
    head_mods = set(results[-1]["modules"]) if results else set()
    for r in results:  # one mapping everywhere (HEAD names); births and deaths are listed, never padded or hidden
        own = set(r["modules"])
        r["born"] = sorted(head_mods - own)        # HEAD modules with no files yet at this snapshot: "born after <date>"
        r["removed"] = sorted(own - head_mods)     # mapped as removed:<top dir>; gone by HEAD
    changes = [compare(a, b) for a, b in zip(results, results[1:])]
    mk = [r for r in results if r["date"] == marker]
    if mk and results[-1] is not mk[0]:
        changes.append(compare(mk[0], results[-1], "ai_marker_vs_latest"))
    a, b = snaps[0], snaps[-1]
    tl = dict(weekly_doc, cum_start_loc=results[0]["loc"] if results else 0, marker=marker,
              **{"from": dict(sha=a["sha"], date=a["date"]), "to": dict(sha=b["sha"], date=b["date"])})
    doc = dict(repo=Path(repo).name, ai_marker=marker,
               module_names=names,
               snapshots=results, changes=changes, ai_era=ai_era(results, marker), timeline=tl,
               window_months=window_months, mapping_doc=MAPPING_DOC)
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        (Path(out) / "drift.json").write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
        raw = json.dumps(dirs, separators=(",", ":"), sort_keys=True).encode()  # not embedded; report/render maps it
        (Path(out) / DIRS_FILE).write_bytes(gzip.compress(raw, mtime=0))
        # timings are non-deterministic -> kept out of drift.json
        (Path(out) / "drift_timing.json").write_text(json.dumps(dict(total_s=round(time.time() - t0, 1), **timings)))
    if not quiet:
        print(f"{doc['repo']}: {len(results)} snapshots, {time.time() - t0:.1f}s", file=sys.stderr)
    return doc
