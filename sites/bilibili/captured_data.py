"""Cached loader for ``captured_catalog.json`` compiled by ``capture_ingestor.py``."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import Any

CATALOG_PATH = Path(__file__).resolve().parent / "captured_catalog.json"


@lru_cache(maxsize=1)
def load_captured_catalog() -> dict[str, Any]:
    if not CATALOG_PATH.is_file():
        return {"schema_version": 1, "stats": {}, "verticals": {}, "in_page_triggers": {}}
    try:
        return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"schema_version": 1, "stats": {}, "verticals": {}, "in_page_triggers": {}}


def get_captured_vertical(name: str, limit: int = 20) -> list[dict[str, Any]]:
    cat = load_captured_catalog()
    items = (cat.get("verticals") or {}).get(name) or []
    return list(items if limit == 0 else items[:limit])


def get_in_page_triggers(route_prefix: str) -> list[dict[str, Any]]:
    cat = load_captured_catalog()
    triggers = cat.get("in_page_triggers") or {}
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for k, vals in triggers.items():
        if k == route_prefix or k.startswith(route_prefix + "_"):
            for item in vals:
                lbl = item.get("trigger_label") or ""
                if lbl and lbl not in seen:
                    seen.add(lbl)
                    out.append(item)
    return out
