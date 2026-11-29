"""Generate deterministic newcomer task questions from module-passport code facts."""
from __future__ import annotations

import hashlib
from collections import Counter
from itertools import zip_longest


def build_module_quiz(passports: list[dict], limit: int = 10) -> dict:
    """Round-robin over modules, biggest first, one task per module per round. Each answer is a code fact (endpoint or
    entity -> module + entry file:line), never passport purpose text; a task that fits two modules is left out."""
    ordered = sorted(passports, key=lambda p: (-p["size"]["files"], p["module"]))
    shared = find_shared_task_keys(ordered)
    picked = pick_round_robin([build_module_tasks(p, shared) for p in ordered], limit)
    names = sorted(p["module"] for p in passports)
    neighbours = {p["module"]: find_neighbour_modules(p) for p in passports}
    return quiz_result([make_question(t, build_options(t["module"], neighbours[t["module"]], names)) for t in picked])


def build_module_tasks(passport: dict, shared: set) -> list[dict]:
    """Endpoint and entity tasks interleaved, then heavily reused classes; each endpoint or class once per module."""
    module, packet = passport["module"], passport["packet"]
    classes = packet.get("classes") or {}
    endpoints = [make_endpoint_task(module, d) for d in packet.get("front_doors") or []]
    entities = [make_entity_task(module, c) for c in classes.get("entities") or []]
    reused = [make_class_task(module, c) for c in classes.get("top_fan_in") or []]
    interleaved = [t for pair in zip_longest(endpoints, entities) for t in pair if t is not None]
    unique = {}
    for task in interleaved + reused:
        if task["key"] not in shared and task["symbol_key"] not in unique:
            unique[task["symbol_key"]] = task
    return list(unique.values())


def find_shared_task_keys(passports: list[dict]) -> set:
    """Task keys (endpoint, entity or class name) found in more than one module: their answer would be ambiguous."""
    counts = Counter(key for p in passports for key in {t["key"] for t in build_module_tasks(p, set())})
    return {key for key, n in counts.items() if n > 1}


def make_endpoint_task(module: str, door: dict) -> dict:
    route = f"{door['method']} {door['path']}"
    return dict(module=module, task=f"Where do you change `{route}`?", source="endpoint", symbol=door["controller"],
                file=door["file"], line=door["line"], key=("endpoint", route), symbol_key=("endpoint", route))


def make_entity_task(module: str, cls: dict) -> dict:
    return dict(module=module, task=f"Where do you change the entity `{cls['name']}`?", source="entity",
                symbol=cls["name"], file=cls["file"], line=cls.get("line") or 1, key=("class", cls["name"]),
                symbol_key=("class", cls["file"]))


def make_class_task(module: str, cls: dict) -> dict:
    return dict(module=module, task=f"Where do you change the heavily reused class `{cls['name']}`?",
                source="fan-in class", symbol=cls["name"], file=cls["file"], line=cls.get("line") or 1,
                key=("class", cls["name"]), symbol_key=("class", cls["file"]))


def pick_round_robin(queues: list[list[dict]], limit: int) -> list[dict]:
    picked, depth = [], 0
    while len(picked) < limit and any(depth < len(q) for q in queues):
        picked += [q[depth] for q in queues if depth < len(q)][: limit - len(picked)]
        depth += 1
    return picked


def find_neighbour_modules(passport: dict) -> list[str]:
    """Modules it imports, then modules importing it (each by import lines): the most plausible wrong answers."""
    edges = passport["packet"].get("edges") or {}
    return [e["module"] for e in (edges.get("out") or []) + (edges.get("incoming") or [])]


def build_options(answer: str, neighbours: list[str], names: list[str], size: int = 4) -> list[str]:
    """The answer plus deterministic distractors (neighbours first, then alphabetical), sorted alphabetically."""
    known = set(names)
    distractors = list(dict.fromkeys(m for m in neighbours + names if m != answer and m in known))
    return sorted([answer] + distractors[: size - 1])


def make_question(task: dict, options: list[str]) -> dict:
    return dict(id=make_question_id(task), task=task["task"],
                answer=dict(module=task["module"], file=task["file"], line=task["line"], symbol=task["symbol"]),
                source=task["source"], options=options, answer_file=task["file"], answer_line=task["line"])


def make_question_id(task: dict) -> str:
    """Stable across runs and input order: derived from the task itself, not from its position."""
    raw = "|".join([task["source"], task["module"], task["task"], task["file"]])
    return "module-task-" + hashlib.sha1(raw.encode()).hexdigest()[:10]


def quiz_result(questions: list[dict]) -> dict:
    return dict(version=2, questions=questions, modules=len({q["answer"]["module"] for q in questions}),
                baseline="README/docs only", comparison="Module Passports", measured=None,
                note="Record correct answers, minutes, and wrong-module picks for both conditions; small sample.")
