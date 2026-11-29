"""Module boundaries (docs/ARCHITECTURE.md): each module may import only the modules listed for it.
Checks every import in backend/src/repojudge, including imports inside functions."""
import ast
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "src" / "repojudge"   # backend/src/repojudge
ALL = {"core", "llm", "integrations", "analysis", "judge", "selftest", "report", "commands", "cli"}
ALLOWED = {
    "core": set(),
    "llm": set(),
    "integrations": {"core"},
    "analysis": {"core", "llm"},
    "judge": {"core", "llm", "analysis", "integrations"},
    "selftest": {"core", "judge"},
    "report": {"core", "analysis", "judge"},
    "commands": ALL,
    "cli": {"commands"},
}


def module_of(path: Path) -> str:
    rel = path.relative_to(PKG)
    return rel.parts[0] if len(rel.parts) > 1 else rel.stem


def imported_modules(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        names = [node.module or ""] if isinstance(node, ast.ImportFrom) else \
            [a.name for a in node.names] if isinstance(node, ast.Import) else []
        if isinstance(node, ast.ImportFrom) and node.level:
            raise AssertionError(f"{path.relative_to(PKG)}: use absolute imports (from repojudge.<module> ...)")
        for n in names:
            parts = n.split(".")
            if parts[0] == "repojudge" and len(parts) > 1:
                found.add(parts[1])
    return found


def test_every_python_file_belongs_to_a_known_module():
    stray = [str(p.relative_to(PKG)) for p in PKG.rglob("*.py")
             if module_of(p) not in ALLOWED and p.name not in ("__init__.py", "__main__.py")]
    assert not stray, f"new top-level code must go into a module folder: {stray}"


def test_modules_only_import_what_they_are_allowed_to():
    bad = []
    for p in PKG.rglob("*.py"):
        mod = module_of(p)
        if mod not in ALLOWED:
            continue
        for dep in imported_modules(p) - {mod}:
            if dep not in ALLOWED[mod]:
                bad.append(f"{p.relative_to(PKG)} imports repojudge.{dep}")
    assert not bad, "boundary violations (see docs/ARCHITECTURE.md):\n" + "\n".join(sorted(bad))


REPO_ROOT = PKG.parents[2]                 # backend/src/repojudge -> repo root
FRONTEND = REPO_ROOT / "frontend"
UI_SUFFIXES = (".html", ".css", ".js")


def test_ui_files_live_only_in_frontend():
    """Python stays in backend/; HTML/CSS/JS stays in frontend/."""
    py_in_frontend = [str(p.relative_to(REPO_ROOT)) for p in FRONTEND.rglob("*.py")
                      if "__pycache__" not in p.parts]
    ui_in_backend = [str(p.relative_to(REPO_ROOT)) for p in PKG.parents[1].rglob("*") if p.suffix in UI_SUFFIXES]
    assert not py_in_frontend, f"Python code belongs in backend/src/repojudge/: {py_in_frontend}"
    assert not ui_in_backend, f"UI files belong in frontend/: {ui_in_backend}"


def test_cli_imports_only_commands():
    """cli.py is the thin interface: argparse + dispatch; every use case lives in commands/."""
    assert imported_modules(PKG / "cli.py") <= {"commands"}, imported_modules(PKG / "cli.py")
