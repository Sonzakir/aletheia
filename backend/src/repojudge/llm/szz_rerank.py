"""LLM4SZZ re-rank hook (Tang et al., ISSTA 2025): an LLM picks the most likely bug-introducing commit among the
B-SZZ candidates, for the TOP findings only.

* Scope: per top finding, up to MAX_FIXES_PER_FINDING fixes in its files that have >= 2 candidates (one candidate
  leaves nothing to re-rank). Only the fix subject, the deleted lines and the candidates' subjects / blamed line
  numbers are sent, never the repo.
* Citation check: the answer counts only if the chosen sha is one of the candidates sent AND every cited line is a
  line that git blame attributed to that candidate. Otherwise it is dropped ("rejected_bad_citation").
* Without a key nothing is sent: llm4szz_plan.json holds the exact prompts and the estimated cost (same heuristic
  and models as llm_plan.json; this module only gets plain dicts from judge/szz.py, so llm/ imports nothing else) and the status is "off (no key)". Replies are cached in <out>/.llm_cache/llm4szz/.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from repojudge.llm import client as llm_client
from repojudge.llm.usage import PLAN_MODELS, Usage

MAX_FIXES_PER_FINDING = 2
MAX_LINES_SENT = 20
SYSTEM = (
    "You find the commit that introduced a bug (SZZ re-ranking). You get a bug-fix commit, the lines it deleted or "
    "changed, and the candidate commits that last wrote those lines according to git blame. Pick the ONE candidate "
    "most likely to have introduced the bug the fix repairs. Use only the given facts. Reply as JSON: "
    '{"introducing": "<candidate sha>", "cited_lines": [{"file": str, "line": int}], '
    '"confidence": "low"|"medium"|"high", "reason": str}'
)


# ---------------------------------------------------------------- 1 which fixes, which prompt
def select_fixes_for_finding(f: dict, szz: dict) -> list[dict]:
    """The most recent fixes in the finding's files with at least two candidate introducers."""
    shas = set((f.get("szz") or {}).get("fix_shas") or [])
    recs = [r for r in szz.get("fixes", []) if r["sha"] in shas and len(r["candidates"]) >= 2]
    return sorted(recs, key=lambda r: (r["date"], r["sha"]))[-MAX_FIXES_PER_FINDING:]


def build_packet(fix: dict, commits: dict) -> dict:
    lines = [dict(file=p, line=n, code=code, blamed_to=sha[:12]) for p, rows in sorted(fix["files"].items())
             for n, sha, code in rows if sha in commits][:MAX_LINES_SENT]
    sent = {ln["blamed_to"] for ln in lines}
    cands = [dict(sha=s[:12], date=commits[s]["date"][:10], subject=commits[s]["subject"], pr=commits[s]["pr"])
             for s in fix["candidates"] if s[:12] in sent]
    return dict(fix=dict(sha=fix["sha"][:12], date=fix["date"][:10], subject=fix["subject"]), changed_lines=lines,
                candidates=cands)


def user_message(pkt: dict) -> str:
    return json.dumps(pkt, sort_keys=True)


def prompt_sha(pkt: dict) -> str:
    return hashlib.sha256((SYSTEM + user_message(pkt)).encode()).hexdigest()[:16]


def is_citation_valid(reply: dict, pkt: dict) -> bool:
    """The chosen sha is a candidate that was sent, and every cited line was blamed to it."""
    if not isinstance(reply, dict):
        return False
    pick = str(reply.get("introducing") or "")[:12]
    if len(pick) < 7 or not any(c["sha"].startswith(pick) or pick.startswith(c["sha"]) for c in pkt["candidates"]):
        return False
    own = {(ln["file"], ln["line"]) for ln in pkt["changed_lines"] if ln["blamed_to"].startswith(pick[:7])}
    cited = reply.get("cited_lines") or []
    try:
        return bool(cited) and all((c.get("file"), int(c.get("line"))) in own for c in cited)
    except (TypeError, ValueError, AttributeError):
        return False


# ---------------------------------------------------------------- 2 plan (no key) or calls (key)
def build_plan(packets: list[tuple[str, dict]]) -> dict:
    prompts = [dict(finding=fid, fix=pkt["fix"]["sha"], prompt_sha=prompt_sha(pkt),
                    est_tokens_in=llm_client.estimate_tokens(SYSTEM + user_message(pkt)),
                    est_tokens_out=llm_client.EST_OUTPUT_TOKENS, user=user_message(pkt)) for fid, pkt in packets]
    tin = sum(p["est_tokens_in"] for p in prompts)
    tout = llm_client.EST_OUTPUT_TOKENS * len(prompts)
    return dict(calls=len(prompts), est_tokens_in=tin, est_tokens_out=tout,
                est_usd={m: llm_client.cost_usd(m, tin, tout) for m in PLAN_MODELS},
                heuristic=f"input = ceil(chars / {llm_client.CHARS_PER_TOKEN}); output = {llm_client.EST_OUTPUT_TOKENS} per call",
                system=SYSTEM, prompts=prompts)


def default_call(pkt: dict, cfg) -> tuple[dict, dict]:
    return llm_client.complete_json(cfg, SYSTEM, user_message(pkt))


def read_cached_or_request(pkt: dict, fid: str, cache: Path, usage: Usage, call) -> dict | None:
    sha = prompt_sha(pkt)
    cp = cache / f"{sha}.json"
    if cp.exists():
        usage.add_cache_hit(fid, None, sha)
        return json.loads(cp.read_text())
    if not usage.can_spend():
        return None
    t0 = time.time()
    try:
        reply, u = call(pkt, usage.cfg)
    except Exception as e:  # noqa: BLE001 - the deterministic report must not depend on the network
        usage.add_error(fid, None, sha, str(e))
        return None
    usage.add(u, fid, None, sha, int((time.time() - t0) * 1000))
    cache.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps(reply, sort_keys=True))
    return reply


def judge_reply(reply: dict | None, pkt: dict, fix: dict, commits: dict) -> dict:
    if reply is None:
        return dict(status="no answer (budget or error)")
    if not is_citation_valid(reply, pkt):
        return dict(status="rejected_bad_citation")
    pick = next(s for s in fix["candidates"] if s.startswith(str(reply["introducing"])[:7]))
    return dict(status="ok", introducing=pick, pr=commits[pick]["pr"], confidence=reply.get("confidence"),
                reason=str(reply.get("reason") or "")[:200], agrees_with_r_szz=pick == fix["introducing"])


def rerank_top_findings(top: list[dict], szz: dict, out: Path, usage: Usage, call=default_call) -> dict:
    """Adds f['szz']['llm4szz'] per top finding when a key is set; always writes llm4szz_plan.json."""
    commits = szz.get("commits", {})
    work = [(f, fix, build_packet(fix, commits)) for f in top for fix in select_fixes_for_finding(f, szz)]
    work = [(f, fix, pkt) for f, fix, pkt in work if len(pkt["candidates"]) >= 2]
    plan = build_plan([(f["id"], pkt) for f, _, pkt in work])
    (Path(out) / "llm4szz_plan.json").write_text(json.dumps(plan, indent=1, sort_keys=True))
    status = "on" if usage.is_calling_enabled() else usage.status().replace("LLM ", "")
    if usage.is_calling_enabled():
        for f, fix, pkt in work:
            reply = read_cached_or_request(pkt, f["id"], Path(out) / ".llm_cache" / "llm4szz", usage, call)
            f["szz"].setdefault("llm4szz", []).append(dict(fix=fix["sha"], **judge_reply(reply, pkt, fix, commits)))
    answered = [x for f, _, _ in work for x in (f.get("szz") or {}).get("llm4szz", [])]
    return dict(status=status, method="LLM4SZZ re-rank (Tang et al. ISSTA 2025) of B-SZZ candidates, top findings only",
                fixes=len(work), plan={k: v for k, v in plan.items() if k not in ("prompts", "system")},
                ok=sum(1 for x in answered if x["status"] == "ok"),
                rejected=sum(1 for x in answered if x["status"] == "rejected_bad_citation"))


def markdown_lines(res: dict | None) -> list[str]:
    if not res:
        return []
    p = res["plan"]
    est = ", ".join(f"{m} USD {v}" for m, v in p["est_usd"].items())
    line = (f"- LLM4SZZ re-rank: {res['status']}; {res['fixes']} fix(es) with 2+ candidates in the top findings; "
            f"cost preview {p['calls']} calls, ~{p['est_tokens_in']} in / ~{p['est_tokens_out']} out tokens ({est}). "
            "Prompts: `llm4szz_plan.json`.")
    if res["status"] == "on":
        line += f" {res['ok']} answers passed the citation check, {res['rejected']} rejected."
    return [line, ""]
