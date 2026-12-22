"""Standalone local reconstruction Flask app bootstrapped by WebAnything Fork-Join scaffold."""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, jsonify, request, session

from db import ensure_runtime_db, get_conn, list_tables, load_site_config, reset_runtime_db
from modules import discover_and_install_modules


ROOT = Path(__file__).resolve().parent
SITE_CONFIG = load_site_config()
SITE_ID = str(SITE_CONFIG.get("site_id") or 'zoom')
PRIMARY_TABLE = str(SITE_CONFIG.get("primary_table") or 'items')

app = Flask(
    __name__,
    template_folder=str(ROOT / "templates"),
    static_folder=str(ROOT / "static"),
)
app.secret_key = os.urandom(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
app.config['BASELINE_DATE'] = SITE_CONFIG['baseline_clock'][:10]


@app.context_processor
def inject_shared_shell_context():
    cfg = load_site_config()
    conn = get_conn()
    try:
        user = dict(conn.execute('SELECT * FROM portal_user WHERE id=1').fetchone())
        preferences = dict(conn.execute('SELECT * FROM portal_preferences'))
        user['signed_in'] = bool(session.get('workspace'))
    finally:
        conn.close()
    return {
        "site_config": cfg,
        "site_id": cfg.get("site_id", SITE_ID),
        "baseline_clock": cfg["baseline_clock"],
        "nav_items": cfg.get("nav_items") or [],
        "current_user": user,
        "prefs": preferences,
    }


@app.after_request
def apply_isolation_and_cache_hygiene(response):
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data:; font-src 'self' data:; "
        "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; "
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
    session.clear()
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
