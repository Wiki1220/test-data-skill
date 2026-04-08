#!/usr/bin/env python3

from __future__ import annotations

import importlib
import json
import shutil
from pathlib import Path


PYTHON_GROUPS = {
    "tabular": ["numpy", "pandas", "scipy", "statsmodels"],
    "ml": ["numpy", "pandas", "scipy", "statsmodels", "sklearn"],
    "full": ["numpy", "pandas", "scipy", "statsmodels", "sklearn", "sdv"],
}


def main() -> int:
    status = {
        "python": {group: _module_status(modules) for group, modules in PYTHON_GROUPS.items()},
        "r": {
            "R": _find_r_binary("R"),
            "Rscript": _find_r_binary("Rscript"),
        },
    }
    print(json.dumps(status, indent=2, ensure_ascii=True))
    return 0


def _module_status(modules: list[str]) -> dict[str, bool]:
    result: dict[str, bool] = {}
    for module in modules:
        try:
            importlib.import_module(module)
            result[module] = True
        except Exception:
            result[module] = False
    return result


def _find_r_binary(name: str) -> str | None:
    direct = shutil.which(name)
    if direct:
        return direct
    candidates = [
        f"/opt/homebrew/bin/{name}",
        f"/opt/homebrew/Cellar/r/4.5.3/bin/{name}",
        f"/opt/homebrew/lib/R/bin/{name}",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return candidate
    return None


if __name__ == "__main__":
    raise SystemExit(main())
