"""Evidence-based BVID discovery over every captured route; no upstream requests.

Real baseline records are immutable; incomplete synthetic owners are removed. Provenance records
route and channel evidence; avatars are captured identities when matched and a
stable captured illustration otherwise (never claim an unmatched face is verified).
"""
from __future__ import annotations
import hashlib
import html
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from lxml import html as dom
from PIL import Image, ImageOps

CHANNELS = dict(douga='动画', game='游戏', kichiku='鬼畜', music='音乐', dance='舞蹈', cinephile='影视', ent='娱乐', knowledge='知识', tech='科技数码', information='资讯', food='美食', shortplay='小剧场', car='汽车', fashion='时尚美妆', sports='体育运动')
ALIASES = {'动画':'动画','番剧':'动画','国创':'动画','游戏':'游戏','鬼畜':'鬼畜','音乐':'音乐','舞蹈':'舞蹈','影视':'影视','电影':'影视','娱乐':'娱乐','生活':'娱乐','知识':'知识','科技':'科技数码','数码':'科技数码','资讯':'资讯','美食':'美食','小剧场':'小剧场','汽车':'汽车','时尚':'时尚美妆','运动':'体育运动'}
BV = re.compile(r'BV[0-9A-Za-z]{10}(?![0-9A-Za-z])')
UI_TITLES = frozenset({
    '首页', '登录', '注册', '立即下载', '稍后再看', '播放', '弹幕', '打开app',
    '相关推荐', 'play', '已失效视频', '视频已失效', '视频封面', '视频回顾', '亲证',
    '查看详情', '立即观看', '点击播放', '看mv', '播放mv', '观看mv', '更多',
    '详情', '展开', '收起', '关注', '分享', '收藏', '下载', '观看', '进入',
    '查看更多', '点击查看', '立即播放', '观看视频', '返回', '下一页', '上一页',
})

CAPTURE_TZ = timezone(timedelta(hours=8))


def real_owner(value):
    name = str(value or '').strip()
    return bool(name and name not in {'创作者', 'UP主'} and not name.endswith('精选UP')
                and 'redacted' not in name.casefold())


def parse_count(value):
    text = str(value if value is not None else '').strip().replace(',', '')
    match = re.fullmatch(r'(\d+(?:\.\d+)?)\s*([万亿]?)', text)
    return int(float(match[1]) * {'': 1, '万': 10000, '亿': 100000000}[match[2]]) if match else None


def parse_duration(value):
    text = str(value or '').strip()
    if re.fullmatch(r'\d+(?::\d{2}){1,2}', text):
        total = 0
        for part in text.split(':'):
            total = total * 60 + int(part)
        return total
    return int(text) if text.isdigit() else None


def parse_pubdate(value, captured_at):
    """Resolve relative labels against the route's frozen clock, in China time."""
    text = str(value or '').strip().lstrip('·').strip()
    if text.isdigit() and len(text) >= 9:
        return int(text)
    now = datetime.fromtimestamp(captured_at, CAPTURE_TZ)
    relative = re.fullmatch(r'(\d+)\s*(分钟|小时|天)前', text)
    if relative:
        return int(captured_at - int(relative[1]) * {'分钟': 60, '小时': 3600, '天': 86400}[relative[2]])
    relative = re.fullmatch(r'(今天|昨天|前天)(?:\s+(\d{1,2}):(\d{2}))?', text)
    if relative:
        day = now - timedelta(days={'今天': 0, '昨天': 1, '前天': 2}[relative[1]])
        return int(day.replace(hour=int(relative[2] or 0), minute=int(relative[3] or 0), second=0, microsecond=0).timestamp())
    match = re.fullmatch(r'(?:(\d{4})[年/-])?(\d{1,2})[月/-](\d{1,2})日?(?:\s+(\d{1,2}):(\d{2})(?::\d{2})?)?', text)
    if match:
        try:
            day = datetime(int(match[1] or now.year), int(match[2]), int(match[3]),
                           int(match[4] or 0), int(match[5] or 0), tzinfo=CAPTURE_TZ)
            if not match[1] and day > now:
                day = day.replace(year=day.year - 1)
            return int(day.timestamp())
        except ValueError:
            pass
    return None


def _class_nodes(node, token):
    return node.xpath('.//*[contains(concat(" ", normalize-space(@class), " "), $token)]', token=f' {token} ')


def _card_for(anchor, bvid):
    card = anchor
    for parent in list(anchor.iterancestors())[:6]:
        if parent.tag in {'body', 'html'}:
            break
        if set(BV.findall(' '.join(parent.xpath('.//a/@href')))) != {bvid}:
            break
        card = parent
    return card


def dom_card_metadata(card, captured_at):
    """Parse the home, channel, popular, search and creator card variants."""
    fields = {}
    def text(token):
        nodes = _class_nodes(card, token)
        return nodes[0].text_content().strip() if nodes else ''
    author_nodes = (_class_nodes(card, 'bili-video-card__author') or
                    _class_nodes(card, 'bili-video-card__info--author') or
                    _class_nodes(card, 'up-name__text') or _class_nodes(card, 'up-name'))
    date = text('bili-video-card__info--date')
    if author_nodes:
        author = author_nodes[0]
        name = author.text_content().strip()
        if ' · ' in name:
            name, date = name.rsplit(' · ', 1)
        if real_owner(name):
            fields['owner_name'] = name
        for node in [author, *author.iterancestors()]:
            uid = re.search(r'(?:space\.bilibili\.com/|/space/)(\d+)', node.get('href', ''))
            if uid:
                fields['owner_mid'] = int(uid[1]); break
            if node is card:
                break
    # Some home cards put the UID on an enclosing anchor rather than the name.
    if fields.get('owner_name') and 'owner_mid' not in fields:
        for a in card.xpath('.//a[contains(@href,"space.bilibili.com/")]'):
            uid = re.search(r'space\.bilibili\.com/(\d+)', a.get('href', ''))
            if uid and fields['owner_name'] in a.text_content():
                fields['owner_mid'] = int(uid[1]); break
    stats = [n.text_content().strip() for n in _class_nodes(card, 'bili-cover-card__stat')]
    if not stats:
        stats = [n.text_content().strip() for n in _class_nodes(card, 'bili-video-card__stats--text')]
    if not stats:
        stats = [n.text_content().strip() for n in _class_nodes(card, 'bili-video-card__stats--item')]
    if not stats:
        state = _class_nodes(card, 'detail-state')
        if state:
            stats = [n.text_content().strip() for n in _class_nodes(state[0], 'data-box')]
    if len(stats) == 1 and re.fullmatch(r'(?:\d+:){1,2}\d{2}/(?:\d+:){1,2}\d{2}', stats[0]):
        fields['duration'] = parse_duration(stats[0].split('/')[1])
        stats = []  # History progress is neither views nor publication time.
    for key, value in zip(('views', 'danmaku', 'duration'), stats):
        parsed = parse_duration(value) if key == 'duration' else parse_count(value)
        if parsed is not None:
            fields[key] = parsed
    for key, tokens in [('views', ('play-text',)), ('danmaku', ('like-text',)),
                        ('duration', ('bili-video-card__stats__duration', 'duration', 'length'))]:
        for token in tokens:
            parsed = (parse_duration if key == 'duration' else parse_count)(text(token))
            if parsed is not None:
                fields[key] = parsed; break
    if not date:
        date = text('bili-video-card__subtitle') or text('pubdate') or text('time')
    parsed = parse_pubdate(date, captured_at)
    if parsed is not None:
        fields['pubdate'] = parsed
    return fields


def xhr_video_metadata(row, captured_at):
    owner, stat = row.get('owner') or {}, row.get('stat') or {}
    result = {}
    name = next((x for x in (owner.get('name'), row.get('author'), row.get('uname')) if real_owner(x)), None)
    if name:
        result['owner_name'] = name
    mid = parse_count(owner.get('mid') or row.get('mid'))
    if mid:
        result['owner_mid'] = mid
    if owner.get('face') and 'redacted' not in owner['face']:
        result['owner_face'] = owner['face']
    for key, candidates in {
        'views': (stat.get('view'), row.get('view'), row.get('play')),
        'danmaku': (stat.get('danmaku'), row.get('danmaku'), row.get('video_review')),
        'duration': (row.get('duration'), row.get('length')),
        'pubdate': (row.get('pubdate'), row.get('created'), row.get('created_at')),
    }.items():
        for value in candidates:
            parsed = (parse_pubdate(value, captured_at) if key == 'pubdate' else
                      parse_duration(value) if key == 'duration' else parse_count(value))
            if parsed is not None:
                result[key] = parsed; break
    return result

def walk(obj):
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from walk(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from walk(value)

def clean_title(value):
    value = html.unescape(re.sub('<[^>]*>', '', str(value or ''))).strip()
    if not 2 <= len(value) <= 200 or re.fullmatch(r'[\d\W]+', value):
        return ''
    # Compare normalized button text, but retain genuine short titles (e.g. 初见).
    label = re.sub(r'[\s\W_]+', '', value).casefold()
    if label in UI_TITLES:
        return ''
    return value


def prune_dirty_videos(manifest, site):
    """Preserve baseline records verbatim; remove only rejected appended records.

    Delete only the removed records' covers, and only when no remaining manifest
    reference uses them. Never sweep unrelated static assets.
    """
    preserved = set(manifest.setdefault('preserved_seed_bvids', [v['bvid'] for v in manifest['videos']]))
    removed = [v for v in manifest['videos'] if v['bvid'] not in preserved and not clean_title(v['title'])]
    manifest['videos'] = [v for v in manifest['videos'] if v not in removed]
    references = json.dumps(manifest, ensure_ascii=False)
    covers = (Path(site) / 'static/covers').resolve()
    for video in removed:
        cover = video.get('cover', '')
        target = (Path(site) / cover.lstrip('/')).resolve()
        if cover and cover not in references and target.parent == covers and target.is_file():
            target.unlink()
    return removed

def channel_for(slug, row):
    name = str(row.get('pid_name_v2') or row.get('tname') or row.get('channel') or row.get('tag_name') or '')
    for word, channel in ALIASES.items():
        if word in name:
            return channel, 'metadata_partition'
    tid = int(row.get('tid') or row.get('typeid') or 0)
    for ids, channel in [({1,24,25,47,27},'动画'),({4,17,171,172,65,173,121,136},'游戏'),({3,28,31,30,59,193},'音乐'),({129,20,154,156},'舞蹈'),({119,22,26,126,216},'鬼畜'),({188,189,190,191},'科技数码'),({160,138,21,76},'娱乐'),({181,182,183,184,85,86},'影视'),({36,124,201,228,207,208,209,210},'知识'),({211,212,213,214,215},'美食'),({223},'汽车'),({155,157,158,159},'时尚美妆'),({234,235,236,237,238},'体育运动')]:
        if tid in ids:
            return channel, 'metadata_tid'
    m = re.match(r'(?:c|v)_([^_]+)', slug)
    if m and m[1] in CHANNELS:
        return CHANNELS[m[1]], 'source_channel_route'
    title = str(row.get('title') or '')
    patterns = [
        ('游戏', r'原神|明日方舟|第五人格|英雄联盟|王者荣耀|阴阳师|崩坏|鸣潮|绝区零|塞尔达|MC生存|我的世界|电竞|总决赛|GEN vs|BLG|游戏|实况|速通|战双|黑神话|GTA6|IVL|实机PV|S16夺冠'),
        ('舞蹈', r'宅舞|手势舞|舞蹈|舞团|编舞|运镜|翻跳|韩舞|热舞|小摇|摇摆|dance|Dance'),
        ('音乐', r'翻唱|演唱|歌手|演奏|歌曲|钢琴|吉他|KTV|音乐|歌曲串烧|声乐|乐队|MV|vocal|Vocal|VOCALOID|V家|洛天依|徵羽摩柯|星尘|初音未来|乐正绫|指弹|术力口|生贺曲'),
        ('鬼畜', r'鬼畜|音MAD|人力VOCALOID|抽象|野兽先辈'),
        ('影视', r'电影|影视|剧集|影评|票房|短片|观后感|奥斯卡|美剧|韩剧|日剧|电视剧|纪录片|乡村爱情|乡爱|谢广坤|谢永强|象牙山|终极三国|觉醒年代|呼延觉罗'),
        ('动画', r'动画|动漫|新番|国创|灵笼|番剧|二次元|作画|芙莉莲|牧神记|凡人修仙传'),
        ('科技数码', r'ChatGPT|AI|人工智能|手机|相机|数码|电脑|编程|Python|显卡|摄影|镜头|显示器|iPhone|苹果|华为|小米|科技|黑科技|硬件|机器人|开箱|DeepSeek|Agent|智能体|KNN|网页开发|PS教程|海报|构图|转场|剃须刀|火箭'),
        ('汽车', r'汽车|车评|试驾|新能源车|比亚迪|特斯拉|驾驶|跑车|电车|燃油车|小米SU|自驾'),
        ('美食', r'美食|食物|餐厅|做饭|下厨|炒饭|吃播|火锅|烤肉|家宴|厨师|蛋糕|面包|料理|牛排|吃遍|干饭|烧鹅|盒饭|嘎嘎乱吃'),
        ('时尚美妆', r'美妆|穿搭|护肤|化妆|眼罩|眼妆|口红|发型|时装|双眼皮|消肿|内裤|整容|上眼睑'),
        ('体育运动', r'足球|篮球|乒乓|网球|羽毛球|游泳|健身|奥运|世界杯|跑步|马拉松|运动|瑜伽|减脂|引体向上|哑铃'),
        ('资讯', r'新闻|反腐|外交|时政|央视|特朗普|普京|记者|警方|发布会|习近平|商务部|选举|国民党|民进党|五角大楼|APEC|BBC|航展|偷排|调查|遇害|总统|G20|当归|高校|落网'),
        ('知识', r'历史|科普|逻辑|推理|诗词|李白|宇宙|数学|物理|经济|人文|哲学|读书|学习|地理|化学|职场|李鸿章|养老金|国债|资治通鉴|高考|雅思|四六级|枕头|床垫|助眠|湿疹|药酒|苏东坡|诗歌|写作|罗翔|优绩主义|建模'),
        ('小剧场', r'小剧场|短剧|剧情|反转|演绎|情景剧'),
    ]
    for channel, pattern in patterns:
        if re.search(pattern,title): return channel, 'title_metadata_inference'
    space = re.fullmatch(r'space_(\d+)(?:_upload|_lists(?:_\d+)?|_channel_collectiond)?', slug)
    # Captured creator feeds have a stable editorial subject; favorites are excluded.
    creator_channels = {'79061224':'影视','946974':'科技数码','105022844':'游戏','456664753':'资讯','211381797':'舞蹈','15749227':'舞蹈','2016957':'舞蹈','483879799':'舞蹈','632887':'舞蹈','3707043928082866':'舞蹈','3493289000962756':'知识','34579852':'娱乐','15385187':'娱乐','3546765452118850':'舞蹈','3706942899882821':'舞蹈'}
    if space and space[1] in creator_channels:
        return creator_channels[space[1]], 'creator_route_inference'
    if slug.startswith('music_'): return '音乐', 'source_vertical_route'
    if slug.startswith(('anime','guochuang','bangumi')): return '动画', 'source_vertical_route'
    # Neutral feed entries lack a partition; retain the evidence gap explicitly.
    return '娱乐', 'general_entertainment_inference'

def compile_videos(capture_dir, site_dir, max_width=480, quality=80, avatar_limit=160):
    from capture_ingestor import normalize_asset_url, resolve_asset_entry
    routes = Path(capture_dir) / 'authorized-browser-export/routes'
    site = Path(site_dir)
    manifest_path = site / 'seed_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    before = {v['bvid']: v.copy() for v in manifest['videos']}
    # Earlier ingestion incorrectly protected 120 fabricated channel owners too.
    preserved = {b for b in manifest.get('preserved_seed_bvids', before)
                 if b in before and real_owner(before[b].get('owner_name'))}
    manifest['preserved_seed_bvids'] = [v['bvid'] for v in manifest['videos'] if v['bvid'] in preserved]
    evidence, evidence_sources, evidence_rank = {}, {}, {}
    identities = {}
    def remember(fields):
        if fields.get('owner_mid') and real_owner(fields.get('owner_name')):
            identities.setdefault(fields['owner_name'], set()).add(fields['owner_mid'])
    def merge(bvid, fields, source, rank):
        remember(fields)
        for key, value in fields.items():
            if value is None or value == '' or (key == 'owner_name' and not real_owner(value)):
                continue
            if rank > evidence_rank.setdefault(bvid, {}).get(key, -1):
                evidence.setdefault(bvid, {})[key] = value
                evidence_sources.setdefault(bvid, {})[key] = source
                evidence_rank[bvid][key] = rank
    @lru_cache(maxsize=None)
    def route_clock(slug):
        path = routes / f'{slug}.json'
        if path.is_file():
            return int(json.loads(path.read_text()).get('captured_at_epoch') or manifest['captured_at'])
        return int(manifest['captured_at'])
    for bvid in preserved:
        remember(before[bvid])
    # Preserve decodable CDN variants even when the largest captured response is corrupt.
    index = {}; decoded_assets = {}
    for asset_file in sorted(routes.glob('*.assets.json')):
        for entry in json.loads(asset_file.read_text()).get('assets', []):
            path = entry.get('path', '')
            if not path or not Path(path).is_file(): continue
            if entry.get('kind') != 'image' and not entry.get('contentType','').startswith('image/'): continue
            if path not in decoded_assets:
                try:
                    with Image.open(path) as im:
                        im.verify()
                    decoded_assets[path] = True
                except (OSError,ValueError): decoded_assets[path] = False
            if not decoded_assets[path]: continue
            for key in normalize_asset_url(entry.get('url','')):
                if key not in index or int(entry.get('bytes') or 0) > int(index[key].get('bytes') or 0): index[key] = entry
    candidates = {}
    seen_bvids = set()
    metadata = {}
    def add(bvid, title, image, slug, row=None):
        row = dict(metadata.get(bvid, {}), **(row or {}))
        row.setdefault('title', title)
        if not BV.fullmatch(str(bvid or '')):
            return
        seen_bvids.add(bvid)
        title = clean_title(title)
        entry = resolve_asset_entry(image or '', index)
        if not title or not entry:
            return
        channel, basis = channel_for(slug, row)
        score = ({'metadata_partition':6,'metadata_tid':6,'source_channel_route':5,'source_vertical_route':4,'title_metadata_inference':2,'creator_route_inference':3,'general_entertainment_inference':0}[basis], bool(row.get('owner')), bool(row.get('tid')))
        old = candidates.get(bvid)
        if old is None or score > old['score']:
            candidates[bvid] = dict(bvid=bvid, title=title, entry=entry, row=row, channel=channel, source_route=slug, channel_basis=basis, score=score)
    xhr_files = sorted(routes.glob('*.xhr.json'))
    for path in xhr_files:
        slug = path.name.removesuffix('.xhr.json')
        data = json.loads(path.read_text())
        for response in data.get('responses', []):
            body = response.get('data', response.get('body'))
            if isinstance(body, str):
                try: body = json.loads(body)
                except ValueError: continue
            for row in walk(body):
                bvid = row.get('bvid')
                if not bvid:
                    m = BV.search(str(row.get('uri') or row.get('arcurl') or row.get('url') or ''))
                    bvid = m[0] if m else None
                if bvid and BV.fullmatch(str(bvid)):
                    merge(bvid, xhr_video_metadata(row, route_clock(slug)), slug + '.xhr.json', 30)
                if bvid and (row.get('tid') or row.get('pid_name_v2') or row.get('owner')):
                    metadata[bvid] = row
                add(bvid, row.get('title') or row.get('name'), row.get('pic') or row.get('cover') or row.get('cover_url'), slug, row)
    dom_files = sorted(routes.glob('*.dom.html'))
    space_owners, space_faces = {}, {}
    for path in dom_files:
        match = re.match(r'space_(\d+)', path.name)
        if not match:
            continue
        tree = dom.fromstring(path.read_text())
        name = re.match(r'(.+?)的个人空间', ''.join(tree.xpath('//title/text()')))
        if name and real_owner(name[1]):
            space_owners[int(match[1])] = name[1]
            remember({'owner_name': name[1], 'owner_mid': int(match[1])})
            # Only the profile header, never the logged-in navbar avatar.
            headers = _class_nodes(tree, 'upinfo-avatar') or _class_nodes(tree, 'space-avatar')
            if headers:
                faces = headers[0].xpath('.//img[contains(@src,"/bfs/face/")]/@src')
                if faces:
                    space_faces[int(match[1])] = faces[0]
    for path in dom_files:
        slug = path.name.removesuffix('.dom.html')
        tree = dom.fromstring(path.read_text())
        captured_at = route_clock(slug)
        # Global identity lookup helps popular cards whose UP label is not a link.
        for author in tree.xpath('//a[contains(@href,"space.bilibili.com/")]'):
            uid = re.search(r'space\.bilibili\.com/(\d+)', author.get('href', ''))
            labels = _class_nodes(author, 'bili-video-card__info--author')
            name = labels[0].text_content().strip() if labels else author.text_content().strip().split(' · ')[0]
            if uid and real_owner(name) and len(name) < 60:
                remember({'owner_name': name, 'owner_mid': int(uid[1])})
        titles = {}
        parsed_cards = set()
        for a in tree.xpath('//a[contains(@href,"BV")]'):
            m = BV.search(a.get('href',''))
            if not m: continue
            seen_bvids.add(m[0])
            card = _card_for(a, m[0])
            if card not in parsed_cards:
                parsed_cards.add(card)
                fields = dom_card_metadata(card, captured_at)
                merge(m[0], fields, path.name, 20)
                # Favorites/dynamic feeds may contain other creators; only an
                # owner's home/upload/collection feed establishes authorship.
                space = re.fullmatch(r'space_(\d+)(?:_upload(?:_video)?|_lists(?:_\d+)?|_channel_collectiond)?', slug)
                if space and int(space[1]) in space_owners and not fields.get('owner_name'):
                    merge(m[0], {'owner_mid': int(space[1]), 'owner_name': space_owners[int(space[1])]}, path.name + ':space_title', 10)
            title = a.get('title') or ''.join(a.xpath('.//h3//text()')) or ''.join(a.xpath('.//*[@title]/@title'))
            if not clean_title(title):
                title_nodes = (_class_nodes(card, 'video-name') or _class_nodes(card, 'bili-video-card__title') or
                               _class_nodes(card, 'bili-video-card__info--tit'))
                if title_nodes:
                    title = title_nodes[0].get('title') or title_nodes[0].text_content().strip()
            if not title and not a.xpath('.//img'):
                title = a.text_content().strip()
            if clean_title(title): titles[m[0]] = title
        for a in tree.xpath('//a[contains(@href,"BV")]'):
            m = BV.search(a.get('href',''))
            if not m: continue
            images = a.xpath('.//img')
            if not images:
                parent = a.getparent()
                # Separate title and thumbnail anchors share a card container.
                for _ in range(3):
                    if parent is None: break
                    links = set(BV.findall(' '.join(parent.xpath('.//a/@href'))))
                    if len(links) == 1:
                        images = parent.xpath('.//img');
                        if images: break
                    parent = parent.getparent()
            for im in images:
                src = im.get('src') or im.get('data-src') or ''
                if '/face/' in src: continue
                title = next((x for x in [im.get('alt'), titles.get(m[0]), a.get('title')] if clean_title(x)), '')
                add(m[0], title, src, slug)
    prune_dirty_videos(manifest, site)
    existing = {v['bvid'] for v in manifest['videos']}
    # Metadata is merged separately from title/cover/channel scoring: a better
    # channel guess must never erase a real author or captured metric.
    for bvid, fields in evidence.items():
        if not fields.get('owner_mid') and len(identities.get(fields.get('owner_name'), ())) == 1:
            fields['owner_mid'] = next(iter(identities[fields['owner_name']]))
            evidence_sources[bvid]['owner_mid'] = 'captured_unique_author_identity'
        if not fields.get('owner_face') and fields.get('owner_mid') in space_faces:
            fields['owner_face'] = space_faces[fields['owner_mid']]
            evidence_sources[bvid]['owner_face'] = 'captured_space_header'
    covers = site / 'static/covers'; covers.mkdir(parents=True, exist_ok=True)
    decoded = {}; rejected = []; dropped = []
    output = {v['bvid']: v for v in manifest['videos'] if v['bvid'] in preserved}
    for bvid, cand in sorted(candidates.items()):
        if bvid in preserved:
            continue
        fields = evidence.get(bvid, {})
        if not real_owner(fields.get('owner_name')) or not fields.get('owner_mid'):
            dropped.append({'bvid': bvid, 'reason': 'missing_captured_owner' if not real_owner(fields.get('owner_name')) else 'missing_captured_uid'})
            continue
        try:
            with Image.open(cand['entry']['path']) as im:
                im.load()
                target = covers / f'{bvid}.jpg'
                if not target.exists():
                    rgb = im.convert('RGB'); rgb.thumbnail((max_width, 2000), Image.Resampling.LANCZOS)
                    rgb.save(target, 'JPEG', quality=quality, optimize=True)
        except (OSError, ValueError):
            rejected.append(bvid); continue
        decoded[bvid] = cand
        row = cand['row']; owner = row.get('owner') or {}; stat = row.get('stat') or {}
        sources = dict(evidence_sources[bvid])
        number = lambda label: int.from_bytes(hashlib.sha256(f'{bvid}:{label}'.encode()).digest()[:8], 'big')
        values = dict(fields)
        for key, fallback in [('views', 1200 + number('views') % 180000),
                              ('duration', 31 + number('duration') % 1439),
                              ('pubdate', route_clock(cand['source_route']) - (1 + number('date') % 730) * 86400),
                              ('danmaku', 3 + number('danmaku') % 400)]:
            if key not in values or (key != 'danmaku' and values[key] <= 0):
                values[key] = fallback
                sources[key] = 'deterministic_fixture_missing_capture'
        record = dict(before.get(bvid, {}))
        record.update(bvid=bvid, title=cand['title'], channel=cand['channel'],
                      tname=row.get('tname') or cand['channel'], desc=row.get('desc') or record.get('desc', ''),
                      cover=record.get('cover') or f'/static/covers/{bvid}.jpg',
                      owner_avatar='/static/avatars/user_default.jpg', **values,
                      provenance={**{k:cand[k] for k in ['source_route','channel_basis']}, 'fields': sources})
        for key, src in [('likes','like'), ('coins','coin'), ('favorites','favorite'), ('shares','share')]:
            record[key] = parse_count(stat.get(src) or row.get(src)) or record.get(key, 0)
        output[bvid] = record
    # Stable order preserves the original feed without protecting fake records.
    order = list(before) + sorted(set(output) - set(before))
    manifest['videos'] = [output[b] for b in order if b in output]
    references = json.dumps(manifest, ensure_ascii=False)
    for bvid, video in before.items():
        if bvid not in output:
            if bvid not in {d['bvid'] for d in dropped}:
                dropped.append({'bvid': bvid, 'reason': 'no_complete_captured_card'})
            for cover in {video.get('cover', ''), f'/static/covers/{bvid}.jpg'}:
                target = (site / cover.lstrip('/')).resolve()
                if cover and cover not in references and target.parent == covers.resolve() and target.is_file():
                    target.unlink()
    # Prefer faces associated with an actual owner, then fill remaining unique captures.
    faces = [resolve_asset_entry(v.get('owner_face',''), index) for v in manifest['videos']]
    faces += [e for key,e in sorted(index.items()) if '/bfs/face/' in key]
    avatars = []; seen = set(); face_map = {}
    avatar_dir = site / 'static/avatars'; avatar_dir.mkdir(parents=True, exist_ok=True)
    for entry in faces:
        if not entry or '/bfs/face/' not in entry.get('url',''): continue
        raw = Path(entry['path']).read_bytes(); digest = hashlib.sha256(raw).hexdigest()[:10]
        url = f'/static/avatars/up_{digest}.jpg'
        if digest in seen:
            face_map[entry['path']] = url; continue
        if len(avatars) >= avatar_limit: continue
        try:
            with Image.open(entry['path']) as im:
                im.load()
                if min(im.size) < 48: continue
                ImageOps.fit(im.convert('RGB'), (128,128), method=Image.Resampling.LANCZOS).save(site / url.lstrip('/'), 'JPEG', quality=80, optimize=True)
        except OSError: continue
        seen.add(digest); avatars.append(url); face_map[entry['path']] = url
    for v in manifest['videos']:
        if v['bvid'] in preserved:
            continue
        face = resolve_asset_entry(v.get('owner_face',''),index)
        matched = face_map.get(face['path']) if face else None
        uid_avatar = f"/static/avatars/{v['owner_mid']}.jpg"
        if (site / uid_avatar.lstrip('/')).is_file():
            v['owner_avatar'] = uid_avatar
            v['avatar_provenance'] = 'preserved_uid_avatar'
        elif avatars:
            v['owner_avatar'] = matched or avatars[int(v['owner_mid']) % len(avatars)]
            v['avatar_provenance'] = 'matched_capture' if matched else 'captured_standin'
        cand = decoded.get(v['bvid'])
        if cand:
            v['channel'] = cand['channel']
            v['provenance'].update({k:cand[k] for k in ['source_route','channel_basis']})
        elif v['channel'] in {'科技','生活'}: v['channel'] = {'科技':'科技数码','生活':'娱乐'}[v['channel']]
    manifest['captured_up_avatars'] = avatars
    manifest['catalog_captured_at'] = max(route_clock(p.name.removesuffix('.dom.html')) for p in dom_files) if dom_files else manifest['captured_at']
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    report = dict(dom_routes_scanned=len(dom_files), xhr_routes_scanned=len(xhr_files), discovered_bvids=len(seen_bvids), decodable_candidates=len(decoded), rejected_images=rejected, preserved_videos=len(preserved), appended_videos=len(manifest['videos'])-len(preserved), added_this_run=len(set(output)-existing), removed_this_run=len(existing-set(output)), total_videos=len(manifest['videos']), up_avatars=len(avatars), channels=dict(Counter(v['channel'] for v in manifest['videos'])), channel_evidence=dict(Counter(v.get('provenance',{}).get('channel_basis','existing_seed') for v in manifest['videos'])))
    report['dropped_videos'] = list({v['bvid']: v for v in dropped}.values())
    report['fixture_fields'] = dict(Counter(k for v in manifest['videos'] for k, src in v.get('provenance', {}).get('fields', {}).items() if src == 'deterministic_fixture_missing_capture'))
    (site / 'capture_video_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return report


def enrich_manga_catalog(routes, items):
    """Recover displayed author, genre, chapter status and rank without inventing metrics."""
    metadata = {}
    for path in sorted(Path(routes).glob('manga*.dom.html')):
        tree=dom.fromstring(path.read_text())
        rank=0; ranked=set()
        for a in tree.xpath('//a[contains(@href,"/detail/mc")]'):
            match=re.search(r'mc\d+',a.get('href',''))
            if not match: continue
            mc=match[0]
            for node in list(a.iterancestors())[:4]:
                ids={m for href in node.xpath('.//a/@href') for m in re.findall(r'mc\d+',href)}
                if ids!={mc}: break
                found={}
                for key, token in [('author','author-text'),('genre','style-text'),('status','show-status-text')]:
                    values=node.xpath('.//*[contains(@class,"'+token+'")]/text()')
                    if values:found[key]=' '.join(values).strip()
                # Schedule markup uses its own class names.
                if 'updates' in path.name:
                    texts=' '.join(node.itertext())
                    m=re.search(r'更新至\s*\d+\s*话',texts)
                    if m:found['status']=m[0];found['schedule_source']='captured_updates'
                if found:metadata.setdefault(mc,{}).update(found)
            if 'ranking' in path.name and mc not in ranked:
                ranked.add(mc);rank+=1
                metadata.setdefault(mc,{})['captured_rank']=rank
    for item in items:
        match=re.search(r'mc\d+',item.get('href',''))
        if match:
            item['extra'].update(metadata.get(match[0],{}),official_mc_id=match[0])
