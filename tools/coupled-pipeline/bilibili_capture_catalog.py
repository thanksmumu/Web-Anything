"""Lossless BVID discovery over every captured route; no upstream requests.

Append-only video ingestion preserves existing fixture records. Provenance records
route and channel evidence; avatars are captured identities when matched and a
stable captured illustration otherwise (never claim an unmatched face is verified).
"""
from __future__ import annotations
import hashlib
import html
import json
import re
from collections import Counter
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
                if bvid and (row.get('tid') or row.get('pid_name_v2') or row.get('owner')):
                    metadata[bvid] = row
                add(bvid, row.get('title') or row.get('name'), row.get('pic') or row.get('cover') or row.get('cover_url'), slug, row)
    dom_files = sorted(routes.glob('*.dom.html'))
    for path in dom_files:
        slug = path.name.removesuffix('.dom.html')
        tree = dom.fromstring(path.read_text())
        titles = {}
        for a in tree.xpath('//a[contains(@href,"BV")]'):
            m = BV.search(a.get('href',''))
            if not m: continue
            seen_bvids.add(m[0])
            title = a.get('title') or ''.join(a.xpath('.//h3//text()')) or ''.join(a.xpath('.//*[@title]/@title'))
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
    manifest_path = site / 'seed_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    preserved = set(manifest.setdefault('preserved_seed_bvids', [v['bvid'] for v in manifest['videos']]))
    prune_dirty_videos(manifest, site)
    existing = {v['bvid'] for v in manifest['videos']}
    covers = site / 'static/covers'; covers.mkdir(parents=True, exist_ok=True)
    decoded = {}; rejected = []
    for bvid, cand in sorted(candidates.items()):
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
        if bvid in existing: continue
        row = cand['row']; owner = row.get('owner') or {}; stat = row.get('stat') or {}
        owner_name = owner.get('name') or row.get('author') or row.get('uname') or '创作者'
        if '<redacted' in str(owner_name): owner_name = '创作者'
        mid = owner.get('mid') or row.get('mid') or (800000000000 + int(hashlib.sha1((str(owner_name) if owner_name != '创作者' else bvid).encode()).hexdigest()[:10],16))
        manifest['videos'].append(dict(bvid=bvid, title=cand['title'], channel=cand['channel'], tname=row.get('tname') or cand['channel'], desc=row.get('desc') or '', cover=f'/static/covers/{bvid}.jpg', owner_mid=int(mid), owner_name=str(owner_name), owner_face=owner.get('face') or '', owner_avatar='/static/avatars/user_default.jpg', pubdate=int(row.get('pubdate') or manifest['captured_at']), duration=int(row.get('duration') or 180) if str(row.get('duration') or 180).isdigit() else 180, **{k:int(stat.get(src) or row.get(src) or 0) if str(stat.get(src) or row.get(src) or 0).isdigit() else 0 for k,src in [('views','view'),('likes','like'),('coins','coin'),('favorites','favorite'),('shares','share'),('danmaku','danmaku')]}, provenance={k:cand[k] for k in ['source_route','channel_basis']}))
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
        if '<redacted' in v['owner_name']: v['owner_name'] = '创作者'
        face = resolve_asset_entry(v.get('owner_face',''),index)
        matched = face_map.get(face['path']) if face else None
        if avatars:
            v['owner_avatar'] = matched or avatars[int(v['owner_mid']) % len(avatars)]
            v['avatar_provenance'] = 'matched_capture' if matched else 'captured_standin'
        cand = decoded.get(v['bvid'])
        if cand:
            v['channel'] = cand['channel']
            v['provenance'] = {k:cand[k] for k in ['source_route','channel_basis']}
        elif v['channel'] in {'科技','生活'}: v['channel'] = {'科技':'科技数码','生活':'娱乐'}[v['channel']]
    manifest['captured_up_avatars'] = avatars
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    report = dict(dom_routes_scanned=len(dom_files), xhr_routes_scanned=len(xhr_files), discovered_bvids=len(seen_bvids), decodable_candidates=len(decoded), rejected_images=rejected, preserved_videos=len(preserved), appended_videos=len(manifest['videos'])-len(preserved), added_this_run=len(manifest['videos'])-len(existing), total_videos=len(manifest['videos']), up_avatars=len(avatars), channels=dict(Counter(v['channel'] for v in manifest['videos'])), channel_evidence=dict(Counter(v.get('provenance',{}).get('channel_basis','existing_seed') for v in manifest['videos'])))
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
