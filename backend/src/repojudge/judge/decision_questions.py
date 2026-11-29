"""Deterministic two-option questions for findings that need a team decision.

One question per DECISION NEEDED card, from a template per finding kind, filled only with measured facts. A fact the
detector did not record is left out of the sentence; it is never shown as 0, "0-module" or "this module".
A merged card (several detectors flag one file, commands/judge.py _merge_per_file) is read through its parts: the lead
detector picks the template and every detector contributes its own facts (never another part's facts of the same kind).
"""
from __future__ import annotations

from pathlib import PurePosixPath


RECORDED_TEXT = "This trade-off is already recorded; see the evidence and gates."
MISSING_QUESTION_TEXT = "Question not generated (re-run the judge)."
TO_APPEALS = "move the finding to Appeals as a deliberate trade-off"


def attach_decision_questions(findings: list[dict]) -> None:
    for finding in findings:
        if finding.get("verdict") == "DECISION NEEDED":
            finding["decision_question"] = build_decision_question(finding)


def build_decision_question(finding: dict) -> dict:
    build = QUESTION_BUILDERS.get(finding.get("kind"), build_generic_question)
    return build(finding, finding_name(finding), facts_by_detector(finding))


def decision_note(finding: dict) -> str | None:
    """Text for a decision card without a question: recorded trade-off, or a question the run did not produce."""
    if finding.get("decision_question"):
        return None
    if finding.get("verdict") == "DECISION (deliberate)":
        return RECORDED_TEXT
    if finding.get("verdict") == "DECISION NEEDED":
        return MISSING_QUESTION_TEXT
    return None


# ---------------------------------------------------------------- one template per finding kind
# Every builder takes (finding, name, facts by detector kind) and returns question(...).

def build_class_question(finding: dict, name: str, facts: dict) -> dict:
    return question(f"Split {name}{clause(class_numbers(facts))} into cohesive services, or declare it a core service?",
                    "Split into services", "move the finding to Fix and track the split until the measured complexity falls",
                    "Declare a core service", TO_APPEALS)


def build_repository_question(finding: dict, name: str, facts: dict) -> dict:
    return question(f"Split {name}{clause(repository_numbers(facts))} by persistence responsibility, or declare it the "
                    f"shared repository boundary?",
                    "Split the repository", "move the finding to Fix and track the split until its measured scope falls",
                    "Declare the boundary", TO_APPEALS)


def build_unstable_interface_question(finding: dict, name: str, facts: dict) -> dict:
    f = facts.get("unstable_interface") or {}
    numbers = value_text(f, "fan_in", "{} dependents") + value_text(f, "co_changing_dependents", "{} change with it")
    return question(f"Put {name}{clause(numbers)} behind a smaller stable interface, or declare the current interface stable?",
                    "Narrow the interface", "move the finding to Fix until dependents use the smaller interface",
                    "Declare it stable", TO_APPEALS)


def build_package_cycle_question(finding: dict, name: str, facts: dict) -> dict:
    f = facts.get("package_cycle") or {}
    tangle = f"the {len(f['modules'])}-module tangle" if f.get("modules") else "the module tangle"
    return question(f"Break {tangle}{clause(value_text(f, 'edges', '{} dependency edges'))}, or approve the cycle as intentional?",
                    "Break a tangle edge", "move the finding to Fix and keep the measured cycle visible until it is broken",
                    "Approve the cycle", TO_APPEALS)


def build_spreading_module_question(finding: dict, name: str, facts: dict) -> dict:
    f = facts.get("spreading_module") or {}
    return question(f"Add an API boundary for {finding.get('module') or name}{clause(consumer_numbers(f))}, or allow direct access?",
                    "Add an API boundary", "move the finding to Fix until consumers use the public API",
                    "Allow direct access", TO_APPEALS)


def build_rule_divergence_question(finding: dict, name: str, facts: dict) -> dict:
    f = facts.get("rule_divergence") or {}
    numbers = value_text(f, "import_lines", "{} import lines")
    return question(f"Allow {dependency_phrase(f, name)}{clause(numbers)}, or remove it?",
                    "Allow the dependency", "generate a guardrail that allows this edge",
                    "Remove the dependency", "move the finding to Fix until the imports are gone")


def build_modularity_violation_question(finding: dict, name: str, facts: dict) -> dict:
    f = facts.get("modularity_violation") or {}
    boundary = f"the boundary between {' and '.join(f['modules'])}" if f.get("modules") else f"the boundary around {name}"
    return question(f"Align {boundary}{clause(value_text(f, 'co_changes', '{} co-changes'))}, or accept the hidden coupling?",
                    "Align the boundary", "move the finding to Fix until the dependency direction is explicit",
                    "Accept the coupling", TO_APPEALS)


def build_layer_leak_question(finding: dict, name: str, facts: dict) -> dict:
    f = facts.get("layer_leak") or {}
    return question(f"Move web types out of {name}{clause(count_text(f, 'lines', '{} import lines'))}, or allow this "
                    f"service-layer exception?",
                    "Move the web types", "move the finding to Fix until the service no longer imports web types",
                    "Allow the exception", TO_APPEALS)


def build_meddling_service_question(finding: dict, name: str, facts: dict) -> dict:
    f = facts.get("meddling_service") or {}
    return question(f"Move persistence access out of {name}{clause(count_text(f, 'lines', '{} persistence API lines'))}, "
                    f"or approve direct persistence access here?",
                    "Move the persistence access", "move the finding to Fix until persistence access is delegated",
                    "Approve direct access", TO_APPEALS)


def build_generic_question(finding: dict, name: str, facts: dict) -> dict:
    return question(f"Change {name} to remove the measured issue, or accept it as an intentional trade-off?",
                    "Change the design", "move the finding to Fix and generate a fitting guardrail when available",
                    "Accept the trade-off", TO_APPEALS)


QUESTION_BUILDERS = {
    "crossing": build_class_question, "god_class": build_class_question,
    "brain_repository": build_repository_question, "fat_repository": build_repository_question,
    "unstable_interface": build_unstable_interface_question, "package_cycle": build_package_cycle_question,
    "spreading_module": build_spreading_module_question, "rule_divergence": build_rule_divergence_question,
    "modularity_violation": build_modularity_violation_question, "layer_leak": build_layer_leak_question,
    "meddling_service": build_meddling_service_question,
}


def question(prompt: str, first_label: str, first_action: str, second_label: str, second_action: str) -> dict:
    return dict(prompt=prompt, options=[dict(label=first_label, action=first_action),
                                       dict(label=second_label, action=second_action)])


# ---------------------------------------------------------------- measured facts -> text (absent -> left out)

def facts_by_detector(finding: dict) -> dict[str, dict]:
    """kind -> that detector's own facts. In a run, a merged card keeps its parts (lead first); read back from judge.json,
    a merged card's facts are already keyed by detector kind."""
    parts = finding.get("_parts")
    if parts:
        out = {}
        for part in parts:
            out.setdefault(part["kind"], part.get("facts") or {})
        return out
    facts = finding.get("facts") or {}
    if len(finding.get("detectors") or []) > 1:
        return {kind: value for kind, value in facts.items() if isinstance(value, dict)}
    return {finding.get("kind"): facts}


def value_text(facts: dict, key: str, template: str) -> list[str]:
    return [] if facts.get(key) is None else [template.format(facts[key])]


def count_text(facts: dict, key: str, template: str) -> list[str]:
    return [] if facts.get(key) is None else [template.format(len(facts[key]))]


def clause(values: list[str]) -> str:
    return f" ({', '.join(values)})" if values else ""


def class_numbers(facts: dict) -> list[str]:
    god, crossing, unstable = (facts.get(k) or {} for k in ("god_class", "crossing", "unstable_interface"))
    fan_in = value_text(crossing, "fan_in", "fan-in {}") or value_text(unstable, "fan_in", "fan-in {}")
    return value_text(god, "wmc", "WMC {}") + fan_in + value_text(unstable, "co_changing_dependents", "{} dependents change with it")


def repository_numbers(facts: dict) -> list[str]:
    brain, fat = facts.get("brain_repository") or {}, facts.get("fat_repository") or {}
    return value_text(brain, "query_complexity", "query complexity {}") + value_text(fat, "entities", "{} entity types")


def consumer_numbers(facts: dict) -> list[str]:
    if facts.get("consumers_b") is None:
        return []
    if facts.get("consumers_a") is None:
        return [f"{facts['consumers_b']} consumers"]
    return [f"{facts['consumers_a']} → {facts['consumers_b']} consumers"]


def dependency_phrase(facts: dict, name: str) -> str:
    """Manifest rules name both units; ArchUnit rules (judge/antipatterns.py) have no from_unit: the importing file is."""
    source = facts.get("from_unit") or name
    target = facts.get("target_module")
    if not target:
        return f"the dependency of {source}"
    if not facts.get("from_unit"):
        target = target.rsplit(".", 1)[-1]
    return f"the dependency {source} → {target}"


def finding_name(finding: dict) -> str:
    files = finding.get("files") or []
    if files:
        return PurePosixPath(files[0]).stem
    return (finding.get("title") or "this finding").split(":", 1)[-1].strip()
