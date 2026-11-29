"""repojudge - deterministic repo analysis first, LLM on top.

Modules (see docs/ARCHITECTURE.md): core, llm, integrations, analysis, judge, selftest, report, commands; cli.py is the
entry point. The UI bundle lives outside the package, in frontend/ at the repo root.
"""
from repojudge.core.git_env import pin_git_config

pin_git_config()
