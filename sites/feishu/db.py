"""Unified SQLite database layer with deterministic byte-identical reset for Feishu (飞书) Triple-Surface.

100% synthetic fictional organization ("星辰研究院 · StarLab") with full multi-user sessions,
IM Messenger (threads, cards, pins, mute), Cloud Docs & Bitable + Comments, Calendar + RSVP,
Tasks + Kanban, Approvals, Mail, Video Meetings, Contacts, and cross-surface real-time sync audit trail.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import time
from typing import Any


ROOT = Path(__file__).resolve().parent
SEED_DIR = ROOT / "instance_seed"
RUNTIME_DIR = ROOT / "instance"
SEED_DB = SEED_DIR / "seed.db"
RUNTIME_DB = RUNTIME_DIR / "app.db"

DEFAULT_UID = 1001
ALT_UID = 1002
FIXED_BASE_TS = 1796726400  # 2026-12-08 18:40:00 +08:00 deterministic anchor

SCHEMA_SQL = """
PRAGMA foreign_keys = OFF;

CREATE TABLE IF NOT EXISTS users (
    uid INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    name TEXT NOT NULL,
    en_name TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    department TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    avatar_bg TEXT NOT NULL DEFAULT '#3370FF',
    avatar_text TEXT NOT NULL DEFAULT '林',
    avatar_url TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'online',
    status_text TEXT NOT NULL DEFAULT '在线',
    is_bot INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    uid INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL DEFAULT 'group',
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    tag TEXT NOT NULL DEFAULT '',
    avatar_bg TEXT NOT NULL DEFAULT '#3370FF',
    avatar_text TEXT NOT NULL DEFAULT '群',
    avatar_url TEXT NOT NULL DEFAULT '',
    is_pinned INTEGER NOT NULL DEFAULT 0,
    is_muted INTEGER NOT NULL DEFAULT 0,
    member_count INTEGER NOT NULL DEFAULT 2,
    unread_count INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS conversation_members (
    conversation_id INTEGER NOT NULL,
    uid INTEGER NOT NULL,
    role TEXT NOT NULL DEFAULT 'member',
    PRIMARY KEY (conversation_id, uid)
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    sender_uid INTEGER NOT NULL,
    msg_type TEXT NOT NULL DEFAULT 'text',
    content TEXT NOT NULL,
    card_json TEXT NOT NULL DEFAULT '',
    reactions_json TEXT NOT NULL DEFAULT '{}',
    is_pinned INTEGER NOT NULL DEFAULT 0,
    reply_to_id INTEGER DEFAULT NULL,
    surface TEXT NOT NULL DEFAULT 'web',
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, created_at ASC, id ASC);

CREATE TABLE IF NOT EXISTS docs (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    doc_type TEXT NOT NULL DEFAULT 'doc',
    icon TEXT NOT NULL DEFAULT 'doc',
    folder TEXT NOT NULL DEFAULT '我的文档库',
    owner_uid INTEGER NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    is_pinned INTEGER NOT NULL DEFAULT 0,
    is_starred INTEGER NOT NULL DEFAULT 0,
    is_shared INTEGER NOT NULL DEFAULT 1,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS doc_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id TEXT NOT NULL,
    author_uid INTEGER NOT NULL,
    quote TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    is_resolved INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_doc_comments_doc ON doc_comments(doc_id, created_at DESC);

CREATE TABLE IF NOT EXISTS calendar_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    day_str TEXT NOT NULL,
    start_hour REAL NOT NULL,
    end_hour REAL NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    calendar_name TEXT NOT NULL DEFAULT '研发主日历',
    color TEXT NOT NULL DEFAULT '#3370FF',
    organizer_uid INTEGER NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    rsvp_status TEXT NOT NULL DEFAULT 'accepted',
    attendees_json TEXT NOT NULL DEFAULT '[]',
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cal_day ON calendar_events(day_str, start_hour);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    list_name TEXT NOT NULL DEFAULT 'Q4 重点专项',
    status TEXT NOT NULL DEFAULT 'todo',
    priority TEXT NOT NULL DEFAULT 'P1',
    assignee_uid INTEGER NOT NULL,
    creator_uid INTEGER NOT NULL,
    due_date TEXT NOT NULL DEFAULT '2026-12-12',
    description TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    applicant_uid INTEGER NOT NULL,
    approver_uid INTEGER NOT NULL,
    amount TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    decision_note TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS mails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    folder TEXT NOT NULL DEFAULT 'inbox',
    sender_name TEXT NOT NULL,
    sender_email TEXT NOT NULL,
    recipient_email TEXT NOT NULL DEFAULT 'linzhixia@starlab.ai',
    subject TEXT NOT NULL,
    preview TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    is_unread INTEGER NOT NULL DEFAULT 1,
    is_starred INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS meetings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL,
    title TEXT NOT NULL,
    host_uid INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'scheduled',
    start_label TEXT NOT NULL DEFAULT '',
    duration_min INTEGER NOT NULL DEFAULT 45,
    participants_json TEXT NOT NULL DEFAULT '[]',
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    surface TEXT NOT NULL DEFAULT 'web',
    module TEXT NOT NULL DEFAULT 'messenger',
    action TEXT NOT NULL,
    detail TEXT NOT NULL,
    entity_id TEXT DEFAULT NULL,
    uid INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);
"""


def hash_password(raw: str) -> str:
    return hashlib.sha256(f"feishu-sandbox-salt-v1:{raw}".encode("utf-8")).hexdigest()


def verify_password(raw: str, stored_hash: str) -> bool:
    return bool(stored_hash) and secrets.compare_digest(hash_password(raw), stored_hash)


def build_seed_db(force: bool = False) -> Path:
    SEED_DIR.mkdir(parents=True, exist_ok=True)
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    if SEED_DB.is_file() and not force:
        return SEED_DB

    tmp_db = SEED_DIR / ".seed.db.tmp"
    if tmp_db.exists():
        tmp_db.unlink()

    conn = sqlite3.connect(tmp_db)
    conn.executescript(SCHEMA_SQL)
    now = FIXED_BASE_TS
    pw = hash_password("feishu2026")

    # 1. Fictional StarLab Users + External Collaborators + Official Feishu Bots
    users = [
        (1001, "linzhixia", pw, "林知夏", "Zhixia Lin", "评测与系统架构师", "基础模型与评测组", "linzhixia@starlab.ai", "#5B5CE6", "知夏", "/static/avatars/1001.svg", "online", "在线", 0),
        (1002, "chenyuhang", pw, "陈宇航", "Yuhang Chen", "多端 Agent 研究员", "多端智能体组", "chenyuhang@starlab.ai", "#2B73FF", "宇航", "/static/avatars/1002.svg", "online", "专注中", 0),
        (1003, "zhoumingyuan", pw, "周明远", "Mingyuan Zhou", "工程平台负责人", "基础设施平台部", "zhoumingyuan@starlab.ai", "#00A870", "明远", "/static/avatars/1003.svg", "busy", "会议中", 0),
        (1004, "suwanqing", pw, "苏婉清", "Wanqing Su", "设计系统负责人", "产品与体验设计组", "suwanqing@starlab.ai", "#F56A00", "婉清", "/static/avatars/1004.svg", "online", "在线", 0),
        (1005, "lujingxing", pw, "陆景行", "Jingxing Lu", "算力与集群 SRE", "基础设施平台部", "lujingxing@starlab.ai", "#0099CC", "景行", "/static/avatars/1005.svg", "online", "在线", 0),
        (1006, "shenmohan", pw, "沈墨涵", "Mohan Shen", "科研项目经理", "产品与体验设计组", "shenmohan@starlab.ai", "#E5487B", "墨涵", "/static/avatars/1006.svg", "online", "在线", 0),
        (1007, "linxi", pw, "林溪", "Xi Lin", "外部评测顾问", "外部合作伙伴", "linxi@openbench.org", "#7A5AF8", "林溪", "/static/avatars/1007.svg", "online", "外部", 0),
        (1008, "zhaomingxuan", pw, "赵明轩", "Mingxuan Zhao", "联合实验室成员", "外部合作伙伴", "zhaomx@ailab.edu", "#2E7D32", "明轩", "/static/avatars/1008.svg", "focus", "外部", 0),
        (1090, "star_assistant", pw, "星辰 AI 助手", "Star AI", "智能协同机器人", "系统应用", "bot@starlab.ai", "#4E6EF2", "AI", "/static/avatars/1090.svg", "online", "随时待命", 1),
        (1091, "approval_bot", pw, "审批助手", "Approval Bot", "流程审批通知", "系统应用", "approval@starlab.ai", "#F27B1D", "批", "/static/avatars/1091.svg", "online", "自动同步", 1),
        (1092, "calendar_bot", pw, "日历助手", "Calendar Bot", "日程提醒与邀请", "系统应用", "calendar@starlab.ai", "#F54A45", "历", "/static/avatars/1092.svg", "online", "自动同步", 1),
        (1093, "bitable_bot", pw, "多维表格助手", "Bitable Bot", "多维表格变更订阅", "系统应用", "bitable@starlab.ai", "#7A5AF8", "表", "/static/avatars/1093.svg", "online", "自动同步", 1),
    ]
    conn.executemany(
        """INSERT INTO users(
            uid, username, password_hash, name, en_name, title, department, email,
            avatar_bg, avatar_text, avatar_url, status, status_text, is_bot
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        users,
    )

    # 2. 12 Rich Conversations (Pinned Groups, DMs, External, Muted, Official Bots)
    convs = [
        (1, "group", "多端沙盒核心研发群", "讨论 Web / Desktop / Mobile 三端同源环境架构与评测进展", "部门", "#3370FF", "研", "", 1, 0, 6, 3, now - 180),
        (2, "group", "Q4 论文发布与博客评审", "技术博客审稿、架构图定稿与实验数据核对", "项目", "#7A5AF8", "论", "", 1, 0, 5, 2, now - 900),
        (3, "dm", "陈宇航", "多端 Agent 研究员 · 多端智能体组", "", "#2B73FF", "宇航", "/static/avatars/1002.svg", 1, 0, 2, 1, now - 1500),
        (4, "dm", "苏婉清", "设计系统负责人 · 产品与体验设计组", "", "#F56A00", "婉清", "/static/avatars/1004.svg", 0, 0, 2, 0, now - 3600),
        (5, "bot", "审批助手", "审批流实时卡片推送，支持一键同意/驳回", "机器人", "#F27B1D", "批", "/static/avatars/1091.svg", 0, 0, 2, 2, now - 4200),
        (6, "bot", "星辰 AI 助手", "会议纪要总结、文档检索与日程冲突提醒", "官方", "#4E6EF2", "AI", "/static/avatars/1090.svg", 1, 0, 2, 0, now - 5100),
        (7, "group", "跨校评测基准协作群", "多端沙盒评测标准、开源复现脚本对齐", "外部", "#00A870", "跨", "", 0, 1, 8, 4, now - 6400),
        (8, "bot", "日历助手", "会议邀请 RSVP 与会议室预定通知", "机器人", "#F54A45", "历", "/static/avatars/1092.svg", 0, 0, 2, 1, now - 8200),
        (9, "bot", "多维表格助手", "Q4 OKR 总表状态变更自动推送", "机器人", "#7A5AF8", "表", "/static/avatars/1093.svg", 0, 0, 2, 1, now - 9800),
        (10, "group", "前端与设计系统组", "Universe Design Token 与暗黑模式规范讨论", "部门", "#0099CC", "设", "", 0, 1, 5, 0, now - 18000),
        (11, "dm", "周明远", "工程平台负责人 · 基础设施平台部", "", "#00A870", "明远", "/static/avatars/1003.svg", 0, 0, 2, 0, now - 26000),
        (12, "dm", "林溪", "外部评测顾问 · OpenBench", "外部", "#7A5AF8", "林溪", "/static/avatars/1007.svg", 0, 0, 2, 0, now - 54000),
    ]
    conn.executemany(
        """INSERT INTO conversations(
            id, kind, name, description, tag, avatar_bg, avatar_text, avatar_url,
            is_pinned, is_muted, member_count, unread_count, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        convs,
    )

    for cid in (1, 2, 10):
        for u in (1001, 1002, 1003, 1004, 1005, 1006):
            conn.execute("INSERT INTO conversation_members(conversation_id, uid, role) VALUES (?, ?, ?)", (cid, u, "owner" if u == 1001 else "member"))
    for u in (1001, 1002, 1003, 1007, 1008):
        conn.execute("INSERT INTO conversation_members(conversation_id, uid) VALUES (?, ?)", (7, u))
    for cid, other in ((3, 1002), (4, 1004), (5, 1091), (6, 1090), (8, 1092), (9, 1093), (11, 1003), (12, 1007)):
        conn.execute("INSERT INTO conversation_members(conversation_id, uid) VALUES (?, ?)", (cid, 1001))
        conn.execute("INSERT INTO conversation_members(conversation_id, uid) VALUES (?, ?)", (cid, other))

    # 3. Rich Seed Messages (including Threaded Replies, Doc Cards, Approval Cards, Calendar Invite Cards!)
    msgs = [
        # Conv 1: 多端沙盒核心研发群 (IDs 1..7, with thread replies on msg 1!)
        (1, 1003, "text", "大家好，B 站三端同源（Web + macOS 桌面端 + 手机 App）已经通过全量路由回归和 `/_reset` 字节级校验。", "", '{"👍": 3, "🚀": 2}', 0, None, "desktop", now - 3600),
        (1, 1002, "text", "太快了！我刚把多端 Agent 的评测脚本接进来，跨端状态同步延迟基本在 50ms 以内。", "", '{"🔥": 2}', 0, 1, "web", now - 3100),
        (1, 1006, "text", "我把这组数据也同步到博客对比表里了，下午联调可以直接过一遍。", "", '{"👍": 1}', 0, 1, "web", now - 2800),
        (1, 1004, "doc_card", "分享了云文档《三端同源协同架构设计规范 v2.1》", json.dumps({
            "doc_id": "doc_arch_v2",
            "title": "三端同源协同架构设计规范 v2.1",
            "summary": "定义 Web / Desktop / Mobile 共享 SQLite 状态内核、Universe Design Token 与跨端同步事件协议。",
            "owner": "苏婉清",
            "tag": "云文档"
        }, ensure_ascii=False), '{"👍": 4, "👀": 2}', 1, None, "desktop", now - 1600),
        (1, 1005, "text", "@林知夏 下午 15:00 的三端联调评审会我已经在日历订好了「启明星会议室」，大家记得确认 RSVP。", "", '{"👌": 3}', 0, None, "mobile", now - 600),
        (1, 1001, "text", "收到！我刚把议程和验收清单补到共享文档里了，大家可以直接在文档右侧留评论。", "", '{"🎉": 1}', 0, None, "web", now - 180),

        # Conv 2: Q4 论文发布与博客评审
        (2, 1006, "text", "各位老师，技术发布博客的第 2 节和对比图已经更新完毕，今天 18:00 前收口最后一轮批注。", "", '{"👍": 2}', 0, None, "web", now - 2800),
        (2, 1004, "doc_card", "分享了云文档《2026 Q4 评测基准发布稿（终审版）》", json.dumps({
            "doc_id": "doc_launch_blog",
            "title": "2026 Q4 评测基准发布稿（终审版）",
            "summary": "包含双端/三端架构图、受控 A/B 速度与保真度实测表格及案例拆解。",
            "owner": "沈墨涵",
            "tag": "文档"
        }, ensure_ascii=False), '{"❤️": 2}', 0, None, "desktop", now - 900),

        # Conv 3: 陈宇航
        (3, 1002, "text", "知夏，手机端发起审批后在桌面端秒批这个链路，我在想能不能作为一个标准跨端 Benchmark Task？", "", '{"👍": 1}', 0, None, "mobile", now - 2000),
        (3, 1001, "text", "完全可以！这就是典型的人机协同跨端任务：手机发起 → 桌面审阅文档并批复 → Web 留档可查。", "", '{}', 0, None, "desktop", now - 1500),

        # Conv 4: 苏婉清
        (4, 1004, "text", "飞书三端的视觉细节都对齐真实客户端了：去除了多余调试标签，补齐了矢量图标、多维表格和话题串抽屉。", "", '{"👍": 2}', 0, None, "desktop", now - 3600),

        # Conv 5: 审批助手
        (5, 1091, "approval_card", "待审批：算力集群评测节点扩容申请（AP-2026-081）", json.dumps({
            "approval_id": 1,
            "code": "AP-2026-081",
            "category": "算力配额",
            "title": "多端评测并发沙盒节点扩容（8 卡 A100）",
            "applicant": "陆景行",
            "amount": "¥12,800 / 月",
            "status": "pending"
        }, ensure_ascii=False), '{}', 0, None, "system", now - 4200),

        # Conv 6: 星辰 AI 助手
        (6, 1090, "text", "早安！今天共有 3 场日程、2 条待你处理的审批和 4 项进行中的高优任务，点击左侧「日历」或「任务」即可快速处理。", "", '{"👍": 1}', 0, None, "system", now - 5100),

        # Conv 7: 跨校评测基准协作群 (外部)
        (7, 1007, "text", "我们这边在本地跑通了你们公开的重置检查脚本，双端和三端的确定性哈希完全一致！", "", '{"🚀": 2}', 0, None, "web", now - 7200),
        (7, 1008, "text", "下周我们可以把移动端手势轨迹验证模块也合并进来，先拉一个飞书会议过接口。", "", '{"👍": 3}', 0, None, "mobile", now - 6400),

        # Conv 8: 日历助手 (Calendar Invite Card!)
        (8, 1092, "event_card", "日程邀请：设计系统 Dark Mode 走查（今天 17:30 - 18:30）", json.dumps({
            "event_id": 4,
            "title": "设计系统 Dark Mode 走查",
            "time_str": "今天 17:30 – 18:30",
            "location": "飞书视频会议",
            "organizer": "苏婉清",
            "rsvp_status": "tentative"
        }, ensure_ascii=False), '{}', 0, None, "system", now - 8200),

        # Conv 9: 多维表格助手 (Bitable Card!)
        (9, 1093, "doc_card", "多维表格更新：《星辰研究院 2026 Q4 OKR 总表》有 2 条记录进度更新", json.dumps({
            "doc_id": "doc_okrs_q4",
            "title": "星辰研究院 2026 Q4 OKR 总表",
            "summary": "多维表格 · 周明远 更新了「三端同源标杆应用上线」进度至 95%，点击在线编辑单元格。",
            "owner": "周明远",
            "tag": "多维表格"
        }, ensure_ascii=False), '{}', 0, None, "system", now - 9800),

        # Conv 10: 前端与设计系统组
        (10, 1004, "text", "最新一版图标和深色模式配色 Token 已经合入主干，欢迎大家在桌面端切换暗黑主题体验。", "", '{"👍": 2}', 0, None, "desktop", now - 18000),

        # Conv 11: 周明远
        (11, 1003, "text", "明天上午十点的评审会我会准时到，8 卡节点审批通过后我让景行立即扩容。", "", '{"👌": 1}', 0, None, "desktop", now - 26000),

        # Conv 12: 林溪 (外部)
        (12, 1007, "text", "知夏你好，会议纪要我已经收到了，非常清晰！", "", '{}', 0, None, "web", now - 54000),
    ]
    conn.executemany(
        """INSERT INTO messages(
            conversation_id, sender_uid, msg_type, content, card_json,
            reactions_json, is_pinned, reply_to_id, surface, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        msgs,
    )

    # 4. Collaborative Cloud Docs + Real Structured Bitable (doc_okrs_q4)
    bitable_okr_payload = json.dumps({
        "kind": "bitable",
        "rows": [
            {"id": "okr-1", "objective": "O1 · 高保真三端数字世界基准", "kr": "上线 B 站 & 飞书三端同源标杆应用（Web × Desktop × Mobile）", "owner": "林知夏", "status": "已完成", "priority": "P0", "progress": 100, "due": "2026-12-08"},
            {"id": "okr-2", "objective": "O1 · 高保真三端数字世界基准", "kr": "所有沙盒通过字节级 /_reset 校验，0 控制台错误、0 死链", "owner": "周明远", "status": "已完成", "priority": "P0", "progress": 100, "due": "2026-12-08"},
            {"id": "okr-3", "objective": "O1 · 高保真三端数字世界基准", "kr": "实现三端零刷新增量同步总线（IM / 文档 / 多维表格 / 弹幕）", "owner": "陈宇航", "status": "进行中", "priority": "P0", "progress": 90, "due": "2026-12-10"},
            {"id": "okr-4", "objective": "O2 · Personal Agent 长程评测", "kr": "设计 50+ 跨端多步协同任务并完成黄金轨迹验证", "owner": "沈墨涵", "status": "进行中", "priority": "P1", "progress": 72, "due": "2026-12-15"},
            {"id": "okr-5", "objective": "O2 · Personal Agent 长程评测", "kr": "完成 8 卡 A100 并发评测集群扩容与压测验收", "owner": "陆景行", "status": "风险中", "priority": "P0", "progress": 45, "due": "2026-12-12"},
            {"id": "okr-6", "objective": "O3 · 设计系统与多端一致性", "kr": "对齐真实 macOS 客户端与 Android APK 控件树视觉规范", "owner": "苏婉清", "status": "进行中", "priority": "P1", "progress": 88, "due": "2026-12-11"},
        ]
    }, ensure_ascii=False)

    docs = [
        (
            "doc_arch_v2",
            "三端同源协同架构设计规范 v2.1",
            "doc",
            "doc",
            "我的文档库",
            1004,
            "## 1. 设计目标\n\n让同一套数字工作空间在 **Web 网页端**、**macOS 桌面客户端**、**iOS/Android 手机 App** 三个表面上各自保持原生交互形态，同时共用唯一一份确定性 SQLite 状态内核。\n\n> 核心原则：先以 Web 端为权威状态与交互内核，再按原生客户端交互规范向桌面端与手机端投影，三端实时零刷新同步。\n\n## 2. 三端核心界面分工\n\n- **Web 端（1440px）**：156px 经典蓝灰主导航栏，完整三栏消息、云文档表格视图、周视图日历与任务列表。\n- **macOS 桌面端（1220px）**：60px 极简图标侧栏 + 一体化原生标题栏 + **聊天右侧分屏直编云文档** + 一键浅/深色模式。\n- **手机 App 端（390px）**：底部 5 Tab 导航，拇指友好单手操作，支持移动审批秒批、快捷日程 RSVP 与随时随地回复群消息。\n\n## 3. 确定性重置协议\n\n任意时刻调用 `POST /_reset`，三端数据库字节级恢复到初始种子快照，确保评测完全可复现。\n\n- [x] 通过 `preflight_reset.py` 两次连续字节级一致校验\n- [ ] 完成 50 条跨端长程任务基准入库",
            1, 1, 1, now - 86400 * 6, now - 1600,
        ),
        (
            "doc_okrs_q4",
            "星辰研究院 2026 Q4 OKR 总表",
            "sheet",
            "sheet",
            "知识库 · 团队管理",
            1003,
            bitable_okr_payload,
            1, 1, 1, now - 86400 * 10, now - 9800,
        ),
        (
            "doc_launch_blog",
            "2026 Q4 评测基准发布稿（终审版）",
            "doc",
            "doc",
            "知识库 · 论文发布",
            1006,
            "## 核心结论\n\n通过「单状态内核 × 多表面投影」范式，构建一个包含 Web、桌面端、手机端的三端协同沙盒，耗时从数天缩短至小时级。\n\n## 实测对比指标\n\n- **状态一致性**：跨端 6 向写入 100% 实时一致，零延迟落盘。\n- **表面真实度**：基于真机 Electron CDP 与 Android APK 控件树校准布局结构。\n- **任务覆盖面**：覆盖即时沟通、文档协作、多维表格、日程排期、任务看板与流程审批高频办公闭环。",
            1, 1, 1, now - 86400 * 4, now - 900,
        ),
        (
            "doc_weekly_1208",
            "多端智能体周报 · 2026-W49",
            "doc",
            "doc",
            "我的文档库",
            1001,
            "## 本周进展\n\n- 完成 B 站三端同源原型并通过全链路自动化验证。\n- 完成飞书三端办公套件深度升级，支持斜杠命令、多维表格与话题串回复。\n\n## 下周计划\n\n- [ ] 补充 20 条跨端复杂协同任务（如「手机收消息 → 桌面改文档 → Web 审审批」）\n- [ ] 接入自动化评分脚本与轨迹回放面板",
            0, 1, 1, now - 86400 * 2, now - 3400,
        ),
        (
            "doc_meeting_notes",
            "智能纪要：三端联调评审会（12月8日）",
            "minutes",
            "minutes",
            "智能纪要",
            1003,
            "## 会议要点\n\n- 确认桌面端聊天窗支持右侧直接分屏打开共享云文档，减少窗口切换。\n- 确认审批流与多维表格状态变更后自动回推卡片到机器人会话。\n\n## 待办结论\n\n- [x] 林知夏：完成飞书三端工作台联调验收\n- [ ] 陆景行：准备 8 卡评测节点压测环境",
            0, 0, 1, now - 86400, now - 5400,
        ),
        (
            "doc_onboarding",
            "新同学入职与开发环境指南",
            "wiki",
            "wiki",
            "知识库 · 研发规范",
            1005,
            "## 1. 环境准备\n\n- Python 3.12+ / Node 22+ / Playwright Chromium。\n- 克隆主仓库后运行 `python app.py` 即可在本地启动完整三端同源沙盒。\n\n## 2. 常用命令\n\n- `POST /_reset`：一键还原数据库初始状态。\n- `GET /triple`：打开 Web × Desktop × Mobile 三端同屏工作台。",
            0, 0, 1, now - 86400 * 14, now - 40000,
        ),
    ]
    conn.executemany(
        """INSERT INTO docs(
            id, title, doc_type, icon, folder, owner_uid, content,
            is_pinned, is_starred, is_shared, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        docs,
    )

    doc_comments = [
        ("doc_arch_v2", 1002, "聊天右侧分屏直编云文档", "这个桌面端专属交互太加分了，建议默认把群里分享的文档卡片点击行为绑定到右侧分屏！", 0, now - 1200),
        ("doc_arch_v2", 1003, "确定性重置协议", "已验证 SQLite 原子替换耗时 < 5ms，满足高频评测循环要求。", 0, now - 800),
        ("doc_launch_blog", 1001, "实测对比指标", "可以把三端同屏截图放进发布稿 Figure 2，视觉冲击力非常强。", 0, now - 500),
    ]
    conn.executemany(
        "INSERT INTO doc_comments(doc_id, author_uid, quote, content, is_resolved, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        doc_comments,
    )

    # 5. Calendar Events (Week of 2026-12-06 Sunday .. 2026-12-12 Saturday; Today = 2026-12-08 Tue)
    events = [
        ("每周基础模型例会", "2026-12-07", 10.0, 11.5, "云端会议室 A", "研发主日历", "#3370FF", 1003, "同步本周评测榜单与训练指标。", "accepted", json.dumps([1001, 1002, 1003, 1005]), now - 86400),
        ("飞书三端同源架构评审", "2026-12-08", 10.0, 11.5, "启明星会议室 3F", "研发主日历", "#3370FF", 1001, "核对 Web / Desktop / Mobile 三端界面差异与共享数据库 Schema。", "accepted", json.dumps([1001, 1002, 1004]), now - 43200),
        ("三端联调与跨端同步验收", "2026-12-08", 15.0, 16.5, "启明星会议室 3F", "研发主日历", "#00A870", 1005, "现场演示手机发消息、桌面改文档、Web 批审批全链路。", "accepted", json.dumps([1001, 1002, 1003, 1004, 1005]), now - 21600),
        ("设计系统 Dark Mode 走查", "2026-12-08", 17.5, 18.5, "飞书视频会议", "设计评审", "#7A5AF8", 1004, "核对桌面端深色模式对比度与图标一致性。", "tentative", json.dumps([1001, 1004]), now - 10800),
        ("Q4 发布博客终审定稿会", "2026-12-09", 14.0, 15.5, "北极星会议室 5F", "项目日程", "#F56A00", 1006, "确定最终配图、表格数字与发布时间。", "accepted", json.dumps([1001, 1004, 1006]), now - 7200),
        ("Personal Agent 评测集标注对齐", "2026-12-10", 11.0, 12.0, "飞书视频会议", "研发主日历", "#3370FF", 1002, "评审 20 条跨端多步评测任务黄金轨迹。", "pending", json.dumps([1001, 1002]), now - 5400),
        ("算力集群扩容方案复核", "2026-12-11", 16.0, 17.0, "启明星会议室 3F", "运维排期", "#0099CC", 1005, "确认 8 卡节点上线窗口与监控告警阈值。", "accepted", json.dumps([1001, 1003, 1005]), now - 3600),
    ]
    conn.executemany(
        """INSERT INTO calendar_events(
            title, day_str, start_hour, end_hour, location, calendar_name,
            color, organizer_uid, description, rsvp_status, attendees_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        events,
    )

    # 6. Tasks (Grouped List & Kanban)
    tasks = [
        ("完成飞书三端同源核心模块构建与联调", "Q4 重点专项", "doing", "P0", 1001, 1003, "2026-12-09", "包含 Web / macOS Desktop / Mobile App 及 /triple 实时同步工作台。", now - 14400, now - 1200),
        ("核对桌面端深色模式与分屏文档交互体验", "Q4 重点专项", "todo", "P1", 1001, 1004, "2026-12-10", "确保桌面端点击群内文档卡片可直接右侧分屏协作编辑。", now - 10800, now - 10800),
        ("审批 8 卡 A100 评测沙盒扩容配额申请", "审批与运维", "todo", "P0", 1001, 1005, "2026-12-08", "关联审批单 AP-2026-081。", now - 7200, now - 7200),
        ("编写 10 条跨端协同 Agent 评测用例", "评测基准", "doing", "P1", 1002, 1001, "2026-12-11", "覆盖手机发起 → 桌面审阅 → Web 归档完整链路。", now - 20000, now - 3600),
        ("整理 Q4 技术发布博客配图与实验数据表", "论文与博客", "todo", "P1", 1006, 1001, "2026-12-09", "导出高清三端同屏效果图。", now - 18000, now - 9000),
        ("B 站三端同源全路由自动化与 /_reset 验收", "Q4 重点专项", "done", "P0", 1001, 1003, "2026-12-08", "全部路由 200，三端零刷新弹幕与三连同步 100% 通过。", now - 86400, now - 3600),
        ("搭建 Android 13 ARM64 本地真机采集流水线", "基础设施", "done", "P1", 1005, 1003, "2026-12-07", "支持 5 秒冷启动与 uiautomator XML 导出。", now - 86400 * 2, now - 43200),
    ]
    conn.executemany(
        """INSERT INTO tasks(
            title, list_name, status, priority, assignee_uid, creator_uid,
            due_date, description, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        tasks,
    )

    # 7. Approvals (Pending + Historical)
    approvals = [
        ("AP-2026-081", "算力配额", "多端评测并发沙盒节点扩容（8 卡 A100）", 1005, 1001, "¥12,800 / 月", "用于下周 Q4 多端 Agent 并发基准跑分，预计使用周期 30 天。", "pending", "", now - 4200, now - 4200),
        ("AP-2026-082", "采购报销", "测试用真机设备采购（iPhone 16 + Android 测试机）", 1002, 1001, "¥9,498", "补充移动端真机视觉回归对比设备。", "pending", "", now - 2600, now - 2600),
        ("AP-2026-079", "差旅申请", "上海学术研讨会差旅与住宿申请", 1001, 1003, "¥3,200", "12月15日-12月17日参加多模态智能体研讨会并做报告。", "approved", "同意，祝汇报顺利！", now - 86400 * 2, now - 43200),
        ("AP-2026-076", "请假申请", "年假申请（12月18日，1天）", 1004, 1001, "1 天", "个人事务安排，工作已交接沈墨涵。", "approved", "已批准，注意休息。", now - 86400 * 3, now - 86400),
    ]
    conn.executemany(
        """INSERT INTO approvals(
            code, category, title, applicant_uid, approver_uid, amount,
            detail, status, decision_note, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        approvals,
    )

    # 8. Feishu Mail (收件箱 / 已发送)
    mails = [
        ("inbox", "周明远", "zhoumingyuan@starlab.ai", "linzhixia@starlab.ai", "【周会纪要】Q4 三端同源环境上线与评测排期", "各位同事，附件为本周架构评审纪要与 8 卡评测节点扩容进度...", "各位同事：\n\n本周我们完成了 B 站与飞书两套三端同源沙盒的零刷新协同升级，并全部通过了字节级 `/_reset` 校验。\n\n下周重点：\n1. 推进 50 条跨端多步任务基准入库；\n2. 完成 8 卡 A100 节点扩容与并发稳定性压测。\n\n—— 周明远", 1, 1, now - 2400),
        ("inbox", "OpenBench 组委会", "chair@openbench.org", "linzhixia@starlab.ai", "Re: 多端智能体评测沙盒投稿补充材料确认", "感谢提交！您的补充材料与可复现验证脚本已通过初审...", "林老师您好：\n\n您提交的三端同源沙盒复现脚本与确定性校验报告已通过技术委员会初审。如需更新最新截图或基准表，请于 12 月 12 日 23:59 前回复本邮件。\n\n祝好，\nOpenBench 组委会", 1, 0, now - 14400),
        ("inbox", "苏婉清", "suwanqing@starlab.ai", "linzhixia@starlab.ai", "Universe Design 多端矢量图标与深色模式验收清单", "整理了 Web / macOS Desktop / Mobile App 的最终视觉走查项...", "知夏：\n\n我把三端视觉走查清单发到云文档了，确认了全站零杂散系统 Emoji、多维表格状态标签与日历月历对齐。\n\n—— 婉清", 0, 1, now - 43200),
        ("sent", "林知夏", "linzhixia@starlab.ai", "all@starlab.ai", "关于启动星辰研究院三端协同联调周的通知", "请各组同学今天 15:00 准时参加启明星会议室 3F 联调评审...", "各位同学：\n\n今天 15:00 在启明星会议室 3F 进行三端同源协同联调验收，请提前在飞书日历确认 RSVP 并审阅《三端同源协同架构设计规范 v2.1》。\n\n—— 林知夏", 0, 0, now - 86400),
    ]
    conn.executemany(
        """INSERT INTO mails(
            folder, sender_name, sender_email, recipient_email, subject,
            preview, body, is_unread, is_starred, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        mails,
    )

    # 9. Feishu Video Meetings (视频会议)
    meetings = [
        ("839-402-918", "三端联调与跨端同步验收", 1005, "live", "今天 15:00 – 16:30", 90, json.dumps([1001, 1002, 1003, 1004, 1005]), now - 3600),
        ("512-774-205", "设计系统 Dark Mode 走查", 1004, "scheduled", "今天 17:30 – 18:30", 60, json.dumps([1001, 1004]), now - 7200),
        ("620-189-334", "Personal Agent 评测集标注对齐", 1002, "scheduled", "周四 11:00 – 12:00", 60, json.dumps([1001, 1002, 1007]), now - 14400),
        ("409-318-771", "每周基础模型例会（已结束 · 含智能纪要）", 1003, "ended", "周一 10:00 – 11:30", 90, json.dumps([1001, 1002, 1003, 1005]), now - 86400),
    ]
    conn.executemany(
        """INSERT INTO meetings(
            code, title, host_uid, status, start_label, duration_min, participants_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        meetings,
    )

    conn.commit()
    conn.close()
    os.replace(tmp_db, SEED_DB)
    shutil.copy2(SEED_DB, RUNTIME_DB)
    return SEED_DB


def ensure_runtime_db() -> Path:
    if not SEED_DB.is_file():
        build_seed_db(force=True)
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    if not RUNTIME_DB.is_file():
        shutil.copy2(SEED_DB, RUNTIME_DB)
    return RUNTIME_DB


def reset_runtime_db() -> str:
    ensure_runtime_db()
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    for suffix in ("-wal", "-shm"):
        extra = Path(str(RUNTIME_DB) + suffix)
        if extra.exists():
            extra.unlink()
    tmp = RUNTIME_DIR / f".app.db.reset.{os.getpid()}"
    shutil.copy2(SEED_DB, tmp)
    os.replace(tmp, RUNTIME_DB)
    return hashlib.sha256(RUNTIME_DB.read_bytes()).hexdigest()


def get_conn() -> sqlite3.Connection:
    ensure_runtime_db()
    conn = sqlite3.connect(RUNTIME_DB, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def record_sync_event(
    conn: sqlite3.Connection,
    surface: str,
    module: str,
    action: str,
    detail: str,
    entity_id: str | None = None,
    uid: int = 0,
) -> None:
    conn.execute(
        """INSERT INTO sync_events(surface, module, action, detail, entity_id, uid, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (surface or "web", module, action, detail[:120], str(entity_id) if entity_id is not None else None, int(uid), int(time.time())),
    )


if __name__ == "__main__":
    p = build_seed_db(force=True)
    print(f"Built deterministic seed DB: {p} ({p.stat().st_size} bytes, sha256={hashlib.sha256(p.read_bytes()).hexdigest()[:16]})")
