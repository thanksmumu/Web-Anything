"""Feishu (飞书) Triple-Surface Collaborative Suite — Single SQLite Core × Web / macOS Desktop / Mobile App.

Built from scratch calibrated to live Feishu Universe Design captures (`156px` slate-blue web rail,
3-pane Messenger, Drive & Docs editor, Week Calendar + RSVP, Tasks List/Kanban, Approvals, Contacts, Workbench).
"""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import secrets
import time
from typing import Any

from flask import Flask, abort, jsonify, make_response, redirect, render_template, request
from markupsafe import Markup, escape

from db import (
    ALT_UID,
    DEFAULT_UID,
    ensure_runtime_db,
    get_conn,
    record_sync_event,
    reset_runtime_db,
    verify_password,
)

ROOT = Path(__file__).resolve().parent
SITE_ID = "feishu"

WEEK_DAYS = [
    {"day_str": "2026-12-06", "wd": "周日", "num": 6, "is_today": False},
    {"day_str": "2026-12-07", "wd": "周一", "num": 7, "is_today": False},
    {"day_str": "2026-12-08", "wd": "周二", "num": 8, "is_today": True},
    {"day_str": "2026-12-09", "wd": "周三", "num": 9, "is_today": False},
    {"day_str": "2026-12-10", "wd": "周四", "num": 10, "is_today": False},
    {"day_str": "2026-12-11", "wd": "周五", "num": 11, "is_today": False},
    {"day_str": "2026-12-12", "wd": "周六", "num": 12, "is_today": False},
]

WORKPLACE_APPS = [
    {"name": "多维表格", "desc": "业务台账、OKR 与数据看板", "color": "#6E56CF", "icon": "表", "href": "/base", "cat": "零/低代码", "fav": True},
    {"name": "飞书审批", "desc": "请假、采购、算力配额一站审批", "color": "#F27B1D", "icon": "批", "href": "/approvals", "cat": "综合OA", "fav": True},
    {"name": "云文档", "desc": "多人实时在线文档与协作编辑", "color": "#3370FF", "icon": "文", "href": "/docs", "cat": "办公协同", "fav": True},
    {"name": "飞书知识库", "desc": "研发架构、发布稿与团队制度沉淀", "color": "#7A5AF8", "icon": "知", "href": "/wiki", "cat": "办公协同", "fav": True},
    {"name": "飞书 OKR", "desc": "季度目标对齐与关键结果复盘", "color": "#1456F0", "icon": "O", "href": "/okr", "cat": "目标管理", "fav": True},
    {"name": "飞书任务", "desc": "列表与看板追踪团队交付进展", "color": "#4E6EF2", "icon": "任", "href": "/tasks", "cat": "项目管理", "fav": True},
    {"name": "飞书日历", "desc": "会议室预定与全员日程协同", "color": "#00A870", "icon": "历", "href": "/calendar", "cat": "办公协同", "fav": True},
    {"name": "周报助手", "desc": "自动汇总研发进展与阻塞项", "color": "#0099CC", "icon": "报", "href": "/docs/doc_weekly_1208", "cat": "项目管理", "fav": True},
    {"name": "飞书妙记", "desc": "会议纪要智能转写与待办提取", "color": "#E5487B", "icon": "纪", "href": "/docs/doc_meeting_notes", "cat": "办公协同", "fav": True},
    {"name": "通讯录", "desc": "星辰研究院组织架构与成员状态", "color": "#2B73FF", "icon": "联", "href": "/contacts", "cat": "综合人事", "fav": True},
    {"name": "视频会议", "desc": "高清音视频协作与屏幕共享", "color": "#00B42A", "icon": "会", "href": "/meetings", "cat": "办公协同", "fav": True},
    {"name": "企业邮箱", "desc": "安全高效的内外部邮件收发", "color": "#165DFF", "icon": "邮", "href": "/mail", "cat": "综合OA", "fav": True},
    {"name": "算力集群申请", "desc": "GPU 训练节点配额审批流", "color": "#D91AD9", "icon": "算", "href": "/approvals", "cat": "综合OA", "fav": False},
    {"name": "服务台", "desc": "IT 运维工单、权限申请与问答", "color": "#5B5CE6", "icon": "服", "href": "/?chat=6", "cat": "客户服务", "fav": False},
    {"name": "入职引导", "desc": "新同学环境配置与导师结对", "color": "#00A870", "icon": "新", "href": "/docs/doc_onboarding", "cat": "综合人事", "fav": False},
    {"name": "研发规范库", "desc": "接口设计规范与代码评审清单", "color": "#3370FF", "icon": "规", "href": "/docs/doc_arch_v2", "cat": "项目管理", "fav": False},
]

app = Flask(
    __name__,
    template_folder=str(ROOT / "templates"),
    static_folder=str(ROOT / "static"),
)


def fmt_hm(ts: int | None) -> str:
    if not ts:
        return "18:40"
    return datetime.fromtimestamp(int(ts)).strftime("%H:%M")


def fmt_mdhm(ts: int | None) -> str:
    if not ts:
        return "12月8日 18:40"
    dt = datetime.fromtimestamp(int(ts))
    return f"{dt.month}月{dt.day}日 {dt.strftime('%H:%M')}"


def fmt_hour(h: float | int) -> str:
    hv = float(h or 0)
    hh = int(hv)
    mm = int(round((hv - hh) * 60))
    return f"{hh:02d}:{mm:02d}"


def render_doc_md(text: str | None) -> Markup:
    """Clean lightweight Markdown renderer for Feishu Cloud Docs."""
    lines = str(text or "").splitlines()
    out: list[str] = []
    in_ul = False
    for raw in lines:
        line = raw.strip()
        if not line:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            continue
        if line.startswith("## "):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append(f"<h2>{escape(line[3:])}</h2>")
        elif line.startswith("### "):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append(f"<h3>{escape(line[4:])}</h3>")
        elif line.startswith("> "):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append(f'<div class="fs-callout">{_inline_md(line[2:])}</div>')
        elif line.startswith("- [ ] ") or line.startswith("- [x] ") or line.startswith("- [X] "):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            checked = line[3] in ("x", "X")
            out.append(f'<div class="fs-todo-line {"checked" if checked else ""}"><span class="fs-todo-box">{"✓" if checked else ""}</span><span>{_inline_md(line[6:])}</span></div>')
        elif line.startswith("- ") or line.startswith("* "):
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            body = _inline_md(line[2:])
            out.append(f"<li>{body}</li>")
        else:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append(f"<p>{_inline_md(line)}</p>")
    if in_ul:
        out.append("</ul>")
    return Markup("\n".join(out))


def _inline_md(s: str) -> str:
    import re
    esc = str(escape(s))
    esc = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    return esc


app.jinja_env.filters["fmt_hm"] = fmt_hm
app.jinja_env.filters["fmt_mdhm"] = fmt_mdhm
app.jinja_env.filters["fmt_hour"] = fmt_hour
app.jinja_env.filters["render_doc_md"] = render_doc_md


def get_current_user(conn: Any) -> dict[str, Any]:
    token = request.cookies.get("feishu_session", "").strip()
    if token:
        row = conn.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.uid = s.uid WHERE s.token = ?",
            (token,),
        ).fetchone()
        if row:
            return dict(row)
    row = conn.execute("SELECT * FROM users WHERE uid = ?", (DEFAULT_UID,)).fetchone()
    return dict(row)


def _load_conversations(conn: Any) -> list[dict[str, Any]]:
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM conversations ORDER BY is_pinned DESC, updated_at DESC, id ASC"
        ).fetchall()
    ]
    for c in rows:
        last = conn.execute(
            """SELECT m.content, m.created_at, u.name AS sender_name
               FROM messages m JOIN users u ON u.uid = m.sender_uid
               WHERE m.conversation_id = ? ORDER BY m.created_at DESC, m.id DESC LIMIT 1""",
            (c["id"],),
        ).fetchone()
        if last:
            c["last_preview"] = f"{last['sender_name']}: {last['content']}" if c["kind"] == "group" else last["content"]
            c["last_time"] = fmt_hm(last["created_at"])
        else:
            c["last_preview"] = c["description"]
            c["last_time"] = fmt_hm(c["updated_at"])
    return rows


def _load_messages(conn: Any, conv_id: int) -> list[dict[str, Any]]:
    rows = [
        dict(r)
        for r in conn.execute(
            """SELECT m.*, u.name AS sender_name, u.avatar_bg, u.avatar_text, u.avatar_url,
                      u.title AS sender_title, u.is_bot
               FROM messages m JOIN users u ON u.uid = m.sender_uid
               WHERE m.conversation_id = ? ORDER BY m.created_at ASC, m.id ASC""",
            (conv_id,),
        ).fetchall()
    ]
    by_id = {m["id"]: m for m in rows}
    threads_map: dict[int, list[dict[str, Any]]] = {}
    for m in rows:
        try:
            m["reactions"] = json.loads(m.get("reactions_json") or "{}")
        except Exception:
            m["reactions"] = {}
        try:
            m["card"] = json.loads(m.get("card_json") or "{}") if m.get("card_json") else None
        except Exception:
            m["card"] = None
        if m.get("reply_to_id") and m["reply_to_id"] in by_id:
            parent = by_id[m["reply_to_id"]]
            m["reply_preview"] = {"id": parent["id"], "sender_name": parent["sender_name"], "content": parent["content"][:64]}
            threads_map.setdefault(m["reply_to_id"], []).append({
                "id": m["id"],
                "sender_uid": m["sender_uid"],
                "sender_name": m["sender_name"],
                "avatar_bg": m["avatar_bg"],
                "avatar_text": m["avatar_text"],
                "avatar_url": m.get("avatar_url") or "",
                "content": m["content"],
                "time_str": fmt_hm(m.get("created_at")),
            })
        else:
            m["reply_preview"] = None
        # Refresh live approval status on approval cards from SQLite
        if m["card"] and m["msg_type"] == "approval_card" and m["card"].get("approval_id"):
            ar = conn.execute("SELECT status, decision_note FROM approvals WHERE id = ?", (m["card"]["approval_id"],)).fetchone()
            if ar:
                m["card"]["status"] = ar["status"]
                m["card"]["decision_note"] = ar["decision_note"]
        # Refresh live RSVP status on calendar event cards from SQLite
        if m["card"] and m["msg_type"] == "event_card" and m["card"].get("event_id"):
            er = conn.execute("SELECT rsvp_status FROM calendar_events WHERE id = ?", (m["card"]["event_id"],)).fetchone()
            if er:
                m["card"]["rsvp_status"] = er["rsvp_status"]
        m["time_str"] = fmt_hm(m.get("created_at"))
    for m in rows:
        m["thread_replies"] = threads_map.get(m["id"], [])
        m["thread_count"] = len(m["thread_replies"])
    return rows


def parse_bitable(doc: dict[str, Any] | None) -> list[dict[str, Any]] | None:
    if not doc or doc.get("doc_type") != "sheet":
        return None
    raw = str(doc.get("content") or "").strip()
    if not raw.startswith("{"):
        return None
    try:
        obj = json.loads(raw)
        if obj.get("kind") == "bitable" and isinstance(obj.get("rows"), list):
            return obj["rows"]
    except Exception:
        return None
    return None


def _global_badges(conn: Any, uid: int) -> dict[str, int]:
    unread = int(conn.execute("SELECT COALESCE(SUM(unread_count), 0) FROM conversations").fetchone()[0])
    pending_tasks = int(conn.execute("SELECT COUNT(*) FROM tasks WHERE status != 'done' AND assignee_uid = ?", (uid,)).fetchone()[0])
    pending_approvals = int(conn.execute("SELECT COUNT(*) FROM approvals WHERE status = 'pending' AND approver_uid = ?", (uid,)).fetchone()[0])
    doc_count = int(conn.execute("SELECT COUNT(*) FROM docs").fetchone()[0])
    unread_mails = int(conn.execute("SELECT COUNT(*) FROM mails WHERE folder = 'inbox' AND is_unread = 1").fetchone()[0])
    return {
        "unread_msgs": unread,
        "pending_tasks": pending_tasks,
        "pending_approvals": pending_approvals,
        "docs": doc_count,
        "unread_mails": unread_mails,
    }


def _switchable_users(conn: Any) -> list[dict[str, Any]]:
    return [
        dict(r)
        for r in conn.execute(
            "SELECT uid, username, name, title, department, avatar_bg, avatar_text, avatar_url, status, status_text FROM users WHERE is_bot = 0 ORDER BY uid"
        ).fetchall()
    ]


@app.context_processor
def inject_feishu_globals() -> dict[str, Any]:
    conn = get_conn()
    try:
        user = get_current_user(conn)
        return {
            "site_id": SITE_ID,
            "current_user": user,
            "badges": _global_badges(conn, user["uid"]),
            "all_users": _switchable_users(conn),
            "week_days": WEEK_DAYS,
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Surface 1: Feishu Web Routes (1440px Universe Design)
# ---------------------------------------------------------------------------

@app.route("/")
@app.route("/messenger")
@app.route("/next/messenger")
@app.route("/next/messenger/")
def web_messenger():
    conv_id = int(request.args.get("chat", "1") or 1)
    filt = request.args.get("filter", "all").strip()
    conn = get_conn()
    try:
        convs = _load_conversations(conn)
        if filt == "unread":
            shown_convs = [c for c in convs if c["unread_count"] > 0]
        elif filt == "pinned":
            shown_convs = [c for c in convs if c["is_pinned"]]
        elif filt == "group":
            shown_convs = [c for c in convs if c["kind"] == "group"]
        else:
            shown_convs = convs

        active_conv = next((c for c in convs if c["id"] == conv_id), convs[0] if convs else None)
        msgs = _load_messages(conn, active_conv["id"]) if active_conv else []
        pinned_msgs = [m for m in msgs if m.get("is_pinned") and m.get("msg_type") != "recalled"]
        conv_members = [
            dict(r)
            for r in conn.execute(
                """SELECT u.* FROM conversation_members cm JOIN users u ON u.uid = cm.uid
                   WHERE cm.conversation_id = ? ORDER BY u.is_bot ASC, u.uid ASC""",
                (active_conv["id"] if active_conv else 1,),
            ).fetchall()
        ]
        docs = [dict(r) for r in conn.execute("SELECT id, title, doc_type, icon FROM docs ORDER BY updated_at DESC LIMIT 8").fetchall()]
        pinned_convs = [c for c in convs if c["is_pinned"]]
        return render_template(
            "web/messenger.html",
            nav_active="messenger",
            conversations=shown_convs,
            pinned_convs=pinned_convs,
            active_conv=active_conv,
            messages=msgs,
            pinned_msgs=pinned_msgs,
            conv_members=conv_members,
            active_filter=filt,
            quick_docs=docs,
        )
    finally:
        conn.close()


@app.route("/docs")
@app.route("/drive/home")
@app.route("/drive/home/")
def web_docs():
    tab = request.args.get("tab", "recent").strip()
    folder = request.args.get("folder", "").strip()
    conn = get_conn()
    try:
        user = get_current_user(conn)
        sql = """SELECT d.*, u.name AS owner_name, u.avatar_bg, u.avatar_text, u.avatar_url,
                        (SELECT COUNT(*) FROM doc_comments c WHERE c.doc_id = d.id AND c.is_resolved = 0) AS open_comments
                 FROM docs d JOIN users u ON u.uid = d.owner_uid"""
        conds, params = [], []
        if tab == "mine":
            conds.append("d.owner_uid = ?")
            params.append(user["uid"])
        elif tab == "starred":
            conds.append("d.is_starred = 1")
        elif tab == "shared":
            conds.append("d.is_shared = 1")
        if folder:
            conds.append("d.folder = ?")
            params.append(folder)
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += " ORDER BY d.is_pinned DESC, d.updated_at DESC"
        docs = [dict(r) for r in conn.execute(sql, params).fetchall()]
        pinned_docs = [dict(r) for r in conn.execute("SELECT id, title, icon FROM docs WHERE is_pinned = 1 ORDER BY updated_at DESC").fetchall()]
        all_docs_tree = [dict(r) for r in conn.execute("SELECT id, title, icon, folder FROM docs ORDER BY updated_at DESC LIMIT 12").fetchall()]
        return render_template(
            "web/docs.html",
            nav_active="docs",
            docs=docs,
            pinned_docs=pinned_docs,
            all_docs_tree=all_docs_tree,
            active_tab=tab,
            active_folder=folder,
        )
    finally:
        conn.close()


@app.route("/docs/<doc_id>")
def web_doc_editor(doc_id: str):
    conn = get_conn()
    try:
        row = conn.execute(
            """SELECT d.*, u.name AS owner_name, u.avatar_bg, u.avatar_text, u.avatar_url
               FROM docs d JOIN users u ON u.uid = d.owner_uid WHERE d.id = ?""",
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
        all_docs = [dict(r) for r in conn.execute("SELECT id, title, doc_type, icon FROM docs ORDER BY updated_at DESC LIMIT 12").fetchall()]
        convs = [dict(r) for r in conn.execute("SELECT id, name FROM conversations WHERE kind != 'bot' ORDER BY is_pinned DESC, id ASC").fetchall()]
        return render_template(
            "web/doc_editor.html",
            nav_active="docs",
            doc=doc,
            bitable_rows=parse_bitable(doc),
            comments=comments,
            all_docs=all_docs,
            share_convs=convs,
        )
    finally:
        conn.close()


@app.route("/calendar")
@app.route("/calendar/week")
def web_calendar():
    view = request.args.get("view", "week").strip()
    if view not in ("day", "week", "month"):
        view = "week"
    conn = get_conn()
    try:
        events = [
            dict(r)
            for r in conn.execute(
                """SELECT e.*, u.name AS organizer_name
                   FROM calendar_events e JOIN users u ON u.uid = e.organizer_uid
                   ORDER BY e.day_str ASC, e.start_hour ASC"""
            ).fetchall()
        ]
        by_day: dict[str, list[dict[str, Any]]] = {d["day_str"]: [] for d in WEEK_DAYS}
        for ev in events:
            ev["top_px"] = max(0, int((float(ev["start_hour"]) - 8.0) * 56))
            ev["height_px"] = max(32, int((float(ev["end_hour"]) - float(ev["start_hour"])) * 56) - 4)
            by_day.setdefault(ev["day_str"], []).append(ev)
        return render_template(
            "web/calendar.html",
            nav_active="calendar",
            cal_view=view,
            events=events,
            events_by_day=by_day,
            hours=list(range(8, 22)),
        )
    finally:
        conn.close()


@app.route("/tasks")
@app.route("/next/task/my-tasks")
def web_tasks():
    view = request.args.get("view", "list").strip()
    scope = request.args.get("scope", "mine").strip()
    if view not in ("list", "kanban"):
        view = "list"
    conn = get_conn()
    try:
        user = get_current_user(conn)
        sql = """SELECT t.*, a.name AS assignee_name, a.avatar_bg AS assignee_bg, a.avatar_text AS assignee_avatar, a.avatar_url AS assignee_avatar_url,
                        c.name AS creator_name
                 FROM tasks t
                 JOIN users a ON a.uid = t.assignee_uid
                 JOIN users c ON c.uid = t.creator_uid"""
        params: list[Any] = []
        if scope == "mine":
            sql += " WHERE t.assignee_uid = ? AND t.status != 'done'"
            params.append(user["uid"])
        elif scope == "done":
            sql += " WHERE t.status = 'done'"
        elif scope == "created":
            sql += " WHERE t.creator_uid = ?"
            params.append(user["uid"])
        sql += " ORDER BY (t.status = 'done') ASC, t.priority ASC, t.updated_at DESC"
        tasks = [dict(r) for r in conn.execute(sql, params).fetchall()]
        counts = {
            "mine": int(conn.execute("SELECT COUNT(*) FROM tasks WHERE assignee_uid = ? AND status != 'done'", (user["uid"],)).fetchone()[0]),
            "all": int(conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]),
            "done": int(conn.execute("SELECT COUNT(*) FROM tasks WHERE status = 'done'").fetchone()[0]),
        }
        return render_template(
            "web/tasks.html",
            nav_active="tasks",
            task_view=view,
            task_scope=scope,
            tasks=tasks,
            task_counts=counts,
        )
    finally:
        conn.close()


@app.route("/approvals")
def web_approvals():
    tab = request.args.get("tab", "pending").strip()
    conn = get_conn()
    try:
        user = get_current_user(conn)
        sql = """SELECT a.*, u1.name AS applicant_name, u1.department AS applicant_dept, u1.avatar_bg, u1.avatar_text, u1.avatar_url,
                        u2.name AS approver_name
                 FROM approvals a
                 JOIN users u1 ON u1.uid = a.applicant_uid
                 JOIN users u2 ON u2.uid = a.approver_uid"""
        params: list[Any] = []
        if tab == "pending":
            sql += " WHERE a.status = 'pending'"
        elif tab == "mine":
            sql += " WHERE a.applicant_uid = ?"
            params.append(user["uid"])
        elif tab == "done":
            sql += " WHERE a.status != 'pending'"
        sql += " ORDER BY a.updated_at DESC, a.id DESC"
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        return render_template("web/approvals.html", nav_active="approvals", active_tab=tab, approvals=rows)
    finally:
        conn.close()


@app.route("/contacts")
@app.route("/next/contacts")
@app.route("/next/contacts/")
def web_contacts():
    dept = request.args.get("dept", "").strip()
    conn = get_conn()
    try:
        depts = [r[0] for r in conn.execute("SELECT DISTINCT department FROM users WHERE is_bot = 0 ORDER BY department").fetchall()]
        if dept:
            members = [dict(r) for r in conn.execute("SELECT * FROM users WHERE is_bot = 0 AND department = ? ORDER BY uid", (dept,)).fetchall()]
        else:
            members = [dict(r) for r in conn.execute("SELECT * FROM users WHERE is_bot = 0 ORDER BY uid").fetchall()]
        groups = [dict(r) for r in conn.execute("SELECT * FROM conversations WHERE kind = 'group' ORDER BY id").fetchall()]
        return render_template("web/contacts.html", nav_active="contacts", departments=depts, active_dept=dept, members=members, groups=groups)
    finally:
        conn.close()


@app.route("/workplace")
@app.route("/next/workplace")
@app.route("/next/workplace/")
def web_workplace():
    cat = request.args.get("cat", "全部").strip()
    fav_apps = [a for a in WORKPLACE_APPS if a.get("fav")]
    apps = WORKPLACE_APPS if cat == "全部" else [a for a in WORKPLACE_APPS if a["cat"] == cat]
    cats = ["全部", "客户服务", "办公协同", "项目管理", "综合OA", "零/低代码", "综合人事", "目标管理"]
    return render_template(
        "web/workplace.html",
        nav_active="workplace",
        favorite_apps=fav_apps,
        apps=apps,
        all_apps=WORKPLACE_APPS,
        categories=cats,
        active_cat=cat,
    )


@app.route("/base")
def web_base():
    return redirect("/docs/doc_okrs_q4")


@app.route("/wiki")
def web_wiki():
    conn = get_conn()
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                """SELECT d.*, u.name AS owner_name
                   FROM docs d JOIN users u ON u.uid = d.owner_uid
                   ORDER BY d.is_pinned DESC, d.updated_at DESC"""
            ).fetchall()
        ]
        return render_template("web/wiki.html", nav_active="docs", wiki_docs=rows)
    finally:
        conn.close()


@app.route("/okr")
def web_okr():
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM docs WHERE id = 'doc_okrs_q4'").fetchone()
        rows = parse_bitable(dict(row)) if row else []
        objectives: dict[str, list[dict[str, Any]]] = {}
        for r in rows or []:
            objectives.setdefault(r.get("objective", "核心目标"), []).append(r)
        total_krs = len(rows or [])
        avg_progress = int(round(sum(int(r.get("progress") or 0) for r in (rows or [])) / max(1, total_krs)))
        risk_count = sum(1 for r in (rows or []) if r.get("status") == "风险中")
        return render_template(
            "web/okr.html",
            nav_active="workplace",
            objectives=objectives,
            total_krs=total_krs,
            avg_progress=avg_progress,
            risk_count=risk_count,
        )
    finally:
        conn.close()


@app.route("/meetings")
def web_meetings():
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
        return render_template("web/meetings.html", nav_active="meetings", meetings=rows)
    finally:
        conn.close()


@app.route("/mail")
def web_mail():
    folder = request.args.get("folder", "inbox").strip()
    mail_id = request.args.get("id", "").strip()
    conn = get_conn()
    try:
        if folder == "starred":
            mails = [dict(r) for r in conn.execute("SELECT * FROM mails WHERE is_starred = 1 ORDER BY created_at DESC").fetchall()]
        elif folder == "sent":
            mails = [dict(r) for r in conn.execute("SELECT * FROM mails WHERE folder = 'sent' ORDER BY created_at DESC").fetchall()]
        else:
            folder = "inbox"
            mails = [dict(r) for r in conn.execute("SELECT * FROM mails WHERE folder = 'inbox' ORDER BY created_at DESC").fetchall()]
        active_mail = next((m for m in mails if str(m["id"]) == mail_id), mails[0] if mails else None)
        return render_template("web/mail.html", nav_active="mail", folder=folder, mails=mails, active_mail=active_mail)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Unified Cross-Surface REST APIs (Shared by Web / Desktop / Mobile)
# ---------------------------------------------------------------------------

def _req_surface(data: dict[str, Any]) -> str:
    return str(data.get("surface") or request.headers.get("X-Feishu-Surface") or "web").strip().lower()


@app.route("/api/auth/switch", methods=["POST"])
def api_auth_switch():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username") or "").strip()
    uid_arg = data.get("uid")
    conn = get_conn()
    try:
        if uid_arg:
            row = conn.execute("SELECT * FROM users WHERE uid = ? AND is_bot = 0", (int(uid_arg),)).fetchone()
        else:
            row = conn.execute("SELECT * FROM users WHERE username = ? AND is_bot = 0", (username,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "账号不存在"}), 404
        token = secrets.token_urlsafe(24)
        conn.execute("INSERT INTO sessions(token, uid, created_at) VALUES (?, ?, ?)", (token, int(row["uid"]), int(time.time())))
        record_sync_event(conn, _req_surface(data), "auth", "switch", f"切换账号为 {row['name']}", uid=int(row["uid"]))
        conn.commit()
        resp = make_response(jsonify({"ok": True, "user": {"uid": row["uid"], "name": row["name"], "title": row["title"]}}))
        resp.set_cookie("feishu_session", token, httponly=True, samesite="Lax", path="/")
        return resp
    finally:
        conn.close()


@app.route("/api/user/status", methods=["POST"])
def api_user_status():
    data = request.get_json(silent=True) or {}
    status = str(data.get("status") or "online").strip()
    status_text = str(data.get("status_text") or {"online": "在线", "busy": "会议中", "focus": "专注中", "dnd": "勿扰"}.get(status, "在线"))
    conn = get_conn()
    try:
        user = get_current_user(conn)
        conn.execute("UPDATE users SET status = ?, status_text = ? WHERE uid = ?", (status, status_text, user["uid"]))
        record_sync_event(conn, _req_surface(data), "user", "status", f"{user['name']} 状态变更为「{status_text}」", uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "status": status, "status_text": status_text})
    finally:
        conn.close()


@app.route("/api/conversations/<int:conv_id>/messages", methods=["GET", "POST"])
def api_send_message(conv_id: int):
    if request.method == "GET":
        conn = get_conn()
        try:
            user = get_current_user(conn)
            msgs = _load_messages(conn, conv_id)
            return jsonify({"ok": True, "current_uid": user["uid"], "messages": msgs})
        finally:
            conn.close()
    data = request.get_json(silent=True) or {}
    content = str(data.get("content") or "").strip()[:1000]
    msg_type = str(data.get("msg_type") or "text").strip()
    reply_to_id = data.get("reply_to_id")
    reply_to_id = int(reply_to_id) if (reply_to_id is not None and str(reply_to_id).isdigit()) else None
    card_obj = data.get("card")
    surface = _req_surface(data)
    if not content:
        return jsonify({"ok": False, "error": "消息不能为空"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        conv = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
        if not conv:
            return jsonify({"ok": False, "error": "会话不存在"}), 404
        now = int(time.time())
        card_json = json.dumps(card_obj, ensure_ascii=False) if card_obj else ""
        cur = conn.execute(
            """INSERT INTO messages(conversation_id, sender_uid, msg_type, content, card_json, reactions_json, is_pinned, reply_to_id, surface, created_at)
               VALUES (?, ?, ?, ?, ?, '{}', 0, ?, ?, ?)""",
            (conv_id, user["uid"], msg_type, content, card_json, reply_to_id, surface, now),
        )
        reply_preview = None
        if reply_to_id:
            pr = conn.execute(
                "SELECT m.id, m.content, u.name AS sender_name FROM messages m JOIN users u ON u.uid = m.sender_uid WHERE m.id = ?",
                (reply_to_id,),
            ).fetchone()
            if pr:
                reply_preview = {"id": pr["id"], "sender_name": pr["sender_name"], "content": pr["content"][:64]}
        conn.execute("UPDATE conversations SET updated_at = ?, unread_count = 0 WHERE id = ?", (now, conv_id))
        record_sync_event(conn, surface, "messenger", "send_msg", f"在「{conv['name']}」发消息：{content[:18]}", entity_id=str(conv_id), uid=user["uid"])
        conn.commit()
        return jsonify({
            "ok": True,
            "message": {
                "id": cur.lastrowid,
                "conversation_id": conv_id,
                "sender_uid": user["uid"],
                "sender_name": user["name"],
                "avatar_bg": user["avatar_bg"],
                "avatar_text": user["avatar_text"],
                "avatar_url": user.get("avatar_url") or "",
                "msg_type": msg_type,
                "content": content,
                "card": card_obj,
                "reactions": {},
                "is_pinned": 0,
                "reply_to_id": reply_to_id,
                "reply_preview": reply_preview,
                "surface": surface,
                "time_str": fmt_hm(now),
            },
        })
    finally:
        conn.close()


@app.route("/api/messages/<int:msg_id>/pin", methods=["POST"])
def api_pin_message(msg_id: int):
    data = request.get_json(silent=True) or {}
    surface = _req_surface(data)
    conn = get_conn()
    try:
        user = get_current_user(conn)
        row = conn.execute("SELECT is_pinned, conversation_id, content FROM messages WHERE id = ?", (msg_id,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "消息不存在"}), 404
        nxt = 0 if row["is_pinned"] else 1
        conn.execute("UPDATE messages SET is_pinned = ? WHERE id = ?", (nxt, msg_id))
        record_sync_event(conn, surface, "messenger", "pin_msg", f"{'置顶' if nxt else '取消置顶'}消息：{row['content'][:14]}", entity_id=str(row["conversation_id"]), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "msg_id": msg_id, "is_pinned": bool(nxt)})
    finally:
        conn.close()


@app.route("/api/messages/<int:msg_id>/recall", methods=["POST"])
def api_recall_message(msg_id: int):
    data = request.get_json(silent=True) or {}
    surface = _req_surface(data)
    conn = get_conn()
    try:
        user = get_current_user(conn)
        row = conn.execute("SELECT sender_uid, conversation_id FROM messages WHERE id = ?", (msg_id,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "消息不存在"}), 404
        conn.execute(
            "UPDATE messages SET msg_type = 'recalled', content = ?, card_json = '' WHERE id = ?",
            (f"{user['name']} 撤回了一条消息", msg_id),
        )
        record_sync_event(conn, surface, "messenger", "recall_msg", f"{user['name']} 撤回了一条消息", entity_id=str(row["conversation_id"]), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "msg_id": msg_id, "content": f"{user['name']} 撤回了一条消息"})
    finally:
        conn.close()


@app.route("/api/docs/<doc_id>/json")
def api_get_doc_json(doc_id: str):
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT d.*, u.name AS owner_name FROM docs d JOIN users u ON u.uid = d.owner_uid WHERE d.id = ?",
            (doc_id,),
        ).fetchone()
        if not row:
            return jsonify({"ok": False}), 404
        doc = dict(row)
        doc["rendered_html"] = str(render_doc_md(doc["content"]))
        doc["bitable_rows"] = parse_bitable(doc)
        doc["updated_str"] = fmt_mdhm(doc["updated_at"])
        comments = [
            {**dict(r), "created_str": fmt_mdhm(r["created_at"])}
            for r in conn.execute(
                """SELECT c.*, u.name AS author_name, u.avatar_bg, u.avatar_text, u.avatar_url
                   FROM doc_comments c JOIN users u ON u.uid = c.author_uid
                   WHERE c.doc_id = ? ORDER BY c.is_resolved ASC, c.created_at DESC""",
                (doc_id,),
            ).fetchall()
        ]
        return jsonify({"ok": True, "doc": doc, "comments": comments})
    finally:
        conn.close()


@app.route("/api/conversations/<int:conv_id>/read", methods=["POST"])
def api_mark_read(conv_id: int):
    conn = get_conn()
    try:
        conn.execute("UPDATE conversations SET unread_count = 0 WHERE id = ?", (conv_id,))
        conn.commit()
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.route("/api/conversations", methods=["POST"])
def api_create_conversation():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name") or "").strip()[:40]
    kind = str(data.get("kind") or "group").strip()
    target_uid = data.get("target_uid")
    surface = _req_surface(data)
    conn = get_conn()
    try:
        user = get_current_user(conn)
        now = int(time.time())
        if kind == "dm" and target_uid:
            tu = conn.execute("SELECT * FROM users WHERE uid = ?", (int(target_uid),)).fetchone()
            if not tu:
                return jsonify({"ok": False, "error": "联系人不存在"}), 404
            existing = conn.execute("SELECT id FROM conversations WHERE kind = 'dm' AND name = ?", (tu["name"],)).fetchone()
            if existing:
                return jsonify({"ok": True, "conversation_id": existing["id"]})
            cur = conn.execute(
                """INSERT INTO conversations(kind, name, description, tag, avatar_bg, avatar_text, member_count, unread_count, updated_at)
                   VALUES ('dm', ?, ?, '', ?, ?, 2, 0, ?)""",
                (tu["name"], f"{tu['title']} · {tu['department']}", tu["avatar_bg"], tu["avatar_text"], now),
            )
            cid = cur.lastrowid
        else:
            if not name:
                return jsonify({"ok": False, "error": "请输入群聊名称"}), 400
            cur = conn.execute(
                """INSERT INTO conversations(kind, name, description, tag, avatar_bg, avatar_text, is_pinned, member_count, unread_count, updated_at)
                   VALUES ('group', ?, '新建协同群聊', '项目', '#3370FF', ?, 0, 4, 0, ?)""",
                (name, name[:1], now),
            )
            cid = cur.lastrowid
            conn.execute(
                """INSERT INTO messages(conversation_id, sender_uid, msg_type, content, surface, created_at)
                   VALUES (?, ?, 'text', ?, ?, ?)""",
                (cid, user["uid"], f"{user['name']} 创建了群聊「{name}」", surface, now),
            )
        record_sync_event(conn, surface, "messenger", "create_chat", f"新建会话「{name or '私聊'}」", entity_id=str(cid), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "conversation_id": cid})
    finally:
        conn.close()


@app.route("/api/messages/<int:msg_id>/react", methods=["POST"])
def api_react_message(msg_id: int):
    data = request.get_json(silent=True) or {}
    emoji = str(data.get("emoji") or "👍").strip()[:4]
    surface = _req_surface(data)
    conn = get_conn()
    try:
        user = get_current_user(conn)
        row = conn.execute("SELECT reactions_json, conversation_id FROM messages WHERE id = ?", (msg_id,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "消息不存在"}), 404
        reac = json.loads(row["reactions_json"] or "{}")
        reac[emoji] = int(reac.get(emoji, 0)) + 1
        conn.execute("UPDATE messages SET reactions_json = ? WHERE id = ?", (json.dumps(reac, ensure_ascii=False), msg_id))
        record_sync_event(conn, surface, "messenger", "react", f"回应表情 {emoji}", entity_id=str(row["conversation_id"]), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "reactions": reac})
    finally:
        conn.close()


@app.route("/api/docs", methods=["POST"])
def api_create_doc():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title") or "未命名云文档").strip()[:80]
    doc_type = str(data.get("doc_type") or "doc").strip()
    folder = str(data.get("folder") or "我的文档库").strip()
    content = str(data.get("content") or "").strip()
    if doc_type == "sheet" and not content.startswith("{"):
        content = json.dumps({
            "kind": "bitable",
            "rows": [
                {"id": f"r-{secrets.token_hex(2)}", "objective": "默认分组", "kr": "第一条记录（点击即可在线编辑）", "owner": "林知夏", "status": "进行中", "priority": "P1", "progress": 30, "due": "2026-12-15"}
            ],
        }, ensure_ascii=False)
    elif not content:
        content = "## 概述\n\n在此输入正文内容，敲击 `/` 可呼出块命令菜单，保存后三端零刷新实时同步。"
    icon = doc_type
    surface = _req_surface(data)
    conn = get_conn()
    try:
        user = get_current_user(conn)
        now = int(time.time())
        doc_id = f"doc_{secrets.token_hex(4)}"
        conn.execute(
            """INSERT INTO docs(id, title, doc_type, icon, folder, owner_uid, content, is_pinned, is_starred, is_shared, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, 1, ?, ?)""",
            (doc_id, title, doc_type, icon, folder, user["uid"], content, now, now),
        )
        record_sync_event(conn, surface, "docs", "create_doc", f"新建云文档《{title[:16]}》", entity_id=doc_id, uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "doc_id": doc_id, "title": title})
    finally:
        conn.close()


@app.route("/api/docs/<doc_id>", methods=["POST"])
def api_update_doc(doc_id: str):
    data = request.get_json(silent=True) or {}
    surface = _req_surface(data)
    conn = get_conn()
    try:
        user = get_current_user(conn)
        row = conn.execute("SELECT * FROM docs WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "文档不存在"}), 404
        title = str(data.get("title") if data.get("title") is not None else row["title"]).strip()[:100] or row["title"]
        content = str(data.get("content") if data.get("content") is not None else row["content"])
        is_starred = int(data["is_starred"]) if "is_starred" in data else int(row["is_starred"])
        is_pinned = int(data["is_pinned"]) if "is_pinned" in data else int(row["is_pinned"])
        now = int(time.time())
        conn.execute(
            "UPDATE docs SET title = ?, content = ?, is_starred = ?, is_pinned = ?, updated_at = ? WHERE id = ?",
            (title, content, is_starred, is_pinned, now, doc_id),
        )
        record_sync_event(conn, surface, "docs", "edit_doc", f"编辑云文档《{title[:16]}》", entity_id=doc_id, uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "doc_id": doc_id, "title": title, "is_starred": bool(is_starred), "is_pinned": bool(is_pinned), "updated_str": fmt_mdhm(now)})
    finally:
        conn.close()


@app.route("/api/docs/<doc_id>/comments", methods=["POST"])
def api_add_doc_comment(doc_id: str):
    data = request.get_json(silent=True) or {}
    content = str(data.get("content") or "").strip()[:400]
    quote = str(data.get("quote") or "").strip()[:120]
    surface = _req_surface(data)
    if not content:
        return jsonify({"ok": False, "error": "评论不能为空"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        doc = conn.execute("SELECT title FROM docs WHERE id = ?", (doc_id,)).fetchone()
        if not doc:
            return jsonify({"ok": False, "error": "文档不存在"}), 404
        now = int(time.time())
        cur = conn.execute(
            "INSERT INTO doc_comments(doc_id, author_uid, quote, content, is_resolved, created_at) VALUES (?, ?, ?, ?, 0, ?)",
            (doc_id, user["uid"], quote, content, now),
        )
        record_sync_event(conn, surface, "docs", "doc_comment", f"评论《{doc['title'][:12]}》：{content[:14]}", entity_id=doc_id, uid=user["uid"])
        conn.commit()
        return jsonify({
            "ok": True,
            "comment": {
                "id": cur.lastrowid,
                "author_name": user["name"],
                "avatar_bg": user["avatar_bg"],
                "avatar_text": user["avatar_text"],
                "quote": quote,
                "content": content,
                "created_str": fmt_mdhm(now),
            },
        })
    finally:
        conn.close()


@app.route("/api/doc-comments/<int:cid>/resolve", methods=["POST"])
def api_resolve_doc_comment(cid: int):
    data = request.get_json(silent=True) or {}
    conn = get_conn()
    try:
        user = get_current_user(conn)
        row = conn.execute("SELECT is_resolved, doc_id FROM doc_comments WHERE id = ?", (cid,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "评论不存在"}), 404
        nxt = 0 if row["is_resolved"] else 1
        conn.execute("UPDATE doc_comments SET is_resolved = ? WHERE id = ?", (nxt, cid))
        record_sync_event(conn, _req_surface(data), "docs", "resolve_comment", "解决文档批注" if nxt else "重开文档批注", entity_id=row["doc_id"], uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "is_resolved": bool(nxt)})
    finally:
        conn.close()


@app.route("/api/docs/<doc_id>/share", methods=["POST"])
def api_share_doc_to_chat(doc_id: str):
    data = request.get_json(silent=True) or {}
    conv_id = int(data.get("conversation_id") or 1)
    surface = _req_surface(data)
    conn = get_conn()
    try:
        user = get_current_user(conn)
        doc = conn.execute(
            "SELECT d.*, u.name AS owner_name FROM docs d JOIN users u ON u.uid = d.owner_uid WHERE d.id = ?",
            (doc_id,),
        ).fetchone()
        if not doc:
            return jsonify({"ok": False, "error": "文档不存在"}), 404
        now = int(time.time())
        card = {
            "doc_id": doc["id"],
            "title": doc["title"],
            "summary": (doc["content"] or "").replace("#", "").strip()[:76] + "...",
            "owner": doc["owner_name"],
            "tag": "云文档",
        }
        conn.execute(
            """INSERT INTO messages(conversation_id, sender_uid, msg_type, content, card_json, surface, created_at)
               VALUES (?, ?, 'doc_card', ?, ?, ?, ?)""",
            (conv_id, user["uid"], f"分享了云文档《{doc['title']}》", json.dumps(card, ensure_ascii=False), surface, now),
        )
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))
        record_sync_event(conn, surface, "docs", "share_doc", f"分享文档《{doc['title'][:14]}》到群聊", entity_id=doc_id, uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "conversation_id": conv_id})
    finally:
        conn.close()


@app.route("/api/calendar/events", methods=["POST"])
def api_create_event():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title") or "").strip()[:80]
    day_str = str(data.get("day_str") or "2026-12-08").strip()
    start_hour = float(data.get("start_hour") or 14.0)
    end_hour = max(start_hour + 0.5, float(data.get("end_hour") or (start_hour + 1.0)))
    location = str(data.get("location") or "飞书视频会议").strip()[:60]
    color = str(data.get("color") or "#3370FF").strip()
    description = str(data.get("description") or "").strip()[:300]
    surface = _req_surface(data)
    if not title:
        return jsonify({"ok": False, "error": "请输入日程主题"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        now = int(time.time())
        cur = conn.execute(
            """INSERT INTO calendar_events(title, day_str, start_hour, end_hour, location, calendar_name, color, organizer_uid, description, rsvp_status, attendees_json, created_at)
               VALUES (?, ?, ?, ?, ?, '研发主日历', ?, ?, ?, 'accepted', '[1001,1002]', ?)""",
            (title, day_str, start_hour, end_hour, location, color, user["uid"], description, now),
        )
        record_sync_event(conn, surface, "calendar", "create_event", f"新建日程「{title[:16]}」({day_str})", entity_id=str(cur.lastrowid), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "event_id": cur.lastrowid})
    finally:
        conn.close()


@app.route("/api/calendar/events/<int:ev_id>/rsvp", methods=["POST"])
def api_event_rsvp(ev_id: int):
    data = request.get_json(silent=True) or {}
    rsvp = str(data.get("rsvp_status") or "accepted").strip()
    if rsvp not in ("accepted", "tentative", "declined"):
        return jsonify({"ok": False, "error": "无效状态"}), 400
    surface = _req_surface(data)
    conn = get_conn()
    try:
        user = get_current_user(conn)
        ev = conn.execute("SELECT title FROM calendar_events WHERE id = ?", (ev_id,)).fetchone()
        if not ev:
            return jsonify({"ok": False, "error": "日程不存在"}), 404
        conn.execute("UPDATE calendar_events SET rsvp_status = ? WHERE id = ?", (rsvp, ev_id))
        cn = {"accepted": "接受", "tentative": "待定", "declined": "谢绝"}[rsvp]
        record_sync_event(conn, surface, "calendar", "rsvp", f"{cn}日程「{ev['title'][:14]}」", entity_id=str(ev_id), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "rsvp_status": rsvp})
    finally:
        conn.close()


@app.route("/api/tasks/<int:tid>", methods=["POST"])
def api_update_task(tid: int):
    data = request.get_json(silent=True) or {}
    surface = _req_surface(data)
    conn = get_conn()
    try:
        user = get_current_user(conn)
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (tid,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "任务不存在"}), 404
        title = str(data.get("title") or row["title"]).strip()[:120]
        priority = str(data.get("priority") or row["priority"]).strip()
        status = str(data.get("status") or row["status"]).strip()
        due_date = str(data.get("due_date") or row["due_date"]).strip()
        description = str(data.get("description") if data.get("description") is not None else row["description"]).strip()[:400]
        now = int(time.time())
        conn.execute(
            "UPDATE tasks SET title = ?, priority = ?, status = ?, due_date = ?, description = ?, updated_at = ? WHERE id = ?",
            (title, priority, status, due_date, description, now, tid),
        )
        record_sync_event(conn, surface, "tasks", "edit_task", f"更新任务「{title[:16]}」", entity_id=str(tid), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "task_id": tid})
    finally:
        conn.close()


@app.route("/api/meetings", methods=["POST"])
def api_create_meeting():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title") or "快速视频会议").strip()[:80]
    surface = _req_surface(data)
    conn = get_conn()
    try:
        user = get_current_user(conn)
        now = int(time.time())
        code = f"{secrets.randbelow(900)+100}-{secrets.randbelow(900)+100}-{secrets.randbelow(900)+100}"
        cur = conn.execute(
            """INSERT INTO meetings(code, title, host_uid, status, start_label, duration_min, participants_json, created_at)
               VALUES (?, ?, ?, 'live', '正在进行中', 45, ?, ?)""",
            (code, title, user["uid"], json.dumps([user["uid"], 1002]), now),
        )
        record_sync_event(conn, surface, "meetings", "create_meeting", f"发起视频会议「{title[:14]}」", entity_id=str(cur.lastrowid), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "meeting_id": cur.lastrowid, "code": code})
    finally:
        conn.close()


@app.route("/api/mail/send", methods=["POST"])
def api_send_mail():
    data = request.get_json(silent=True) or {}
    recipient = str(data.get("recipient") or "all@starlab.ai").strip()[:100]
    subject = str(data.get("subject") or "").strip()[:120]
    body = str(data.get("body") or "").strip()[:2000]
    surface = _req_surface(data)
    if not subject:
        return jsonify({"ok": False, "error": "请输入邮件主题"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        now = int(time.time())
        cur = conn.execute(
            """INSERT INTO mails(folder, sender_name, sender_email, recipient_email, subject, preview, body, is_unread, is_starred, created_at)
               VALUES ('sent', ?, ?, ?, ?, ?, ?, 0, 0, ?)""",
            (user["name"], user["email"], recipient, subject, body[:60], body, now),
        )
        record_sync_event(conn, surface, "mail", "send_mail", f"发送邮件「{subject[:14]}」", entity_id=str(cur.lastrowid), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "mail_id": cur.lastrowid})
    finally:
        conn.close()


@app.route("/api/mail/<int:mid>/read", methods=["POST"])
def api_read_mail(mid: int):
    conn = get_conn()
    try:
        conn.execute("UPDATE mails SET is_unread = 0 WHERE id = ?", (mid,))
        conn.commit()
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.route("/api/tasks", methods=["POST"])
def api_create_task():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title") or "").strip()[:120]
    list_name = str(data.get("list_name") or "Q4 重点专项").strip()
    priority = str(data.get("priority") or "P1").strip()
    due_date = str(data.get("due_date") or "2026-12-12").strip()
    assignee_uid = int(data.get("assignee_uid") or 0)
    surface = _req_surface(data)
    if not title:
        return jsonify({"ok": False, "error": "请输入任务标题"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        if not assignee_uid:
            assignee_uid = user["uid"]
        now = int(time.time())
        cur = conn.execute(
            """INSERT INTO tasks(title, list_name, status, priority, assignee_uid, creator_uid, due_date, description, created_at, updated_at)
               VALUES (?, ?, 'todo', ?, ?, ?, ?, '', ?, ?)""",
            (title, list_name, priority, assignee_uid, user["uid"], due_date, now, now),
        )
        record_sync_event(conn, surface, "tasks", "create_task", f"新建任务「{title[:16]}」", entity_id=str(cur.lastrowid), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "task_id": cur.lastrowid})
    finally:
        conn.close()


@app.route("/api/tasks/<int:task_id>/status", methods=["POST"])
def api_update_task_status(task_id: int):
    data = request.get_json(silent=True) or {}
    status = str(data.get("status") or "").strip()
    surface = _req_surface(data)
    conn = get_conn()
    try:
        user = get_current_user(conn)
        row = conn.execute("SELECT title, status FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "任务不存在"}), 404
        if not status:
            status = "todo" if row["status"] == "done" else "done"
        if status not in ("todo", "doing", "done"):
            return jsonify({"ok": False, "error": "无效状态"}), 400
        conn.execute("UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?", (status, int(time.time()), task_id))
        cn = {"todo": "待处理", "doing": "进行中", "done": "已完成"}[status]
        record_sync_event(conn, surface, "tasks", "task_status", f"任务「{row['title'][:14]}」→ {cn}", entity_id=str(task_id), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "task_id": task_id, "status": status})
    finally:
        conn.close()


@app.route("/api/approvals", methods=["POST"])
def api_create_approval():
    data = request.get_json(silent=True) or {}
    category = str(data.get("category") or "采购报销").strip()[:20]
    title = str(data.get("title") or "").strip()[:80]
    amount = str(data.get("amount") or "¥1,500").strip()[:30]
    detail = str(data.get("detail") or "").strip()[:300]
    surface = _req_surface(data)
    if not title:
        return jsonify({"ok": False, "error": "请输入审批标题"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        now = int(time.time())
        cnt = int(conn.execute("SELECT COUNT(*) FROM approvals").fetchone()[0]) + 83
        code = f"AP-2026-{cnt:03d}"
        cur = conn.execute(
            """INSERT INTO approvals(code, category, title, applicant_uid, approver_uid, amount, detail, status, decision_note, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', '', ?, ?)""",
            (code, category, title, user["uid"], DEFAULT_UID, amount, detail, now, now),
        )
        aid = cur.lastrowid
        # Auto-push interactive Approval Card to Approval Bot chat (conv_id=5)!
        card = {
            "approval_id": aid,
            "code": code,
            "category": category,
            "title": title,
            "applicant": user["name"],
            "amount": amount,
            "status": "pending",
        }
        conn.execute(
            """INSERT INTO messages(conversation_id, sender_uid, msg_type, content, card_json, surface, created_at)
               VALUES (5, 1091, 'approval_card', ?, ?, ?, ?)""",
            (f"待审批：{title}（{code}）", json.dumps(card, ensure_ascii=False), surface, now),
        )
        conn.execute("UPDATE conversations SET updated_at = ?, unread_count = unread_count + 1 WHERE id = 5", (now,))
        record_sync_event(conn, surface, "approvals", "create_approval", f"发起审批「{title[:14]}」", entity_id=str(aid), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "approval_id": aid, "code": code})
    finally:
        conn.close()


@app.route("/api/approvals/<int:aid>/decide", methods=["POST"])
def api_decide_approval(aid: int):
    data = request.get_json(silent=True) or {}
    decision = str(data.get("decision") or "approved").strip()
    note = str(data.get("note") or ("同意办理" if decision == "approved" else "请补充预算说明")).strip()[:160]
    surface = _req_surface(data)
    if decision not in ("approved", "rejected"):
        return jsonify({"ok": False, "error": "无效审批结果"}), 400
    conn = get_conn()
    try:
        user = get_current_user(conn)
        row = conn.execute("SELECT * FROM approvals WHERE id = ?", (aid,)).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "审批单不存在"}), 404
        now = int(time.time())
        conn.execute(
            "UPDATE approvals SET status = ?, decision_note = ?, updated_at = ? WHERE id = ?",
            (decision, note, now, aid),
        )
        cn = "已通过" if decision == "approved" else "已驳回"
        conn.execute(
            """INSERT INTO messages(conversation_id, sender_uid, msg_type, content, surface, created_at)
               VALUES (5, 1091, 'text', ?, ?, ?)""",
            (f"审批单 {row['code']}《{row['title']}》已由 {user['name']} 处理：{cn}（{note}）", surface, now),
        )
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = 5", (now,))
        record_sync_event(conn, surface, "approvals", decision, f"审批 {row['code']} → {cn}", entity_id=str(aid), uid=user["uid"])
        conn.commit()
        return jsonify({"ok": True, "approval_id": aid, "status": decision, "decision_note": note})
    finally:
        conn.close()


@app.route("/api/search")
def api_global_search():
    q = (request.args.get("q") or "").strip()
    if not q:
        return jsonify({"ok": True, "messages": [], "docs": [], "tasks": [], "users": []})
    like = f"%{q}%"
    conn = get_conn()
    try:
        msgs = [dict(r) for r in conn.execute("SELECT m.id, m.conversation_id, m.content, c.name AS conv_name FROM messages m JOIN conversations c ON c.id = m.conversation_id WHERE m.content LIKE ? ORDER BY m.created_at DESC LIMIT 6", (like,)).fetchall()]
        docs = [dict(r) for r in conn.execute("SELECT id, title, icon, folder FROM docs WHERE title LIKE ? OR content LIKE ? LIMIT 6", (like, like)).fetchall()]
        tasks = [dict(r) for r in conn.execute("SELECT id, title, status, priority FROM tasks WHERE title LIKE ? LIMIT 6", (like,)).fetchall()]
        users = [dict(r) for r in conn.execute("SELECT uid, name, title, department FROM users WHERE is_bot = 0 AND (name LIKE ? OR department LIKE ?) LIMIT 6", (like, like)).fetchall()]
        return jsonify({"ok": True, "messages": msgs, "docs": docs, "tasks": tasks, "users": users})
    finally:
        conn.close()


@app.route("/api/sync/state")
def api_sync_state():
    conn = get_conn()
    try:
        user = get_current_user(conn)
        totals = {
            "messages": int(conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]),
            "docs": int(conn.execute("SELECT COUNT(*) FROM docs").fetchone()[0]),
            "doc_comments": int(conn.execute("SELECT COUNT(*) FROM doc_comments WHERE is_resolved = 0").fetchone()[0]),
            "events": int(conn.execute("SELECT COUNT(*) FROM calendar_events").fetchone()[0]),
            "tasks_open": int(conn.execute("SELECT COUNT(*) FROM tasks WHERE status != 'done'").fetchone()[0]),
            "tasks_done": int(conn.execute("SELECT COUNT(*) FROM tasks WHERE status = 'done'").fetchone()[0]),
            "approvals_pending": int(conn.execute("SELECT COUNT(*) FROM approvals WHERE status = 'pending'").fetchone()[0]),
        }
        events = [
            dict(r)
            for r in conn.execute("SELECT id, surface, module, action, detail, entity_id, created_at FROM sync_events ORDER BY id DESC LIMIT 10").fetchall()
        ]
        return jsonify({
            "ok": True,
            "rev": events[0]["id"] if events else 0,
            "user": {"uid": user["uid"], "name": user["name"], "status": user["status"], "status_text": user["status_text"]},
            "totals": totals,
            "events": events,
        })
    finally:
        conn.close()


@app.route("/_reset", methods=["POST", "GET"])
@app.route("/api/reset", methods=["POST", "GET"])
def reset_site():
    digest = reset_runtime_db()
    resp = make_response(jsonify({"ok": True, "site_id": SITE_ID, "runtime_sha256": digest}))
    resp.delete_cookie("feishu_session", path="/")
    return resp


@app.route("/_health")
def health():
    ensure_runtime_db()
    conn = get_conn()
    try:
        return jsonify({
            "ok": True,
            "site_id": SITE_ID,
            "users": conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            "messages": conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
            "docs": conn.execute("SELECT COUNT(*) FROM docs").fetchone()[0],
            "tasks": conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
            "approvals": conn.execute("SELECT COUNT(*) FROM approvals").fetchone()[0],
        })
    finally:
        conn.close()


@app.route("/favicon.ico")
def favicon():
    return ("", 204)


ensure_runtime_db()

# Blueprints for Surface 2 (Desktop), Surface 3 (Mobile), and /triple Workbench
from desktop_surface import desktop_bp
from mobile_surface import mobile_bp
from triple_workbench import triple_bp

app.register_blueprint(desktop_bp)
app.register_blueprint(mobile_bp)
app.register_blueprint(triple_bp)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5199")), debug=False)
