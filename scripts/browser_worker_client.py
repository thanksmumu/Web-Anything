#!/usr/bin/env python3
"""Run the stdlib-only browser worker client from an isolated workspace."""

from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from webanything.browser_worker_client import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
