# Rules for coding agents in this repo

- **Read `docs/ARCHITECTURE.md` before writing code.** Put Python code into the module that owns it (`backend/src/repojudge/`: `core`, `llm`, `integrations`, `analysis`, `judge`, `selftest`, `report`, `commands`; `cli.py` only dispatches), UI code into `frontend/`, respect the allowed imports, and use absolute imports.
- Done = `uv run pytest` passes (`backend/tests/test_architecture.py`, the module boundaries) and the report renders and works in the browser. Never weaken that test to make a change pass; if a boundary is wrong, propose a change in the vault (DEC note) first.
- Base new work on `stable/main` (Soner + Samet combined). Branch names: `<name>/<topic>`.
- No Claude/AI attribution in commits.
