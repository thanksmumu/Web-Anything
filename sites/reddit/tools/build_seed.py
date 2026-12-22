#!/usr/bin/env python3
"""Reproducible Fork-Join seed builder: merges all `seeds/*.py::apply_seed(conn)` fragments."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from db import rebuild_seed_from_fragments  # noqa: E402


if __name__ == "__main__":
    result = rebuild_seed_from_fragments()
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
