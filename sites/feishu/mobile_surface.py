"""Feishu Mobile App Surface (/m) — 1:1 Feishu 8.12 Universe Design Mobile on shared StarLab SQLite."""

from __future__ import annotations

import json
from typing import Any

from flask import Blueprint, abort, render_template, request

from db import get_conn

mobile_bp = Blueprint("mobile", __name__, url_prefix="/m")


def _helpers():
    from app import WEEK_DAYS, WORKPLACE_APPS, _load_conversations, _load_messages, get_current_user, parse_bitable
    return WEEK_DAYS, WORKPLACE_APPS, _load_conversations, _load_messages, get_current_user, parse_bitable


def _mobile_app_href(web_href: str) -> str:
    h = (web_href or "").strip()
    if h.startswith("/base"):
        return "/m/bitable"
    if h.startswith("/approvals"):
        return "/m/approvals"
    if h.startswith("/wiki"):
        return "/m/docs?tab=wiki"
    if h.startswith("/okr"):
        return "/m/okr"
    if h.startswith("/tasks"):
        return "/m/tasks"
    if h.startswith("/calendar"):
        return "/m/calendar"
    if h.startswith("/minutes"):
        return "/m/docs?tab=minutes"
    if h.startswith("/contacts"):
        return "/m/contacts"
    if h.startswith("/meetings"):
        return "/m/meetings"
    if h.startswith("/mail"):
        return "/m/mail"
    if h.startswith("/?chat="):
        cid = h.split("chat=", 1)[1].split("&", 1)[0]
        return f"/m/chat/{cid}" if cid.isdigit() else "/m"
    if h.startswith("/docs"):
        return "/m" + h
    return "/m/workplace"


MOBILE_FAV_APPS: list[dict[str, str]] = [
    {"name": "多维表格", "icon_url": "/static/feishu_cdn/apps/bitable.webp", "href": "/m/bitable"},
    {"name": "飞书问卷", "icon_url": "/static/feishu_cdn/apps/survey.webp", "href": "/m/docs/doc_onboarding"},
    {"name": "假勤", "icon_url": "/static/feishu_cdn/apps/attendance.webp", "href": "/m/approvals?tab=mine"},
    {"name": "审批", "icon_url": "/static/feishu_cdn/apps/approval.webp", "href": "/m/approvals"},
    {"name": "数字总部", "icon_url": "/static/feishu_cdn/apps/hq.webp", "href": "/m/docs/doc_arch_v2"},
    {"name": "周报", "icon_url": "/static/feishu_cdn/apps/weekly.webp", "href": "/m/docs/doc_weekly_1208"},
    {"name": "飞书OKR", "icon_url": "/static/feishu_cdn/apps/okr.webp", "href": "/m/okr"},
    {"name": "飞书人事", "icon_url": "/static/feishu_cdn/apps/people.webp", "href": "/m/contacts?sec=internal"},
    {"name": "工资单", "icon_url": "/static/feishu_cdn/apps/payroll.webp", "href": "/m/approvals?tab=done"},
    {"name": "飞书帮助中心", "icon_url": "/static/feishu_cdn/apps/helpcenter.webp", "href": "/m/docs/doc_ui_tokens_v2"},
    {"name": "企业管理", "icon_url": "/static/feishu_cdn/apps/admin.webp", "href": "/m/okr"},
    {"name": "任务管理", "icon_url": "/static/feishu_cdn/apps/tasks.webp", "href": "/m/tasks"},
]


@mobile_bp.route("/")
@mobile_bp.route("")
def mobile_messages():
    _, _, _load_conversations, _, _, _ = _helpers()
    filt = request.args.get("filter", "all").strip() or "all"
    conn = get_conn()
    try:
        convs = _load_conversations(conn)
        pinned_convs = [c for c in convs if c["is_pinned"]]
        if filt == "unread":
            shown = [c for c in convs if c["unread_count"] > 0]
        elif filt == "group":
            shown = [c for c in convs if c["kind"] == "group"]
        elif filt == "bot":
            shown = [c for c in convs if c["kind"] == "bot"]
        elif filt == "dm":
            shown = [c for c in convs if c["kind"] == "dm"]
        else:
            filt = "all"
            shown = convs
        return render_template(
            "mobile/home.html",
            m_tab="messenger",
            conversations=shown,
            all_conversations=convs,
            pinned_convs=pinned_convs,
            active_filter=filt,
        )
    finally:
        conn.close()


@mobile_bp.route("/doubao")
def mobile_doubao():
    _, _, _, _load_messages, _, _ = _helpers()
    conn = get_conn()
    try:
        msgs = _load_messages(conn, 6)
        recent_docs = [
            dict(r)
            for r in conn.execute(
                "SELECT id, title, doc_type, folder FROM docs ORDER BY is_pinned DESC, updated_at DESC LIMIT 5"
            ).fetchall()
        ]
        return render_template(
            "mobile/doubao.html",
            m_tab="doubao",
            hide_bottom=True,
            messages=msgs,
            recent_docs=recent_docs,
        )
    finally:
        conn.close()


@mobile_bp.route("/recommend")
def mobile_recommend():
    conn = get_conn()
    try:
        recent_docs = [
            dict(r)
            for r in conn.execute(
                "SELECT id, title, doc_type, folder FROM docs ORDER BY is_pinned DESC, updated_at DESC LIMIT 6"
            ).fetchall()
        ]
        return render_template(
            "mobile/recommend.html",
            m_tab="recommend",
            recent_docs=recent_docs,
        )
    finally:
        conn.close()


@mobile_bp.route("/bitable")
def mobile_bitable():
    sub = (request.args.get("sub") or "home").strip() or "home"
    conn = get_conn()
    try:
        docs = [
            dict(r)
            for r in conn.execute(
                """SELECT d.*, u.name AS owner_name
                   FROM docs d JOIN users u ON u.uid = d.owner_uid
                   ORDER BY (d.doc_type = 'sheet') DESC, d.is_pinned DESC, d.updated_at DESC LIMIT 6"""
            ).fetchall()
        ]
        return render_template(
            "mobile/bitable.html",
            m_tab="bitable",
            hide_bottom=True,
            bitable_docs=docs,
            active_sub=sub,
        )
    finally:
        conn.close()


@mobile_bp.route("/search")
def mobile_search():
    q = (request.args.get("q") or "").strip()
    scope = (request.args.get("scope") or "all").strip()
    conn = get_conn()
    try:
        contacts = [
            dict(r)
            for r in conn.execute(
                "SELECT uid, name, title, department, avatar_bg, avatar_text, avatar_url FROM users WHERE is_bot = 0 ORDER BY uid LIMIT 6"
            ).fetchall()
        ]
        recent_docs = [
            dict(r)
            for r in conn.execute(
                "SELECT id, title, doc_type, folder FROM docs ORDER BY updated_at DESC LIMIT 4"
            ).fetchall()
        ]
        return render_template(
            "mobile/search.html",
            m_tab="messenger",
            hide_bottom=True,
            q=q,
            scope=scope,
            contacts=contacts,
            recent_docs=recent_docs,
        )
    finally:
        conn.close()


@mobile_bp.route("/chat/<int:conv_id>")
def mobile_chat(conv_id: int):
    _, _, _load_conversations, _load_messages, get_current_user, _ = _helpers()
    conn = get_conn()
    try:
        me = get_current_user(conn)
        convs = _load_conversations(conn)
        conv = next((c for c in convs if c["id"] == conv_id), None)
        if not conv:
            abort(404)
        msgs = _load_messages(conn, conv_id)
        pinned_msgs = [m for m in msgs if m.get("is_pinned") and m.get("msg_type") != "recalled"]
        conv_members = [
            dict(r)
            for r in conn.execute(
                """SELECT u.* FROM conversation_members cm JOIN users u ON u.uid = cm.uid
                   WHERE cm.conversation_id = ? ORDER BY u.is_bot ASC, u.uid ASC""",
                (conv_id,),
            ).fetchall()
        ]
        peer_user = next((u for u in conv_members if u["uid"] != me["uid"]), None) if conv["kind"] != "group" else None
        bot_count = sum(1 for u in conv_members if u.get("is_bot"))
        human_count = max(conv["member_count"], len(conv_members) - bot_count)
        quick_docs = [
            dict(r)
            for r in conn.execute(
                "SELECT id, title, doc_type, folder FROM docs ORDER BY is_pinned DESC, updated_at DESC LIMIT 6"
            ).fetchall()
        ]
        return render_template(
            "mobile/chat.html",
            m_tab="messenger",
            conv=conv,
            peer_user=peer_user,
            messages=msgs,
            pinned_msgs=pinned_msgs,
            conv_members=conv_members,
            human_count=human_count,
            bot_count=max(1, bot_count) if conv["kind"] == "group" else bot_count,
            quick_docs=quick_docs,
        )
    finally:
        conn.close()


@mobile_bp.route("/docs")
def mobile_docs():
    tab = request.args.get("tab", "recent").strip() or "recent"
    conn = get_conn()
    try:
        sql = """SELECT d.*, u.name AS owner_name,
                        (SELECT COUNT(*) FROM doc_comments c WHERE c.doc_id = d.id AND c.is_resolved = 0) AS open_comments
                 FROM docs d JOIN users u ON u.uid = d.owner_uid"""
        if tab == "starred":
            sql += " WHERE d.is_starred = 1"
        elif tab == "offline":
            sql += " WHERE (d.is_pinned = 1 OR d.is_starred = 1)"
        elif tab == "bitable":
            sql += " WHERE d.doc_type = 'sheet'"
        elif tab == "wiki":
            sql += " WHERE (d.doc_type = 'wiki' OR d.folder LIKE '%知识库%')"
        elif tab == "minutes":
            sql += " WHERE d.doc_type = 'minutes'"
        elif tab == "shared":
            sql += " WHERE d.is_shared = 1"
        elif tab == "drive":
            sql += " WHERE d.folder = '我的文档库'"
        sql += " ORDER BY d.is_pinned DESC, d.updated_at DESC"
        docs = [dict(r) for r in conn.execute(sql).fetchall()]
        folders = [
            {"name": r[0], "count": r[1]}
            for r in conn.execute("SELECT folder, COUNT(*) FROM docs GROUP BY folder ORDER BY COUNT(*) DESC").fetchall()
        ]
        return render_template("mobile/docs.html", m_tab="docs", docs=docs, folders=folders, active_tab=tab)
    finally:
        conn.close()


@mobile_bp.route("/docs/<doc_id>")
def mobile_doc_editor(doc_id: str):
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
        share_convs = [
            dict(r)
            for r in conn.execute("SELECT id, name FROM conversations WHERE kind != 'bot' ORDER BY is_pinned DESC, id ASC").fetchall()
        ]
        return render_template(
            "mobile/doc_editor.html",
            m_tab="docs",
            hide_bottom=True,
            doc=doc,
            bitable_rows=parse_bitable(doc),
            comments=comments,
            share_convs=share_convs,
        )
    finally:
        conn.close()


@mobile_bp.route("/calendar")
def mobile_calendar():
    WEEK_DAYS, _, _, _, _, _ = _helpers()
    day_arg = (request.args.get("day") or "2026-12-08").strip()
    sub = (request.args.get("sub") or "calendar").strip()
    mode = (request.args.get("mode") or "three").strip()
    conn = get_conn()
    try:
        all_events = [
            dict(r)
            for r in conn.execute(
                """SELECT e.*, u.name AS organizer_name
                   FROM calendar_events e JOIN users u ON u.uid = e.organizer_uid
                   ORDER BY e.day_str ASC, e.start_hour ASC"""
            ).fetchall()
        ]
        for ev in all_events:
            ev["top_px"] = max(0, int(round((float(ev["start_hour"]) - 8.0) * 52)))
            ev["height_px"] = max(30, int(round((float(ev["end_hour"]) - float(ev["start_hour"])) * 52)) - 3)

        events = [ev for ev in all_events if ev["day_str"] == day_arg]
        idx = next((i for i, d in enumerate(WEEK_DAYS) if d["day_str"] == day_arg), 2)
        start_i = max(0, min(len(WEEK_DAYS) - 3, idx))
        three_days = WEEK_DAYS[start_i : start_i + 3]
        events_by_day: dict[str, list[dict[str, Any]]] = {d["day_str"]: [] for d in WEEK_DAYS}
        for ev in all_events:
            events_by_day.setdefault(ev["day_str"], []).append(ev)

        all_days_counts = {
            r["day_str"]: r["cnt"]
            for r in conn.execute("SELECT day_str, COUNT(*) AS cnt FROM calendar_events GROUP BY day_str").fetchall()
        }
        rooms = [
            {"name": "启明星会议室 3F", "cap": "12人 · 双屏投屏", "busy": "10:00–11:30, 15:00–16:30", "status": "空闲中"},
            {"name": "北极星会议室 5F", "cap": "16人 · 视频终端", "busy": "14:00–15:30", "status": "可预约"},
            {"name": "云端研讨室 A", "cap": "8人 · 白板协作", "busy": "10:00–11:30", "status": "可预约"},
        ]
        return render_template(
            "mobile/calendar.html",
            m_tab="more",
            active_day=day_arg,
            cal_sub=sub,
            cal_mode=mode,
            week_days=WEEK_DAYS,
            three_days=three_days,
            events=events,
            events_by_day=events_by_day,
            day_counts=all_days_counts,
            hours=list(range(8, 21)),
            rooms=rooms,
        )
    finally:
        conn.close()


@mobile_bp.route("/workplace")
def mobile_workplace():
    _, WORKPLACE_APPS, _, _, get_current_user, _ = _helpers()
    cat = (request.args.get("cat") or "最近使用").strip()
    conn = get_conn()
    try:
        user = get_current_user(conn)
        pending_approvals = [
            dict(r)
            for r in conn.execute(
                """SELECT a.*, u1.name AS applicant_name, u1.department AS applicant_dept, u1.avatar_bg, u1.avatar_text, u1.avatar_url
                   FROM approvals a JOIN users u1 ON u1.uid = a.applicant_uid
                   WHERE a.status = 'pending' ORDER BY a.created_at DESC"""
            ).fetchall()
        ]
        my_tasks = [
            dict(r)
            for r in conn.execute(
                """SELECT t.*, a.name AS assignee_name
                   FROM tasks t JOIN users a ON a.uid = t.assignee_uid
                   WHERE t.status != 'done'
                   ORDER BY t.priority ASC, t.updated_at DESC LIMIT 4"""
            ).fetchall()
        ]
        categories = ["最近使用", "办公协同", "项目管理", "综合OA", "零/低代码"]
        all_mobile_apps = []
        for a in WORKPLACE_APPS:
            item = dict(a)
            item["mobile_href"] = _mobile_app_href(a.get("href", ""))
            item["short_name"] = (
                "知识库" if a["name"] == "飞书知识库"
                else ("飞书邮箱" if a["name"] == "汇报" else a["name"])
            )
            all_mobile_apps.append(item)
        if cat != "最近使用" and cat in categories:
            filtered_apps = [a for a in all_mobile_apps if a.get("cat") == cat]
        else:
            cat = "最近使用"
            filtered_apps = all_mobile_apps[:12]
        return render_template(
            "mobile/workplace.html",
            m_tab="more",
            fav_apps=MOBILE_FAV_APPS,
            all_apps=filtered_apps,
            categories=categories,
            active_cat=cat,
            pending_approvals=pending_approvals,
            my_tasks=my_tasks,
            me=user,
        )
    finally:
        conn.close()


@mobile_bp.route("/approvals")
def mobile_approvals():
    _, _, _, _, get_current_user, _ = _helpers()
    tab = request.args.get("tab", "pending").strip() or "pending"
    cat_filter = request.args.get("cat", "").strip()
    q = request.args.get("q", "").strip()
    conn = get_conn()
    try:
        user = get_current_user(conn)
        sql = """SELECT a.*, u1.name AS applicant_name, u1.department AS applicant_dept,
                        u1.avatar_bg, u1.avatar_text, u1.avatar_url, u2.name AS approver_name
                 FROM approvals a
                 JOIN users u1 ON u1.uid = a.applicant_uid
                 JOIN users u2 ON u2.uid = a.approver_uid"""
        conds: list[str] = []
        params: list[Any] = []
        if tab == "pending":
            conds.append("a.status = 'pending'")
        elif tab == "mine":
            conds.append("a.applicant_uid = ?")
            params.append(user["uid"])
        elif tab == "cc":
            conds.append("a.status = 'approved'")
        elif tab == "done":
            conds.append("a.status != 'pending'")
        if cat_filter:
            conds.append("a.category = ?")
            params.append(cat_filter)
        if q:
            conds.append("(a.title LIKE ? OR a.code LIKE ? OR u1.name LIKE ?)")
            params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += " ORDER BY a.updated_at DESC, a.id DESC"
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        counts = {
            "pending": int(conn.execute("SELECT COUNT(*) FROM approvals WHERE status = 'pending'").fetchone()[0]),
            "done": int(conn.execute("SELECT COUNT(*) FROM approvals WHERE status != 'pending'").fetchone()[0]),
            "mine": int(conn.execute("SELECT COUNT(*) FROM approvals WHERE applicant_uid = ?", (user["uid"],)).fetchone()[0]),
        }
        return render_template(
            "mobile/approvals.html",
            m_tab="workplace",
            hide_bottom=True,
            active_tab=tab,
            cat_filter=cat_filter,
            q=q,
            approvals=rows,
            counts=counts,
        )
    finally:
        conn.close()


@mobile_bp.route("/tasks")
def mobile_tasks():
    _, _, _, _, get_current_user, _ = _helpers()
    scope = request.args.get("scope", "mine").strip() or "mine"
    conn = get_conn()
    try:
        user = get_current_user(conn)
        sql = """SELECT t.*, a.name AS assignee_name, a.avatar_bg AS assignee_bg,
                        a.avatar_text AS assignee_text, a.avatar_url AS assignee_url
                 FROM tasks t JOIN users a ON a.uid = t.assignee_uid"""
        params: list[Any] = []
        if scope == "mine":
            sql += " WHERE t.assignee_uid = ? AND t.status != 'done'"
            params.append(user["uid"])
        elif scope == "following":
            sql += " WHERE t.status != 'done'"
        elif scope == "done":
            sql += " WHERE t.status = 'done'"
        sql += " ORDER BY (t.status = 'done') ASC, t.priority ASC, t.updated_at DESC"
        tasks = [dict(r) for r in conn.execute(sql, params).fetchall()]
        grouped: dict[str, list[dict[str, Any]]] = {}
        for t in tasks:
            grouped.setdefault(t.get("list_name") or "默认分组", []).append(t)
        return render_template(
            "mobile/tasks.html",
            m_tab="more",
            active_scope=scope,
            tasks=tasks,
            grouped_tasks=grouped,
        )
    finally:
        conn.close()


@mobile_bp.route("/okr")
def mobile_okr():
    _, _, _, _, _, parse_bitable = _helpers()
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
            "mobile/okr.html",
            m_tab="workplace",
            hide_bottom=True,
            objectives=objectives,
            total_krs=total_krs,
            avg_progress=avg_progress,
            risk_count=risk_count,
        )
    finally:
        conn.close()


@mobile_bp.route("/meetings")
def mobile_meetings():
    conn = get_conn()
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                """SELECT m.*, u.name AS host_name, u.avatar_bg, u.avatar_text, u.avatar_url
                   FROM meetings m JOIN users u ON u.uid = m.host_uid
                   ORDER BY (m.status = 'live') DESC, (m.status = 'scheduled') DESC, m.id DESC"""
            ).fetchall()
        ]
        for m in rows:
            try:
                pids = json.loads(m.get("participants_json") or "[]")
            except Exception:
                pids = []
            m["participant_count"] = max(2, len(pids))
        return render_template("mobile/meetings.html", m_tab="more", meetings=rows)
    finally:
        conn.close()


@mobile_bp.route("/mail")
def mobile_mail():
    folder = request.args.get("folder", "inbox").strip() or "inbox"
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
        unread_inbox = int(conn.execute("SELECT COUNT(*) FROM mails WHERE folder = 'inbox' AND is_unread = 1").fetchone()[0])
        open_mail = next((m for m in mails if str(m["id"]) == mail_id), None)
        return render_template(
            "mobile/mail.html",
            m_tab="workplace",
            hide_bottom=True,
            folder=folder,
            mails=mails,
            unread_inbox=unread_inbox,
            open_mail=open_mail,
        )
    finally:
        conn.close()


@mobile_bp.route("/contacts")
def mobile_contacts():
    dept = request.args.get("dept", "").strip()
    section = request.args.get("sec", "").strip()
    conn = get_conn()
    try:
        all_members = [dict(r) for r in conn.execute("SELECT * FROM users WHERE is_bot = 0 ORDER BY uid").fetchall()]
        internal_members = [m for m in all_members if m.get("department") != "外部合作伙伴"]
        external_members = [m for m in all_members if m.get("department") == "外部合作伙伴"]
        depts: list[dict[str, Any]] = []
        for d_name in sorted({m["department"] for m in internal_members if m.get("department")}):
            depts.append({
                "name": d_name,
                "count": sum(1 for m in internal_members if m["department"] == d_name),
            })
        if section == "external":
            members = external_members
        elif section == "starred":
            members = internal_members[:3]
        elif section == "new":
            members = external_members[:2]
        elif dept:
            members = [m for m in all_members if m.get("department") == dept]
        else:
            members = internal_members
        groups = [dict(r) for r in conn.execute("SELECT * FROM conversations WHERE kind = 'group' ORDER BY is_pinned DESC, id ASC").fetchall()]
        return render_template(
            "mobile/contacts.html",
            m_tab="more",
            members=members,
            all_members=all_members,
            external_count=len(external_members),
            internal_count=len(internal_members),
            depts=depts,
            groups=groups,
            active_dept=dept,
            active_sec=section,
        )
    finally:
        conn.close()
