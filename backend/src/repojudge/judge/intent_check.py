"""Said vs. Did, steps 2-4: what each PR SAID about structure vs what the dependency graph shows it DID.

    said -> did   every structural claim found in PR text is checked in git at the PR's merge commit and at B:
                  HOLDS (true at merge and at B), CONTRADICTED (false at the merge), REVERSED LATER (true at the merge,
                  false at B), NOT CHECKABLE (the text names nothing the graph can measure). Git decides every verdict.
    did -> said   every new module dependency since A gets two separate states, never a blame:
                  documentation  EXPLICIT | CONTRADICTS CLAIM (false at the merge) | CLAIM REVERSED LATER (true at the
                                 merge, reversed later) | RELOCATED | UNDOCUMENTED / CONSISTENT WITH SCOPE /
                                 INDETERMINATE (LLM only; "NOT CHECKED (LLM off)" without a key, never guessed)
                  impact         RULE BREAK (the repo's own rule) | NEW 2-CYCLE (direct, A->B and B->A) | GROWTH
                                 (>= 2 later PRs added lines) | NONE FOUND
Impact first, intent second: the graph picks the PRs to read (the PRs that gave birth to a new dependency plus the
PRs that changed most files behind new dependencies); patterns read them always, the LLM (with a key) only those.
Funnel: new pairs -> relocated -> with impact -> PRs read -> top 3. Deterministic: same input, same block hash.
"""
from __future__ import annotations

import hashlib
import json
import posixpath
import re
import subprocess
import time
from collections import Counter, defaultdict
from pathlib import Path

from repojudge.core.rules import classify_edge
from repojudge.integrations.github_graphql import PrTextCache, prs_merged_after
from repojudge.judge.guardrails import find_archunit_layout
from repojudge.judge.intent_patterns import extract_pattern_claims, module_aliases, split_sentences
from repojudge.judge.intent_provenance import build_provenance, compress_roots, import_specs_of_line, is_tracked_source
from repojudge.judge.snapshots import declared_edges, git, java_root
from repojudge.llm import intent_claims

MAX_EDITOR_PRS = 120        # besides every birth PR: the PRs that touched most files behind new dependencies
LLM_MAX_PRS = 40            # the LLM reads at most this many PRs (birth PRs of new dependencies with impact first)
GROWTH_PRS = 2
TOP_N = 3
MAX_EVIDENCE = 3
SNIPPET_CONTEXT = 3
UNTRUSTED_SHARE = 0.5       # module model suspicious when > half of the new pairs touch a folder-guessed module
IMPACT_ORDER = ("RULE BREAK", "NEW 2-CYCLE", "GROWTH", "NONE FOUND")
KIND_ORDER = {"breaks_cycle": 0, "forbids": 1, "removes": 2, "moves_to": 3}
CLIENT_HINT = re.compile(r"\b(client|angular|component|webapp|typescript|frontend|signals?)\b", re.I)
SERVER_HINT = re.compile(r"\b(server|java|spring|package|backend|archunit|jpa|hibernate)\b|\b[a-z]\w*\.[a-z]\w*\.[A-Z]\w+", re.I)
GREP = r"^[[:space:]]*import([[:space:]]|$)|from[[:space:]]+['\"]|(import|require)\([[:space:]]*['\"]"   # POSIX ERE (git grep -E)
WORDS_NOT_CODE = {"code", "entities", "entity", "files", "file", "functionality", "method", "methods", "module", "modules",
                  "server", "client", "related", "logic", "classes", "class", "components", "component", "parts"}


# ================================================================ top level

def build_said_vs_did(repo: str, sa, sb, module_births: list[dict], out_dir: Path, usage, slug: str | None,
                      tsconfig_text: str | None = None, expected_slug: str | None = None) -> dict:
    """The judge.json `said_vs_did` block. slug=None means no GitHub (--no-gh): the frozen PR-text cache only
    (checked against expected_slug, the repo's origin)."""
    t0 = time.time()
    new_pairs = sorted(set(declared_edges(sb)) - set(declared_edges(sa)))
    if tsconfig_text is None:
        tsconfig_text = git(repo, "show", f"{sb.sha}:tsconfig.json", check=False) or None
    prov = build_provenance(sa, sb, repo, new_pairs, module_births, tsconfig_text)
    warning = module_model_warning(new_pairs, prov["mapper"].all_module_roots()) or provenance_warning(prov["summary"])
    if warning:
        return build_suppressed_block(new_pairs, warning, t0)
    impacts = impact_of_new_pairs(sb, new_pairs, prov["rows"])
    wanted = select_prs_to_read(prov["rows"], prov["commits"], prov["pair_files"])
    cache = PrTextCache(out_dir / "pr_texts.json", slug, expected_slug=expected_slug)
    texts = cache.texts(wanted)
    cache.stats["merged_after_b"] = prs_merged_after(texts, sb.date)
    modules = sorted(set(sa.declared.values()) | set(sb.declared.values()))
    claims, llm_stats = find_claims(texts, modules, prov, impacts, usage, out_dir / ".llm_cache" / "said_vs_did")
    index = ImportLineIndex(repo, prov["mapper"])
    merges = merge_commits_by_pr(prov["commits"])
    checked = [flag_if_merged_after_b(check_claim(c, texts[c["pr"]], merges[c["pr"]], sb.sha, index, modules),
                                      cache.stats["merged_after_b"]) for c in claims]
    pairs = build_pair_rows(prov["rows"], impacts, checked, usage.is_calling_enabled(), texts)
    top = pick_top_cards(checked, pairs, sb, index)
    block = assemble_block(prov, pairs, checked, top, texts, wanted, cache, llm_stats, usage, modules)
    block["code"] = embed_cited_snippets(repo, top)
    block["seconds"] = round(time.time() - t0, 1)
    return block


def module_model_warning(new_pairs: list[tuple[str, str]], roots: dict[str, list[str]]) -> str | None:
    """The module split is not trusted when more than half of the new pairs touch a module that sits INSIDE another
    module's folder (n8n: client/stores is packages/frontend/editor-ui/src/app/stores/, inside client/editor-ui)."""
    nested = nested_modules(roots)
    hit = [p for p in new_pairs if p[0] in nested or p[1] in nested]
    if len(new_pairs) >= 10 and len(hit) > UNTRUSTED_SHARE * len(new_pairs):
        uses = Counter(x for p in hit for x in p if x in nested)
        m = min(uses, key=lambda x: (-uses[x], x))
        return (f"suppressed: module model not trusted ({len(hit)} of {len(new_pairs)} new module pairs involve modules "
                f"nested inside another module's folder, e.g. {m} inside {nested[m]})")
    return None


def nested_modules(roots: dict[str, list[str]]) -> dict[str, str]:
    """module -> the innermost other module whose folder contains all of its folders (both named by the server/ client/
    convention; folder-fallback modules such as loose files in app/ are not containers)."""
    roots = {m: rs for m, rs in roots.items() if m.startswith(("server/", "client/"))}
    flat = sorted(((r, m) for m, rs in roots.items() for r in rs), key=lambda x: (-len(x[0]), x))
    out = {}
    for m, rs in roots.items():
        containers = [[o for q, o in flat if o != m and len(q) < len(r) and r.startswith(q)] for r in rs]
        if rs and all(containers):
            inner = containers[0][0]
            if all(inner in c for c in containers):
                out[m] = inner
    return out


def provenance_warning(summary: dict) -> str | None:
    """Provenance is not trusted when fewer than half of the new pairs could be traced to a commit."""
    rate = summary.get("attribution_rate")
    if summary.get("new_pairs", 0) >= 10 and rate is not None and rate < 0.5:
        return (f"suppressed: provenance not trusted (only {summary['attributed']} of {summary['new_pairs']} new module pairs "
                f"traced to a commit; most imports use aliases this tool cannot follow through history)")
    return None


def build_suppressed_block(new_pairs: list, warning: str, t0: float) -> dict:
    return dict(status="suppressed", reason=warning, funnel=dict(new_pairs=len(new_pairs)), claims=[], top=[], pairs=[],
                code={}, hash=block_hash([], []), seconds=round(time.time() - t0, 1))


# ================================================================ impact (did, deterministic)

def impact_of_new_pairs(sb, new_pairs: list[tuple[str, str]], rows: list[dict]) -> dict[tuple, list[str]]:
    """pair -> impact states in IMPACT_ORDER ("NONE FOUND" when none applies)."""
    edges_b = declared_edges(sb)
    breaks = rule_break_lines(sb)
    by_pair = {(r["src"], r["dst"]): r for r in rows}
    out = {}
    for p in new_pairs:
        states = []
        if breaks.get(p):
            states.append("RULE BREAK")
        if (p[1], p[0]) in edges_b:
            states.append("NEW 2-CYCLE")
        if (by_pair.get(p) or {}).get("expanded_prs", 0) >= GROWTH_PRS:
            states.append("GROWTH")
        out[p] = states or ["NONE FOUND"]
    return out


def rule_break_lines(sb) -> Counter:
    """(module, module) -> import lines that break the repo's own module rules at B (core/rules.classify_edge)."""
    out = Counter()
    for (a, b), lines in sorted(sb.model.edge_lines.items()):
        if sb.roles.get(a) != "prod" or sb.roles.get(b) != "prod" or sb.declared[a] == sb.declared[b]:
            continue
        if classify_edge(sb.rules, sb.model.files[a], sb.model.files[b])[0] == "violation":
            out[(sb.declared[a], sb.declared[b])] += len(lines)
    return out


def has_impact(states: list[str]) -> bool:
    return "RULE BREAK" in states or "NEW 2-CYCLE" in states


def is_only_relocated(row: dict) -> bool:
    """Every import line of the pair was moved (at its birth and after): an old dependency in a new place. A relocated
    pair that later gained genuinely new import lines is not only relocated: it keeps its impact."""
    return row["state"] == "RELOCATED" and not row.get("new_lines_later")


def has_new_dependency_with_impact(row: dict) -> bool:
    return not is_only_relocated(row) and has_impact(row["impact"])


def impact_rank(states: list[str]) -> int:
    return min(IMPACT_ORDER.index(s) for s in states)


# ================================================================ which PRs to read

def select_prs_to_read(rows: list[dict], commits: list, pair_files: dict[str, set]) -> list[int]:
    """Every PR that gave birth to a new dependency, plus the MAX_EDITOR_PRS PRs that touched most production files
    behind new dependencies (ties: newer PR first)."""
    births = {r["birth"]["pr"] for r in rows if r["birth"] and r["birth"]["pr"]}
    touched = Counter()
    for c in commits:
        if c.pr and c.pr not in births:
            touched[c.pr] += sum((fd.new or fd.old) in pair_files for fd in c.files)
    editors = sorted((p for p in touched if touched[p]), key=lambda p: (-touched[p], -p))[:MAX_EDITOR_PRS]
    return sorted(births | set(editors))


def merge_commits_by_pr(commits: list) -> dict[int, object]:
    """PR number -> its first-parent commit (the squash or merge commit); the last one wins for reverted re-lands."""
    return {c.pr: c for c in commits if c.pr}


# ================================================================ claims (said)

def find_claims(texts: dict[int, dict], modules: list[str], prov: dict, impacts: dict, usage, cache_dir: Path) -> tuple[list, dict]:
    """Pattern claims for every PR read; LLM claims (with a key) for the PRs picked by impact. Deduped per PR."""
    claims = []
    for n, row in sorted(texts.items()):
        text = pr_text(row)
        claims += [dict(c, pr=n) for c in extract_pattern_claims(text, modules)]
    llm_claims, stats = find_llm_claims(texts, modules, prov["rows"], impacts, usage, cache_dir)
    seen = {(c["pr"], c["kind"], c["from"], c["to"]) for c in claims}
    claims += [c for c in llm_claims if (c["pr"], c["kind"], c["from"], c["to"]) not in seen]
    return sorted(claims, key=lambda c: (c["pr"], KIND_ORDER[c["kind"]], c["from"] or "", c["to"], c["quote"])), stats


def find_llm_claims(texts: dict[int, dict], modules: list[str], rows: list[dict], impacts: dict, usage,
                    cache_dir: Path) -> tuple[list, dict]:
    shorts = module_aliases(modules)
    if not usage.is_calling_enabled():
        return [], dict(enabled=False, prs_sent=0, status="LLM off: claims found by patterns, not LLM-read")
    picked = pick_impact_prs_for_llm(texts, rows, impacts)
    plan = intent_claims.sample_plan(usage.cfg)
    out, sent = [], 0
    for n in picked:
        got = intent_claims.extract_llm_claims(texts[n], shorts, cache_dir, usage, plan=plan)
        sent += got["sent"]
        out += [dict(c, pr=n) for c in got["claims"]]
    return out, dict(enabled=True, prs_sent=sent, prs_picked=len(picked), check=plan["label"],
                     status=f"LLM on: claims proposed by the LLM ({plan['label']}), checked by git")


def pick_impact_prs_for_llm(texts: dict, rows: list[dict], impacts: dict) -> list[int]:
    """Only the birth PRs of new dependencies WITH impact (strongest first, at most LLM_MAX_PRS); never filled up
    with PRs whose dependency has no impact."""
    with_impact = [r for r in rows if has_new_dependency_with_impact(dict(r, impact=impacts[(r["src"], r["dst"])]))]
    ranked = sorted(with_impact, key=lambda r: (impact_rank(impacts[(r["src"], r["dst"])]), r["src"], r["dst"]))
    picked = [r["birth"]["pr"] for r in ranked if r["birth"] and r["birth"]["pr"] in texts]
    return list(dict.fromkeys(picked))[:LLM_MAX_PRS]


def pr_text(row: dict) -> str:
    return (row.get("title", "") + "\n" + row.get("intent_text", "")).strip()


# ================================================================ checking a claim (git decides)

class GitReadError(RuntimeError):
    """`git grep` / `git ls-tree` failed (bad revision, broken repo): the state is unknown, never 0 lines."""


class ImportLineIndex:
    """Import lines and files of one module at any commit, read with `git grep` / `git ls-tree`, cached. The module
    map is the one of THAT revision: the path rules applied to the files present at that commit (not B's roots)."""

    def __init__(self, repo: str, mapper):
        self.repo, self.mapper = repo, mapper
        self.lines_cache: dict = {}
        self.tree_cache: dict = {}

    def module_lines(self, rev: str, module: str) -> list[tuple[str, int, str, str]]:
        """(path, line, import spec, line text) for the production files of `module` at `rev`."""
        key = (rev, module)
        if key not in self.lines_cache:
            self.lines_cache[key] = self.read_module_lines(rev, module)
        return self.lines_cache[key]

    def module_map_at(self, rev: str) -> dict[str, list[str]]:
        """module -> its source files at `rev` (one `git ls-tree` per revision)."""
        if rev not in self.tree_cache:
            self.tree_cache[rev] = self.read_module_map(rev)
        return self.tree_cache[rev]

    def read_module_map(self, rev: str) -> dict[str, list[str]]:
        out = run_git_checked(self.repo, ["ls-tree", "-r", "--name-only", rev], ok=(0,))
        files: dict[str, list[str]] = defaultdict(list)
        for p in out.splitlines():
            m = self.module_of_at_revision(p) if is_tracked_source(p) else None
            if m:
                files[m].append(p)
        return {m: sorted(ps) for m, ps in files.items()}

    def module_of_at_revision(self, path: str) -> str | None:
        """The path rule first (it holds at every commit), B's declared map only for paths no rule covers."""
        return self.mapper.module_by_path_rule(path) or self.mapper.module_of(path)

    def module_roots_at(self, rev: str, module: str) -> list[str]:
        files = self.module_map_at(rev).get(module, [])
        return compress_roots({self.mapper.root_of(p, module) for p in files})

    def read_module_lines(self, rev: str, module: str) -> list[tuple[str, int, str, str]]:
        roots = self.module_roots_at(rev, module)
        if not roots:
            return []
        out = run_git_checked(self.repo, ["grep", "-n", "-I", "-E", GREP, rev, "--", *roots], ok=(0, 1))
        rows = []
        for raw in out.splitlines():
            parts = raw.split(":", 3)
            if len(parts) < 4 or not parts[2].isdigit():
                continue
            path, line, text = parts[1], int(parts[2]), parts[3]
            if is_tracked_source(path) and self.module_of_at_revision(path) == module:
                rows += [(path, line, spec, text.strip()) for spec in import_specs_of_line(path, text)]
        return sorted(rows)

    def pair_lines(self, rev: str, src: str, dst: str, src_sub: str | None = None, dst_sub: str | None = None) -> list:
        root = self.mapper.java_root_pkg
        rows = [r for r in self.module_lines(rev, src) if self.mapper.target_module(r[0], r[2]) == dst]
        if src_sub:
            rows = [r for r in rows if f"/{src.split('/', 1)[-1]}/{src_sub}/" in r[0]]
        if dst_sub and root:
            rows = [r for r in rows if r[2].startswith(f"{root}.{dst.split('/', 1)[-1]}.{dst_sub}.")]
        return rows

    def module_files(self, rev: str, module: str) -> list[str]:
        return self.module_map_at(rev).get(module, [])


def run_git_checked(repo: str, args: list[str], ok: tuple[int, ...]) -> str:
    """stdout of one git command; a return code outside `ok` (git grep: 1 = no match) raises GitReadError."""
    p = subprocess.run(["git", "-C", repo, *args], capture_output=True, encoding="utf-8", errors="replace")
    if p.returncode not in ok:
        raise GitReadError(f"git {args[0]} failed (exit {p.returncode}): {(p.stderr or '').strip()[:160]}")
    return p.stdout


def check_claim(claim: dict, text_row: dict, merge, b_sha: str, index: ImportLineIndex, modules: list[str]) -> dict:
    """The claim with verdict, side, measured counts and file:line evidence at the merge commit and at B."""
    text = pr_text(text_row)
    context = context_after(text, claim["quote"])
    base = dict(claim, id=claim_id(claim), pr_title=text_row.get("title", ""), merge=dict(sha=merge.sha, date=merge.date[:10]),
                touched=sorted({fd.new or fd.old for fd in merge.files if fd.new or fd.old})[:400])
    candidates = candidate_module_pairs(claim, claim["quote"], modules)
    if not candidates:
        return finish(base, dict(verdict="NOT CHECKABLE", reason="these modules do not exist side by side in this repo"))
    try:
        results = [check_on_side(claim, context, pair, merge, b_sha, index, base["touched"]) for pair in candidates]
    except GitReadError as exc:
        return finish(base, dict(verdict="NOT CHECKABLE", reason=f"git could not read the state ({exc})"))
    usable = [r for r in results if r["verdict"] != "NOT CHECKABLE"] or results
    verdicts = {r["verdict"] for r in usable}
    if len(verdicts) > 1:
        sides = ", ".join(f"{r['pair'][1].split('/')[0]}: {r['verdict']}" for r in usable)
        return finish(base, dict(verdict="NOT CHECKABLE", reason=f"server and client disagree ({sides}); the text does not say which"))
    return finish(base, usable[0])


def flag_if_merged_after_b(claim: dict, late: list[int]) -> dict:
    """GitHub says this PR merged after B: the commit-to-PR mapping is suspect; the claim says so."""
    return dict(claim, merged_after_b=True) if claim["pr"] in late else claim


def finish(base: dict, result: dict) -> dict:
    out = dict(base, **result)
    out.pop("touched", None)
    return out


def claim_id(claim: dict) -> str:
    key = json.dumps([claim["pr"], claim["kind"], claim["from"], claim["to"], claim["quote"]])
    return "claim:" + hashlib.sha1(key.encode()).hexdigest()[:8]


def context_after(text: str, quote: str, n_sentences: int = 2) -> str:
    """The quote and the next sentences of the PR text (where PRs name the packages they mean)."""
    i = text.find(quote)
    if i < 0:
        return quote
    tail = split_sentences(text[i + len(quote):])[:n_sentences]
    return " ".join([quote] + tail)


def candidate_module_pairs(claim: dict, sentence: str, modules: list[str]) -> list[tuple[str | None, str]]:
    """Declared (from, to) modules for the claim's short names, on one side (server/client) when the claim's OWN
    sentence says which; else both sides are checked and a disagreement is NOT CHECKABLE (check_claim)."""
    by_short = defaultdict(list)
    for m in modules:
        by_short[m.split("/", 1)[-1].lower()].append(m)
    side_of = lambda m: m.split("/", 1)[0] if "/" in m else ""
    tos = by_short.get(claim["to"], [])
    froms = by_short.get(claim["from"], []) if claim["from"] else [None]
    pairs = [(f, t) for t in tos for f in froms if f is None or side_of(f) == side_of(t)]
    hinted = side_hint(sentence)
    if hinted and any(side_of(t) == hinted for _, t in pairs):
        pairs = [(f, t) for f, t in pairs if side_of(t) == hinted]
    return sorted(pairs, key=lambda p: (side_of(p[1]) != "server", p[1], p[0] or ""))


def side_hint(context: str) -> str | None:
    client, server = bool(CLIENT_HINT.search(context)), bool(SERVER_HINT.search(context))
    return "client" if client and not server else "server" if server and not client else None


def check_on_side(claim: dict, context: str, pair: tuple, merge, b_sha: str, index: ImportLineIndex, touched: list) -> dict:
    if claim["kind"] in ("forbids", "removes") and claim.get("mode") == "no_new":
        return check_no_new_dependency(pair, merge, b_sha, index, touched)
    if claim["kind"] == "forbids":
        return check_no_dependency(pair, merge, b_sha, index, touched)
    if claim["kind"] == "removes":
        return check_removed_dependency(pair, merge, b_sha, index, touched)
    if claim["kind"] == "breaks_cycle":
        return check_no_cycle(pair, context, merge, b_sha, index, touched)
    return check_move(claim, context, pair, merge, b_sha, index)


def n_lines(n: int) -> str:
    return f"{n} import line" + ("" if n == 1 else "s")


def state_verdict(true_at_merge: bool, true_at_b: bool) -> str:
    return "HOLDS" if true_at_merge and true_at_b else "CONTRADICTED" if not true_at_merge else "REVERSED LATER"


def is_trivial(claim: dict) -> bool:
    """HOLDS (trivial): a boundary that was never violated (0 lines before the PR, at the merge and at B)."""
    return claim.get("verdict") == "HOLDS" and bool(claim.get("trivial"))


def is_kept_promise(claim: dict) -> bool:
    return claim.get("verdict") == "HOLDS" and not claim.get("trivial")


def read_pair_lines_at_parent_merge_and_b(pair: tuple, merge, b_sha: str, index: ImportLineIndex) -> tuple[list, list, list]:
    src, dst = pair
    return (index.pair_lines(merge.parent, src, dst), index.pair_lines(merge.sha, src, dst), index.pair_lines(b_sha, src, dst))


def check_no_dependency(pair: tuple, merge, b_sha: str, index: ImportLineIndex, touched: list) -> dict:
    """forbids: X has no import line into Y at the merge and at B. Never violated (0 lines before the PR too) =
    HOLDS (trivial): true, but nothing the PR did."""
    src, dst = pair
    at_p, at_m, at_b = read_pair_lines_at_parent_merge_and_b(pair, merge, b_sha, index)
    verdict = state_verdict(not at_m, not at_b)
    trivial = verdict == "HOLDS" and not at_p
    reason = (f"{len(at_p)} before the PR, {n_lines(len(at_m))} {src} → {dst} at the merge, {len(at_b)} at B"
              + ("; never violated, so trivially true" if trivial else ""))
    return dict(verdict=verdict, trivial=trivial, pair=[src, dst], reason=reason,
                counts=dict(parent=len(at_p), merge=len(at_m), b=len(at_b)),
                evidence=dict(merge=cite_lines(at_m, merge.sha, "merge", touched), B=cite_lines(at_b, b_sha, "B", touched)))


def check_removed_dependency(pair: tuple, merge, b_sha: str, index: ImportLineIndex, touched: list) -> dict:
    """removes: X -> Y had import lines before the PR and none at the merge (and at B); with 0 lines before the PR
    there was nothing to remove, so the claim is NOT CHECKABLE."""
    src, dst = pair
    at_p, at_m, at_b = read_pair_lines_at_parent_merge_and_b(pair, merge, b_sha, index)
    counts = dict(parent=len(at_p), merge=len(at_m), b=len(at_b))
    if not at_p:
        return dict(verdict="NOT CHECKABLE", pair=[src, dst], counts=counts,
                    reason=f"0 import lines {src} → {dst} before the PR: nothing to remove")
    reason = f"{n_lines(len(at_p))} {src} → {dst} before the PR, {len(at_m)} at the merge, {len(at_b)} at B"
    return dict(verdict=state_verdict(not at_m, not at_b), trivial=False, pair=[src, dst], reason=reason, counts=counts,
                evidence=dict(merge=cite_lines(at_m, merge.sha, "merge", touched), B=cite_lines(at_b, b_sha, "B", touched)))


def check_no_new_dependency(pair: tuple, merge, b_sha: str, index: ImportLineIndex, touched: list) -> dict:
    """"X gains no dependency on Y": this PR adds no import line X -> Y (parent vs merge); B is not part of the claim.
    0 lines before and after = HOLDS (trivial)."""
    src, dst = pair
    before, at_m = index.pair_lines(merge.parent, src, dst), index.pair_lines(merge.sha, src, dst)
    verdict = "HOLDS" if len(at_m) <= len(before) else "CONTRADICTED"
    reason = f"{n_lines(len(before))} {src} → {dst} before the PR, {len(at_m)} at the merge (the claim is about this PR only)"
    return dict(verdict=verdict, trivial=verdict == "HOLDS" and not before and not at_m, pair=[src, dst], reason=reason,
                counts=dict(parent=len(before), merge=len(at_m)),
                evidence=dict(merge=cite_lines(at_m, merge.sha, "merge", touched), B=[]))


def check_no_cycle(pair: tuple, context: str, merge, b_sha: str, index: ImportLineIndex, touched: list) -> dict:
    """breaks_cycle: the X <-> Y cycle existed before the PR (else NOT CHECKABLE: nothing to break), and is gone at the
    merge and at B; at the packages the PR names, if it names them."""
    x, y = pair
    if x is None:
        return dict(verdict="NOT CHECKABLE", pair=[x, y], reason="only one module named")
    sx, sy = named_subpackage(context, x), named_subpackage(context, y)
    scope = (sx, sy) if sx and sy and x.startswith("server/") else (None, None)
    nx, ny = (f"{x.split('/', 1)[-1]}.{scope[0]}", f"{y.split('/', 1)[-1]}.{scope[1]}") if scope[0] else (x, y)
    revs = ((merge.parent, "parent"), (merge.sha, "merge"), (b_sha, "B"))
    rows = {label: (index.pair_lines(rev, x, y, scope[0], scope[1]), index.pair_lines(rev, y, x, scope[1], scope[0]))
            for rev, label in revs}
    n = {label: [len(f), len(r)] for label, (f, r) in rows.items()}
    counts = dict(parent=n["parent"], merge=n["merge"], b=n["B"])
    named = " (packages named in the PR text)" if scope[0] else ""
    if not all(rows["parent"]):
        return dict(verdict="NOT CHECKABLE", pair=[x, y], scope=[nx, ny], counts=counts,
                    reason=f"no {nx} ⇄ {ny} cycle before the PR ({nx} → {ny}: {n['parent'][0]} lines, {ny} → {nx}: "
                           f"{n['parent'][1]}){named}: nothing to break")
    reason = (f"before the PR {nx} → {ny}: {n['parent'][0]} lines, {ny} → {nx}: {n['parent'][1]}; "
              f"{nx} → {ny}: {n['merge'][0]} lines at the merge, {n['B'][0]} at B; "
              f"{ny} → {nx}: {n['merge'][1]} at the merge, {n['B'][1]} at B" + named)
    ev = {label: cite_lines(rows[label][0], rev, label, touched)[:2] + cite_lines(rows[label][1], rev, label, touched)[:2]
          for rev, label in revs[1:]}
    out = dict(verdict=state_verdict(not all(rows["merge"]), not all(rows["B"])), trivial=False, pair=[x, y], reason=reason,
               scope=[nx, ny], counts=counts, evidence=ev)
    return add_named_class_evidence(out, context, merge, b_sha, index)


def named_subpackage(context: str, module: str) -> str | None:
    """`course.domain.Course` in the PR text -> "domain" for module server/course."""
    short = re.escape(module.split("/", 1)[-1])
    m = re.search(rf"(?<![\w.]){short}\.([a-z]\w*)\.[A-Z]\w*", context)
    return m.group(1) if m else None


def add_named_class_evidence(out: dict, context: str, merge, b_sha: str, index: ImportLineIndex) -> dict:
    """When the cycle has no lines left to cite, cite where the class the PR names now lives (e.g. `Organization`)."""
    if out["evidence"]["merge"] or out["evidence"]["B"] or out["verdict"] != "HOLDS":
        return out
    cls = re.search(r"`([A-Z][A-Za-z0-9]+)`", context)
    if not cls:
        return out
    for rev, label in ((merge.sha, "merge"), (b_sha, "B")):
        hit = find_class_file(index, rev, cls.group(1), label)
        if hit:
            out["evidence"][label] = [dict(hit, why=f"`{cls.group(1)}` lives here at {label}")]
    return out


def find_class_file(index: ImportLineIndex, rev: str, cls: str, label: str) -> dict | None:
    out = run_git_checked(index.repo, ["grep", "-n", "-E",
                          rf"^[[:space:]]*(public[[:space:]]+)?(abstract[[:space:]]+)?(class|interface|record|enum)[[:space:]]+{cls}([^A-Za-z0-9_]|$)",
                          rev, "--", f"*{cls}.java", f"*{cls}.ts"], ok=(0, 1))
    for raw in out.splitlines():
        parts = raw.split(":", 3)
        if len(parts) == 4 and parts[2].isdigit() and is_tracked_source(parts[1]):
            return dict(file=parts[1], start=int(parts[2]), end=int(parts[2]), rev=rev, at=label,
                        text=parts[3].strip(), module=index.mapper.module_of(parts[1]))
    return None


def check_move(claim: dict, context: str, pair: tuple, merge, b_sha: str, index: ImportLineIndex) -> dict:
    """moves_to: the named code lives in the target at the merge and at B, and (when a source is named) no longer in
    the source. A move of a whole module also needs the source module to be empty at the merge."""
    src, dst = pair
    token = moved_token(claim, src, dst)
    if token is None:
        return dict(verdict="NOT CHECKABLE", pair=[src, dst], reason="the text does not name the moved code by a name the files carry")
    if src is None and token.lower() == dst.split("/", 1)[-1].lower():
        return dict(verdict="NOT CHECKABLE", pair=[src, dst], reason="no source module named, so there is nothing to compare")
    checks = {label: move_facts(token, src, dst, rev, index) for rev, label in ((merge.sha, "merge"), (b_sha, "B"))}
    if not checks["merge"]["target_files"]:
        return dict(verdict="NOT CHECKABLE", pair=[src, dst], reason=f"module {dst} has no files at the merge")
    if not checks["merge"]["known"]:
        return dict(verdict="NOT CHECKABLE", pair=[src, dst], reason=f"no file in {dst} or {src or 'the repo'} carries the name {token}")
    moved = files_moved_into_target(merge, token, src, dst, index)
    if not moved:
        return dict(verdict="NOT CHECKABLE", pair=[src, dst], token=token,
                    reason=f"the PR's diff moves no file named like {token} into {dst} (files only present there prove no move)")
    ok_m, ok_b = checks["merge"]["ok"], checks["B"]["ok"]
    reason = f"the PR moved {len(moved)} file{'s' if len(moved) != 1 else ''} into {dst}; " + \
        "; ".join(f"at {label}: {c['text']}" for label, c in checks.items())
    ev = {label: [dict(e, rev=rev, at=label) for e in checks[label]["cite"]][:MAX_EVIDENCE]
          for rev, label in ((merge.sha, "merge"), (b_sha, "B"))}
    return dict(verdict=state_verdict(ok_m, ok_b), pair=[src, dst], reason=reason, token=token, evidence=ev,
                counts=dict(merge=checks["merge"]["counts"], b=checks["B"]["counts"]))


def files_moved_into_target(merge, token: str, src: str | None, dst: str, index: ImportLineIndex) -> list[str]:
    """Files the PR's own diff moved into dst (a rename, or a delete + add of the same file name) from another module
    (from src when the text names one), named like the token; a module-wide token (the source or target module's
    name) counts every file moved from src."""
    deleted = {posixpath.basename(fd.old): fd.old for fd in merge.files if fd.old and not fd.new}
    whole_module = token.lower() in {dst.split("/", 1)[-1].lower(), (src or "").split("/", 1)[-1].lower()}
    out = []
    for fd in merge.files:
        if not fd.new or index.mapper.module_of(fd.new) != dst:
            continue
        old = fd.old if fd.old and fd.old != fd.new else deleted.get(posixpath.basename(fd.new))
        from_module = index.mapper.module_of(old) if old else None
        if not old or from_module == dst or (src and from_module != src):
            continue
        if whole_module and src or is_named_like(fd.new, index.mapper.root_of(fd.new, dst), token):
            out.append(fd.new)
    return sorted(out)


def moved_token(claim: dict, src: str | None, dst: str) -> str | None:
    """A name the moved files carry: a module name in the moved thing, a backticked class name (`Organization`, not a
    title tag like `Development`:), or a hyphenated feature name; None for "one method", "code", ..."""
    thing = (claim.get("thing") or "").lower()
    names = [w for w in re.findall(r"[a-z][\w-]*", thing) if w not in WORDS_NOT_CODE]
    compact = re.sub(r"[\s_-]", "", thing)
    for short in (dst.split("/", 1)[-1], (src or "").split("/", 1)[-1]):
        if short and (short in names or short.replace("-", "") in compact):
            return short
    cls = re.search(r"`([A-Z][A-Za-z0-9]+)`(?!:)", claim["quote"])
    if cls:
        return cls.group(1)
    hyph = [w for w in names if "-" in w]
    return hyph[0] if hyph else None


def move_facts(token: str, src: str | None, dst: str, rev: str, index: ImportLineIndex) -> dict:
    """ok / not ok at one commit, plus whether that is known (a name no file carries proves nothing)."""
    tgt_files = index.module_files(rev, dst)
    src_files = index.module_files(rev, src) if src else []
    dst_short, src_short = dst.split("/", 1)[-1], (src or "").split("/", 1)[-1]
    if token.lower() == src_short.lower():                      # "move the course module to core": source must be gone
        in_tgt = [p for p in tgt_files if is_named_like(p, index.mapper.root_of(p, dst), token)]
        text = f"{len(src_files)} files left in {src}, {len(in_tgt)} files named like {token} in {dst}"
        return dict(ok=not src_files and bool(in_tgt), known=bool(src_files or in_tgt), target_files=tgt_files, text=text,
                    counts=[len(src_files), len(in_tgt)], cite=[file_cite(p, index) for p in (src_files or in_tgt)[:1]])
    broad = token.lower() == dst_short.lower()                  # a module word: only a leftover FOLDER of that name counts
    in_tgt = tgt_files if broad else [p for p in tgt_files if is_named_like(p, index.mapper.root_of(p, dst), token)]
    left = [p for p in src_files if is_named_like(p, index.mapper.root_of(p, src), token, folders_only=broad)]
    text = f"{len(in_tgt)} files of {token} in {dst}" + (f", {len(left)} still in {src}" if src else "")
    return dict(ok=bool(in_tgt) and not left, known=bool(in_tgt or left), target_files=tgt_files, text=text,
                counts=[len(in_tgt), len(left)], cite=[file_cite(p, index) for p in (left or in_tgt)[:1]])


def is_named_like(path: str, root: str, token: str, folders_only: bool = False) -> bool:
    """A folder or file below the module root is named like the token (quiz/, quiz-exercise.model.ts, QuizService)."""
    rel = path[len(root):] if path.startswith(root) else path
    t = token.lower()
    segments = rel.split("/")
    for seg in segments[:-1] if folders_only else segments:
        low = seg.lower()
        if low == t or low.startswith((t + "-", t + "_", t + ".")):
            return True
        if seg[:len(token)].lower() == t and (len(seg) == len(token) or seg[len(token):len(token) + 1].isupper()):
            return True
    return False


def file_cite(path: str, index: ImportLineIndex) -> dict:
    return dict(file=path, start=1, end=1, module=index.mapper.module_of(path), why="file named like the moved code")


def cite_lines(rows: list, rev: str, label: str, touched: list) -> list[dict]:
    """Up to MAX_EVIDENCE import lines, files the PR touched first."""
    t = set(touched)
    ranked = sorted(rows, key=lambda r: (r[0] not in t, r[0], r[1]))
    return [dict(file=p, start=n, end=n, rev=rev, at=label, text=txt, why=f"import at {label}"
                 + (" (file changed by this PR)" if p in t else "")) for p, n, _, txt in ranked[:MAX_EVIDENCE]]


# ================================================================ pairs (did -> said)

def build_pair_rows(rows: list[dict], impacts: dict, checked: list[dict], llm_on: bool, texts: dict) -> list[dict]:
    claims_on = defaultdict(list)
    for c in checked:
        if c.get("pair") and c["pair"][0]:
            claims_on[tuple(c["pair"])].append(c)
            if c["kind"] == "breaks_cycle":
                claims_on[(c["pair"][1], c["pair"][0])].append(c)
    out = []
    for r in rows:
        p = (r["src"], r["dst"])
        doc = documentation_state(r, claims_on.get(p, []), llm_on, texts)
        out.append(dict(r, impact=impacts[p], documentation=doc, claims=[c["id"] for c in claims_on.get(p, [])]))
    return out


DOC_OF_VERDICT = {"CONTRADICTED": "CONTRADICTS CLAIM", "REVERSED LATER": "CLAIM REVERSED LATER"}


def documentation_state(row: dict, claims: list[dict], llm_on: bool, texts: dict) -> str:
    """CONTRADICTS CLAIM (a structural claim was false at its merge) before CLAIM REVERSED LATER (true at the merge,
    reversed later) before EXPLICIT / RELOCATED / LLM states."""
    structural = [c["verdict"] for c in claims if c["kind"] in ("forbids", "removes", "breaks_cycle")]
    for verdict in ("CONTRADICTED", "REVERSED LATER"):
        if verdict in structural:
            return DOC_OF_VERDICT[verdict]
    birth_pr = (row.get("birth") or {}).get("pr")
    if any(c["pr"] == birth_pr for c in claims):
        return "EXPLICIT"
    if row["state"] == "RELOCATED":
        return "RELOCATED"
    if not llm_on:
        return "NOT CHECKED (LLM off)"
    return "INDETERMINATE" if birth_pr not in texts else "UNDOCUMENTED"


# ================================================================ top 3

def pick_top_cards(checked: list[dict], pairs: list[dict], sb, index: ImportLineIndex) -> list[dict]:
    """Three cards that each end in one decision: the strongest contradiction, the strongest kept structural
    promise, the strongest new dependency with impact that no claim explains. An empty slot takes the next best."""
    impact_of = {(p["src"], p["dst"]): p["impact"] for p in pairs}
    pair_of = {(p["src"], p["dst"]): p for p in pairs}
    contra = sorted((c for c in checked if c["verdict"] in ("CONTRADICTED", "REVERSED LATER") and c["kind"] != "moves_to"),
                    key=lambda c: (c["verdict"] != "CONTRADICTED", impact_rank(impact_of.get(tuple(c["pair"]), ["NONE FOUND"])),
                                   KIND_ORDER[c["kind"]], -c["pr"]))
    kept = sorted((c for c in checked if is_kept_promise(c) and c["kind"] != "moves_to"),
                  key=lambda c: (KIND_ORDER[c["kind"]], -c["pr"]))
    loose = sorted((p for p in pairs if has_new_dependency_with_impact(p) and p["documentation"] not in ("EXPLICIT",)),
                   key=lambda p: (impact_rank(p["impact"]), -p["lines_b"], -p["expanded_prs"], p["src"], p["dst"]))
    slots = [[claim_card(c, impact_of, pair_of, sb) for c in contra], [claim_card(c, impact_of, pair_of, sb) for c in kept],
             [pair_card(p, sb, index) for p in loose[:TOP_N]]]
    top = [s[0] for s in slots if s]
    rest = [card for s in slots for card in s[1:]]
    return (top + rest)[:TOP_N]


def claim_card(c: dict, impact_of: dict, pair_of: dict, sb) -> dict:
    pair = tuple(c["pair"])
    impact = impact_of.get(pair) or (impact_of.get((pair[1], pair[0])) if c["kind"] == "breaks_cycle" else None) or ["NONE FOUND"]
    row = pair_of.get(pair)
    doc = DOC_OF_VERDICT.get(c["verdict"], "EXPLICIT")
    reason = c["reason"]
    if c["kind"] == "breaks_cycle" and c.get("scope") and c["scope"][0] != pair[0] and "NEW 2-CYCLE" in impact:
        reason += f"; at module level {pair[0]} ⇄ {pair[1]} is still a two-way dependency through other packages"
    return dict(type="claim", id=c["id"], verdict=c["verdict"], kind=c["kind"], pr=c["pr"], pr_title=c["pr_title"],
                quote=c["quote"], tier=c["tier"], pair=c["pair"], reason=reason, merge=c["merge"],
                evidence=c["evidence"], documentation=doc, impact=impact,
                provenance=provenance_of(row) if row else None, action=action_for_claim(c, sb))


def pair_card(p: dict, sb, index: ImportLineIndex) -> dict:
    b = p["birth"] or {}
    ev_birth = [dict(file=b["file"], start=b["line"], end=b["line"], rev=b["sha"], at="merge",
                     why="first new import line, in the PR that introduced it")] if b.get("file") and b.get("line") else []
    at_b = cite_lines(index.pair_lines(sb.sha, p["src"], p["dst"]), sb.sha, "B", [b.get("file")])
    return dict(type="pair", id=f"pair:{p['src']}->{p['dst']}", verdict=None, pr=b.get("pr"), pr_title=b.get("title"),
                pair=[p["src"], p["dst"]], documentation=p["documentation"], impact=p["impact"], lines_b=p["lines_b"],
                provenance=provenance_of(p), evidence=dict(merge=ev_birth, B=at_b), merge=dict(sha=b.get("sha"), date=b.get("date")),
                reason=pair_card_reason(p),
                action=action_for_pair(p, sb))


def pair_card_reason(p: dict) -> str:
    """"none at A" only when A really had 0 import lines (a pair can be new in the module matrix with lines at A)."""
    at_a = "none at A" if not p.get("lines_a") else f"{p['lines_a']} at A"
    return f"{n_lines(p['lines_b'])} {p['src']} → {p['dst']} at B; {at_a}"


def provenance_of(row: dict) -> dict:
    b = row.get("birth") or {}
    return dict(caused_by=dict(pr=b.get("pr"), sha=b.get("sha"), short=b.get("short"), date=b.get("date"), title=b.get("title")),
                born_by=row.get("born_by"), state=row.get("state"),
                expanded_by=[dict(pr=e["pr"], sha=e["sha"], short=e["short"], date=e["date"]) for e in row.get("expanded_by") or []],
                expanded_more=row.get("expanded_more", 0))


def action_for_claim(c: dict, sb) -> dict:
    src, dst = c["pair"]
    if c["kind"] in ("forbids", "removes"):
        n = c["counts"].get("b", c["counts"].get("merge", 0))
        if c["verdict"] == "HOLDS":
            return dict(kind="make_rule", text=f"Make it a rule so {src} never depends on {dst} again.", rule=rule_text(src, dst, sb))
        return dict(kind="make_rule", text=f"Decide: make the believed boundary real (rule below; it fails today on "
                                           f"{n_lines(n)}, remove them first), or drop the belief.",
                    rule=rule_text(src, dst, sb))
    if c["kind"] == "breaks_cycle":
        a, b = sorted(c["pair"])
        return dict(kind="make_rule", text=f"Lock the broken cycle: a rule so {a} ↛ {b} stays true.", rule=rule_text(a, b, sb))
    return dict(kind="review", text="Check the move against the module's owners.", rule=None)


def action_for_pair(p: dict, sb) -> dict:
    if "RULE BREAK" in p["impact"]:
        return dict(kind="remove", text=f"Remove the dependency: {p['lines_b']} import lines break the repo's own module rule.", rule=None)
    return dict(kind="remove", text=f"Remove the dependency ({p['lines_b']} import lines) to undo the new 2-cycle, "
                                    f"or make it a rule if it is meant to stay.", rule=rule_text(p["src"], p["dst"], sb))


def rule_text(src: str, dst: str, sb) -> dict | None:
    """ArchUnit (Java modules) or ESLint no-restricted-imports (TS modules) that forbids src -> dst."""
    if src.startswith("server/") and dst.startswith("server/"):
        layout = find_archunit_layout(sb)
        root = next((m.package.rsplit(".", 1)[0] for m in sb.rules.modules), None) or java_root_of(sb)
        a, b = src.split("/", 1)[1], dst.split("/", 1)[1]
        name = f"{a}ShouldNotDependOn{b[:1].upper()}{b[1:]}".replace("-", "")
        base = layout.base_fqn.rsplit(".", 1)[-1] if layout else "an ArchUnit test class"
        body = (f"@Test\nvoid {name}() {{\n    noClasses().that().resideInAPackage(\"{root}.{a}..\")\n"
                f"        .should().dependOnClassesThat().resideInAPackage(\"{root}.{b}..\")\n        .check(productionClasses);\n}}")
        return dict(mechanism="ArchUnit", where=f"a test class extending {base}", body=body)
    if src.startswith("client/") and dst.startswith("client/"):
        a, b = src.split("/", 1)[1], dst.split("/", 1)[1]
        body = json.dumps({"files": [f"src/main/webapp/app/{a}/**/*.ts"], "rules": {"no-restricted-imports": ["error", {
            "patterns": [{"group": [f"app/{b}/*"], "message": f"{a} must not depend on {b}"}]}]}}, indent=2)
        return dict(mechanism="ESLint", where="an override in the client ESLint config", body=body)
    return None


def java_root_of(sb) -> str:
    return java_root(sb.files)


# ================================================================ output

def assemble_block(prov: dict, pairs: list[dict], checked: list[dict], top: list[dict], texts: dict, wanted: list[int],
                   cache: PrTextCache, llm_stats: dict, usage, modules: list[str]) -> dict:
    s = prov["summary"]
    relocated = sum(is_only_relocated(p) for p in pairs)
    with_impact = [p for p in pairs if has_new_dependency_with_impact(p)]
    verdicts = Counter(c["verdict"] for c in checked)
    funnel = dict(new_pairs=len(pairs), relocated=relocated, with_impact=len(with_impact), prs_selected=len(wanted),
                  prs_read=len(texts), prs_read_by_llm=llm_stats.get("prs_sent", 0), llm_usd=feature_usd(usage), top=len(top))
    trivial = sum(is_trivial(c) for c in checked)
    claim_line = dict(found=len(checked), checkable=sum(c["verdict"] != "NOT CHECKABLE" for c in checked),
                      hold=verdicts["HOLDS"] - trivial, trivial=trivial, contradicted=verdicts["CONTRADICTED"], reversed_later=verdicts["REVERSED LATER"],
                      not_checkable=verdicts["NOT CHECKABLE"], by_tier=dict(Counter(c["tier"] for c in checked)))
    return dict(status="ok", llm=llm_stats, header=llm_stats["status"], pr_text=cache.status(len(wanted), len(texts)),
                pr_text_stats=dict(cache.stats), funnel=funnel, claims_line=claim_line, provenance=s,
                impact_counts=dict(Counter(st for p in pairs for st in p["impact"])),
                documentation_counts=dict(Counter(p["documentation"] for p in pairs)),
                top=top, claims=[slim_claim(c) for c in checked], pairs=[slim_pair(p) for p in pairs],
                module_names=module_aliases(modules), hash=block_hash(checked, top))


def feature_usd(usage) -> float:
    rows = [r for r in usage.rows if str(r.get("finding") or "").startswith(intent_claims.LEDGER_PREFIX)]
    return round(sum(r.get("usd") or 0.0 for r in rows), 6)


def feature_usage(usage) -> dict:
    """Tokens and USD of this feature's rows in the shared ledger (llm_usage.json)."""
    rows = [r for r in usage.rows if str(r.get("finding") or "").startswith(intent_claims.LEDGER_PREFIX)]
    return dict(feature="said_vs_did", calls=sum(r["status"] == "ok" for r in rows), cache_hits=sum(r["status"] == "cache" for r in rows),
                tokens_in=sum(r["tokens_in"] for r in rows), tokens_out=sum(r["tokens_out"] for r in rows),
                usd=round(sum(r.get("usd") or 0.0 for r in rows), 6), status=usage.status())


def slim_claim(c: dict) -> dict:
    keep = ("id", "pr", "pr_title", "kind", "from", "to", "quote", "tier", "verdict", "trivial", "pair", "reason", "merge", "scope",
            "token", "counts", "agreement", "merged_after_b")
    out = {k: c[k] for k in keep if k in c}
    out["evidence"] = {k: v[:1] for k, v in (c.get("evidence") or {}).items()}
    return out


def slim_pair(p: dict) -> dict:
    b = p.get("birth") or {}
    return dict(src=p["src"], dst=p["dst"], state=p["state"], born_by=p["born_by"], relocated_by=p.get("relocated_by"),
                new_lines_later=p.get("new_lines_later", 0), lines_b=p["lines_b"],
                caused_by=dict(pr=b.get("pr"), short=b.get("short"), sha=b.get("sha"), date=b.get("date")) if b else None,
                expanded_by=[e["pr"] for e in p.get("expanded_by") or [] if e.get("pr")], expanded_more=p.get("expanded_more", 0),
                impact=p["impact"], documentation=p["documentation"], claims=p["claims"])


def block_hash(checked: list[dict], top: list[dict]) -> str:
    key = [[c["id"], c["verdict"]] for c in checked] + [[t["id"]] for t in top]
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]


def embed_cited_snippets(repo: str, top: list[dict]) -> dict:
    """'file@rev8:start:end' -> {s, t, a, b} for every file:line on the top cards, read at that commit."""
    out = {}
    for card in top:
        for items in (card.get("evidence") or {}).values():
            for e in items:
                key = f"{e['file']}@{str(e['rev'])[:8]}:{e['start']}:{e['end']}"
                if key in out:
                    continue
                text = subprocess.run(["git", "-C", repo, "show", f"{e['rev']}:{e['file']}"], capture_output=True,
                                      encoding="utf-8", errors="replace").stdout
                lines = text.splitlines()
                s = max(1, int(e["start"]) - SNIPPET_CONTEXT)
                last = min(len(lines), int(e["end"]) + SNIPPET_CONTEXT + 6)
                if lines and last >= s:
                    out[key] = dict(s=s, t="\n".join(lines[s - 1:last]), a=int(e["start"]), b=int(e["end"]))
    return out


# ================================================================ judge.md

def markdown_lines(block: dict | None, pr_url=None) -> list[str]:
    """The "Said vs. Did" section of judge.md (empty when the block is missing)."""
    if not block:
        return []
    L = ["", "## Said vs. Did: what PRs said about structure vs what the graph shows", ""]
    if block.get("status") != "ok":
        return L + [f"- Not shown: {block.get('reason') or block.get('error') or 'no data'}."]
    f, c, p = block["funnel"], block["claims_line"], block["provenance"]
    L += [f"> {block['header']}", "",
          f"- **Funnel:** {f['new_pairs']} new module dependencies → {f['relocated']} relocated (moved code or module "
          f"extraction) → {f['with_impact']} with impact (new direct 2-cycle or rule break) → {f['prs_read']} PRs read "
          f"(patterns; {f['prs_read_by_llm']} by the LLM, ${f['llm_usd']}) → top {f['top']}.",
          f"- **Claims:** {c['found']} found · {c['checkable']} checkable · {c['hold']} hold · {c['contradicted']} contradicted"
          f" · {c['reversed_later']} reversed later · {c.get('trivial', 0)} trivially true (never violated) · {c['not_checkable']} not checkable.",
          f"- **Provenance:** {p['attributed']}/{p['new_pairs']} new dependencies have a birth commit "
          f"({round(100 * (p['attribution_rate'] or 0), 1)}%); replayed counts equal B for {p['replay']['matching']}/"
          f"{p['replay']['pairs']} pairs ({round(100 * p['replay']['agreement'], 1)}%, needs ≥ {round(100 * p['replay']['threshold'])}%).",
          f"- **PR text:** {block['pr_text']}.", ""]
    for n, card in enumerate(block.get("top") or [], 1):
        L += card_markdown(n, card, pr_url)
    return L


def card_markdown(n: int, card: dict, pr_url) -> list[str]:
    ref = lambda pr: (f"[PR #{pr}]({pr_url(pr)})" if pr_url else f"PR #{pr}") if pr else "a commit without PR"
    head = card["verdict"] or " · ".join(card["impact"])
    L = [f"### {n}. {head}: {card['pair'][0] or '?'} → {card['pair'][1]} ({ref(card['pr'])})", ""]
    if card.get("quote"):
        L += [f"> “{card['quote']}”", ""]
    L.append(f"- **Measured:** {card['reason']}.")
    for label, items in (card.get("evidence") or {}).items():
        if items:
            e = items[0]
            L.append(f"- **At {label}** (`{str(e['rev'])[:8]}`): `{e['file']}:{e['start']}`" + (f" `{e['text']}`" if e.get("text") else ""))
    prov = card.get("provenance") or {}
    cb = prov.get("caused_by") or {}
    if cb.get("pr") or cb.get("short"):
        more = ", ".join(f"#{e['pr']}" for e in prov.get("expanded_by") or [] if e.get("pr"))
        L.append(f"- **Introduced or moved by** {ref(cb.get('pr'))} ({cb.get('date')}, {prov.get('born_by')})" + (f"; expanded by {more}" if more else ""))
    L.append(f"- **Documentation:** {card['documentation']} · **Impact:** {', '.join(card['impact'])}")
    L.append(f"- **Action:** {card['action']['text']}")
    return L + [""]
