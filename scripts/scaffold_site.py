#!/usr/bin/env python3
"""Bootstrap a clean, standalone, preflight-passing Flask + SQLite candidate skeleton.

Eliminates repetitive boilerplate bugs (missing /_reset, hardcoded /tmp paths,
WAL/seed byte mismatches, dummy 1-row state tables) by generating a completely
self-contained site directory under ``sites/<site_id>/`` with zero external
package dependencies beyond Flask and Python stdlib.

Optionally ingests captured ``*.xhr.json`` entity collections directly into
immutable SQLite seed tables so Builders start with real grounded data.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import sqlite3
from typing import Any


SAFE_IDENT_RE = re.compile(r"[^a-zA-Z0-9_]+")
SITE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


def _safe_ident(raw: str, *, fallback: str = "col") -> str:
    cleaned = SAFE_IDENT_RE.sub("_", str(raw or "")).strip("_").lower()
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"{fallback}_{cleaned}" if cleaned else fallback
    return cleaned[:48]


def _extract_xhr_tables(xhr_bundle_path: Path, *, max_tables: int = 4, max_rows: int = 80) -> list[tuple[str, list[dict[str, Any]]]]:
    """Extract clean scalar-normalized entity tables from a captured *.xhr.json bundle."""
    doc = json.loads(xhr_bundle_path.read_text(encoding="utf-8"))
    responses = doc.get("responses") if isinstance(doc, dict) else []
    found: list[tuple[str, list[dict[str, Any]]]] = []
    seen_names: set[str] = set()

    def _flatten_row(row: dict[str, Any]) -> dict[str, Any]:
        flat: dict[str, Any] = {}
        for k, v in list(row.items())[:20]:
            col = _safe_ident(k, fallback="field")
            if isinstance(v, (str, int, float, bool)) or v is None:
                flat[col] = int(v) if isinstance(v, bool) else v
            elif isinstance(v, dict):
                # Flatten 1-level scalar subfields (e.g. owner.name, stat.view)
                for sk, sv in list(v.items())[:5]:
                    if isinstance(sv, (str, int, float, bool)):
                        flat[_safe_ident(f"{col}_{sk}", fallback="sub")] = int(sv) if isinstance(sv, bool) else sv
        return flat

    def _walk(node: Any, path_hint: str, depth: int = 0) -> None:
        if depth > 6 or len(found) >= max_tables * 3:
            return
        if isinstance(node, list):
            dict_rows = [item for item in node if isinstance(item, dict) and len(item) >= 2]
            if len(dict_rows) >= 2:
                normalized = [_flatten_row(r) for r in dict_rows[:max_rows]]
                normalized = [r for r in normalized if len(r) >= 2]
                if len(normalized) >= 2:
                    base_name = _safe_ident(path_hint.split(".")[-1] if path_hint else "items", fallback="items")
                    if base_name in {"data", "list", "items", "result", "results"} and "." in path_hint:
                        parts = [p for p in path_hint.split(".") if p]
                        base_name = _safe_ident("_".join(parts[-2:]), fallback="items")
                    name = base_name
                    serial = 2
                    while name in seen_names:
                        name = f"{base_name}_{serial}"
                        serial += 1
                    seen_names.add(name)
                    found.append((name, normalized))
                    return
        elif isinstance(node, dict):
            for k, v in list(node.items())[:40]:
                _walk(v, f"{path_hint}.{k}" if path_hint else str(k), depth + 1)

    for resp in responses or []:
        _walk(resp.get("data"), "")

    found.sort(key=lambda item: (-len(item[1]), item[0]))
    return found[:max_tables]


DB_HELPER_TEMPLATE = '''"""Self-contained SQLite seed/runtime helper with atomic byte-identical reset."""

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
'''

APP_TEMPLATE = '''"""Standalone local reconstruction Flask app bootstrapped by WebAnything scaffold."""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from db import ensure_runtime_db, get_conn, list_tables, query_table, reset_runtime_db


ROOT = Path(__file__).resolve().parent
SITE_ID = __SITE_ID__
PRIMARY_TABLE = __PRIMARY_TABLE__

app = Flask(
    __name__,
    template_folder=str(ROOT / "templates"),
    static_folder=str(ROOT / "static"),
)


@app.route("/")
def home():
    q = request.args.get("q", "").strip()
    items = query_table(PRIMARY_TABLE, search=q, limit=60)
    return render_template("index.html", site_id=SITE_ID, table=PRIMARY_TABLE, items=items, query=q)


@app.route("/search")
def search():
    q = request.args.get("q", "").strip()
    items = query_table(PRIMARY_TABLE, search=q, limit=60)
    return render_template("index.html", site_id=SITE_ID, table=PRIMARY_TABLE, items=items, query=q)


@app.route("/api/items", methods=["GET", "POST"])
def api_items():
    if request.method == "POST":
        payload = request.get_json(silent=True) or {}
        title = str(payload.get("title") or "").strip()
        if not title:
            return jsonify({"ok": False, "error": "title is required"}), 400
        conn = get_conn()
        try:
            cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{PRIMARY_TABLE}")').fetchall()]
            target_col = next((c for c in ("title", "name", "label", "summary") if c in cols), None)
            if not target_col:
                return jsonify({"ok": False, "error": "no writable text column"}), 400
            cur = conn.execute(f'INSERT INTO "{PRIMARY_TABLE}" ("{target_col}") VALUES (?)', (title,))
            conn.commit()
            return jsonify({"ok": True, "id": cur.lastrowid})
        finally:
            conn.close()
    q = request.args.get("q", "").strip()
    return jsonify({"ok": True, "table": PRIMARY_TABLE, "items": query_table(PRIMARY_TABLE, search=q, limit=60)})


@app.route("/_reset", methods=["GET", "POST"])
@app.route("/api/reset", methods=["GET", "POST"])
def reset():
    return jsonify(reset_runtime_db())


@app.route("/_health")
def health():
    ensure_runtime_db()
    return jsonify({"ok": True, "site_id": SITE_ID, "tables": list_tables()})


@app.route("/favicon.ico")
def favicon():
    return ("", 204)


ensure_runtime_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
'''

BASE_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block title %}{{ site_id }}{% endblock %}</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <header class="wa-header">
    <a class="wa-brand" href="/">{{ site_id }}</a>
    <form class="wa-search" action="/search" method="get">
      <input name="q" type="search" value="{{ query or '' }}" placeholder="Search...">
      <button type="submit">Search</button>
    </form>
  </header>
  <main class="wa-main">
    {% block content %}{% endblock %}
  </main>
</body>
</html>
"""

INDEX_HTML = """{% extends "base.html" %}
{% block content %}
<section class="wa-list">
  <h1>{{ table }}</h1>
  {% if items %}
    <div class="wa-grid">
      {% for item in items %}
      <article class="wa-card">
        {% for k, v in item.items() %}
          {% if v is not none and k != 'id' %}
          <div class="wa-row"><span class="wa-key">{{ k }}:</span> <span class="wa-val">{{ v }}</span></div>
          {% endif %}
        {% endfor %}
      </article>
      {% endfor %}
    </div>
  {% else %}
    <p>No items matched.</p>
  {% endif %}
</section>
{% endblock %}
"""

STYLE_CSS = """* { box-sizing: border-box; }
body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #1f2937; background: #f9fafb; }
.wa-header { display: flex; align-items: center; gap: 16px; padding: 12px 24px; background: #fff; border-bottom: 1px solid #e5e7eb; }
.wa-brand { font-weight: 700; text-decoration: none; color: #111827; font-size: 18px; }
.wa-search { display: flex; gap: 8px; margin-left: auto; }
.wa-search input { padding: 6px 10px; border: 1px solid #d1d5db; border-radius: 6px; }
.wa-search button { padding: 6px 12px; border: 0; border-radius: 6px; background: #2563eb; color: #fff; cursor: pointer; }
.wa-main { max-width: 1200px; margin: 24px auto; padding: 0 24px; }
.wa-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; }
.wa-card { background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 14px; }
.wa-row { font-size: 13px; margin: 4px 0; overflow-wrap: anywhere; }
.wa-key { color: #6b7280; font-weight: 600; }
"""


def scaffold_site(
    site_dir: Path,
    *,
    site_id: str,
    xhr_bundle: Path | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    if not SITE_ID_RE.fullmatch(site_id):
        raise ValueError(f"invalid site_id: {site_id}")
    site_dir = site_dir.expanduser().resolve()
    if site_dir.exists() and any(site_dir.iterdir()) and not overwrite:
        raise ValueError(f"target site directory is not empty: {site_dir}")

    (site_dir / "instance_seed").mkdir(parents=True, exist_ok=True)
    (site_dir / "instance").mkdir(parents=True, exist_ok=True)
    (site_dir / "templates").mkdir(parents=True, exist_ok=True)
    (site_dir / "static").mkdir(parents=True, exist_ok=True)

    tables_data: list[tuple[str, list[dict[str, Any]]]] = []
    if xhr_bundle is not None and xhr_bundle.is_file():
        tables_data = _extract_xhr_tables(xhr_bundle)
    if not tables_data:
        tables_data = [
            (
                "items",
                [
                    {"title": f"{site_id} Sample Item 1", "summary": "Replace with source-grounded records"},
                    {"title": f"{site_id} Sample Item 2", "summary": "Replace with source-grounded records"},
                ],
            )
        ]

    seed_path = site_dir / "instance_seed" / "seed.db"
    runtime_path = site_dir / "instance" / "app.db"
    if seed_path.exists():
        seed_path.unlink()
    if runtime_path.exists():
        runtime_path.unlink()

    con = sqlite3.connect(seed_path)
    seeded_counts: dict[str, int] = {}
    try:
        for table_name, rows in tables_data:
            # Collect union of columns across rows
            cols: list[str] = []
            for r in rows:
                for k in r:
                    if k != "id" and k not in cols:
                        cols.append(k)
            if not cols:
                continue
            col_defs = ", ".join(f'"{c}" TEXT' for c in cols)
            con.execute(f'CREATE TABLE "{table_name}" (id INTEGER PRIMARY KEY AUTOINCREMENT, {col_defs})')
            placeholders = ", ".join("?" for _ in cols)
            col_list = ", ".join(f'"{c}"' for c in cols)
            for r in rows:
                vals = [None if r.get(c) is None else str(r.get(c)) for c in cols]
                con.execute(f'INSERT INTO "{table_name}" ({col_list}) VALUES ({placeholders})', vals)
            seeded_counts[table_name] = len(rows)
        con.commit()
    finally:
        con.close()

    shutil.copyfile(seed_path, runtime_path)
    primary_table = next(iter(seeded_counts))

    (site_dir / "db.py").write_text(DB_HELPER_TEMPLATE, encoding="utf-8")
    (site_dir / "app.py").write_text(
        APP_TEMPLATE.replace("__SITE_ID__", repr(site_id)).replace("__PRIMARY_TABLE__", repr(primary_table)),
        encoding="utf-8",
    )
    (site_dir / "templates" / "base.html").write_text(BASE_HTML, encoding="utf-8")
    (site_dir / "templates" / "index.html").write_text(INDEX_HTML, encoding="utf-8")
    (site_dir / "static" / "style.css").write_text(STYLE_CSS, encoding="utf-8")

    return {
        "status": "ok",
        "site_id": site_id,
        "site_dir": str(site_dir),
        "primary_table": primary_table,
        "seeded_tables": seeded_counts,
        "seed_db": str(seed_path),
        "runtime_db": str(runtime_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Scaffold a standalone preflight-passing WebAnything Flask+SQLite site")
    parser.add_argument("site_dir", type=Path)
    parser.add_argument("--site-id", required=True)
    parser.add_argument("--from-xhr-bundle", type=Path, help="Optional captured *.xhr.json to auto-seed SQLite tables")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    result = scaffold_site(
        args.site_dir,
        site_id=args.site_id,
        xhr_bundle=args.from_xhr_bundle,
        overwrite=args.overwrite,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
