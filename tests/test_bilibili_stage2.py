"""Regression coverage for unbounded ingestion and stateful Bilibili workflows."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/coupled-pipeline'))
from bilibili_capture_catalog import compile_videos
import capture_ingestor as ci


def test_all_routes_bvid_cover_variants_and_original_preservation(tmp_path):
    cap=tmp_path/'capture';routes=cap/'authorized-browser-export/routes';routes.mkdir(parents=True)
    site=tmp_path/'site';site.mkdir()
    pool=cap/'_shared_pool';pool.mkdir()
    image=pool/'cover.png';Image.new('RGB',(960,540),'blue').save(image)
    face=pool/'face.png';Image.new('RGB',(256,256),'green').save(face)
    corrupt=pool/'corrupt.avif';corrupt.write_bytes(b'corrupt'*1000)
    url='https://i0.hdslb.com/bfs/archive/cover.jpg'
    assets=[dict(kind='image',path=str(image),url=url,bytes=image.stat().st_size),dict(kind='image',path=str(corrupt),url=url+'@960w.avif',bytes=corrupt.stat().st_size),dict(kind='image',path=str(face),url='https://i0.hdslb.com/bfs/face/owner.jpg',bytes=face.stat().st_size)]
    (routes/'c_food.assets.json').write_text(json.dumps({'assets':assets}))
    (routes/'c_food.dom.html').write_text('<div><a href="/video/BV1234567890"><img src="'+url+'@480w.webp" alt="家常炒饭教程"></a><a class="bili-video-card__author" href="https://space.bilibili.com/123">厨房小记 · 12-08</a></div>')
    # Deep nested payload and final route are both included.
    row={'bvid':'BVabcdefghij','title':'完整音乐作品','cover':url,'owner':{'mid':12,'name':'UP','face':assets[2]['url']},'pid_name_v2':'音乐'}
    body=row
    for _ in range(12):body={'nested':[body]}
    (routes/'z_tail.xhr.json').write_text(json.dumps({'responses':[{'data':body}]}))
    (routes/'z_tail.dom.html').write_text('<a href="/video/BV0000000000"><img src="'+url+'" alt="已失效视频"></a>')
    original={'bvid':'BVexisting12','title':'原始测试视频','channel':'知识','owner_mid':7,'owner_name':'Original','owner_avatar':'/static/old.jpg'}
    (site/'seed_manifest.json').write_text(json.dumps({'captured_at':100,'videos':[original]}))
    report=compile_videos(cap,site)
    m=json.loads((site/'seed_manifest.json').read_text())
    assert report['total_videos']==3
    assert report['preserved_videos']==1 and report['appended_videos']==2
    assert {v['bvid'] for v in m['videos']}=={'BVexisting12','BV1234567890','BVabcdefghij'}
    assert m['videos'][0]['title']==original['title']
    assert m['videos'][0] == original
    assert next(v for v in m['videos'] if v['bvid']=='BVabcdefghij')['channel']=='音乐'
    cover=site/'static/covers/BV1234567890.jpg'
    with Image.open(cover) as im:assert im.size==(480,270)
    digest=hashlib.sha256(cover.read_bytes()).hexdigest();modified=cover.stat().st_mtime_ns
    again=compile_videos(cap,site)
    assert again['total_videos']==3 and again['added_this_run']==0
    assert hashlib.sha256(cover.read_bytes()).hexdigest()==digest and cover.stat().st_mtime_ns==modified
    avatar=site/m['captured_up_avatars'][0].lstrip('/')
    with Image.open(avatar) as im:assert im.size==(128,128)


def test_materialized_catalog_respects_changed_bounds(tmp_path):
    path=tmp_path/'source.png'
    Image.effect_noise((1000,600),50).convert('RGB').save(path)
    name,_=ci.materialize_image(path,tmp_path/'out',max_width=672)
    assert name
    same,dims=ci.materialize_image(path,tmp_path/'out',max_width=560,quality=80)
    assert same==name and dims==(560,336)
    with Image.open(tmp_path/'out'/name) as im:assert im.size==dims


def test_stage2_real_seed_routes_persistence_and_complete_pagination():
    result=subprocess.run([sys.executable,str(ROOT/'tools/coupled-pipeline/verify_bilibili_stage2.py')],cwd=ROOT,capture_output=True,text=True)
    assert result.returncode==0,result.stdout+'\n'+result.stderr
    report=json.loads((ROOT/'sites/bilibili/stage2_audit.json').read_text())
    assert report['passed']
    assert report['paginated_videos']>=1000
    assert report['raw_gate_report']['gates']['mutation_reload_persistence']['checked']==5
    assert report['raw_gate_report']['gates']['no_hardcoded_catalog']['checked']==5


def test_title_filter_and_prune_preserves_baseline_and_shared_covers(tmp_path):
    from bilibili_capture_catalog import clean_title, prune_dirty_videos
    for title in ['视频回顾', '亲证', '查看详情', '立即观看', '点击播放', ' 看 MV › ', '<b>更多</b>', '收藏', '123', '！！']:
        assert not clean_title(title), title
    for title in ['初见', '实验', '正视', '如何查看详情页的源代码', '视频回顾：我的十年']:
        assert clean_title(title) == title
    covers = tmp_path / 'static/covers'
    covers.mkdir(parents=True)
    for name in ['baseline', 'orphan', 'shared', 'unrelated']:
        (covers / f'{name}.jpg').write_bytes(b'cover')
    baseline = dict(bvid='base', title='视频回顾', cover='/static/covers/baseline.jpg')
    keep = dict(bvid='keep', title='初见', cover='/static/covers/shared.jpg')
    manifest = dict(preserved_seed_bvids=['base'], videos=[baseline.copy(), keep,
        dict(bvid='bad1', title='亲证', cover='/static/covers/orphan.jpg'),
        dict(bvid='bad2', title='看MV', cover='/static/covers/shared.jpg')])
    assert len(prune_dirty_videos(manifest, tmp_path)) == 2
    assert manifest['videos'] == [baseline, keep]
    assert not (covers / 'orphan.jpg').exists()
    assert all((covers / f'{n}.jpg').exists() for n in ['baseline', 'shared', 'unrelated'])


def test_full_catalog_engagement_and_three_detail_surfaces():
    code = 'import sys,json; sys.path.insert(0, "tools/coupled-pipeline"); import verify_bilibili_engagement as v; print(json.dumps(v.verify()))'
    result = subprocess.run([sys.executable, '-c', code], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + '\n' + result.stderr
    report = json.loads(result.stdout)
    assert report['passed'] and report['coverage_percent'] == 100
    assert len(report['detail_checks']) == 15
    assert report['reset_byte_identical']
    assert report['engagement_gate']['passed']


def test_dom_metadata_variants_relative_dates_and_redacted_xhr():
    from lxml import html
    from datetime import datetime
    from bilibili_capture_catalog import dom_card_metadata, xhr_video_metadata, parse_pubdate, CAPTURE_TZ
    clock = int(datetime(2026, 12, 10, 12, tzinfo=CAPTURE_TZ).timestamp())
    channel = html.fromstring('''<div><a class="bili-video-card__author" href="https://space.bilibili.com/483879799?a=1">猛男舞团IconX · 10-23</a>
        <div class="bili-cover-card__stat"><span>461.7万</span></div>
        <div class="bili-cover-card__stat"><span>870</span></div>
        <div class="bili-cover-card__stat"><span>00:37</span></div></div>''')
    fields = dom_card_metadata(channel, clock)
    assert fields == dict(owner_name='猛男舞团IconX', owner_mid=483879799, views=4617000, danmaku=870,
                          duration=37, pubdate=int(datetime(2026,10,23,tzinfo=CAPTURE_TZ).timestamp()))
    home = html.fromstring('''<div><a href="//space.bilibili.com/99"><span class="bili-video-card__info--author">真实UP</span>
        <span class="bili-video-card__info--date">· 昨天 10:31</span></a>
        <span class="bili-video-card__stats--item"><span>1361</span></span>
        <span class="bili-video-card__stats--item"><span>0</span></span>
        <span class="bili-video-card__stats__duration">12:10</span></div>''')
    assert dom_card_metadata(home, clock) == dict(owner_name='真实UP', owner_mid=99, views=1361, danmaku=0,
        duration=730, pubdate=int(datetime(2026,12,9,10,31,tzinfo=CAPTURE_TZ).timestamp()))
    popular = html.fromstring('<div><span class="up-name__text">食贫道</span><span class="play-text">62.8万</span><span class="like-text">5683</span><span class="duration">1:02:03</span></div>')
    assert dom_card_metadata(popular, clock) == dict(owner_name='食贫道', views=628000, danmaku=5683, duration=3723)
    history = html.fromstring('<div><div class="bili-cover-card__stat"><span>10:08/12:40</span></div></div>')
    assert dom_card_metadata(history, clock) == {'duration': 760}
    assert parse_pubdate('2024年1月10日', clock) == int(datetime(2024,1,10,tzinfo=CAPTURE_TZ).timestamp())
    assert parse_pubdate('9小时前', clock) == clock - 9*3600
    assert parse_pubdate('12-08', clock) == int(datetime(2026,12,8,tzinfo=CAPTURE_TZ).timestamp())
    assert parse_pubdate('今天', clock) == int(datetime(2026,12,10,tzinfo=CAPTURE_TZ).timestamp())
    assert parse_pubdate('not a date', clock) is None
    assert xhr_video_metadata({'author': '<redacted>', 'owner': {'name':'<redacted>', 'mid':99},
                               'play':'1.2万','length':'12:10','video_review':0}, clock) == dict(owner_mid=99,views=12000,duration=730,danmaku=0)


def test_repair_existing_fake_owners_space_identity_and_drop_orphans(tmp_path):
    cap=tmp_path/'capture';routes=cap/'authorized-browser-export/routes';routes.mkdir(parents=True)
    site=tmp_path/'site';covers=site/'static/covers';covers.mkdir(parents=True)
    avatars=site/'static/avatars';avatars.mkdir()
    (avatars/'7.jpg').write_bytes(b'immutable avatar')
    image=cap/'cover.png';Image.new('RGB',(480,270),'blue').save(image)
    url='https://i0.hdslb.com/bfs/archive/test.jpg'
    (routes/'c_dance.assets.json').write_text(json.dumps({'assets':[dict(kind='image',path=str(image),url=u,bytes=image.stat().st_size) for u in [url,'https://i0.hdslb.com/bfs/face/space.jpg']]}))
    def anchor(bvid,title):return f'<a href="/video/{bvid}"><img src="{url}" alt="{title}"></a>'
    (routes/'c_dance.dom.html').write_text('<div>'+anchor('BV1234567890','真实舞蹈')+'<a class="bili-video-card__author" href="//space.bilibili.com/42">跳舞的人 · 12-08</a></div><section>'+anchor('BVabcdefghij','只有横幅没有作者')+'</section>')
    (routes/'c_dance.xhr.json').write_text(json.dumps({'responses':[{'data':{'bvid':'BV1234567890','title':'真实舞蹈','pic':url,'author':'<redacted>'}}]}))
    (routes/'space_55.dom.html').write_text('<html><title>真正的空间UP的个人空间-哔哩哔哩</title><body><div class="upinfo-avatar"><img src="https://i0.hdslb.com/bfs/face/space.jpg"></div><div>'+anchor('BV0000000000','空间投稿')+'</div></body></html>')
    baseline=dict(bvid='BVexisting12',title='原始视频',channel='知识',owner_name='真实基线',owner_mid=7,owner_avatar='/static/avatars/7.jpg')
    orphan=dict(bvid='BVabcdefghij',title='只有横幅没有作者',owner_name='创作者',cover='/static/covers/orphan.jpg')
    (covers/'orphan.jpg').write_bytes(b'orphan');(covers/'unrelated.jpg').write_bytes(b'unrelated')
    (site/'seed_manifest.json').write_text(json.dumps(dict(captured_at=1796905207,preserved_seed_bvids=['BVexisting12','BV1234567890'],videos=[baseline,dict(bvid='BV1234567890',title='真实舞蹈',owner_name='舞蹈精选UP',owner_mid=111),orphan])))
    compile_videos(cap,site)
    m=json.loads((site/'seed_manifest.json').read_text());videos={v['bvid']:v for v in m['videos']}
    assert m['preserved_seed_bvids']==['BVexisting12']
    assert videos['BVexisting12']==baseline
    assert videos['BV1234567890']['owner_name']=='跳舞的人' and videos['BV1234567890']['owner_mid']==42
    assert videos['BV0000000000']['owner_name']=='真正的空间UP' and videos['BV0000000000']['owner_mid']==55
    assert videos['BV0000000000']['avatar_provenance']=='matched_capture'
    assert videos['BV0000000000']['provenance']['fields']['owner_face']=='captured_space_header'
    assert 'BVabcdefghij' not in videos and not (covers/'orphan.jpg').exists()
    assert (covers/'unrelated.jpg').read_bytes()==b'unrelated'
    assert (avatars/'7.jpg').read_bytes()==b'immutable avatar'
    for b in ['BV1234567890','BV0000000000']:
        assert videos[b]['views']>0 and videos[b]['duration']>0
        assert videos[b]['provenance']['fields']['views']=='deterministic_fixture_missing_capture'
    first=(site/'seed_manifest.json').read_bytes()
    compile_videos(cap,site)
    assert first==(site/'seed_manifest.json').read_bytes()


def test_channel_engagement_pools_are_large_unique_and_not_templates():
    pools=json.loads((ROOT/'sites/bilibili/engagement_pools.json').read_text())['channels']
    assert len(pools)==15
    from anti_laziness_gate import ROBOTIC_COMMENT_PHRASES
    for channel,pool in pools.items():
        comments,replies=zip(*pool['threads'])
        assert len(set(comments))>=30 and len(set(replies))>=25 and len(set(pool['danmaku']))>=35,channel
        for text in (*comments,*replies,*pool['danmaku']):
            assert not any(p in text for p in ROBOTIC_COMMENT_PHRASES)
            assert '《' not in text and '{' not in text
        assert min(map(len,comments))<15 and max(map(len,comments))>=20
