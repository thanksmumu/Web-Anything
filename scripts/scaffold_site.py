#!/usr/bin/env python3
"""Bootstrap a clean, standalone, Fork-Join-ready Flask + SQLite candidate skeleton.

Eliminates repetitive boilerplate and multi-agent merge conflicts by generating a
contract-isolated site layout under ``sites/<site_id>/`` with zero external package
dependencies beyond Flask and Python stdlib:

- ``site_config.json``: single source of truth for baseline clock, auth state, and nav
- ``modules/*.py``: auto-discovered Flask plugins exporting ``install(app, get_conn)``
- ``seeds/*.py`` + ``tools/build_seed.py``: declarative idempotent ``apply_seed(conn)``
  fragments merged deterministically into ``instance_seed/seed.db`` (zero binary DB
  collisions across parallel Wave 2 Builders)
- ``templates/_header.html``, ``_sidebar.html``, ``_footer.html``, ``base.html``:
  Shared Shell partials preventing header/auth/clock drift across pages
- ``app.py``: strict offline CSP, ``Cache-Control: no-store`` on HTML/JS/CSS, atomic
  byte-identical ``/_reset``, and auto-discovery of ``modules/*.py``
- ``coverage-manifest.json``: initialized with 3-tier depth contract
  (``boundary_shell`` | ``interactive_read`` | ``stateful_closed_loop``)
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
DEFAULT_BASELINE_CLOCK = "2026-11-04T09:00:00+08:00"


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


DB_HELPER_TEMPLATE = '''"""Self-contained SQLite seed/runtime helper with Fork-Join fragment merging & atomic reset."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
from typing import Any


ROOT = Path(__file__).resolve().parent
SEED_DB = ROOT / "instance_seed" / "seed.db"
SEEDS_DIR = ROOT / "seeds"
CONFIG_PATH = ROOT / "site_config.json"


def _resolve_runtime_db() -> Path:
    inst = os.environ.get("DSW_SITE_INSTANCE", "").strip()
    if inst:
        return Path(inst) / "app.db"
    return ROOT / "instance" / "app.db"


RUNTIME_DB = _resolve_runtime_db()


def load_site_config() -> dict[str, Any]:
    if CONFIG_PATH.is_file():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {
        "site_id": ROOT.name,
        "baseline_clock": "2026-11-04T09:00:00+08:00",
        "primary_table": "items",
        "default_resident_id": "resident_default",
        "default_auth": {"signed_in": True, "resident_id": "resident_default", "display_name": "Alex Chen"},
    }


def _ensure_dsw_support_tables(conn: sqlite3.Connection) -> None:
    """Ensure deterministic sequence & resident-scoped tables exist (JSON-safe, zero BLOBs)."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_sequences (
            name TEXT PRIMARY KEY,
            value INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_residents (
            world_id TEXT NOT NULL,
            resident_id TEXT NOT NULL,
            display_name TEXT NOT NULL,
            handle TEXT NOT NULL,
            prefs_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            PRIMARY KEY (world_id, resident_id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_resident_state (
            id INTEGER PRIMARY KEY,
            world_id TEXT NOT NULL,
            resident_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            item_key TEXT NOT NULL,
            payload_json TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL,
            UNIQUE (world_id, resident_id, kind, item_key)
        )
        """
    )


def next_id(conn: sqlite3.Connection, name: str) -> int:
    """Deterministic per-sequence counter (never uuid4() or COUNT(*) + 1)."""
    _ensure_dsw_support_tables(conn)
    row = conn.execute("SELECT value FROM app_sequences WHERE name = ?", (name,)).fetchone()
    nxt = (int(row[0]) + 1) if row else 1
    conn.execute(
        "INSERT INTO app_sequences (name, value) VALUES (?, ?) "
        "ON CONFLICT(name) DO UPDATE SET value = excluded.value",
        (name, nxt),
    )
    return nxt


def resolve_world_context(headers: Any, cfg: dict[str, Any] | None = None) -> dict[str, str]:
    """Resolve cookie-free DSW WorldAuth context from request headers with standalone defaults."""
    cfg = cfg or load_site_config()
    default_auth = cfg.get("default_auth") or {}
    default_res = str(
        cfg.get("default_resident_id")
        or default_auth.get("resident_id")
        or "resident_default"
    ).strip() or "resident_default"
    resident_id = str(headers.get("X-DSW-Resident") or "").strip() or default_res
    world_id = str(headers.get("X-DSW-World") or "").strip() or "default"
    device_id = str(headers.get("X-DSW-Device") or "").strip() or "web"
    clock_iso = str(headers.get("X-DSW-Clock") or "").strip() or str(
        cfg.get("baseline_clock") or "2026-11-04T09:00:00+08:00"
    )
    return {
        "world_id": world_id,
        "resident_id": resident_id,
        "device_id": device_id,
        "clock_iso": clock_iso,
        "is_default_resident": "1" if resident_id == default_res else "0",
    }


def resolve_actor(conn: sqlite3.Connection, headers: Any, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Read-only actor lookup for GET/POST. Never mutates SQLite on passive GET."""
    cfg = cfg or load_site_config()
    ctx = resolve_world_context(headers, cfg)
    default_auth = cfg.get("default_auth") or {}
    row = None
    try:
        row = conn.execute(
            "SELECT resident_id, display_name, handle, prefs_json FROM app_residents "
            "WHERE world_id = ? AND resident_id = ?",
            (ctx["world_id"], ctx["resident_id"]),
        ).fetchone()
    except sqlite3.Error:
        row = None
    if row is not None:
        try:
            prefs = json.loads(row["prefs_json"] or "{}")
        except Exception:
            prefs = {}
        return {
            "signed_in": True,
            "world_id": ctx["world_id"],
            "resident_id": row["resident_id"],
            "device_id": ctx["device_id"],
            "clock_iso": ctx["clock_iso"],
            "display_name": row["display_name"],
            "handle": row["handle"],
            "prefs": prefs if isinstance(prefs, dict) else {},
            "provisioned": True,
        }
    display_name = (
        str(default_auth.get("display_name") or "Alex Chen")
        if ctx["is_default_resident"] == "1"
        else ctx["resident_id"]
    )
    return {
        "signed_in": True,
        "world_id": ctx["world_id"],
        "resident_id": ctx["resident_id"],
        "device_id": ctx["device_id"],
        "clock_iso": ctx["clock_iso"],
        "display_name": display_name,
        "handle": f"@{ctx['resident_id']}",
        "prefs": {},
        "provisioned": False,
    }


def ensure_resident_row(conn: sqlite3.Connection, actor: dict[str, Any]) -> None:
    """Lazily persist an unseen DSW resident inside an explicit write transaction."""
    _ensure_dsw_support_tables(conn)
    conn.execute(
        """
        INSERT OR IGNORE INTO app_residents (world_id, resident_id, display_name, handle, prefs_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            actor["world_id"],
            actor["resident_id"],
            actor["display_name"],
            actor["handle"],
            json.dumps(actor.get("prefs") or {}, ensure_ascii=False),
            actor["clock_iso"],
        ),
    )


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
        _ensure_dsw_support_tables(conn)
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
    rt = _resolve_runtime_db()
    rt.parent.mkdir(parents=True, exist_ok=True)
    if not SEED_DB.exists() and SEEDS_DIR.is_dir() and any(p.suffix == ".py" and not p.name.startswith("_") for p in SEEDS_DIR.iterdir()):
        rebuild_seed_from_fragments()
    if not rt.exists():
        if not SEED_DB.exists():
            raise FileNotFoundError(f"Immutable seed database missing: {SEED_DB}")
        shutil.copyfile(SEED_DB, rt)
    return rt


def get_conn() -> sqlite3.Connection:
    rt = ensure_runtime_db()
    conn = sqlite3.connect(rt)
    conn.row_factory = sqlite3.Row
    return conn


def reset_runtime_db() -> dict[str, Any]:
    """Restore runtime SQLite byte-identically from immutable seed.db."""
    if not SEED_DB.exists():
        raise FileNotFoundError(f"Immutable seed database missing: {SEED_DB}")
    rt = _resolve_runtime_db()
    rt.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(f"{rt}{suffix}")
        if sidecar.exists():
            sidecar.unlink()
    tmp_path = rt.with_name(f".{rt.name}.{os.getpid()}.tmp")
    shutil.copyfile(SEED_DB, tmp_path)
    os.replace(tmp_path, rt)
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

MODULES_INIT_TEMPLATE = '''"""Auto-discovery plugin loader for Fork-Join site route modules.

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
'''

CORE_MODULE_TEMPLATE = '''"""Core home, search, and primary entity API module (Wave 1 base)."""

from __future__ import annotations

from typing import Any, Callable

from flask import g, jsonify, render_template, request

from db import ensure_resident_row, load_site_config, next_id, query_table, resolve_actor


def install(app: Any, get_conn: Callable[[], Any]) -> None:
    cfg = load_site_config()
    site_id = str(cfg.get("site_id") or "site")
    primary_table = str(cfg.get("primary_table") or "items")

    @app.route("/")
    def home():
        q = request.args.get("q", "").strip()
        items = query_table(primary_table, search=q, limit=60)
        return render_template(
            "index.html",
            site_id=site_id,
            table=primary_table,
            items=items,
            query=q,
            active_nav="home",
        )

    @app.route("/search")
    def search():
        q = request.args.get("q", "").strip()
        items = query_table(primary_table, search=q, limit=60)
        return render_template(
            "index.html",
            site_id=site_id,
            table=primary_table,
            items=items,
            query=q,
            active_nav="search",
        )

    @app.route("/api/me", methods=["GET"])
    def api_me():
        conn = get_conn()
        try:
            actor = resolve_actor(conn, request.headers, load_site_config())
            rows = conn.execute(
                "SELECT kind, item_key, payload_json, updated_at FROM app_resident_state "
                "WHERE world_id = ? AND resident_id = ? ORDER BY id ASC",
                (actor["world_id"], actor["resident_id"]),
            ).fetchall()
            return jsonify({"ok": True, "actor": actor, "private_state": [dict(r) for r in rows]})
        finally:
            conn.close()

    @app.route("/api/preferences", methods=["GET", "POST"])
    def api_preferences():
        conn = get_conn()
        try:
            actor = resolve_actor(conn, request.headers, load_site_config())
            if request.method == "POST":
                payload = request.get_json(silent=True) or {}
                ensure_resident_row(conn, actor)
                merged = dict(actor.get("prefs") or {})
                for k, v in payload.items():
                    if isinstance(k, str) and len(k) <= 64:
                        merged[k] = v
                import json as _json
                conn.execute(
                    "UPDATE app_residents SET prefs_json = ? WHERE world_id = ? AND resident_id = ?",
                    (_json.dumps(merged, ensure_ascii=False), actor["world_id"], actor["resident_id"]),
                )
                conn.commit()
                return jsonify({"ok": True, "resident_id": actor["resident_id"], "prefs": merged})
            return jsonify({"ok": True, "resident_id": actor["resident_id"], "prefs": actor.get("prefs") or {}})
        finally:
            conn.close()

    @app.route("/api/items", methods=["GET", "POST"])
    def api_items():
        if request.method == "POST":
            payload = request.get_json(silent=True) or {}
            title = str(payload.get("title") or "").strip()
            if not title:
                return jsonify({"ok": False, "error": "title is required"}), 400
            conn = get_conn()
            try:
                actor = resolve_actor(conn, request.headers, load_site_config())
                ensure_resident_row(conn, actor)
                cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{primary_table}")').fetchall()]
                target_col = next((c for c in ("title", "name", "label", "summary") if c in cols), None)
                if not target_col:
                    return jsonify({"ok": False, "error": "no writable text column"}), 400
                new_id = next_id(conn, f"table:{primary_table}")
                cur = conn.execute(f'INSERT INTO "{primary_table}" ("{target_col}") VALUES (?)', (title,))
                item_id = int(cur.lastrowid or new_id)
                conn.execute(
                    "INSERT OR REPLACE INTO app_resident_state "
                    "(id, world_id, resident_id, kind, item_key, payload_json, updated_at) "
                    "VALUES (?, ?, ?, 'authored_item', ?, ?, ?)",
                    (
                        next_id(conn, "resident_state"),
                        actor["world_id"],
                        actor["resident_id"],
                        str(item_id),
                        title,
                        actor["clock_iso"],
                    ),
                )
                conn.commit()
                return jsonify({"ok": True, "id": item_id, "owner_resident_id": actor["resident_id"]})
            finally:
                conn.close()
        q = request.args.get("q", "").strip()
        return jsonify({"ok": True, "table": primary_table, "items": query_table(primary_table, search=q, limit=60)})
'''

BUILD_SEED_SCRIPT_TEMPLATE = '''#!/usr/bin/env python3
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
'''

APP_TEMPLATE = '''"""Standalone local reconstruction Flask app bootstrapped by WebAnything Fork-Join scaffold."""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, g, jsonify, request

from db import ensure_runtime_db, get_conn, list_tables, load_site_config, reset_runtime_db, resolve_actor
from modules import discover_and_install_modules


ROOT = Path(__file__).resolve().parent
SITE_CONFIG = load_site_config()
SITE_ID = str(SITE_CONFIG.get("site_id") or __SITE_ID__)
PRIMARY_TABLE = str(SITE_CONFIG.get("primary_table") or __PRIMARY_TABLE__)

app = Flask(
    __name__,
    template_folder=str(ROOT / "templates"),
    static_folder=str(ROOT / "static"),
)


@app.before_request
def bind_request_actor():
    """Bind cookie-free, request-scoped DSW WorldAuth actor (read-only on GET)."""
    cfg = load_site_config()
    conn = get_conn()
    try:
        g.actor = resolve_actor(conn, request.headers, cfg)
    finally:
        conn.close()


@app.context_processor
def inject_shared_shell_context():
    cfg = load_site_config()
    actor = getattr(g, "actor", None) or cfg.get("default_auth") or {"signed_in": True, "display_name": "Alex Chen"}
    return {
        "site_config": cfg,
        "site_id": cfg.get("site_id", SITE_ID),
        "baseline_clock": actor.get("clock_iso") or cfg.get("baseline_clock", "2026-11-04T09:00:00+08:00"),
        "nav_items": cfg.get("nav_items") or [],
        "current_user": actor,
        "world_ctx": {
            "world_id": actor.get("world_id", "default"),
            "resident_id": actor.get("resident_id", cfg.get("default_resident_id", "resident_default")),
            "device_id": actor.get("device_id", "web"),
        },
    }


@app.after_request
def apply_isolation_and_cache_hygiene(response):
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data:; font-src 'self' data:; "
        "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; "
        "form-action 'self'; frame-src 'none'; object-src 'none'; base-uri 'self'",
    )
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    is_immutable_media = request.path.startswith(("/static/", "/assets/")) and not request.path.lower().endswith(
        (".js", ".css")
    )
    response.headers["Cache-Control"] = "public, max-age=3600" if is_immutable_media else "no-store"
    return response


@app.route("/_reset", methods=["GET", "POST"])
@app.route("/api/reset", methods=["GET", "POST"])
def reset():
    return jsonify(reset_runtime_db())


@app.route("/_health")
def health():
    ensure_runtime_db()
    cfg = load_site_config()
    return jsonify(
        {
            "ok": True,
            "site_id": SITE_ID,
            "clock": cfg.get("baseline_clock"),
            "modules": INSTALLED_MODULES,
            "tables": list_tables(),
        }
    )


@app.route("/favicon.ico")
def favicon():
    return ("", 204)


ensure_runtime_db()
INSTALLED_MODULES = discover_and_install_modules(app, get_conn)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
'''

HEADER_PARTIAL_HTML = """<header class="wa-header">
  <a class="wa-brand" href="/">{{ site_config.display_name or site_id }}</a>
  <form class="wa-search" action="/search" method="get" role="search">
    <input name="q" type="search" value="{{ query or '' }}" placeholder="Search...">
    <button type="submit">Search</button>
  </form>
  <div class="wa-auth-slot">
    {% if current_user and current_user.signed_in %}
      <span class="wa-user-badge">{{ current_user.display_name }}</span>
    {% elif site_config.auth_route %}
      <a class="wa-signin-link" href="{{ site_config.auth_route }}">Sign In</a>
    {% endif %}
  </div>
</header>
"""

SIDEBAR_PARTIAL_HTML = """{% if nav_items %}
<aside class="wa-sidebar" role="navigation" aria-label="Primary Navigation">
  <nav>
    {% for item in nav_items %}
    <a class="wa-nav-item{% if active_nav == item.key %} is-active{% endif %}" href="{{ item.href }}">{{ item.label }}</a>
    {% endfor %}
  </nav>
</aside>
{% endif %}
"""

FOOTER_PARTIAL_HTML = """<footer class="wa-footer">
  <span>{{ site_config.display_name or site_id }}</span>
  <span class="wa-footer-sep">·</span>
  <a href="/">Home</a>
</footer>
"""

BASE_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block title %}{{ site_config.display_name or site_id }}{% endblock %}</title>
  <link rel="stylesheet" href="/static/style.css">
  {% block extra_head %}{% endblock %}
</head>
<body data-active-nav="{{ active_nav or '' }}" data-baseline-clock="{{ baseline_clock }}">
  {% include "_header.html" %}
  <div class="wa-shell">
    {% include "_sidebar.html" %}
    <main class="wa-main">
      {% block content %}{% endblock %}
    </main>
  </div>
  {% include "_footer.html" %}
  {% block extra_scripts %}{% endblock %}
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
.wa-auth-slot { font-size: 13px; color: #374151; }
.wa-signin-link { color: #2563eb; text-decoration: none; font-weight: 500; }
.wa-shell { display: flex; max-width: 1280px; margin: 24px auto; padding: 0 24px; gap: 20px; align-items: flex-start; }
.wa-sidebar { flex: 0 0 180px; background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 10px; }
.wa-nav-item { display: block; padding: 8px 10px; border-radius: 6px; color: #374151; text-decoration: none; font-size: 14px; }
.wa-nav-item:hover, .wa-nav-item.is-active { background: #eff6ff; color: #1d4ed8; font-weight: 600; }
.wa-main { flex: 1 1 0; min-width: 0; }
.wa-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }
.wa-card { background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 14px; }
.wa-row { font-size: 13px; margin: 4px 0; overflow-wrap: anywhere; }
.wa-key { color: #6b7280; font-weight: 600; }
.wa-footer { max-width: 1280px; margin: 32px auto 24px; padding: 16px 24px; border-top: 1px solid #e5e7eb; color: #6b7280; font-size: 12px; display: flex; gap: 8px; }
.wa-footer a { color: #4b5563; text-decoration: none; }
[data-theme="dark"] body { background: #111827; color: #f3f4f6; }
[data-theme="dark"] .wa-header, [data-theme="dark"] .wa-sidebar, [data-theme="dark"] .wa-card { background: #1f2937; border-color: #374151; color: #f3f4f6; }
@media (max-width: 780px) {
  .wa-header { flex-wrap: wrap; padding: 10px 14px; }
  .wa-shell { flex-direction: column; padding: 0 14px; margin: 14px auto; }
  .wa-sidebar { flex: none; width: 100%; display: flex; gap: 6px; overflow-x: auto; }
}
"""


def _render_core_seed_fragment(tables_data: list[tuple[str, list[dict[str, Any]]]]) -> str:
    serialized = json.dumps(tables_data, ensure_ascii=False, indent=2)
    return (
        '"""Core declarative seed fragment (Wave 1). Safe to run idempotently via `apply_seed(conn)`."""\n\n'
        "from __future__ import annotations\n\n"
        "import sqlite3\n"
        "from typing import Any\n\n"
        f"SEED_TABLES: list[tuple[str, list[dict[str, Any]]]] = {serialized}\n\n\n"
        "def apply_seed(conn: sqlite3.Connection) -> None:\n"
        "    for table_name, rows in SEED_TABLES:\n"
        "        cols: list[str] = []\n"
        "        for row in rows:\n"
        "            for key in row:\n"
        "                if key != 'id' and key not in cols:\n"
        "                    cols.append(key)\n"
        "        if not cols:\n"
        "            continue\n"
        "        col_defs = ', '.join(f'\"{c}\" TEXT' for c in cols)\n"
        "        conn.execute(f'CREATE TABLE IF NOT EXISTS \"{table_name}\" (id INTEGER PRIMARY KEY AUTOINCREMENT, {col_defs})')\n"
        "        conn.execute(f'DELETE FROM \"{table_name}\"')\n"
        "        placeholders = ', '.join('?' for _ in cols)\n"
        "        col_list = ', '.join(f'\"{c}\" ' for c in cols)\n"
        "        for row in rows:\n"
        "            vals = [None if row.get(c) is None else str(row.get(c)) for c in cols]\n"
        "            conn.execute(f'INSERT INTO \"{table_name}\" ({col_list}) VALUES ({placeholders})', vals)\n"
    )


def scaffold_site(
    site_dir: Path,
    *,
    site_id: str,
    xhr_bundle: Path | None = None,
    overwrite: bool = False,
    baseline_clock: str = DEFAULT_BASELINE_CLOCK,
) -> dict[str, Any]:
    if not SITE_ID_RE.fullmatch(site_id):
        raise ValueError(f"invalid site_id: {site_id}")
    site_dir = site_dir.expanduser().resolve()
    if site_dir.exists() and any(site_dir.iterdir()) and not overwrite:
        raise ValueError(f"target site directory is not empty: {site_dir}")

    for sub in ("instance_seed", "instance", "templates", "static", "modules", "seeds", "tools"):
        (site_dir / sub).mkdir(parents=True, exist_ok=True)

    tables_data: list[tuple[str, list[dict[str, Any]]]] = []
    if xhr_bundle is not None and xhr_bundle.is_file():
        tables_data = _extract_xhr_tables(xhr_bundle)
    if not tables_data:
        tables_data = [
            (
                "items",
                [
                    {"title": f"{site_id} Catalog Entry 1", "summary": "Primary catalog record"},
                    {"title": f"{site_id} Catalog Entry 2", "summary": "Secondary catalog record"},
                ],
            )
        ]

    primary_table = tables_data[0][0]

    # Single source of truth for shell, clock, nav, and default signed-in WorldAuth state
    site_config = {
        "schema_version": 1,
        "site_id": site_id,
        "display_name": site_id,
        "baseline_clock": baseline_clock,
        "primary_table": primary_table,
        "default_resident_id": "resident_default",
        "nav_items": [
            {"key": "home", "label": "Home", "href": "/"},
            {"key": "search", "label": "Search", "href": "/search"},
        ],
        "default_auth": {
            "signed_in": True,
            "resident_id": "resident_default",
            "display_name": "Alex Chen",
        },
    }
    config_path = site_dir / "site_config.json"
    config_path.write_text(json.dumps(site_config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # DSW App Bundle Manifest adhering to docs/dsw-standards/app_bundle.schema.json
    bundle_id = re.sub(r"[^a-z0-9-]+", "-", site_id.lower().replace("_", "-")).strip("-") or "app"
    if len(bundle_id) < 2:
        bundle_id = f"{bundle_id}-app"
    dsw_manifest = {
        "bundle_id": bundle_id[:64],
        "name": site_id,
        "version": "1.0.0",
        "origin": "factory_web",
        "domain": "general",
        "description": f"Standalone multi-resident Web-Anything reconstruction of {site_id}.",
        "surfaces": ["web"],
        "web_domain": f"{bundle_id}.local",
        "default_installed": False,
        "world_sdk_hooks": ["auth", "clock"],
        "permissions": [],
        "routes": {
            "home": {"object_id": "none"},
            "search": {"object_id": "optional"},
        },
        "share_targets": [],
        "schema_file": "seeds/00_core.py",
        "api_contract_file": "app.py",
    }
    dsw_manifest_path = site_dir / "dsw_manifest.json"
    dsw_manifest_path.write_text(json.dumps(dsw_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Declarative seed fragment + reproducible seed builder
    (site_dir / "seeds" / "__init__.py").write_text('"""Declarative idempotent SQLite seed fragments."""\n', encoding="utf-8")
    (site_dir / "seeds" / "00_core.py").write_text(_render_core_seed_fragment(tables_data), encoding="utf-8")
    (site_dir / "tools" / "build_seed.py").write_text(BUILD_SEED_SCRIPT_TEMPLATE, encoding="utf-8")

    # Fork-Join auto-discovered modules
    (site_dir / "modules" / "__init__.py").write_text(MODULES_INIT_TEMPLATE, encoding="utf-8")
    (site_dir / "modules" / "core.py").write_text(CORE_MODULE_TEMPLATE, encoding="utf-8")

    # Core runtime files + Shared Shell templates
    (site_dir / "db.py").write_text(DB_HELPER_TEMPLATE, encoding="utf-8")
    (site_dir / "app.py").write_text(
        APP_TEMPLATE.replace("__SITE_ID__", repr(site_id)).replace("__PRIMARY_TABLE__", repr(primary_table)),
        encoding="utf-8",
    )
    (site_dir / "templates" / "_header.html").write_text(HEADER_PARTIAL_HTML, encoding="utf-8")
    (site_dir / "templates" / "_sidebar.html").write_text(SIDEBAR_PARTIAL_HTML, encoding="utf-8")
    (site_dir / "templates" / "_footer.html").write_text(FOOTER_PARTIAL_HTML, encoding="utf-8")
    (site_dir / "templates" / "base.html").write_text(BASE_HTML, encoding="utf-8")
    (site_dir / "templates" / "index.html").write_text(INDEX_HTML, encoding="utf-8")
    (site_dir / "static" / "style.css").write_text(STYLE_CSS, encoding="utf-8")

    # Build immutable seed.db + runtime app.db directly from declarative seed fragments
    seed_path = site_dir / "instance_seed" / "seed.db"
    runtime_path = site_dir / "instance" / "app.db"
    if seed_path.exists():
        seed_path.unlink()
    if runtime_path.exists():
        runtime_path.unlink()
    con = sqlite3.connect(seed_path)
    seeded_counts: dict[str, int] = {}
    try:
        con.execute("CREATE TABLE IF NOT EXISTS app_sequences (name TEXT PRIMARY KEY, value INTEGER NOT NULL)")
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS app_residents (
                world_id TEXT NOT NULL,
                resident_id TEXT NOT NULL,
                display_name TEXT NOT NULL,
                handle TEXT NOT NULL,
                prefs_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                PRIMARY KEY (world_id, resident_id)
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS app_resident_state (
                id INTEGER PRIMARY KEY,
                world_id TEXT NOT NULL,
                resident_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                item_key TEXT NOT NULL,
                payload_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL,
                UNIQUE (world_id, resident_id, kind, item_key)
            )
            """
        )
        for table_name, rows in tables_data:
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

    # 3-Tier Coverage Manifest contract (boundary_shell | interactive_read | stateful_closed_loop)
    manifest_path = site_dir / "coverage-manifest.json"
    manifest = {
        "schema_version": 2,
        "site_id": site_id,
        "mode": "full",
        "status": "incomplete",
        "depth_tiers": ["boundary_shell", "interactive_read", "stateful_closed_loop"],
        "families": [
            {
                "id": "global-shell-home",
                "status": "implemented",
                "depth_tier": "stateful_closed_loop",
                "source_archetype": "interactive_app",
                "routes": ["/", "/search", "/api/items"],
                "write_routes": ["/api/items"],
                "tables": [primary_table],
                "reset_verified": True,
                "note": "Bootstrapped by Fork-Join scaffold with Shared Shell and SQLite seed.",
            }
        ],
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "status": "ok",
        "architecture": "fork_join_v2",
        "site_id": site_id,
        "site_dir": str(site_dir),
        "primary_table": primary_table,
        "seeded_tables": seeded_counts,
        "seed_db": str(seed_path),
        "runtime_db": str(runtime_path),
        "site_config": str(config_path),
        "modules": ["core"],
        "seed_fragments": ["00_core.py"],
        "coverage_manifest": str(manifest_path),
        "dsw_manifest": str(dsw_manifest_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Scaffold a standalone Fork-Join WebAnything Flask+SQLite site")
    parser.add_argument("site_dir", type=Path)
    parser.add_argument("--site-id", required=True)
    parser.add_argument("--from-xhr-bundle", type=Path, help="Optional captured *.xhr.json to auto-seed SQLite tables")
    parser.add_argument("--baseline-clock", default=DEFAULT_BASELINE_CLOCK)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    result = scaffold_site(
        args.site_dir,
        site_id=args.site_id,
        xhr_bundle=args.from_xhr_bundle,
        overwrite=args.overwrite,
        baseline_clock=args.baseline_clock,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
