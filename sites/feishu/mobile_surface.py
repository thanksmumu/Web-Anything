"""Feishu Mobile App Surface (/m) — Authentic 390px iOS/Android Feishu layout on shared SQLite."""

from __future__ import annotations

from flask import Blueprint, abort, render_template, request

from db import get_conn

mobile_bp = Blueprint("mobile", __name__, url_prefix="/m")


def _helpers():
    from app import WEEK_DAYS, WORKPLACE_APPS, _load_conversations, _load_messages, get_current_user, parse_bitable
    return WEEK_DAYS, WORKPLACE_APPS, _load_conversations, _load_messages, get_current_user, parse_bitable


@mobile_bp.route("/")
@mobile_bp.route("")
def mobile_messages():
    _, _, _load_conversations, _, _, _ = _helpers()
    conn = get_conn()
    try:
        convs = _load_conversations(conn)
        pinned_convs = [c for c in convs if c["is_pinned"]]
        return render_template("mobile/home.html", m_tab="messenger", conversations=convs, pinned_convs=pinned_convs)
    finally:
        conn.close()


@mobile_bp.route("/chat/<int:conv_id>")
def mobile_chat(conv_id: int):
    _, _, _load_conversations, _load_messages, _, _ = _helpers()
    conn = get_conn()
    try:
        convs = _load_conversations(conn)
        conv = next((c for c in convs if c["id"] == conv_id), None)
        if not conv:
            abort(404)
        msgs = _load_messages(conn, conv_id)
        return render_template("mobile/chat.html", m_tab="messenger", conv=conv, messages=msgs)
    finally:
        conn.close()


@mobile_bp.route("/docs")
def mobile_docs():
    tab = request.args.get("tab", "recent").strip()
    conn = get_conn()
    try:
        sql = """SELECT d.*, u.name AS owner_name,
                        (SELECT COUNT(*) FROM doc_comments c WHERE c.doc_id = d.id AND c.is_resolved = 0) AS open_comments
                 FROM docs d JOIN users u ON u.uid = d.owner_uid"""
        if tab == "starred":
            sql += " WHERE d.is_starred = 1"
        sql += " ORDER BY d.is_pinned DESC, d.updated_at DESC"
        docs = [dict(r) for r in conn.execute(sql).fetchall()]
        return render_template("mobile/docs.html", m_tab="docs", docs=docs, active_tab=tab)
    finally:
        conn.close()


@mobile_bp.route("/docs/<doc_id>")
def mobile_doc_editor(doc_id: str):
    _, _, _, _, _, parse_bitable = _helpers()
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT d.*, u.name AS owner_name FROM docs d JOIN users u ON u.uid = d.owner_uid WHERE d.id = ?",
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
        return render_template("mobile/doc_editor.html", m_tab="docs", doc=doc, bitable_rows=parse_bitable(doc), comments=comments)
    finally:
        conn.close()


@mobile_bp.route("/calendar")
def mobile_calendar():
    WEEK_DAYS, _, _, _, _, _ = _helpers()
    day_arg = (request.args.get("day") or "2026-12-08").strip()
    conn = get_conn()
    try:
        events = [
            dict(r)
            for r in conn.execute(
                """SELECT e.*, u.name AS organizer_name
                   FROM calendar_events e JOIN users u ON u.uid = e.organizer_uid
                   WHERE e.day_str = ? ORDER BY e.start_hour ASC""",
                (day_arg,),
            ).fetchall()
        ]
        all_days_counts = {
            r["day_str"]: r["cnt"]
            for r in conn.execute("SELECT day_str, COUNT(*) AS cnt FROM calendar_events GROUP BY day_str").fetchall()
        }
        return render_template("mobile/calendar.html", m_tab="calendar", active_day=day_arg, events=events, day_counts=all_days_counts)
    finally:
        conn.close()


@mobile_bp.route("/workplace")
def mobile_workplace():
    _, WORKPLACE_APPS, _, _, get_current_user, _ = _helpers()
    conn = get_conn()
    try:
        user = get_current_user(conn)
        pending_approvals = [
            dict(r)
            for r in conn.execute(
                """SELECT a.*, u1.name AS applicant_name, u1.avatar_bg, u1.avatar_text
                   FROM approvals a JOIN users u1 ON u1.uid = a.applicant_uid
                   WHERE a.status = 'pending' ORDER BY a.created_at DESC"""
            ).fetchall()
        ]
        my_tasks = [
            dict(r)
            for r in conn.execute(
                """SELECT t.*, a.name AS assignee_name
                   FROM tasks t JOIN users a ON a.uid = t.assignee_uid
                   ORDER BY (t.status = 'done') ASC, t.priority ASC, t.updated_at DESC LIMIT 8"""
            ).fetchall()
        ]
        return render_template(
            "mobile/workplace.html",
            m_tab="workplace",
            apps=WORKPLACE_APPS[:8],
            pending_approvals=pending_approvals,
            my_tasks=my_tasks,
            me=user,
        )
    finally:
        conn.close()


@mobile_bp.route("/contacts")
def mobile_contacts():
    conn = get_conn()
    try:
        members = [dict(r) for r in conn.execute("SELECT * FROM users WHERE is_bot = 0 ORDER BY uid").fetchall()]
        return render_template("mobile/contacts.html", m_tab="contacts", members=members)
    finally:
        conn.close()
