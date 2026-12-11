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
    (routes/'c_food.dom.html').write_text('<a href="/video/BV1234567890"><img src="'+url+'@480w.webp" alt="家常炒饭教程"></a>')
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
