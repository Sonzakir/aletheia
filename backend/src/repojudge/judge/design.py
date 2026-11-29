"""Step 3 (design level) - class-level design smells with PUBLISHED definitions (deterministic).

Aniche, Bavota, Treude, Gerosa, van Deursen, "Code smells for MVC architectures", EMSE 23(4) 2018:
    promiscuous_controller  > 10 routes OR > 3 injected services          (paper thresholds)
    brain_controller        logic in a controller: WMC above the role outlier bar (paper: RFC > 55; we use WMC)
    meddling_service        a service uses a persistence API directly      (developer severity median 4/5; OR 2.53 bugs)
    fat_repository          a repository depends on > 1 entity              (paper threshold)
    brain_repository        @Query complexity above the role outlier bar   (paper: McCabe>24 AND SQL>29)
Spring layering convention: layer_leak = a service imports HTTP/web types (controller concern).
Lanza & Marinescu (2006) God Class: WMC >= 47 AND TCC < 1/3 AND ATFD > 5, on DesigniteJava's type-resolved metrics
(precise mode). Without them (fast mode, tool not installed, class not measured) the approximation WMC >= 47 AND
fan-out > 5 is used; facts["rule"] says which one.

Outlier bars ("role thresholds", Aniche SATT SCAM 2016): Q3 + 1.5*IQR per role, computed on snapshot A and FROZEN
for B, so a finding reads "B pushes this class past the repo's own bar".
"""
from __future__ import annotations

import statistics

PRINCIPLE = {  # Designite / Suryanarayana et al. 2014 taxonomy + layering
    "promiscuous_controller": "Modularization (one class serves too many concerns)",
    "brain_controller": "Abstraction (business logic in the web layer)",
    "meddling_service": "Encapsulation (persistence leaks into the service layer)",
    "fat_repository": "Modularization (one repository for several entities)",
    "brain_repository": "Abstraction (logic hidden in queries)",
    "layer_leak": "Layering (web concerns inside the service layer)",
    "god_class": "Modularization (multifaceted abstraction)",
}
PAPER = {
    "promiscuous_controller": "Aniche et al., EMSE 2018 (>10 routes or >3 services)",
    "brain_controller": "Aniche et al., EMSE 2018 (Brain Controller; WMC role bar)",
    "meddling_service": "Aniche et al., EMSE 2018 (Meddling Service)",
    "fat_repository": "Aniche et al., EMSE 2018 (Fat Repository, >1 entity)",
    "brain_repository": "Aniche et al., EMSE 2018 (Brain Repository; @Query role bar)",
    "layer_leak": "Spring layering convention (web > service > repository)",
    "god_class": "Lanza & Marinescu 2006 (God Class, approximated: WMC>=47, fan-out>5)",
}
PAPER_GOD_CLASS_EXACT = "Lanza & Marinescu 2006 (God Class: WMC>=47, TCC<1/3, ATFD>5; DesigniteJava metrics)"
GOD_CLASS_KINDS = ("controller", "service", "other")
SEVERITY_DEV = {  # developer-perceived severity (Aniche 2018 survey medians; Palomba ICSME 2014 for god class)
    "promiscuous_controller": 4, "brain_controller": 4, "meddling_service": 4, "fat_repository": 4,
    "brain_repository": 3, "layer_leak": 3, "god_class": 4,
}


def outlier_bar(values: list[float], floor: float = 0.0) -> float:
    v = sorted(x for x in values if x is not None)
    if len(v) < 8:
        return float("inf")
    q = statistics.quantiles(v, n=4, method="inclusive")
    return max(floor, q[2] + 1.5 * (q[2] - q[0]))


def thresholds(snap_a) -> dict:
    by = lambda k: [c for c in snap_a.classes.values() if c.kind == k]
    return dict(
        controller_wmc=outlier_bar([c.wmc for c in by("controller")], floor=20),
        repository_query=outlier_bar([c.query_complexity for c in by("repository") if c.query_complexity], floor=10),
    )


def _ev(path, start, end, why):
    return dict(file=path, start=int(start), end=int(end), why=why)


def detect(snap, bars: dict, metrics: dict | None = None) -> list[dict]:
    """Design smells in one snapshot. Returns raw candidates (no verdict yet).
    metrics: DesigniteJava class metrics by path (precise mode) for the exact God Class rule."""
    metrics = metrics or {}
    out = []
    for p, c in sorted(snap.classes.items()):
        name = p.rsplit("/", 1)[-1]

        def add(kind, facts, why, start=1, end=None, paper=None):
            out.append(dict(level="design", kind=kind, key=p, title=f"{_title(kind)}: {name}", files=[p],
                            module=c.module, principle=PRINCIPLE[kind], paper=paper or PAPER[kind], dev_severity=SEVERITY_DEV[kind],
                            facts=facts, evidence=[_ev(p, start, end or min(c.loc, start + 40), why)]))

        if c.kind == "controller":
            if c.routes > 10 or len(c.services) > 3:
                add("promiscuous_controller", dict(routes=c.routes, services=len(c.services), service_types=c.services[:20],
                                                   loc=c.loc), f"{c.routes} routes, {len(c.services)} service types used")
            if c.wmc > bars["controller_wmc"]:
                add("brain_controller", dict(wmc=c.wmc, bar=round(bars["controller_wmc"], 1), repositories=len(c.repositories),
                                             loc=c.loc), f"WMC {c.wmc} > repo bar {bars['controller_wmc']:.0f}")
        if c.kind == "service":
            if c.persistence_api:
                add("meddling_service", dict(lines=c.persistence_api), "imports a persistence query API",
                    c.persistence_api[0], c.persistence_api[0])
            if c.http_types:
                add("layer_leak", dict(lines=c.http_types), "service imports HTTP/web types", c.http_types[0], c.http_types[-1])
        if c.kind == "repository":
            if len(c.entities) > 1:
                add("fat_repository", dict(entities=len(c.entities), entity_types=c.entities[:20]),
                    f"depends on {len(c.entities)} entity types")
            if c.query_complexity > bars["repository_query"]:
                add("brain_repository", dict(query_complexity=c.query_complexity, bar=round(bars["repository_query"], 1)),
                    f"@Query complexity {c.query_complexity} > repo bar {bars['repository_query']:.0f}")
        if c.kind in GOD_CLASS_KINDS:
            god = god_class_exact(c, metrics[p]) if has_exact_god_class_metrics(metrics.get(p)) else god_class_approximation(c)
            if god:
                add("god_class", *god)
    return out


def has_exact_god_class_metrics(m: dict | None) -> bool:
    return bool(m) and all(m.get(k) is not None for k in ("wmc", "tcc", "atfd"))


def god_class_exact(c, m: dict) -> tuple | None:
    """Lanza & Marinescu (2006) on DesigniteJava metrics: WMC >= 47, TCC < 1/3, ATFD > 5."""
    if not (m["wmc"] >= 47 and m["tcc"] < 1 / 3 and m["atfd"] > 5):
        return None
    return (dict(wmc=m["wmc"], tcc=m["tcc"], atfd=m["atfd"], loc=c.loc, methods=c.n_methods, rule="Lanza-Marinescu (DesigniteJava)"),
            f"WMC {m['wmc']}, TCC {m['tcc']:.2f}, ATFD {m['atfd']}", 1, None, PAPER_GOD_CLASS_EXACT)


def god_class_approximation(c) -> tuple | None:
    """Fallback without type resolution: WMC >= 47 AND fan-out > 5 (no TCC / ATFD)."""
    if not (c.wmc >= 47 and c.fan_out > 5):
        return None
    return (dict(wmc=c.wmc, fan_out=c.fan_out, loc=c.loc, methods=c.n_methods),
            f"WMC {c.wmc}, fan-out {c.fan_out}")


def _title(kind: str) -> str:
    return {"promiscuous_controller": "Promiscuous controller", "brain_controller": "Brain controller",
            "meddling_service": "Meddling service", "fat_repository": "Fat repository", "brain_repository": "Brain repository",
            "layer_leak": "Web types in service layer", "god_class": "God class"}[kind]
