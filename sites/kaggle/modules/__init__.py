"""Auto-discovery plugin loader for Fork-Join site route modules.

Parallel Wave 2 shards drop self-contained `modules/<family>.py` files exporting
`install(app, get_conn)` without ever editing shared `app.py`.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Callable


def discover_and_install_modules(app: Any, get_conn: Callable[[], Any]) -> list[str]:
    modules_dir = Path(__file__).resolve().parent
    installed: list[str] = []
    for py_path in sorted(modules_dir.glob("*.py")):
        if py_path.name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(f"_wa_mod_{py_path.stem}", py_path)
        if spec is None or spec.loader is None:
            continue
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        installer = getattr(mod, "install", None)
        if callable(installer):
            installer(app, get_conn)
            installed.append(py_path.stem)
    return installed
