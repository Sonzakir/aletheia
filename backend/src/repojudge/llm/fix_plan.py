"""AI fix plan, step 2: ask the LLM for a concrete fix plan per top finding, then check every part of the answer.

Input: the packet from judge/fix_plan.py (plain dict; `llm` imports nothing outside llm/). Output per finding:
    problem        1-2 sentences, grounded in the packet
    steps          2-5 concrete actions, each with its targets (classes / methods / files)
    affected_files files that change; new_names: classes/files the plan proposes to create
    risk, effort   low|medium|high, S|M|L;  safety_test: the first test to write before refactoring
Checks (deterministic, no second LLM):
    vocabulary     every CamelCase class, camelCase method or file name in the text must be in the packet, be a
                   declared new name, or be a known framework word; otherwise that step is DROPPED with the reason
    numbers        every number must appear in the packet (0-5 allowed: step counts, "split into 2"); else DROPPED
    citations      cited line ranges must lie inside the evidence ranges that were sent
    on target      at least one kept step must name the finding's own class/file, else the plan is REJECTED
    grounded       the "problem" text must pass the vocabulary and number checks, else the plan is REJECTED
Status: ok (all kept) | partial (some steps dropped) | rejected (+ reason) | no answer (budget/error).
Same robustness as the LLM judge: replies cached by prompt hash (re-runs identical and free), token ledger,
budget guard; without a key only fix_plan_plan.json (exact prompts + estimated cost) is written.
The plan never changes ranking, verdicts or the hash.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from repojudge.llm import client as llm_client
from repojudge.llm.usage import PLAN_MODELS, Usage

EST_OUTPUT_TOKENS = 700
SYSTEM = (
    "You are a senior software engineer. You get ONE architecture/design finding from static analysis: the measured "
    "facts, the deterministic fix the tool computed (what_if), the cited code lines (each line starts with its line "
    "number), the file's methods and imports, and the PRs that made it worse. Write a concrete, safe fix plan a "
    "developer can start today. Rules: use only names that appear in the input, except new classes/files you propose, "
    "which you must list in new_names; copy numbers verbatim from the input, never compute new ones; do not contradict "
    "the tool's what_if fix (refine it into steps); cite only line ranges whose lines appear numbered in the evidence "
    "code (the start/end of members are not citable, those lines were not shown); "
    "2 to 5 steps; no code patches. Reply as JSON: "
    '{"problem": str, "steps": [{"action": str, "targets": [str]}], "affected_files": [str], "new_names": [str], '
    '"risk": "low"|"medium"|"high", "effort": "S"|"M"|"L", "safety_test": str, '
    '"cited": [{"file": str, "start": int, "end": int}]}'
)
RISKS, EFFORTS = ("low", "medium", "high"), ("S", "M", "L")
FRAMEWORK_WORDS = {
    "ArchUnit", "TypeScript", "JavaScript", "GitHub", "OpenAPI", "RestController", "Controller", "Service",
    "Repository", "Component", "Injectable", "GetMapping", "PostMapping", "PutMapping", "DeleteMapping",
    "PatchMapping", "RequestMapping", "PreAuthorize", "Transactional", "SpringBoot", "JUnit", "Mockito", "MockMvc",
    "WebMvcTest", "SpringBootTest", "DataJpaTest", "ResponseEntity", "HttpStatus", "Optional", "List", "Map", "Set",
    "String", "Long", "Integer", "Boolean", "Object", "Exception", "RuntimeException", "NgModule", "HttpClient",
    "Observable", "Angular", "Spring", "Java", "Hibernate", "JPA", "DTO", "API", "REST", "PR", "CI", "SQL", "URL",
    # JDK / Spring / test vocabulary a fix plan may legitimately name (audit: these were dropped as "unknown")
    "ApplicationEvent", "ApplicationEventPublisher", "EventListener", "TransactionalEventListener", "EntityManager",
    "RestTemplate", "WebClient", "JpaRepository", "CrudRepository", "RequestBody", "PathVariable", "RequestParam",
    "Autowired", "Bean", "Configuration", "Profile", "Value", "Async", "Scheduled", "Entity", "Table", "Query",
    "AssertJ", "BeforeEach", "AfterEach", "ParameterizedTest", "MockBean", "SpyBean", "InjectMocks", "Mock",
    "IllegalArgumentException", "IllegalStateException", "NullPointerException", "Collectors", "Stream",
    "CompletableFuture", "LocalDate", "ZonedDateTime", "UUID", "JSON", "HTTP", "DB", "UI", "JDK", "JVM", "Gradle",
    "Maven", "Kotlin", "Python", "Django", "Jest", "Cypress", "Playwright", "RxJS", "Signal", "NgRx",
    "toString", "hashCode", "equals", "getClass", "build.gradle", "pom.xml", "package.json", "tsconfig.json",
}
CAMEL = re.compile(r"\b[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]*)+\b")          # ExamService, FileUploadSubmissionResource
METHOD = re.compile(r"\b[a-z][a-z0-9]*(?:[A-Z][a-z0-9]*)+\b(?=\s*\()|\b[a-z][a-z0-9]*(?:[A-Z][a-z0-9]*){2,}\b")
CALL = re.compile(r"\b([A-Za-z_]\w*)\(")                                 # process(), Validator(  (no space before "(")
QUALIFIED = re.compile(r"\b([A-Z]\w*)\.([a-z]\w*)\b")                     # Validator.process
BACKTICK = re.compile(r"`([A-Za-z_][\w.]*)`")                             # `validateExam`
FILE = re.compile(r"\b[\w\-.]+\.(?:java|ts|tsx|js|py|go|kt|xml|gradle|json)\b")
PRODUCT_JS = re.compile(r"^[A-Z]\w*\.js$")                                # Node.js, Next.js, Vue.js: products, not files
NUM = re.compile(r"(?<![A-Za-z_.\d])\d+(?:,\d{3})*(?:\.\d+)?")             # also catches 40kloc, 99x, #9999
VERSIONED = re.compile(r"\b(?:Java|JDK|Node|Spring|Spring Boot|Angular|Python|Gradle|Kotlin|TypeScript|Hibernate)\s+v?(\d+(?:\.\d+)*)")
SMALL_NUMBERS = {"0", "1", "2", "3", "4", "5"}
HTTP_STATUS = {"200", "201", "202", "204", "206", "301", "302", "304", "400", "401", "403", "404", "409", "422", "500", "503"}
MAX_NEW_NAMES = 8


# ---------------------------------------------------------------- prompt
def user_message(pkt: dict) -> str:
    return json.dumps(pkt, sort_keys=True)


def prompt_sha(pkt: dict) -> str:
    return hashlib.sha256((SYSTEM + user_message(pkt)).encode()).hexdigest()[:16]


def cache_key(pkt: dict, cfg) -> str:
    """Prompt hash + provider + model: switching model never serves another model's plan (audit #3)."""
    who = f"{getattr(cfg, 'provider', '')}|{getattr(cfg, 'model', '')}"
    return hashlib.sha256((who + "\n" + SYSTEM + user_message(pkt)).encode()).hexdigest()[:16]


def strs(v) -> list[str]:
    """Only the string items of a list; anything else (int, str, dict, None) -> [] (audit #1: no crash on bad types)."""
    return [x.strip() for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []


# ---------------------------------------------------------------- checks
def vocabulary(pkt: dict) -> set[str]:
    """Every word-like token in the packet (identifiers, FQN parts, file names and their stems)."""
    text = user_message(pkt)
    words = set(re.findall(r"[A-Za-z_][\w$]*", text))
    for f in FILE.findall(text):
        words.add(f)
        words.add(f.rsplit(".", 1)[0])
    return words


def packet_numbers(pkt: dict) -> set[str]:
    """Numbers the plan may quote: facts, what_if, cited ranges, members, PR numbers. NOT the literals and line
    prefixes inside the code snippets (audit #6: those made almost any number look grounded)."""
    nums: set[str] = set()

    def walk(v, key=""):
        if key == "code":
            return
        if isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            nums.add(str(v) if isinstance(v, int) or v != int(v) else str(int(v)))
        elif isinstance(v, str):
            nums.update(n.replace(",", "") for n in NUM.findall(v))
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, k)
        elif isinstance(v, list):
            for x in v:
                walk(x, key)
    walk(pkt)
    for lines in shown_lines(pkt).values():                                     # line numbers the model was shown
        nums.update(str(n) for n in lines)
    for unit in ("complexity", "lines"):                                        # "+22 complexity" = sum of the PR deltas
        parts = [int(m) for c in pkt.get("caused_by") or [] for m in re.findall(rf"\+(\d+) {unit}", str(c.get("what", "")))]
        if len(parts) > 1:
            nums.add(str(sum(parts)))
    return nums


def name_ok(n: str, ok: set[str], ok_lower: set[str] = frozenset()) -> bool:
    return (n in ok or n.rsplit(".", 1)[0] in ok or bool(PRODUCT_JS.match(n))
            or n.lower() in ok_lower)                                          # "LocalCI" = package `localci`


def unknown_names(text: str, vocab: set[str], new_names: set[str]) -> list[str]:
    found = set(CAMEL.findall(text)) | set(METHOD.findall(text)) | set(FILE.findall(text))
    found |= set(CALL.findall(text)) | set(BACKTICK.findall(text))              # any case: process(), `validate`
    for cls, member in QUALIFIED.findall(text):                                # Validator.process
        if not FILE.fullmatch(f"{cls}.{member}"):
            found |= {cls, member}
    ok = vocab | new_names | FRAMEWORK_WORDS | {n.rsplit(".", 1)[0] for n in new_names}
    ok_lower = {w.lower() for w in vocab}
    return sorted(n for n in found if not name_ok(n, ok, ok_lower))


def bad_numbers(text: str, nums: set[str]) -> list[str]:
    versions = set(VERSIONED.findall(text))                                     # "Java 17" is a version, not a claim
    found = {n.replace(",", "") for n in NUM.findall(text)}
    return sorted(n for n in found - nums - SMALL_NUMBERS - HTTP_STATUS                # "304 Not Modified" is a term
                  if n not in versions and n.split(".")[0] not in versions)


def shown_lines(pkt: dict) -> dict[str, set[int]]:
    """The line numbers actually shown to the model, per file (from the numbered snippet lines; audit #11)."""
    out: dict[str, set[int]] = {}
    for e in pkt.get("evidence") or []:
        lines = {int(m) for m in re.findall(r"(?m)^\s*(\d+)\s", e.get("code") or "")}
        if lines:
            out.setdefault(e["file"], set()).update(lines)
    return out


def cited_ok(cited, pkt: dict) -> bool:
    if not cited:
        return True
    if not isinstance(cited, list):
        return False
    shown = shown_lines(pkt)
    try:
        for c in cited:
            s, e = int(c["start"]), int(c["end"])
            if e < s or e - s > 2000 or not set(range(s, e + 1)) <= shown.get(c["file"], set()):
                return False
        return True
    except (TypeError, ValueError, KeyError, AttributeError):
        return False


def subject_names(pkt: dict) -> set[str]:
    """File names + stems of the finding's files (subject first; a cycle/module finding has several; audit #10)."""
    paths = [pkt.get("subject_file")] + list(pkt.get("files") or [])
    names = set()
    for p in paths:
        name = (p or "").rsplit("/", 1)[-1]
        if name:
            names |= {name, name.rsplit(".", 1)[0]}
    return {n for n in names if len(n) >= 3}


def mentions(text: str, names: set[str]) -> bool:
    return any(re.search(rf"(?<![\w]){re.escape(n)}(?![\w])", text) for n in names)


def class_like(n: str) -> bool:
    """A proposed new name must be a class (CamelCase start) or a file name, never an invented method (audit #5)."""
    return bool(re.fullmatch(r"[A-Z][A-Za-z0-9_]*", n) or FILE.fullmatch(n))


def problems_in(text: str, vocab: set[str], new_names: set[str], nums: set[str]) -> list[str]:
    out = [f"unknown name {n}" for n in unknown_names(text, vocab, new_names)]
    out += [f"number {n} not in the facts" for n in bad_numbers(text, nums)]
    return out


def check(reply, pkt: dict) -> dict:
    """The checked plan (see module doc). Pure function of (reply, packet)."""
    if not isinstance(reply, dict) or not isinstance(reply.get("steps"), list) or not str(reply.get("problem") or "").strip():
        return dict(status="rejected", reason="answer is not a plan (missing problem or steps)")
    vocab, nums = vocabulary(pkt), packet_numbers(pkt)
    new_names = {n for n in strs(reply.get("new_names")) if class_like(n) and n not in vocab}
    new_names = set(sorted(new_names)[:MAX_NEW_NAMES])
    problem = str(reply["problem"]).strip()
    issues = problems_in(problem, vocab, new_names, nums)
    if issues:
        return dict(status="rejected", reason="problem statement not grounded: " + "; ".join(issues[:3]))
    if not cited_ok(reply.get("cited"), pkt):
        return dict(status="rejected", reason="cites lines outside the evidence that was sent")
    kept, dropped = [], []
    for i, st in enumerate(reply["steps"][:5], 1):
        if not isinstance(st, dict) or not str(st.get("action") or "").strip():
            dropped.append(dict(step=i, reason="empty step"))
            continue
        targets = strs(st.get("targets"))
        text = str(st["action"]) + " " + " ".join(targets)
        why = problems_in(text, vocab, new_names, nums)
        if why:
            dropped.append(dict(step=i, action=str(st["action"])[:200], reason="; ".join(why[:3])))
        else:
            kept.append(dict(action=str(st["action"]).strip()[:300], targets=targets[:6]))
    subj = subject_names(pkt)
    if not kept:
        return dict(status="rejected", reason="no step passed the checks", dropped=dropped)
    if subj and not any(mentions(k["action"] + " " + " ".join(k["targets"]), subj) for k in kept):
        return dict(status="rejected", reason="no step touches the finding's own class/file", dropped=dropped)
    allowed_files = {e["file"] for e in pkt.get("evidence") or []} | set(pkt.get("files") or []) | {pkt.get("subject_file")}
    new_stems = new_names | {n.rsplit(".", 1)[0] for n in new_names}
    new_stems |= {str(i).rsplit(".", 1)[-1] for i in pkt.get("imports") or []}   # existing classes the file imports
    files_ok, files_dropped = [], []
    for f in strs(reply.get("affected_files")):
        base = f.rsplit("/", 1)[-1]
        (files_ok if f in allowed_files or base in new_stems or base.rsplit(".", 1)[0] in new_stems
         else files_dropped).append(f)
    test = str(reply.get("safety_test") or "").strip() if isinstance(reply.get("safety_test"), str) else ""
    test_issues = problems_in(test, vocab, new_names, nums) if test else []
    clean = not dropped and not files_dropped and not test_issues
    return dict(status="ok" if clean else "partial", problem=problem[:400], steps=kept,
                dropped=dropped, affected_files=files_ok[:10], dropped_files=files_dropped[:10],
                new_names=sorted(new_names)[:8],
                risk=reply.get("risk") if reply.get("risk") in RISKS else None,
                effort=reply.get("effort") if reply.get("effort") in EFFORTS else None,
                safety_test=test[:300] if test and not test_issues else None,
                safety_test_dropped="; ".join(test_issues[:2]) if test_issues else None)


# ---------------------------------------------------------------- calls (key) or plan (no key)
def build_plan(packets: list[dict]) -> dict:
    prompts = [dict(finding=p["finding_id"], title=p.get("title"), prompt_sha=prompt_sha(p),
                    est_tokens_in=llm_client.estimate_tokens(SYSTEM + user_message(p)), est_tokens_out=EST_OUTPUT_TOKENS,
                    user=user_message(p)) for p in packets]
    tin = sum(p["est_tokens_in"] for p in prompts)
    tout = EST_OUTPUT_TOKENS * len(prompts)
    return dict(calls=len(prompts), est_tokens_in=tin, est_tokens_out=tout,
                est_usd={m: llm_client.cost_usd(m, tin, tout) for m in PLAN_MODELS},
                heuristic=f"input = ceil(chars / {llm_client.CHARS_PER_TOKEN}); output = {EST_OUTPUT_TOKENS} per call",
                system=SYSTEM, prompts=prompts)


FIX_PLAN_MAX_TOKENS = 4096   # a plan (problem, 3-6 steps, test, files) + a reasoning model's hidden tokens: at the client's
                             # 1024 gpt-6-luna was cut on all 5 Keycloak and all 5 Artemis plans (finish_reason length)


def default_call(pkt: dict, cfg) -> tuple[dict, dict]:
    return llm_client.complete_json(cfg, SYSTEM, user_message(pkt), max_tokens=FIX_PLAN_MAX_TOKENS)


def read_cache(cp: Path):
    """Cached reply, or None when missing or corrupt (a corrupt file is a cache miss, never a crash; audit #2)."""
    try:
        return json.loads(cp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_cached_or_request(pkt: dict, cache: Path, usage: Usage, call) -> dict | None:
    sha = prompt_sha(pkt)
    cp = cache / f"{cache_key(pkt, usage.cfg)}.json"
    cached = read_cache(cp) if cp.exists() else None
    if cached is not None:
        usage.add_cache_hit(pkt["finding_id"], None, sha)
        return cached
    if not usage.can_spend():
        return None
    t0 = time.time()
    try:
        reply, u = call(pkt, usage.cfg)
    except Exception as e:  # noqa: BLE001 - the deterministic report must not depend on the network
        usage.add_error(pkt["finding_id"], None, sha, str(e), getattr(e, "usage", None))
        return None
    usage.add(u, pkt["finding_id"], None, sha, int((time.time() - t0) * 1000))
    cache.mkdir(parents=True, exist_ok=True)
    tmp = cp.with_suffix(".tmp")
    tmp.write_text(json.dumps(reply, sort_keys=True), encoding="utf-8")
    tmp.replace(cp)                                                             # atomic: no half-written cache file
    return reply


def safe_check(reply, pkt: dict) -> dict:
    """check() that can never take the judge run down: any unexpected shape -> rejected."""
    try:
        return check(reply, pkt)
    except Exception as e:  # noqa: BLE001 - LLM output is untrusted input
        return dict(status="rejected", reason=f"answer could not be checked ({type(e).__name__})")


def plan_findings(packets: list[dict], out: Path, usage: Usage, call=default_call) -> tuple[dict, dict]:
    """-> ({finding_id: checked plan}, summary). Always writes <out>/fix_plan_plan.json (prompts + cost preview)."""
    plan = build_plan(packets)
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / "fix_plan_plan.json").write_text(json.dumps(plan, indent=1, sort_keys=True), encoding="utf-8")
    results = {}
    if usage.is_calling_enabled():
        cache = Path(out) / ".llm_cache" / "fix_plan"
        for pkt in packets:
            reply = read_cached_or_request(pkt, cache, usage, call)
            results[pkt["finding_id"]] = (safe_check(reply, pkt) if reply is not None
                                          else dict(status="no answer", reason="budget reached or API error"))
    status = "on" if usage.is_calling_enabled() else usage.status().replace("LLM ", "")
    counts = {s: sum(1 for r in results.values() if r["status"] == s) for s in ("ok", "partial", "rejected", "no answer")}
    return results, dict(status=status, findings=len(packets), model=usage.model, **counts,
                         plan={k: v for k, v in plan.items() if k not in ("prompts", "system")})


def md(text, limit: int = 400) -> str:
    """LLM text for judge.md: one line, no links/images/HTML (audit #9: the prompt contains repo code, so a reply
    could be steered to inject markdown)."""
    t = " ".join(str(text or "").split())[:limit]
    return re.sub(r"([\[\]<>!`*_|])", r"\\\1", t)


def markdown_lines(f: dict) -> list[str]:
    p = f.get("fix_plan")
    if not p:
        return []
    if p["status"] in ("rejected", "no answer"):
        return [f"- **AI fix plan:** not shown ({p['status']}: {md(p.get('reason', ''))})."]
    L = [f"- **AI fix plan** (checked against the code, {p['status']}; risk {p.get('risk') or '?'}, effort {p.get('effort') or '?'}): "
         f"{md(p['problem'])}"]
    L += [f"  {i}. {md(s['action'], 300)}" for i, s in enumerate(p["steps"], 1)]
    if p.get("safety_test"):
        L.append(f"  - First test: {md(p['safety_test'], 300)}")
    if p.get("dropped"):
        L.append(f"  - {len(p['dropped'])} step(s) dropped by the checks: " + "; ".join(md(d["reason"], 200) for d in p["dropped"][:2]))
    return L


def summary_lines(s: dict | None) -> list[str]:
    if not s:
        return []
    est = ", ".join(f"{m} USD {v}" for m, v in s["plan"]["est_usd"].items())
    line = (f"- AI fix plans: {s['status']}; {s['findings']} top finding(s); cost preview {s['plan']['calls']} calls, "
            f"~{s['plan']['est_tokens_in']} in / ~{s['plan']['est_tokens_out']} out tokens ({est}). Prompts: `fix_plan_plan.json`.")
    if s["status"] == "on":
        line += f" {s['ok']} ok, {s['partial']} partial, {s['rejected']} rejected, {s['no answer']} without answer."
    return [line, ""]
