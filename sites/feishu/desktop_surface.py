"""Feishu macOS Desktop Client Surface (/desktop) — Compact 60px icon rail, native macOS titlebar tabs,
Dark/Light mode toggle, and signature Messenger + Right Split-Pane Live Cloud Doc Editor.

Shares the exact same SQLite database (`instance/app.db`) and REST APIs with Web (/) and Mobile (/m).
"""

from __future__ import annotations

from flask import Blueprint, abort, render_template, request

from db import get_conn

desktop_bp = Blueprint("desktop", __name__, url_prefix="/desktop")


def _helpers():
    from app import WEEK_DAYS, WORKPLACE_APPS, _load_conversations, _load_messages, get_current_user, parse_bitable
    return WEEK_DAYS, WORKPLACE_APPS, _load_conversations, _load_messages, get_current_user, parse_bitable


@desktop_bp.route("/")
@desktop_bp.route("")
def desktop_messenger():
    WEEK_DAYS, WORKPLACE_APPS, _load_conversations, _load_messages, get_current_user, parse_bitable = _helpers()
    conv_id = int(request.args.get("chat", "1") or 1)
    split_doc_id = (request.args.get("split_doc") or "").strip()
    conn = get_conn()
    try:
        convs = _load_conversations(conn)
        pinned_convs = [c for c in convs if c["is_pinned"]]
        active_conv = next((c for c in convs if c["id"] == conv_id), convs[0] if convs else None)
        msgs = _load_messages(conn, active_conv["id"]) if active_conv else []
        pinned_msgs = [m for m in msgs if m.get("is_pinned") and m.get("msg_type") != "recalled"]
        split_doc = None
        split_comments = []
        if split_doc_id:
            row = conn.execute(
                "SELECT d.*, u.name AS owner_name FROM docs d JOIN users u ON u.uid = d.owner_uid WHERE d.id = ?",
                (split_doc_id,),
            ).fetchone()
            if row:
                split_doc = dict(row)
                split_comments = [
                    dict(r)
                    for r in conn.execute(
                        """SELECT c.*, u.name AS author_name, u.avatar_bg, u.avatar_text, u.avatar_url
                           FROM doc_comments c JOIN users u ON u.uid = c.author_uid
                           WHERE c.doc_id = ? ORDER BY c.is_resolved ASC, c.created_at DESC""",
                        (split_doc_id,),
                    ).fetchall()
                ]
        pinned_docs = [dict(r) for r in conn.execute("SELECT id, title, doc_type, icon FROM docs ORDER BY is_pinned DESC, updated_at DESC LIMIT 8").fetchall()]
        return render_template(
            "desktop/messenger.html",
            d_nav="messenger",
            conversations=convs,
            pinned_convs=pinned_convs,
            active_conv=active_conv,
            messages=msgs,
            pinned_msgs=pinned_msgs,
            split_doc=split_doc,
            split_bitable_rows=parse_bitable(split_doc),
            split_comments=split_comments,
            pinned_docs=pinned_docs,
        )
    finally:
        conn.close()


@desktop_bp.route("/docs")
def desktop_docs():
    _, _, _, _, get_current_user, _ = _helpers()
    tab = request.args.get("tab", "recent").strip()
    conn = get_conn()
    try:
        user = get_current_user(conn)
        sql = """SELECT d.*, u.name AS owner_name, u.avatar_bg, u.avatar_text, u.avatar_url,
                        (SELECT COUNT(*) FROM doc_comments c WHERE c.doc_id = d.id AND c.is_resolved = 0) AS open_comments
                 FROM docs d JOIN users u ON u.uid = d.owner_uid"""
        params = []
        if tab == "mine":
            sql += " WHERE d.owner_uid = ?"
            params.append(user["uid"])
        elif tab == "starred":
            sql += " WHERE d.is_starred = 1"
        sql += " ORDER BY d.is_pinned DESC, d.updated_at DESC"
        docs = [dict(r) for r in conn.execute(sql, params).fetchall()]
        return render_template("desktop/docs.html", d_nav="docs", docs=docs, active_tab=tab)
    finally:
        conn.close()


@desktop_bp.route("/docs/<doc_id>")
def desktop_doc_editor(doc_id: str):
    _, _, _, _, _, parse_bitable = _helpers()
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT d.*, u.name AS owner_name, u.avatar_bg, u.avatar_text, u.avatar_url FROM docs d JOIN users u ON u.uid = d.owner_uid WHERE d.id = ?",
            (doc_id,),
        ).fetchone()
        if not row:
            abort(404)
        doc = dict(row)
        comments = [
            dict(r)
            for r in conn.execute(
                """SELECT c.*, u.name AS author_name, u.avatar_bg, u.avatar_text, u.avatar_url
                   FROM doc_comments c JOIN users u ON u.uid = c.author_uid
                   WHERE c.doc_id = ? ORDER BY c.is_resolved ASC, c.created_at DESC""",
                (doc_id,),
            ).fetchall()
        ]
        convs = [dict(r) for r in conn.execute("SELECT id, name FROM conversations WHERE kind != 'bot' ORDER BY is_pinned DESC, id ASC").fetchall()]
        return render_template("desktop/doc_editor.html", d_nav="docs", doc=doc, bitable_rows=parse_bitable(doc), comments=comments, share_convs=convs)
    finally:
        conn.close()


@desktop_bp.route("/calendar")
def desktop_calendar():
    WEEK_DAYS, _, _, _, _, _ = _helpers()
    conn = get_conn()
    try:
        events = [
            dict(r)
            for r in conn.execute(
                "SELECT e.*, u.name AS organizer_name FROM calendar_events e JOIN users u ON u.uid = e.organizer_uid ORDER BY e.day_str ASC, e.start_hour ASC"
            ).fetchall()
        ]
        by_day = {d["day_str"]: [] for d in WEEK_DAYS}
        for ev in events:
            ev["top_px"] = max(0, int((float(ev["start_hour"]) - 8.0) * 52))
            ev["height_px"] = max(30, int((float(ev["end_hour"]) - float(ev["start_hour"])) * 52) - 4)
            by_day.setdefault(ev["day_str"], []).append(ev)
        return render_template("desktop/calendar.html", d_nav="calendar", events=events, events_by_day=by_day, hours=list(range(8, 22)))
    finally:
        conn.close()


@desktop_bp.route("/tasks")
def desktop_tasks():
    _, _, _, _, get_current_user, _ = _helpers()
    view = request.args.get("view", "kanban").strip()
    conn = get_conn()
    try:
        tasks = [
            dict(r)
            for r in conn.execute(
                """SELECT t.*, a.name AS assignee_name
                   FROM tasks t JOIN users a ON a.uid = t.assignee_uid
                   ORDER BY (t.status = 'done') ASC, t.priority ASC, t.updated_at DESC"""
            ).fetchall()
        ]
        return render_template("desktop/tasks.html", d_nav="tasks", tasks=tasks, task_view=view)
    finally:
        conn.close()


@desktop_bp.route("/approvals")
def desktop_approvals():
    tab = request.args.get("tab", "pending").strip()
    conn = get_conn()
    try:
        sql = """SELECT a.*, u1.name AS applicant_name, u1.department AS applicant_dept, u1.avatar_bg, u1.avatar_text, u1.avatar_url
                 FROM approvals a JOIN users u1 ON u1.uid = a.applicant_uid"""
        if tab == "pending":
            sql += " WHERE a.status = 'pending'"
        elif tab == "done":
            sql += " WHERE a.status != 'pending'"
        sql += " ORDER BY a.updated_at DESC, a.id DESC"
        rows = [dict(r) for r in conn.execute(sql).fetchall()]
        return render_template("desktop/approvals.html", d_nav="approvals", approvals=rows, active_tab=tab)
    finally:
        conn.close()


@desktop_bp.route("/workplace")
def desktop_workplace():
    _, WORKPLACE_APPS, _, _, _, _ = _helpers()
    return render_template("desktop/workplace.html", d_nav="workplace", apps=WORKPLACE_APPS)


@desktop_bp.route("/meetings")
def desktop_meetings():
    conn = get_conn()
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                """SELECT m.*, u.name AS host_name, u.avatar_url AS host_avatar, u.avatar_bg, u.avatar_text
                   FROM meetings m JOIN users u ON u.uid = m.host_uid
                   ORDER BY (m.status = 'live') DESC, m.id ASC"""
            ).fetchall()
        ]
        return render_template("desktop/meetings.html", d_nav="meetings", meetings=rows)
    finally:
        conn.close()


@desktop_bp.route("/mail")
def desktop_mail():
    folder = request.args.get("folder", "inbox").strip()
    mail_id = request.args.get("id", "").strip()
    conn = get_conn()
    try:
        if folder == "sent":
            mails = [dict(r) for r in conn.execute("SELECT * FROM mails WHERE folder = 'sent' ORDER BY created_at DESC").fetchall()]
        else:
            folder = "inbox"
            mails = [dict(r) for r in conn.execute("SELECT * FROM mails WHERE folder = 'inbox' ORDER BY created_at DESC").fetchall()]
        active_mail = next((m for m in mails if str(m["id"]) == mail_id), mails[0] if mails else None)
        return render_template("desktop/mail.html", d_nav="mail", folder=folder, mails=mails, active_mail=active_mail)
    finally:
        conn.close()
