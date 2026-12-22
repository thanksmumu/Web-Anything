"""Standalone local reconstruction Flask app bootstrapped by WebAnything Fork-Join scaffold."""

from __future__ import annotations

import os
import secrets
from contextlib import closing
from pathlib import Path

from flask import Flask, g, jsonify, redirect, request, session

from db import ensure_runtime_db, get_conn, list_tables, load_site_config, reset_runtime_db
from modules import discover_and_install_modules


ROOT = Path(__file__).resolve().parent
SITE_CONFIG = load_site_config()
SITE_ID = str(SITE_CONFIG.get("site_id") or 'kaggle')
PRIMARY_TABLE = str(SITE_CONFIG.get("primary_table") or 'items')

app = Flask(
    __name__,
    template_folder=str(ROOT / "templates"),
    static_folder=str(ROOT / "static"),
)
app.secret_key = f"wa-local-{SITE_ID}-session-secret"
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


@app.before_request
def local_identity():
    if request.endpoint in ('static', 'favicon', 'health', 'reset'):
        return
    with closing(get_conn()) as conn, conn:
        private_entry = (request.path.startswith(('/work','/settings','/demo_kaggler','/code/new','/datasets/new','/models/new'))
                         or '/demo_kaggler/' in request.path or request.path.endswith('/edit')
                         or request.args.get('new') == 'true' or request.args.get('create') == 'true')
        access = conn.execute('SELECT signed_in, browser FROM wc_access LEFT JOIN wc_owner USING(handle)').fetchone()
        g.guest = not access['signed_in'] or bool(access['browser'] and access['browser'] != session.get('wc_browser'))
        if request.path == '/account/login' and not g.guest:
            return redirect('/', 303)
        if request.method == 'POST' and request.endpoint != 'home_preferences':
            if g.guest:
                return jsonify(error='Sign in required'), 401
            browser = session.setdefault('wc_browser', secrets.token_hex(24))
            conn.execute("INSERT OR IGNORE INTO wc_owner VALUES('demo_kaggler',?)", (browser,))
            if conn.execute('SELECT browser FROM wc_owner').fetchone()[0] != browser:
                return jsonify(error='Sign in required'), 401
            if request.endpoint in ('work_signout', 'wb_sign_out'):
                conn.execute('UPDATE wc_access SET signed_in=0')
                conn.execute('UPDATE wb_notebook_access SET signed_in=0')
                session.clear()
                if request.endpoint == 'wb_sign_out':
                    return jsonify(url='/code')
                return redirect('/account/login', 303)
        if g.guest:
            if request.endpoint == 'home_preferences':
                return jsonify(ok=True)
            if private_entry:
                return redirect('/account/login', 303)
            if request.endpoint == 'home':
                return redirect('/account/login', 303)


@app.context_processor
def inject_shared_shell_context():
    cfg = load_site_config()
    return {
        "site_config": cfg,
        "site_id": cfg.get("site_id", SITE_ID),
        "baseline_clock": cfg["baseline_clock"],
        "nav_items": cfg.get("nav_items") or [],
        "current_user": None if getattr(g, 'guest', False) else cfg.get('default_auth'),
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
