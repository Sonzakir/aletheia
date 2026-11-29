"""Class roles + role-aware facts (Aniche et al., EMSE 2018: role detection from Spring annotations / naming).

Roles: controller, service, repository, entity, dto, config, component (Angular), ng_service (Angular), other.
Facts per class are the inputs of the MVC smells and the Lanza-Marinescu God Class approximation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

ROUTE = re.compile(r"@(Get|Post|Put|Delete|Patch|Request)Mapping\b")
PERSISTENCE_API = re.compile(r"^import\s+(?:static\s+)?(jakarta|javax)\.persistence\.(EntityManager|criteria|Query|TypedQuery)"
                             r"|^import\s+org\.springframework\.jdbc\.|^import\s+org\.hibernate\.(Session|query)", re.M)
HTTP_TYPES = re.compile(r"^import\s+org\.springframework\.http\.(ResponseEntity|HttpStatus|HttpHeaders)\b"
                        r"|^import\s+jakarta\.servlet\.|^import\s+org\.springframework\.web\.bind\.annotation\.", re.M)
QUERY = re.compile(r"@Query\s*\(\s*(?:value\s*=\s*)?((?:\"\"\"[\s\S]*?\"\"\")|(?:\"(?:[^\"\\]|\\.)*\"(?:\s*\+\s*\"(?:[^\"\\]|\\.)*\")*))", re.M)
SQL_TOKENS = re.compile(r"\b(SELECT|JOIN|WHERE|AND|OR|GROUP BY|ORDER BY|HAVING|EXISTS|IN|UNION|CASE|COUNT|DISTINCT)\b", re.I)
JAVA_TYPE_DECL = re.compile(r"^\s*(?:@[\w.]+(?:\([^)]*\))?\s+)*"          # annotations on the same line (@Slf4j public class X)
                            r"(?:(?:public|protected|private|abstract|final|static|sealed|non-sealed|strictfp)\s+)*"
                            r"(?:class|interface|enum|record|@interface)\s+([A-Za-z_$][\w$]*)")


def route_lines(text: str) -> list[int]:
    """1-based lines of endpoint mappings: an annotation line (starts with '@') holding a *Mapping, after the first
    type declaration. A class-level @RequestMapping (base path) is not an endpoint; mentions in comments are not
    counted. One source for the route count, the route evidence and the before/after facts (origin.py).
    Lines are split on '\\n' only, like the parser, git and every other cited line number."""
    lines = text.split("\n")
    decl = next((i for i, ln in enumerate(lines) if JAVA_TYPE_DECL.match(ln)), -1)
    return [i + 1 for i, ln in enumerate(lines) if i > decl and ln.lstrip().startswith("@") and ROUTE.search(ln)]


@dataclass
class ClassInfo:
    path: str
    kind: str                     # role
    module: str                   # declared module
    loc: int
    wmc: int                      # sum of cyclomatic complexity over methods (Lanza-Marinescu WMC)
    n_methods: int
    routes: int = 0               # controller endpoints
    services: list[str] = field(default_factory=list)       # injected/imported service types
    repositories: list[str] = field(default_factory=list)   # imported repository types
    entities: list[str] = field(default_factory=list)       # imported domain/entity types
    persistence_api: list[int] = field(default_factory=list)  # lines importing JPA/JDBC/Hibernate query APIs
    http_types: list[int] = field(default_factory=list)       # lines importing HTTP/web types
    query_complexity: int = 0     # SQL tokens over all @Query strings
    fan_in: int = 0
    fan_out: int = 0


def _role(path: str, text: str, lang: str) -> str:
    name = path.rsplit("/", 1)[-1]
    if lang == "java":
        if re.search(r"@(RestController|Controller)\b", text) or (name.endswith("Resource.java") and "/web/" in path):
            return "controller"
        if re.search(r"\binterface\s+\w+\s+extends\s+[\w<>, .]*Repository\b", text) or re.search(r"@Repository\b", text) \
                or name.endswith("Repository.java"):
            return "repository"
        if re.search(r"@Service\b", text) or name.endswith("Service.java"):
            return "service"
        if re.search(r"@(Entity|MappedSuperclass|Embeddable)\b", text):
            return "entity"
        if "/dto/" in path or re.search(r"(DTO|Dto)\.java$", name) or re.search(r"\brecord\s+\w+DTO\b", text):
            return "dto"
        if re.search(r"@Configuration\b", text):
            return "config"
        return "other"
    if name.endswith(".component.ts"):
        return "component"
    if name.endswith(".service.ts"):
        return "ng_service"
    return "other"


def class_infos(snap) -> dict[str, ClassInfo]:
    out = {}
    g = snap.model.file_graph
    for p, f in snap.files.items():
        if snap.roles.get(p) != "prod" or f.lang not in ("java", "typescript", "tsx"):
            continue
        text = snap.blobs[p].decode("utf-8", "replace")
        kind = _role(p, text, f.lang)
        ci = ClassInfo(p, kind, snap.declared[p], f.loc, sum(fn.ccn for fn in f.functions), len(f.functions),
                       fan_in=sum(1 for q in g.predecessors(p) if snap.roles.get(q) == "prod"),
                       fan_out=sum(1 for q in g.successors(p) if snap.roles.get(q) == "prod"))
        if f.lang == "java":
            ci.routes = len(route_lines(text))
            for raw, _line in f.imports:
                last = raw.rsplit(".", 1)[-1]
                if ".service." in raw and last.endswith("Service"):
                    ci.services.append(raw)
                elif ".repository." in raw and last.endswith("Repository"):
                    ci.repositories.append(raw)
                elif ".domain." in raw and last[:1].isupper():
                    ci.entities.append(raw)
            for m in PERSISTENCE_API.finditer(text):
                ci.persistence_api.append(text.count("\n", 0, m.start()) + 1)
            for m in HTTP_TYPES.finditer(text):
                ci.http_types.append(text.count("\n", 0, m.start()) + 1)
            for m in QUERY.finditer(text):
                ci.query_complexity += len(SQL_TOKENS.findall(m.group(1)))
            ci.services, ci.repositories, ci.entities = sorted(set(ci.services)), sorted(set(ci.repositories)), sorted(set(ci.entities))
        else:
            for raw, _line in f.imports:
                if raw.endswith(".service") or raw.endswith("-service"):
                    ci.services.append(raw)
            ci.services = sorted(set(ci.services))
        out[p] = ci
    return out
