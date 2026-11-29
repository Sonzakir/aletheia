import re, subprocess, sys, collections, json

REPOS = {"artemis": "d8fc4519", "keycloak": "94ec569eb1", "n8n": "fb1aec9c26"}
A = "2025-03-01"

AI_NAMES = (r"\bclaude\b|\banthropic\b|copilot|cursor|\bdevin\b|devin-ai|\bcodex\b|chatgpt|openai|\bgemini\b|\baider\b"
            r"|windsurf|codeium|google-labs-jules|\bjules\b|coderabbit|cubic-dev-ai|mendral|multica|tabnine|codewhisperer|amazon q")
AI_TRAILER = re.compile(r"(?im)^\s*(co-authored-by|assisted-by|generated-by|signed-off-by)\s*:.*(" + AI_NAMES + ")")
AI_SESSION = re.compile(r"(?im)^\s*claude-session\s*:|🤖|generated (with|by) \[?(claude|copilot|cursor|codex|chatgpt|gemini|aider|devin)")
AI_AUTHOR = re.compile(r"(?i)\bclaude\b|\banthropic\b|copilot|cursoragent|devin-ai|\bcodex\b|google-labs-jules|coderabbit|cubic-dev-ai|mendral|multica")
UNCLEAR_BOT = re.compile(r"(?i)n8n-cat-bot")
AUTO_AUTHOR = re.compile(r"(?i)\[bot\]|\(bot\)|github-actions|renovate|dependabot|weblate")
AUTO_TRAILER = re.compile(r"(?im)^\s*co-authored-by:.*(dependabot|renovate|github-actions)")
LOCK = re.compile(r"(^|/)(pnpm-lock\.yaml|package-lock\.json|yarn\.lock|gradle\.lockfile)$")

def norm(p):
    if "=>" in p:
        p = re.sub(r"\{[^{}]*=> ([^{}]*)\}", r"\1", p)
        if "=>" in p:
            p = p.split("=> ")[-1]
        p = p.replace("//", "/")
    return p

def classify(author, body):
    if AI_TRAILER.search(body) or AI_SESSION.search(body) or AI_AUTHOR.search(author):
        return "ai"
    if UNCLEAR_BOT.search(author):
        return "unclear_bot"
    if AUTO_AUTHOR.search(author) or AUTO_TRAILER.search(body):
        return "auto"
    return "other"

def run(repo, base):
    cmd = ["git", "-C", f"/Users/fazlisonerkiraz/hackatum-repos/{repo}", "log", base, "--no-merges",
           "--since=2024-03-01", "--format=%x1e%H%x1f%cs%x1f%an <%ae>%x1f%B%x1f", "--numstat"]
    out = subprocess.run(cmd, capture_output=True, text=True, errors="replace").stdout
    commits = []
    for rec in out.split("\x1e")[1:]:
        h, date, author, body, stat = rec.split("\x1f", 4)
        files = []
        for line in stat.strip().splitlines():
            parts = line.split("\t")
            if len(parts) != 3: continue
            a, d, p = parts
            a = 0 if a == "-" else int(a); d = 0 if d == "-" else int(d)
            files.append((norm(p), a + d))
        commits.append(dict(h=h, date=date, month=date[:7], cls=classify(author, body), files=files))
    return commits

res = {}
for repo, base in REPOS.items():
    cs = run(repo, base)
    monthly = collections.defaultdict(collections.Counter)
    for c in cs:
        monthly[c["month"]]["all"] += 1
        monthly[c["month"]][c["cls"]] += 1
    before = collections.Counter(c["cls"] for c in cs if c["date"] < A)
    after_cs = [c for c in cs if c["date"] >= A]
    after = collections.Counter(c["cls"] for c in after_cs)
    lines = collections.Counter(); lines_nolock = collections.Counter(); fchg = collections.Counter()
    files_by = collections.defaultdict(set)
    for c in after_cs:
        for p, n in c["files"]:
            lines[c["cls"]] += n; fchg[c["cls"]] += 1
            if not LOCK.search(p): lines_nolock[c["cls"]] += n
            files_by[c["cls"]].add(p)
    all_files = set().union(*files_by.values())
    ai_files = files_by["ai"]
    res[repo] = dict(before=before, after=after, lines=lines, lines_nolock=lines_nolock, fchg=fchg,
                     n_files_after=len(all_files), n_ai_files=len(ai_files),
                     n_files_only_nonai=len(all_files - ai_files))
    print(f"== {repo} (base {base}) total non-merge commits since 2024-03: {len(cs)}")
    print(" before A:", dict(before), "| after A:", dict(after))
    tl = sum(lines.values()); tln = sum(lines_nolock.values()); tf = sum(fchg.values())
    for k in ("ai", "unclear_bot", "auto", "other"):
        if lines[k] or after[k]:
            print(f"  {k:12s} commits {after[k]:6d} ({after[k]/len(after_cs):.1%})  file-changes {fchg[k]/tf:.1%}  lines {lines[k]/tl:.1%}  lines-excl-lock {lines_nolock[k]/tln:.1%}")
    print(f"  distinct files changed after A: {len(all_files)}; touched by AI-marked: {len(ai_files)}; only non-AI: {len(all_files-ai_files)}")
    print("  month: all/ai/auto/unclear")
    row = []
    for m in sorted(monthly):
        mc = monthly[m]
        row.append(f"{m[2:]}:{mc['all']}/{mc['ai']}/{mc['auto']}" + (f"/{mc['unclear_bot']}" if mc['unclear_bot'] else ""))
    for i in range(0, len(row), 6):
        print("   ", "  ".join(row[i:i+6]))
