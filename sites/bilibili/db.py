"""Multi-user SQLite database layer with deterministic byte-identical reset for Bilibili."""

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

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parent
SEED_DIR = ROOT / "instance_seed"
RUNTIME_DIR = ROOT / "instance"
SEED_DB = SEED_DIR / "seed.db"
RUNTIME_DB = RUNTIME_DIR / "app.db"
MANIFEST_PATH = ROOT / "seed_manifest.json"

DEFAULT_ACTIVE_UID = 354672109
ALT_USER_UID = 354672110

SCHEMA_SQL = """
PRAGMA foreign_keys = OFF;

CREATE TABLE IF NOT EXISTS users (
    uid INTEGER PRIMARY KEY,
    username TEXT UNIQUE,
    phone TEXT UNIQUE,
    password_hash TEXT NOT NULL DEFAULT '',
    uname TEXT NOT NULL,
    avatar TEXT NOT NULL,
    level INTEGER NOT NULL DEFAULT 5,
    coins INTEGER NOT NULL DEFAULT 50,
    b_coins INTEGER NOT NULL DEFAULT 6,
    is_vip INTEGER NOT NULL DEFAULT 0,
    vip_label TEXT NOT NULL DEFAULT '',
    bio TEXT NOT NULL DEFAULT '',
    follower_count INTEGER NOT NULL DEFAULT 0,
    is_creator INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    uid INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS videos (
    bvid TEXT PRIMARY KEY,
    aid INTEGER NOT NULL DEFAULT 0,
    cid INTEGER NOT NULL DEFAULT 0,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    channel TEXT NOT NULL,
    tname TEXT NOT NULL DEFAULT '',
    duration INTEGER NOT NULL DEFAULT 180,
    pubdate INTEGER NOT NULL,
    cover TEXT NOT NULL,
    owner_mid INTEGER NOT NULL,
    owner_name TEXT NOT NULL,
    owner_avatar TEXT NOT NULL,
    views INTEGER NOT NULL DEFAULT 0,
    danmaku_count INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    coins INTEGER NOT NULL DEFAULT 0,
    favorites INTEGER NOT NULL DEFAULT 0,
    shares INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS video_frames (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bvid TEXT NOT NULL,
    seq INTEGER NOT NULL,
    time_sec INTEGER NOT NULL,
    src TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_video_frames_bvid ON video_frames(bvid, seq);

CREATE TABLE IF NOT EXISTS danmaku (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bvid TEXT NOT NULL,
    time_sec INTEGER NOT NULL DEFAULT 0,
    text TEXT NOT NULL,
    color TEXT NOT NULL DEFAULT '#ffffff',
    mode TEXT NOT NULL DEFAULT 'scroll',
    author_uid INTEGER NOT NULL DEFAULT 0,
    author TEXT NOT NULL DEFAULT '用户',
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_danmaku_bvid ON danmaku(bvid, time_sec);

CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bvid TEXT NOT NULL,
    parent_id INTEGER DEFAULT NULL,
    author_uid INTEGER NOT NULL DEFAULT 0,
    author TEXT NOT NULL,
    author_avatar TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    likes INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_comments_bvid ON comments(bvid, created_at DESC);

CREATE TABLE IF NOT EXISTS comment_likes (
    uid INTEGER NOT NULL,
    comment_id INTEGER NOT NULL,
    PRIMARY KEY (uid, comment_id)
);

CREATE TABLE IF NOT EXISTS user_video_actions (
    uid INTEGER NOT NULL,
    bvid TEXT NOT NULL,
    is_liked INTEGER NOT NULL DEFAULT 0,
    coin_count INTEGER NOT NULL DEFAULT 0,
    is_favorited INTEGER NOT NULL DEFAULT 0,
    is_watch_later INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (uid, bvid)
);

CREATE TABLE IF NOT EXISTS favorite_folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid INTEGER NOT NULL,
    name TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS favorite_items (
    folder_id INTEGER NOT NULL,
    uid INTEGER NOT NULL,
    bvid TEXT NOT NULL,
    added_at INTEGER NOT NULL,
    PRIMARY KEY (folder_id, bvid)
);

CREATE TABLE IF NOT EXISTS follows (
    follower_uid INTEGER NOT NULL,
    target_uid INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (follower_uid, target_uid)
);

CREATE TABLE IF NOT EXISTS watch_history (
    uid INTEGER NOT NULL,
    bvid TEXT NOT NULL,
    last_sec INTEGER NOT NULL DEFAULT 0,
    watched_at INTEGER NOT NULL,
    PRIMARY KEY (uid, bvid)
);

CREATE TABLE IF NOT EXISTS dynamics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid INTEGER NOT NULL,
    content TEXT NOT NULL,
    bvid TEXT DEFAULT NULL,
    likes INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS dynamic_likes (
    uid INTEGER NOT NULL,
    dynamic_id INTEGER NOT NULL,
    PRIMARY KEY (uid, dynamic_id)
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_uid INTEGER NOT NULL,
    receiver_uid INTEGER NOT NULL,
    category TEXT NOT NULL DEFAULT 'chat',
    content TEXT NOT NULL,
    related_bvid TEXT DEFAULT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS hot_searches (
    rank INTEGER PRIMARY KEY,
    keyword TEXT NOT NULL,
    badge TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS search_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid INTEGER NOT NULL,
    keyword TEXT NOT NULL,
    searched_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS offline_caches (
    uid INTEGER NOT NULL,
    bvid TEXT NOT NULL,
    quality TEXT NOT NULL DEFAULT '1080P 高清',
    size_mb INTEGER NOT NULL DEFAULT 64,
    surface TEXT NOT NULL DEFAULT 'desktop',
    cached_at INTEGER NOT NULL,
    PRIMARY KEY (uid, bvid)
);

CREATE TABLE IF NOT EXISTS sync_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    surface TEXT NOT NULL DEFAULT 'web',
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    bvid TEXT DEFAULT NULL,
    uid INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS wallet_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'recharge',
    amount INTEGER NOT NULL DEFAULT 0,
    title TEXT NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS live_danmaku (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id TEXT NOT NULL,
    uid INTEGER NOT NULL DEFAULT 0,
    author TEXT NOT NULL,
    content TEXT NOT NULL,
    gift_name TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_live_danmaku_room ON live_danmaku(room_id, id DESC);

CREATE TABLE IF NOT EXISTS judgement_votes (
    case_id TEXT NOT NULL,
    uid INTEGER NOT NULL,
    verdict TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (case_id, uid)
);
CREATE TABLE IF NOT EXISTS charity_donations (
 id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, project_id TEXT NOT NULL, coins INTEGER NOT NULL DEFAULT 1, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS live_host_rooms (
 uid INTEGER PRIMARY KEY, room_id TEXT UNIQUE NOT NULL, title TEXT NOT NULL, area TEXT NOT NULL DEFAULT '娱乐'
);
CREATE TABLE IF NOT EXISTS opus_posts (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL, avatar TEXT NOT NULL,
 date TEXT NOT NULL, cover TEXT NOT NULL, bvid TEXT NOT NULL, paragraphs TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS opus_likes (
 opus_id TEXT NOT NULL REFERENCES opus_posts(id), uid INTEGER NOT NULL, PRIMARY KEY(opus_id,uid)
);
CREATE TABLE IF NOT EXISTS opus_comments (
 id INTEGER PRIMARY KEY, opus_id TEXT NOT NULL REFERENCES opus_posts(id), uid INTEGER NOT NULL,
 content TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS manga_shelf (
 uid INTEGER NOT NULL, mc_id TEXT NOT NULL, chapter INTEGER NOT NULL DEFAULT 1,
 updated_at INTEGER NOT NULL, PRIMARY KEY(uid,mc_id)
);
CREATE TABLE IF NOT EXISTS account_quiz (
 uid INTEGER PRIMARY KEY, score INTEGER NOT NULL, completed_at INTEGER NOT NULL
);

"""


def hash_password(raw: str) -> str:
    return hashlib.sha256(f"bili-local-salt-v1:{raw}".encode("utf-8")).hexdigest()


def verify_password(raw: str, stored_hash: str) -> bool:
    return bool(stored_hash) and secrets.compare_digest(hash_password(raw), stored_hash)


def _ensure_user_avatars() -> None:
    avatars_dir = ROOT / "static" / "avatars"
    avatars_dir.mkdir(parents=True, exist_ok=True)
    specs = [
        ("user_default.jpg", (0, 174, 236), (255, 255, 255)),
        ("user_alt.jpg", (251, 114, 153), (255, 255, 255)),
    ]
    for fname, bg, fg in specs:
        p = avatars_dir / fname
        if p.is_file():
            continue
        im = Image.new("RGB", (128, 128), bg)
        draw = ImageDraw.Draw(im)
        # Clean stylized Bilibili TV silhouette avatar
        draw.rounded_rectangle([24, 38, 104, 96], radius=14, outline=fg, width=5)
        draw.line([44, 24, 56, 38], fill=fg, width=5)
        draw.line([84, 24, 72, 38], fill=fg, width=5)
        draw.ellipse([44, 58, 54, 68], fill=fg)
        draw.ellipse([74, 58, 84, 68], fill=fg)
        draw.arc([52, 68, 76, 84], start=15, end=165, fill=fg, width=4)
        im.save(p, "JPEG", quality=90)


# Synthetic fixture engagement: captured text is retained; missing rows use
# SHA-256 of BVID + field label. No process RNG, hash(), or wall-clock seed.
CHANNEL_DISCUSSIONS = {
    '动画': ('作画|分镜|角色表情', ('这帧可以当壁纸', '动作衔接好流畅', '这个表情太传神了', '背景也有好多细节', '再看一遍分镜'), ('角色动作和情绪是连起来的，暂停看才发现这么多细节。', '喜欢这种用画面交代信息的方式，不用把台词说满。', '想看一期分镜拆解，尤其是镜头之间怎么衔接。')),
    '游戏': ('操作|路线|节奏', ('这波操作学到了', '走位有东西', '原来还能这样处理', '细节决定成败', '这一段值得慢放'), ('我自己打的时候总在这里着急，看完想换个思路试试。', '路线选择比单纯拼操作更关键，前面的准备很有用。', '想问问不同配置下，这个打法需要怎么调整？')),
    '鬼畜': ('卡点|音轨|素材', ('节奏刻进DNA了', '这个卡点离谱', '居然接得上', '脑子里开始循环了', '音轨剪得真细'), ('素材之间的衔接太自然了，听第二遍才发现转场。', '最好笑的是停顿，节奏再快一点反而没这个效果。', '戴耳机能听出好多小音效，建议再听一遍。')),
    '音乐': ('编曲|音色|旋律', ('耳机党集合', '这个音色好舒服', '旋律留在脑子里了', '和声进来那下好听', '忍不住跟着打拍子'), ('人声和伴奏的层次很清楚，耳机听感比外放更好。', '喜欢这里的留白，情绪不用一直推到最高。', '希望有机会聊聊编曲思路，尤其是音色的选择。')),
    '舞蹈': ('动作|重心|卡点', ('卡点好准', '这个重心控制', '动作干净利落', '表情管理也在线', '已经开始跟着比划了'), ('看起来轻松，自己跟着做才知道重心有多难控制。', '镜头和动作配合得挺好，能看清整个动作路线。', '希望出个慢速拆解，手脚一起动就跟不上了。')),
    '影视': ('镜头|人物动机|叙事', ('这个镜头有意思', '人物眼神有戏', '前后呼应了', '台词值得琢磨', '配乐刚刚好'), ('第一遍跟着情节走，第二遍才注意到人物的选择。', '这里的镜头和台词提供了不同的信息，值得回看。', '我对人物动机有点不同理解，可能得结合前后的情境。')),
    '娱乐': ('剪辑|互动|节奏', ('这个反应太真实', '笑着看完了', '剪辑节奏很舒服', '突然被戳中了', '这段可以反复看'), ('最喜欢自然的互动，不用刻意强调也能让人笑出来。', '有些小细节第一遍没注意，评论区提醒后又回去看了。', '这个节奏适合下班后看，轻轻松松看完一整条。')),
    '知识': ('例子|推理|背景', ('这个例子好懂', '原来是这样串起来的', '先记下来', '思路逐渐清晰', '这里值得暂停想想'), ('例子把抽象的部分串起来了，不过适用条件也要一起记。', '我试着用自己的话复述了一遍，才知道哪里没理解透。', '想继续读相关资料，能补一份参考书或出处吗？')),
    '科技数码': ('测试|使用场景|体验', ('这个对比很直观', '日常体验更重要', '参数之外还有细节', '等一个长期体验', '这个场景我也常用'), ('对我来说日常场景比单项参数更有参考价值，感谢把过程展示出来。', '如果环境换一下，结果会不会有变化？想看更多条件下的对比。', '希望后续再聊聊长期使用，刚上手和用久了感受可能不一样。')),
    '资讯': ('时间线|信息来源|背景', ('时间线理清了', '还要继续关注后续', '背景补充很有用', '先把信息看完整', '等进一步消息'), ('把背景和时间线放在一起看，比只看一个片段清楚多了。', '希望后续有更新也能补上，现阶段还是结合来源看。', '评论区讨论时最好带上出处，方便大家核对上下文。')),
    '美食': ('火候|调味|做法', ('隔着屏幕都饿了', '这个火候记住了', '下次买菜安排上', '调味顺序有讲究', '端着碗来看了'), ('步骤讲得清楚，准备按家里两个人的量试一下。', '家用灶火力不一样，我做的时候可能得多观察状态。', '想问某种材料买不到时，有没有口味接近的替代方案？')),
    '小剧场': ('伏笔|人物|反转', ('前面原来有伏笔', '表情已经说明一切', '没想到会这么接', '代入感来了', '回头再看开头'), ('回看开头才发现早就埋了线索，第一次完全没注意。', '人物的反应比直接解释更有意思，留点空间挺好的。', '想看后续怎么接，希望人物的选择能和前面呼应。')),
    '汽车': ('驾驶感受|路况|空间', ('这个视角很直观', '路况也得一起看', '空间展示很实用', '日常通勤参考了', '想看长途表现'), ('这种实际使用场景比较有参考价值，参数表看不出全部体验。', '不同路况的感受应该差不少，想再看看日常通勤的表现。', '希望补充一下乘坐视角，家里人更关心舒适度和空间。')),
    '时尚美妆': ('配色|质感|搭配', ('配色好舒服', '细节一下不一样了', '这个思路可以试试', '自然光下更直观', '整体搭配有层次'), ('喜欢这种解释思路的方式，可以按自己的条件调整。', '不同光线下看起来会有区别，想看自然光下的效果。', '准备先用手头已有的东西试试，不一定要买完全同款。')),
    '体育运动': ('动作|发力|节奏', ('动作好稳', '这个发力看明白了', '节奏控制真好', '基础还是得练', '慢放再看一遍'), ('慢下来观察动作顺序，比直接照着速度模仿有帮助。', '我会先从自己能稳定完成的强度开始，动作质量更重要。', '想看常见错误的对比，知道哪里容易做错就更清楚了。')),
}
VIEWER_NAMES = ('路过的团子', '橘子汽水', '今天也想摸鱼', '小熊不熬夜', '云边的猫', '认真看完再说', '一只咸鱼', '半糖乌龙', '星河慢慢走', '周末观察员', '青柠气泡', '山间有风', '晚饭吃什么', '纸飞机同学', '豆沙包', '空想收藏家')


def _seed_number(bvid: str, label: str) -> int:
    return int.from_bytes(hashlib.sha256(f'{bvid}:{label}'.encode()).digest()[:8], 'big')


def _seed_engagement(conn, video, avatars, now):
    bvid = video['bvid']
    number = lambda label: _seed_number(bvid, label)
    topics, channel_dm, channel_comments = CHANNEL_DISCUSSIONS.get(video['channel'], CHANNEL_DISCUSSIONS['娱乐'])
    topics = topics.split('|')
    topic = topics[number('topic') % len(topics)]
    title = video['title'].strip()
    title = title if len(title) <= 24 else title[:23] + '…'
    owner = video['owner_name']
    dm_count = 16 + number('danmaku-count') % 9
    top_count = 6 + number('comment-count') % 5
    reply_count = 2 + number('reply-count') % 3
    end = max(20, int(video.get('duration', 180)) - 3)
    views = max(1, int(video.get('views') or 0))
    conn.execute('''UPDATE videos SET danmaku_count=?, likes=?, coins=?, favorites=? WHERE bvid=?''', (
        max(int(video.get('danmaku') or 0), dm_count, views // (80 + number('dm-ratio') % 120)),
        max(int(video.get('likes') or 0), 12 + views // (18 + number('like-ratio') % 22)),
        max(int(video.get('coins') or 0), 3 + views // (90 + number('coin-ratio') % 120)),
        max(int(video.get('favorites') or 0), 5 + views // (45 + number('fav-ratio') % 100)), bvid))

    frames = sorted(video.get('frames', []), key=lambda fr: fr['seq'])
    # Captured frames are retained. Missing footage falls back to the actual
    # cover, sampled at four timestamps; no unrelated or invented video images.
    while len(frames) < 4:
        i = len(frames)
        frames.append(dict(seq=max((f['seq'] for f in frames), default=-1) + 1,
                           time_sec=max(0, int(video.get('duration', 180)) - 1) * i // 4,
                           src=video['cover']))
    conn.executemany('INSERT INTO video_frames(bvid, seq, time_sec, src) VALUES (?, ?, ?, ?)',
                     [(bvid, fr['seq'], fr['time_sec'], fr['src']) for fr in frames])
    dm_pool = (*channel_dm, '前排坐好', '刚刚这里倒回去看了', '细节好多', '看完再来一遍',
               '这段我喜欢', '来了来了', '不知不觉看完了', '收藏慢慢看', '同感',
               f'{topic}这一段有意思', f'冲着《{title}》点进来的', f'{owner}这期用心了')
    captured_dm = video.get('danmaku_rows', [])
    colors = ('#ffffff', '#00aeec', '#fb7299', '#ffe135', '#66ff99')
    for i in range(dm_count):
        # Stratified timestamps retain a natural spread even on short clips.
        span = max(1, (end - 2) // dm_count)
        at = min(end, 2 + (end - 2) * i // dm_count + number(f'dm-time-{i}') % span)
        text = captured_dm[i]['text'] if i < len(captured_dm) else dm_pool[(i + number('dm-text')) % len(dm_pool)]
        if i >= dm_count - 2:
            text = dm_pool[-2 + (i - (dm_count - 2))]
        conn.execute('''INSERT INTO danmaku(bvid,time_sec,text,color,mode,author_uid,author,created_at)
                        VALUES (?,?,?,?,?,0,?,?)''',
                     (bvid, at, text, colors[(i + number('color')) % len(colors)],
                      ('top' if i % 9 == 0 else 'bottom' if i % 9 == 5 else 'scroll'),
                      VIEWER_NAMES[(i + number('dm-author')) % len(VIEWER_NAMES)], now - 7200 + i * 71))

    comment_pool = (*channel_comments,
        f'本来是被《{title}》这个标题吸引进来的，没想到{topic}的部分也值得细看。',
        f'{owner}这期的{topic}讲得挺清楚，想看这个方向的后续。',
        f'关于{topic}，我和前面几位的感受不太一样，准备回看一下再讨论。',
        f'把{topic}这部分收藏了，下次遇到类似内容可以拿来对照。',
        f'看到《{title}》想起之前看过的相关内容，放在一起对照很有意思。',
        f'先把这一期看完了，{topic}那里还想听听大家怎么理解。',
        f'给{owner}留个脚印，这个选题正好是最近在关注的。')
    captured_comments = video.get('comment_rows', [])
    parent_ids = []
    author_offset = number('comment-author')
    def insert_comment(i, content, likes, parent=None, captured=None):
        cm = captured or {}
        return conn.execute('''INSERT INTO comments(bvid,parent_id,author_uid,author,author_avatar,content,likes,created_at)
                               VALUES (?,?,?,?,?,?,?,?)''',
                            (bvid, parent, int(cm.get('author_uid', 0)),
                             cm.get('author') or VIEWER_NAMES[(author_offset + i) % len(VIEWER_NAMES)],
                             avatars[(author_offset + i) % len(avatars)], content, likes,
                             int(cm.get('created_at', now - 3600 + i * 113)))).lastrowid
    for i in range(top_count):
        cm = captured_comments[i] if i < len(captured_comments) else {}
        content = cm.get('content') or comment_pool[(i + number('comment-text')) % len(comment_pool)]
        likes = max(int(cm.get('likes', 0)), (top_count - i) ** 2 * (2 + number('hot-scale') % 9) + number(f'likes-{i}') % 8)
        parent_ids.append(insert_comment(i, content, likes, captured=cm))
    replies = (f'回复 @{VIEWER_NAMES[author_offset % len(VIEWER_NAMES)]}：我也是回看后才注意到{topic}的。',
               f'{topic}这一点可以结合前后一起看，单看一段感受不太一样。',
               f'同意先看完整段，我刚又把《{title}》翻回去看了一遍。',
               '谢谢补充，顺着这个思路再看就清楚多了。')
    for i in range(reply_count):
        # Keep first reply's mention correct even when the parent was captured.
        content = replies[i]
        parent = parent_ids[i % min(2, top_count)]
        if i == 0:
            author = conn.execute('SELECT author FROM comments WHERE id=?', (parent,)).fetchone()[0]
            content = f'回复 @{author}：我也是回看后才注意到{topic}的。'
        insert_comment(top_count + i, content, 1 + number(f'reply-likes-{i}') % 65, parent)


def build_seed_db(force: bool = False) -> Path:
    SEED_DIR.mkdir(parents=True, exist_ok=True)
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    if SEED_DB.is_file() and not force:
        return SEED_DB

    _ensure_user_avatars()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    videos = manifest.get("videos", [])
    captured_avatars = manifest.get("captured_up_avatars", [])
    for v in videos:
        uid_ava_rel = f"/static/avatars/{int(v['owner_mid'])}.jpg"
        if (ROOT / uid_ava_rel.lstrip("/")).is_file():
            v["owner_avatar"] = uid_ava_rel
            continue
        cur_ava = (v.get("owner_avatar") or "").strip()
        is_real_existing = (
            cur_ava.startswith("/static/avatars/")
            and not cur_ava.endswith(("user_default.jpg", "user_alt.jpg"))
            and (ROOT / cur_ava.lstrip("/")).is_file()
        )
        if captured_avatars and not is_real_existing:
            v["owner_avatar"] = captured_avatars[int(v["owner_mid"]) % len(captured_avatars)]
    hot_searches = manifest.get("hot_searches", [])
    now = int(manifest.get("captured_at") or 1796860800)
    engagement_avatars = ["/static/avatars/" + p.name for p in sorted((ROOT / "static/avatars").glob("up_*.jpg"))]
    if not engagement_avatars:
        raise ValueError("Seed engagement requires captured static/avatars/up_*.jpg assets")

    tmp_db = SEED_DIR / ".seed.db.tmp"
    if tmp_db.exists():
        tmp_db.unlink()

    conn = sqlite3.connect(tmp_db)
    conn.executescript(SCHEMA_SQL)

    # 1. Seed two realistic local logged-in accounts (primary default + alternate for multi-user/auth testing)
    seed_users = [
        (
            DEFAULT_ACTIVE_UID,
            "qingkong",
            "13800138001",
            hash_password("bili2026"),
            "青空旅人",
            "/static/avatars/user_default.jpg",
            5,
            50,
            6,
            1,
            "年度大会员",
            "记录日常与喜欢的好视频，欢迎交流～",
            128,
            0,
        ),
        (
            ALT_USER_UID,
            "xinghai",
            "13800138002",
            hash_password("bili2026"),
            "星海观测者",
            "/static/avatars/user_alt.jpg",
            4,
            32,
            0,
            0,
            "",
            "科技、游戏与动画爱好者",
            45,
            0,
        ),
    ]
    conn.executemany(
        """INSERT INTO users(
            uid, username, phone, password_hash, uname, avatar, level, coins, b_coins,
            is_vip, vip_label, bio, follower_count, is_creator
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        seed_users,
    )

    conn.execute("INSERT INTO live_host_rooms VALUES (?, ?, ?, ?)", (DEFAULT_ACTIVE_UID, "local354672109", "青空旅人的直播间", "娱乐"))
    for idx, v in enumerate(videos[:5]):
        conn.execute("INSERT INTO opus_posts VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (str(1131342502318571528 + idx), v["title"], v["owner_name"], v["owner_avatar"], "2026-12-09",
             v["cover"], v["bvid"], json.dumps([v.get("desc") or v["title"], "欢迎在评论区交流观看感受。"], ensure_ascii=False)))

    # 2. Seed all video UP主 accounts into users table so /space/<uid> works for every creator
    seen_creators: set[int] = {DEFAULT_ACTIVE_UID, ALT_USER_UID}
    for v in videos:
        mid = int(v["owner_mid"])
        if mid in seen_creators:
            continue
        seen_creators.add(mid)
        conn.execute(
            """INSERT INTO users(
                uid, username, phone, password_hash, uname, avatar, level, coins, b_coins,
                is_vip, vip_label, bio, follower_count, is_creator
            ) VALUES (?, NULL, NULL, '', ?, ?, 6, 999, 0, 1, '知名UP主', ?, ?, 1)""",
            (
                mid,
                v["owner_name"],
                v["owner_avatar"],
                f"{v['channel']}区创作者 · 感谢每一位三连支持的小伙伴！",
                max(12000, int(v.get("views", 100000) // 4)),
            ),
        )

    # 3. Seed videos, 5-10s keyframes, danmaku, and comments
    for v in videos:
        conn.execute(
            """INSERT INTO videos(
                bvid, aid, cid, title, description, channel, tname, duration, pubdate,
                cover, owner_mid, owner_name, owner_avatar, views, danmaku_count,
                likes, coins, favorites, shares
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                v["bvid"],
                int(v.get("aid", 0)),
                int(v.get("cid", 0)),
                v["title"],
                v.get("desc", ""),
                v["channel"],
                v.get("tname", v["channel"]),
                int(v.get("duration", 180)),
                int(v.get("pubdate", now - 86400)),
                v["cover"],
                int(v["owner_mid"]),
                v["owner_name"],
                v["owner_avatar"],
                int(v.get("views", 100000)),
                int(v.get("danmaku", 500)),
                int(v.get("likes", 5000)),
                int(v.get("coins", 1000)),
                int(v.get("favorites", 1500)),
                int(v.get("shares", 300)),
            ),
        )
        _seed_engagement(conn, v, engagement_avatars, now)

    # 4. Seed default favorite folders for both accounts
    cur = conn.execute(
        "INSERT INTO favorite_folders(uid, name, is_default, created_at) VALUES (?, '默认收藏夹', 1, ?)",
        (DEFAULT_ACTIVE_UID, now - 86400 * 30),
    )
    default_folder_id = cur.lastrowid
    conn.execute(
        "INSERT INTO favorite_folders(uid, name, is_default, created_at) VALUES (?, '精选学习', 0, ?)",
        (DEFAULT_ACTIVE_UID, now - 86400 * 15),
    )
    conn.execute(
        "INSERT INTO favorite_folders(uid, name, is_default, created_at) VALUES (?, '默认收藏夹', 1, ?)",
        (ALT_USER_UID, now - 86400 * 20),
    )

    # 5. Seed realistic initial activity for default logged-in user (follows, favorites, watch history, dynamics, messages)
    if len(videos) >= 6:
        # Follow first 4 creators
        followed_mids: list[int] = []
        for v in videos[:6]:
            mid = int(v["owner_mid"])
            if mid not in followed_mids and len(followed_mids) < 4:
                followed_mids.append(mid)
                conn.execute(
                    "INSERT OR IGNORE INTO follows(follower_uid, target_uid, created_at) VALUES (?, ?, ?)",
                    (DEFAULT_ACTIVE_UID, mid, now - 86400 * 5),
                )
        # Seed 2 initial favorites + 1 watch later + 3 watch history items
        for i, v in enumerate(videos[:2]):
            conn.execute(
                "INSERT OR IGNORE INTO favorite_items(folder_id, uid, bvid, added_at) VALUES (?, ?, ?, ?)",
                (default_folder_id, DEFAULT_ACTIVE_UID, v["bvid"], now - 3600 * (i + 2)),
            )
            conn.execute(
                """INSERT INTO user_video_actions(uid, bvid, is_liked, coin_count, is_favorited, is_watch_later, updated_at)
                   VALUES (?, ?, 1, 0, 1, 0, ?)""",
                (DEFAULT_ACTIVE_UID, v["bvid"], now - 3600 * (i + 2)),
            )
        conn.execute(
            """INSERT INTO user_video_actions(uid, bvid, is_liked, coin_count, is_favorited, is_watch_later, updated_at)
               VALUES (?, ?, 0, 0, 0, 1, ?)""",
            (DEFAULT_ACTIVE_UID, videos[2]["bvid"], now - 5400),
        )
        for i, v in enumerate(videos[:3]):
            conn.execute(
                "INSERT OR IGNORE INTO watch_history(uid, bvid, last_sec, watched_at) VALUES (?, ?, ?, ?)",
                (DEFAULT_ACTIVE_UID, v["bvid"], min(45, max(10, int(v["duration"]) // 4)), now - 1800 * (i + 1)),
            )
        # Seed UP主 & user dynamics
        for i, v in enumerate(videos[:5]):
            conn.execute(
                "INSERT INTO dynamics(uid, content, bvid, likes, created_at) VALUES (?, ?, ?, ?, ?)",
                (
                    int(v["owner_mid"]),
                    f"新视频上线啦！{v['title']}，欢迎大家在评论区聊聊看法～",
                    v["bvid"],
                    max(42, int(v.get("likes", 500)) // 12),
                    now - 3600 * (i + 1),
                ),
            )
        conn.execute(
            "INSERT INTO dynamics(uid, content, bvid, likes, created_at) VALUES (?, ?, NULL, 12, ?)",
            (DEFAULT_ACTIVE_UID, "今天刷到了好几个宝藏视频，收藏夹又要满啦！", now - 7200),
        )
        # Seed realistic notifications & private chat messages
        seed_msgs = [
            (
                int(videos[0]["owner_mid"]),
                DEFAULT_ACTIVE_UID,
                "reply",
                f"回复了你的评论：「感谢支持！下期已经在剪辑中啦～」",
                videos[0]["bvid"],
                0,
                now - 1200,
            ),
            (
                ALT_USER_UID,
                DEFAULT_ACTIVE_UID,
                "like",
                "赞了你在视频下的评论",
                videos[1]["bvid"],
                0,
                now - 3400,
            ),
            (
                ALT_USER_UID,
                DEFAULT_ACTIVE_UID,
                "chat",
                "嗨！你昨天分享的那个视频太有意思了，后面还有推荐吗？",
                videos[0]["bvid"],
                0,
                now - 5200,
            ),
            (
                int(videos[1]["owner_mid"]),
                DEFAULT_ACTIVE_UID,
                "system",
                "你关注的 UP 主发布了新投稿，快去看看吧！",
                videos[1]["bvid"],
                1,
                now - 18000,
            ),
        ]
        conn.executemany(
            """INSERT INTO messages(sender_uid, receiver_uid, category, content, related_bvid, is_read, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            seed_msgs,
        )

    # 6. Seed hot searches & initial search history
    badges = ["热", "新", "热", "", "新", "", "", "", "", ""]
    for idx, kw in enumerate(hot_searches[:10], 1):
        conn.execute(
            "INSERT INTO hot_searches(rank, keyword, badge) VALUES (?, ?, ?)",
            (idx, kw, badges[idx - 1] if idx - 1 < len(badges) else ""),
        )
    for idx, kw in enumerate(hot_searches[:3]):
        conn.execute(
            "INSERT INTO search_history(uid, keyword, searched_at) VALUES (?, ?, ?)",
            (DEFAULT_ACTIVE_UID, kw, now - 3600 * (idx + 1)),
        )

    # 7. Seed 2 initial offline cached videos for Desktop/Mobile cache shelves
    if len(videos) >= 4:
        for idx, v in enumerate(videos[:2]):
            size_mb = max(28, min(420, int(v.get("duration", 180)) // 3))
            conn.execute(
                """INSERT OR IGNORE INTO offline_caches(uid, bvid, quality, size_mb, surface, cached_at)
                   VALUES (?, ?, '1080P 高清', ?, 'desktop', ?)""",
                (DEFAULT_ACTIVE_UID, v["bvid"], size_mb, now - 7200 * (idx + 1)),
            )

    # Seed wallet transactions & sample live danmaku deterministically
    for idx, (kind, amount, title) in enumerate([
        ("recharge", 6, "大会员月度赠送 B币券"),
        ("recharge", 15, "B币余额充值（支付宝）"),
        ("spend", -15, "开通年度大会员优惠抵扣"),
    ]):
        conn.execute(
            "INSERT INTO wallet_transactions(uid, kind, amount, title, created_at) VALUES (?, ?, ?, ?, ?)",
            (DEFAULT_ACTIVE_UID, kind, amount, title, now - 86400 * (idx + 1)),
        )

    for idx, (author, text, gift) in enumerate([
        ("星辰观众", "主播晚上好，今天这把稳了！", ""),
        ("深夜弹幕君", "666666 画质超清晰", ""),
        ("可乐加冰", "投喂了一个 小电视飞船 ×1", "小电视飞船"),
    ]):
        conn.execute(
            "INSERT INTO live_danmaku(room_id, uid, author, content, gift_name, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("default", ALT_USER_UID, author, text, gift, now - 180 * (idx + 1)),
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
    action: str,
    detail: str,
    *,
    bvid: str | None = None,
    uid: int = 0,
) -> int:
    """Append a cross-surface sync audit event inside an active SQLite transaction."""
    surf = (surface or "web").strip().lower()
    if surf not in ("web", "desktop", "mobile", "system"):
        surf = "web"
    cur = conn.execute(
        """INSERT INTO sync_events(surface, action, detail, bvid, uid, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (surf, action, detail[:160], bvid, int(uid or 0), int(time.time())),
    )
    return int(cur.lastrowid or 0)


if __name__ == "__main__":
    p = build_seed_db(force=True)
    print("Built seed DB:", p, "sha256:", hashlib.sha256(p.read_bytes()).hexdigest()[:16])
