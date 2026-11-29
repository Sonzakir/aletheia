"""The team's written intent: rule-like sentences in docs (guidelines, AGENTS.md, CONTRIBUTING).

Deterministic: sentences with must/should/never/do not are listed with file:line; a small set of keyword
templates maps a sentence to a detector kind (so a design finding can cite "the team's own rule").
`enforced` = the sentence or its paragraph names an enforcement mechanism (ArchUnit, ArchitectureTest, ESLint,
lint rule, CI) -> documented AND checked; otherwise documented only.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field

DOC_PATH = re.compile(r"(^|/)(documentation|docs?)/.*\.(md|mdx|rst)$|(^|/)(AGENTS|CLAUDE|CONTRIBUTING|ARCHITECTURE)\.md$", re.I)
RULE_WORD = re.compile(r"\b(must not|must|should not|shouldn't|never|do not|don't|always|avoid)\b", re.I)
ENFORCED = re.compile(r"ArchUnit|ArchitectureTest|ESLint|eslint|lint rule|enforced|CI (check|job)|checkstyle", re.I)
MAX_DOCS = 600

TEMPLATES = {
    # detector kind -> regex over one sentence (lower-cased)
    "brain_controller": re.compile(r"(controller|resource)[^.]{0,120}(business logic|delegat)"),
    "promiscuous_controller": re.compile(r"(controller|resource)[^.]{0,120}(business logic|delegat)"),
    "meddling_service": re.compile(r"(service)[^.]{0,120}(entitymanager|jdbc|native quer|sql)|(repositor)[^.]{0,80}(only place|access the database)"),
    "layer_leak": re.compile(r"\bservices?\b[^.]{0,120}(responseentity|httpstatus|servlet|http request|web layer)"),
    "module_access": re.compile(r"(other modules?|cross-module|another module)[^.]{0,160}(\bapi\b|api package|domain|dto)"),
    "migration:angular-signals": re.compile(r"(@input|@output|@viewchild|decorator)[^.]{0,120}(must not|signal)"),
}


@dataclass
class DocRule:
    file: str
    line: int
    text: str
    enforced: bool
    kinds: list[str] = field(default_factory=list)


def _doc_blobs(repo: str, sha: str) -> dict[str, str]:
    ls = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "-l", sha], capture_output=True, encoding="utf-8",
                        errors="replace").stdout
    want = []
    for line in ls.splitlines():
        meta, path = line.split("\t", 1)
        parts = meta.split()
        if len(parts) == 4 and parts[1] == "blob" and DOC_PATH.search(path) and parts[3].isdigit() and int(parts[3]) < 400_000:
            want.append((path, parts[2]))
    want = sorted(want)[:MAX_DOCS]
    if not want:
        return {}
    proc = subprocess.run(["git", "-C", repo, "cat-file", "--batch"], input="".join(f"{s}\n" for _, s in want).encode(),
                          capture_output=True)
    data, out, pos = proc.stdout, {}, 0
    for path, _ in want:
        nl = data.index(b"\n", pos)
        size = int(data[pos:nl].split()[2])
        out[path] = data[nl + 1: nl + 1 + size].decode("utf-8", "replace")
        pos = nl + 1 + size + 1
    return out


def doc_rules(repo: str, sha: str) -> list[DocRule]:
    rules = []
    for path, text in sorted(_doc_blobs(repo, sha).items()):
        if "/developer" not in path and "guideline" not in path.lower() and not re.search(r"(AGENTS|CLAUDE|CONTRIBUTING|ARCHITECTURE)\.md$", path):
            continue  # user/admin docs are not architecture intent
        paras = re.split(r"\n\s*\n", text)
        offset = 0
        for para in paras:
            start_line = text.count("\n", 0, text.find(para, offset)) + 1 if para else 1
            offset = text.find(para, offset) + len(para) if para else offset
            enforced_para = bool(ENFORCED.search(para))
            for sent in re.split(r"(?<=[.!?])\s+|\n[-*] ", para):
                s = " ".join(sent.split())
                if len(s) < 25 or not RULE_WORD.search(s):
                    continue
                low = s.lower()
                kinds = sorted(k for k, rx in TEMPLATES.items() if rx.search(low))
                ln = start_line + para[: para.find(sent)].count("\n") if sent in para else start_line
                rules.append(DocRule(path, ln, s[:300], enforced_para or bool(ENFORCED.search(s)), kinds))
    return rules
