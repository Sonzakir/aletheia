"""Just-in-time (JIT) change risk per commit / PR (Kamei et al., TSE 2013), labelled by SZZ, in plain numpy.

Features per commit (Kamei's change metrics; LT and the REXP/SEXP variants are left out):
    la, ld   lines added / deleted (code files)          nf, nd, ns  files, directories, subsystems (declared modules)
    entropy  how evenly the change is spread over files    exp         prior commits by the author
    nuc      prior changes to the touched files            ndev        distinct prior authors of the touched files
    age      mean days since the touched files last changed  fix       the commit is a fix (title regex)
History state (exp, nuc, ndev, age) starts 12 months before A, so the first commits after A are not "new".
Label = SZZ named the commit as a candidate bug-introducing commit for some fix between A and B (szz.py).
Model: L2 logistic regression with balanced class weights on log1p + standardised features; time-ordered split
(train on the oldest TRAIN_SHARE of the A..B commits, test on the rest); AUC reported as is, even when weak, next to
the one-feature LA baseline (Zeng et al. ISSTA 2021: added lines alone match deep JIT models).
Caveat (said in the output): test commits near B had less time to be blamed, so their labels are incomplete.
Scoring: open PRs from the gh cache with a FILES-ONLY model (the cache has file lists, not line counts or authors),
otherwise / additionally the latest LATEST_N commits before B with the full model.
"""
from __future__ import annotations

import json
import math
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

from repojudge.judge.archaeology import FIX, MAX_FILES, PR_NUM
from repojudge.judge.snapshots import git

FEATURES = ("la", "ld", "nf", "nd", "ns", "entropy", "exp", "nuc", "ndev", "age", "fix")
FILE_FEATURES = ("nf", "nd", "ns", "nuc", "ndev", "age")
LOG_FEATURES = {"la", "ld", "nf", "nd", "ns", "exp", "nuc", "ndev", "age"}
TRAIN_SHARE = 0.7
LATEST_N = 20
RISKY_PERCENTILE = 0.8          # riskiest 20% (of the open PRs; latest commits: of the test-set scores)
L2, LR, ITERS = 1e-2, 0.5, 600
CODE_PATHS = ("*.java", "*.ts", "*.tsx")
RENAME = re.compile(r"^(.*)\{(.*) => (.*)\}(.*)$")


@dataclass
class Change:
    sha: str
    date: str
    author: str
    subject: str
    files: list = field(default_factory=list)       # [(new path, old path, added, deleted)]


# ---------------------------------------------------------------- 1 read commits with line counts
def split_numstat_path(p: str) -> tuple[str, str]:
    """'src/{a => b}/X.java' -> ('src/b/X.java', 'src/a/X.java'); 'x => y' -> ('y', 'x'); plain -> (p, p)."""
    m = RENAME.match(p)
    if m:
        return (m.group(1) + m.group(3) + m.group(4)).replace("//", "/"), (m.group(1) + m.group(2) + m.group(4)).replace("//", "/")
    if " => " in p:
        old, new = p.split(" => ", 1)
        return new, old
    return p, p


def read_changes(repo: str, start: str, end: str) -> list[Change]:
    """Oldest first: one `git log --numstat` pass over start..end (code files only, no merges)."""
    out = git(repo, "log", "--reverse", "--no-merges", "-M", "--numstat", "--format=##J##%H|%cI|%ae|%s",
              f"{start}..{end}", "--", *CODE_PATHS)
    changes, cur = [], None
    for line in out.splitlines():
        if line.startswith("##J##"):
            sha, date, author, subject = line[5:].split("|", 3)
            cur = Change(sha, date, author.lower(), subject)
            changes.append(cur)
        elif cur is not None and line.count("\t") >= 2:
            a, d, p = line.split("\t", 2)
            new, old = split_numstat_path(p)
            cur.files.append((new, old, int(a) if a.isdigit() else 0, int(d) if d.isdigit() else 0))
    return changes


# ---------------------------------------------------------------- 2 Kamei change metrics
def subsystem_of(path: str, declared: dict) -> str:
    return declared.get(path) or "/".join(path.split("/")[:3])


def change_entropy(lines_per_file: list[int]) -> float:
    """Normalised Shannon entropy of the modified lines over files (0 = one file, 1 = perfectly spread)."""
    tot = sum(lines_per_file)
    if len(lines_per_file) < 2 or tot == 0:
        return 0.0
    h = -sum((n / tot) * math.log2(n / tot) for n in lines_per_file if n)
    return round(h / math.log2(len(lines_per_file)), 6)


def days_between(a: str, b: str) -> float:
    return max(0.0, (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() / 86400)


class FileHistory:
    """Who changed which file how often and when, up to the current commit (state for exp / nuc / ndev / age)."""

    def __init__(self):
        self.author_commits = Counter()
        self.changes = Counter()
        self.devs = defaultdict(set)
        self.last = {}

    def file_features(self, paths: list[str], declared: dict, now: str) -> dict:
        nuc = sum(self.changes[p] for p in paths)
        devs = set().union(*(self.devs[p] for p in paths)) if paths else set()
        ages = [days_between(self.last[p], now) for p in paths if p in self.last]
        return dict(nf=len(paths), nd=len({p.rsplit("/", 1)[0] for p in paths}),
                    ns=len({subsystem_of(p, declared) for p in paths}), nuc=nuc, ndev=len(devs),
                    age=round(sum(ages) / len(ages), 3) if ages else 0.0)

    def record(self, ch: Change) -> None:
        self.author_commits[ch.author] += 1
        for new, old, _, _ in ch.files:
            if old != new and old in self.last:
                self.changes[new] += self.changes.pop(old, 0)
                self.devs[new] |= self.devs.pop(old, set())
                self.last[new] = self.last.pop(old)
            self.changes[new] += 1
            self.devs[new].add(ch.author)
            self.last[new] = ch.date


def build_feature_rows(changes: list[Change], examples: set, declared: dict) -> tuple[list[dict], FileHistory]:
    """One row per example commit (features from the state BEFORE it), plus the history state at the end."""
    fh, rows = FileHistory(), []
    for ch in changes:
        if ch.sha in examples and ch.files:
            paths = [old for _, old, _, _ in ch.files]
            row = dict(sha=ch.sha, date=ch.date, subject=ch.subject[:120], pr=_pr_of(ch.subject),
                       la=sum(a for *_, a, _ in ch.files), ld=sum(d for *_, d in ch.files),
                       entropy=change_entropy([a + d for *_, a, d in ch.files]), exp=fh.author_commits[ch.author],
                       fix=int(bool(FIX.search(ch.subject))), **fh.file_features(paths, declared, ch.date))
            rows.append(row)
        fh.record(ch)
    return rows, fh


def _pr_of(subject: str) -> int | None:
    m = PR_NUM.search(subject)
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- 3 logistic regression + AUC (numpy only)
def to_matrix(rows: list[dict], features: tuple) -> np.ndarray:
    return np.array([[math.log1p(r[f]) if f in LOG_FEATURES else float(r[f]) for f in features] for r in rows], dtype=float)


def fit_logistic(X: np.ndarray, y: np.ndarray) -> dict:
    """Full-batch gradient descent, balanced class weights, L2; deterministic (zero init, fixed steps)."""
    mu, sd = X.mean(axis=0), X.std(axis=0)
    sd[sd == 0] = 1.0
    Z = (X - mu) / sd
    pos = max(1, int(y.sum()))
    neg = max(1, len(y) - pos)
    wts = np.where(y == 1, len(y) / (2 * pos), len(y) / (2 * neg))
    w, b = np.zeros(Z.shape[1]), 0.0
    for _ in range(ITERS):
        p = 1 / (1 + np.exp(-(Z @ w + b)))
        g = wts * (p - y)
        w -= LR * (Z.T @ g / len(y) + L2 * w)
        b -= LR * g.mean()
    return dict(w=w, b=b, mu=mu, sd=sd)


def predict(model: dict, X: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-(((X - model["mu"]) / model["sd"]) @ model["w"] + model["b"])))


def auc(y: np.ndarray, p: np.ndarray) -> float | None:
    """Mann-Whitney AUC with tied scores sharing their average rank; None if a class is missing."""
    n1 = int(y.sum())
    n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return None
    order = np.argsort(p, kind="mergesort")
    ranks = np.empty(len(p))
    sp = p[order]
    i = 0
    while i < len(sp):
        j = i
        while j + 1 < len(sp) and sp[j + 1] == sp[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return round(float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)), 3)


def split_by_time(rows: list[dict], share: float = TRAIN_SHARE) -> tuple[list[dict], list[dict]]:
    rows = sorted(rows, key=lambda r: (r["date"], r["sha"]))
    cut = int(len(rows) * share)
    return rows[:cut], rows[cut:]


def train_and_evaluate(train: list[dict], test: list[dict], features: tuple) -> dict:
    ytr = np.array([r["label"] for r in train], dtype=float)
    yte = np.array([r["label"] for r in test], dtype=float)
    model = fit_logistic(to_matrix(train, features), ytr)
    p_test = predict(model, to_matrix(test, features)) if test else np.array([])
    return dict(model=model, features=features, auc_test=auc(yte, p_test) if test else None,
                auc_train=auc(ytr, predict(model, to_matrix(train, features))), test_scores=np.sort(p_test))


def percentile_of(score: float, sorted_scores: np.ndarray) -> float:
    return round(float(np.searchsorted(sorted_scores, score, side="right") / len(sorted_scores)), 3) if len(sorted_scores) else 0.0


# ---------------------------------------------------------------- 4 score open PRs / latest commits
def score_latest_commits(rows: list[dict], fit: dict, n: int = LATEST_N) -> list[dict]:
    latest = sorted(rows, key=lambda r: (r["date"], r["sha"]))[-n:]
    p = predict(fit["model"], to_matrix(latest, fit["features"])) if latest else []
    return [dict(sha=r["sha"][:10], date=r["date"][:10], pr=r["pr"], subject=r["subject"][:90], risk=round(float(s), 3),
                 percentile=percentile_of(float(s), fit["test_scores"]), la=r["la"], ld=r["ld"], nf=r["nf"])
            for r, s in sorted(zip(latest, p), key=lambda rs: (-rs[1], rs[0]["sha"]))]


def score_open_prs(open_prs: dict, fh: FileHistory, declared: dict, fit_files: dict, now: str) -> list[dict]:
    """Files-only features of each open PR against the history state at B (the gh cache has no sizes / authors)."""
    out = []
    for n, d in sorted(open_prs.items(), key=lambda kv: int(kv[0])):
        paths = sorted(p for p in d.get("files", []) if p.endswith((".java", ".ts", ".tsx")))
        if not paths:
            continue
        row = fh.file_features(paths, declared, now)
        s = float(predict(fit_files["model"], to_matrix([row], fit_files["features"]))[0])
        out.append(dict(pr=int(n), title=d.get("title", "")[:90], risk=round(s, 3),
                        percentile=percentile_of(s, fit_files["test_scores"]), **row))
    return rank_open_prs_against_each_other(sorted(out, key=lambda r: (-r["risk"], r["pr"])))


def rank_open_prs_against_each_other(prs: list[dict]) -> list[dict]:
    """An open PR bundles many commits, so most of them out-score single commits; 'risky' is therefore relative
    to the other open PRs (share_of_open = 0.2 means the riskiest fifth)."""
    for i, r in enumerate(prs):
        r["share_of_open"] = round((i + 1) / len(prs), 3)
    return prs


# ---------------------------------------------------------------- 5 the step
def label_rows(rows: list[dict], szz: dict) -> None:
    buggy = {s for f in szz.get("fixes", []) for s in f["candidates"]}
    for r in rows:
        r["label"] = int(r["sha"] in buggy)


def coefficients(fit: dict) -> dict:
    return {f: round(float(w), 3) for f, w in zip(fit["features"], fit["model"]["w"])}


def run_jit(repo: str, start: str, hist, szz: dict, declared: dict, gh_data: dict | None, out: Path, b_date: str) -> dict:
    """jit.json: per-commit change risk trained on SZZ labels (time-ordered split), open PRs / latest commits scored."""
    t0 = time.time()
    examples = {c.sha for c in hist.commits if len(c.files) <= MAX_FILES}
    rows, fh = build_feature_rows(read_changes(repo, start, hist.b), examples, declared)
    label_rows(rows, szz)
    train, test = split_by_time(rows)
    if len(train) < 20 or not any(r["label"] for r in train):
        return write_jit_json(out, dict(status="skipped: too few labelled commits", n=len(rows)))
    full, files_only, la_only = (train_and_evaluate(train, test, fs) for fs in (FEATURES, FILE_FEATURES, ("la",)))
    open_prs = (gh_data or {}).get("open_prs") or {}
    res = dict(
        status="ok", method="Kamei et al. TSE 2013 change metrics, L2 logistic regression (numpy), SZZ labels",
        label="suspected: labels come from SZZ (about half right on Java); risk is a ranking aid, not a verdict",
        n_commits=len(rows), n_train=len(train), n_test=len(test), cut_date=test[0]["date"][:10] if test else None,
        positives_train=sum(r["label"] for r in train), positives_test=sum(r["label"] for r in test),
        auc_test=full["auc_test"], auc_train=full["auc_train"], auc_test_files_only=files_only["auc_test"],
        auc_test_la_only=la_only["auc_test"], coefficients=coefficients(full), coefficients_files_only=coefficients(files_only),
        caveat=("test commits near B had less time to be blamed by a later fix, so test labels are incomplete; and big "
                "commits have more lines a later fix can blame, so size predicts SZZ labels partly by construction"),
        open_prs_scored=score_open_prs(open_prs, fh, declared, files_only, b_date),
        open_pr_model="files-only (nf, nd, ns, nuc, ndev, age): the gh cache has file lists, not line counts or authors",
        latest_commits=score_latest_commits(rows, full),
        note=None if open_prs else f"no open PRs in the gh cache: scored the latest {LATEST_N} commits before B instead",
        seconds=round(time.time() - t0, 1))
    return write_jit_json(out, res)


def write_jit_json(out: Path, res: dict) -> dict:
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / "jit.json").write_text(json.dumps(res, indent=1, sort_keys=True))
    return res


def risky_open_prs(jit: dict) -> dict[int, dict]:
    """The riskiest fifth of the open PRs (relative ranking, see rank_open_prs_against_each_other)."""
    return {r["pr"]: r for r in jit.get("open_prs_scored") or [] if r["share_of_open"] <= round(1 - RISKY_PERCENTILE, 3)}


def annotate_findings_with_open_pr_risk(findings: list[dict], jit: dict) -> int:
    """f['jit_open_pr'] for findings an open PR in the riskiest fifth touches (text only, no ranking effect)."""
    risky, n = risky_open_prs(jit), 0
    total = len(jit.get("open_prs_scored") or [])
    for f in findings:
        hits = [risky[p] for p in (f.get("rank") or {}).get("open_prs") or [] if p in risky]
        if hits:
            h = min(hits, key=lambda r: (r["share_of_open"], r["pr"]))
            f["jit_open_pr"] = dict(pr=h["pr"], risk=h["risk"], share_of_open=h["share_of_open"], percentile=h["percentile"],
                                    text=f"open PR #{h['pr']} is among the riskiest {max(1, round(100 * h['share_of_open']))}% "
                                         f"of {total} open PRs ({h['nf']} code files, {h['ns']} modules; files-only JIT model, "
                                         f"AUC {jit.get('auc_test_files_only')}; suspected)")
            n += 1
    return n


def markdown_lines(jit: dict | None) -> list[str]:
    if not jit:
        return []
    L = ["## Change risk per commit (JIT, Kamei et al. TSE 2013)", ""]
    if jit.get("status") != "ok":
        return L + [f"- {jit.get('status')}.", ""]
    L += [f"- {jit['method']}; {jit['label']}.",
          f"- {jit['n_commits']} commits A..B; trained on the oldest {jit['n_train']} ({jit['positives_train']} SZZ-blamed), "
          f"tested on the {jit['n_test']} after {jit['cut_date']} ({jit['positives_test']} blamed).",
          f"- Test AUC {jit['auc_test']} (all features), {jit['auc_test_files_only']} (files only), {jit['auc_test_la_only']} "
          f"(added lines only, LApredict baseline); train AUC {jit['auc_train']}. 0.5 = coin flip. Caveat: {jit['caveat']}.",
          "- Strongest risk factors (standardised weights): " + ", ".join(
              f"{k} {v:+.2f}" for k, v in sorted(jit["coefficients"].items(), key=lambda kv: (-abs(kv[1]), kv[0]))[:4]) + "."]
    if jit["open_prs_scored"]:
        L.append("- Riskiest open PRs (" + jit["open_pr_model"] + "): " + "; ".join(
            f"#{r['pr']} {r['title'][:50]} (risk {r['risk']})" for r in jit["open_prs_scored"][:5]))
    if jit.get("note"):
        L.append(f"- {jit['note']}.")
    L.append("- Riskiest of the latest commits: " + "; ".join(
        f"{('#' + str(r['pr'])) if r['pr'] else r['sha']} {r['subject'][:50]} (risk {r['risk']}, top {max(1, round(100 * (1 - r['percentile'])))}%)"
        for r in jit["latest_commits"][:3]) + ".")
    return L + [""]
