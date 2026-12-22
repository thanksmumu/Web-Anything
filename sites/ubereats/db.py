"""Self-contained SQLite seed/runtime helper with Fork-Join fragment merging & atomic reset."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
import secrets
from flask import has_request_context, request, session
from typing import Any


ROOT = Path(__file__).resolve().parent
SEED_DB = ROOT / "instance_seed" / "seed.db"
RUNTIME_DB = ROOT / "instance" / "app.db"
SEEDS_DIR = ROOT / "seeds"
CONFIG_PATH = ROOT / "site_config.json"


def load_site_config() -> dict[str, Any]:
    if CONFIG_PATH.is_file():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {"site_id": ROOT.name, "baseline_clock": "2026-11-04T09:00:00+08:00", "primary_table": "items"}


def rebuild_seed_from_fragments() -> dict[str, Any]:
    """Run every sorted `seeds/*.py::apply_seed(conn)` fragment to build immutable seed.db."""
    SEED_DB.parent.mkdir(parents=True, exist_ok=True)
    RUNTIME_DB.parent.mkdir(parents=True, exist_ok=True)
    tmp_seed = SEED_DB.with_name(f".{SEED_DB.name}.{os.getpid()}.tmp")
    if tmp_seed.exists():
        tmp_seed.unlink()
    applied: list[str] = []
    conn = sqlite3.connect(tmp_seed)
    try:
        if SEEDS_DIR.is_dir():
            for frag in sorted(SEEDS_DIR.glob("*.py")):
                if frag.name.startswith("_"):
                    continue
                spec = importlib.util.spec_from_file_location(f"_wa_seed_{frag.stem}", frag)
                if spec is None or spec.loader is None:
                    continue
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                fn = getattr(mod, "apply_seed", None)
                if callable(fn):
                    fn(conn)
                    applied.append(frag.name)
        conn.commit()
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        counts = {t: int(conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]) for t in tables}
    finally:
        conn.close()
    os.replace(tmp_seed, SEED_DB)
    reset_runtime_db()
    return {"ok": True, "fragments": applied, "tables": counts}


def ensure_runtime_db() -> Path:
    RUNTIME_DB.parent.mkdir(parents=True, exist_ok=True)
    if not SEED_DB.exists() and SEEDS_DIR.is_dir() and any(p.suffix == ".py" and not p.name.startswith("_") for p in SEEDS_DIR.iterdir()):
        rebuild_seed_from_fragments()
    if not RUNTIME_DB.exists():
        if not SEED_DB.exists():
            raise FileNotFoundError(f"Immutable seed database missing: {SEED_DB}")
        shutil.copyfile(SEED_DB, RUNTIME_DB)
    return RUNTIME_DB


def get_conn() -> sqlite3.Connection:
    ensure_runtime_db()
    conn = sqlite3.connect(RUNTIME_DB)
    conn.row_factory = sqlite3.Row
    owner = ''
    if has_request_context() and request.endpoint not in ('static', 'health', 'reset'):
        if 'workspace' not in session:
            session['workspace'] = secrets.token_hex(24)
        workspace = session['workspace']
        if conn.execute('SELECT 1 FROM preferences WHERE owner=?', (workspace,)).fetchone():
            owner = workspace
        elif request.method == 'POST':
            with conn:
                for table in ('preferences','local_addresses','wa_settings','wc_membership','profile','wallet'):
                    fields = ','.join(row[1] for row in conn.execute(f'PRAGMA table_info({table})') if row[1]!='owner')
                    conn.execute(f"INSERT OR IGNORE INTO {table} SELECT {fields},? FROM {table} WHERE owner=''", (workspace,))
            owner = workspace
    conn.create_function('guest', 0, lambda: owner, deterministic=True)
    return conn


def reset_runtime_db() -> dict[str, Any]:
    """Restore runtime SQLite byte-identically from immutable seed.db."""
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


def list_tables() -> list[str]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        return [r[0] for r in rows]
    finally:
        conn.close()


def query_table(table: str, *, search: str = "", limit: int = 50) -> list[dict[str, Any]]:
    tables = set(list_tables())
    if table not in tables:
        return []
    conn = get_conn()
    try:
        cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall()]
        if search.strip() and cols:
            like = f"%{search.strip()}%"
            clauses = " OR ".join(f'CAST("{c}" AS TEXT) LIKE ?' for c in cols)
            rows = conn.execute(
                f'SELECT * FROM "{table}" WHERE {clauses} LIMIT ?',
                [like] * len(cols) + [limit],
            ).fetchall()
        else:
            rows = conn.execute(f'SELECT * FROM "{table}" LIMIT ?', (limit,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
