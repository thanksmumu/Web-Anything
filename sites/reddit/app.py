"""Standalone local reconstruction Flask app bootstrapped by WebAnything Fork-Join scaffold."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from flask import Flask, jsonify, request, session, has_request_context
from contextlib import closing

from db import ensure_runtime_db, get_conn as open_database, list_tables, load_site_config, reset_runtime_db
from modules import discover_and_install_modules


ROOT = Path(__file__).resolve().parent
SITE_CONFIG = load_site_config()
SITE_ID = str(SITE_CONFIG.get("site_id") or 'reddit')
PRIMARY_TABLE = str(SITE_CONFIG.get("primary_table") or 'items')

app = Flask(
    __name__,
    template_folder=str(ROOT / "templates"),
    static_folder=str(ROOT / "static"),
)
app.secret_key = f"wa-local-{SITE_ID}-session-secret"
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
app.url_map.strict_slashes = False


def get_conn():
    conn = open_database()
    viewer = None
    if has_request_context() and not session.get('signed_out'):
        if 'r_owner' not in session:
            session['r_owner'] = secrets.token_urlsafe(24)
        viewer = session['r_owner']
    conn.create_function('viewer_id', 0, lambda: viewer)
    conn.execute('''CREATE TEMP VIEW viewer_recent AS
        SELECT post_id,max(position) AS position FROM recent_posts
        WHERE owner=viewer_id() OR (owner='' AND viewer_id() IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM viewer_preferences WHERE owner=viewer_id() AND name='history_cleared'))
        GROUP BY post_id''')
    conn.execute('''CREATE TEMP VIEW viewer_posts AS
        SELECT p.rowid AS rowid,p.id,p.community,p.author,p.title,p.body,p.url,
          p.score + (SELECT coalesce(sum(v.vote),0) FROM post_choices v WHERE v.post_id=p.id)
            - coalesce(choice.vote,0) AS score,
          p.comment_count,p.reposts,p.age,p.created,p.image,p.promoted,p.feed_rank,
          coalesce(choice.vote,0) AS vote, p.saved,coalesce(choice.hidden,0) AS hidden,
          coalesce(choice.followed,0) AS followed,coalesce(choice.reported,'') AS reported,
          coalesce(choice.awarded,0) AS awarded FROM posts p
        LEFT JOIN post_choices choice ON choice.post_id=p.id AND choice.owner=viewer_id()''')
    conn.execute('''CREATE TEMP VIEW viewer_profiles AS
        SELECT p.name,p.display,p.bio,p.metadata,p.wave,coalesce(choice.following,0) AS following,
          coalesce(choice.blocked,0) AS blocked,coalesce(choice.member,0) AS member
        FROM u_profiles p LEFT JOIN profile_choices choice ON choice.name=p.name AND choice.owner=viewer_id()''')
    conn.execute('''CREATE TEMP VIEW viewer_communities AS
        SELECT c.rowid AS rowid,c.name,c.icon,coalesce(m.joined,c.joined) AS joined
        FROM communities c LEFT JOIN explore_memberships m ON m.name=c.name AND m.owner=viewer_id()''')
    return conn


@app.context_processor
def inject_shared_shell_context():
    cfg = SITE_CONFIG
    with closing(get_conn()) as conn:
        communities = conn.execute('''SELECT * FROM viewer_communities WHERE joined OR name NOT IN
            (SELECT name FROM directory_only) OR name=? COLLATE NOCASE ORDER BY joined DESC, name COLLATE NOCASE''',
            ((request.view_args or {}).get('name',''),)).fetchall()
        unread = conn.execute('SELECT count(*) FROM notifications WHERE read = 0 AND (owner IS NULL OR owner=viewer_id())').fetchone()[0]
        preferences = dict(conn.execute('''SELECT p.name,coalesce(v.value,p.value) FROM preferences p
            LEFT JOIN viewer_preferences v ON v.name=p.name AND v.owner=viewer_id()'''))
        custom_feeds = conn.execute('SELECT * FROM custom_feeds WHERE owner=viewer_id() ORDER BY name').fetchall()
    return {
        "shell_communities": communities,
        "shell_feeds": custom_feeds,
        "shell_preferences": preferences,
        "unread_count": unread,
        "site_config": cfg,
        "site_id": cfg.get("site_id", SITE_ID),
        "baseline_clock": cfg["baseline_clock"],
        "nav_items": cfg.get("nav_items") or [],
        "current_user": session.get("user", cfg.get("default_auth")),
    }


@app.after_request
def apply_isolation_and_cache_hygiene(response):
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data:; media-src 'self' data: blob:; font-src 'self' data:; "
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
