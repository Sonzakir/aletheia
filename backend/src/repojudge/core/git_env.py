"""Machine-independent git output for every git subprocess repojudge spawns (applied once, on package import)."""
from __future__ import annotations

import os




def pin_git_config() -> None:
    """Make git output machine-independent for every subprocess we spawn.

    core.quotePath=true (git's default) prints non-ASCII paths as "\\303\\274.py" and those
    files were silently dropped. GIT_CONFIG_* env entries behave like `git -c` and beat any
    user/repo config (git >= 2.31)."""
    pins = {"core.quotePath": "false", "core.precomposeUnicode": "true", "log.showSignature": "false",
            "diff.noprefix": "false", "log.mailmap": "false"}
    n = int(os.environ.get("GIT_CONFIG_COUNT", "0") or 0)
    have = {os.environ.get(f"GIT_CONFIG_KEY_{i}") for i in range(n)}
    for k, v in pins.items():
        if k not in have:
            os.environ[f"GIT_CONFIG_KEY_{n}"], os.environ[f"GIT_CONFIG_VALUE_{n}"] = k, v
            n += 1
    os.environ["GIT_CONFIG_COUNT"] = str(n)
