"""Self-contained SQLite storage & atomic byte-identical reset for bilibili-pilot."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import sqlite3
from typing import Any


ROOT = Path(__file__).resolve().parent
SEED_DB = ROOT / "instance_seed" / "seed.db"
RUNTIME_DB = ROOT / "instance" / "app.db"


def ensure_runtime_db() -> Path:
    RUNTIME_DB.parent.mkdir(parents=True, exist_ok=True)
    if not RUNTIME_DB.exists():
        if not SEED_DB.exists():
            raise FileNotFoundError(f"Immutable seed database missing: {SEED_DB}")
        shutil.copyfile(SEED_DB, RUNTIME_DB)
    return RUNTIME_DB


def get_conn() -> sqlite3.Connection:
    ensure_runtime_db()
    conn = sqlite3.connect(RUNTIME_DB)
    conn.row_factory = sqlite3.Row
    return conn


def reset_runtime_db() -> dict[str, Any]:
    if not SEED_DB.exists():
        raise FileNotFoundError(f"Immutable seed database missing: {SEED_DB}")
    RUNTIME_DB.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(f"{RUNTIME_DB}{suffix}")
        if sidecar.exists():
            sidecar.unlink()
    tmp_path = RUNTIME_DB.with_name(f".{RUNTIME_DB.name}.{os.getpid()}.tmp")
    shutil.copyfile(SEED_DB, tmp_path)
    os.replace(tmp_path, RUNTIME_DB)
    return {"ok": True, "seed": SEED_DB.name}
