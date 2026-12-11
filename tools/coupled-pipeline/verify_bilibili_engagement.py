"""Full-catalog SQLite and three-surface detail checks on an isolated runtime.

Use --rebuild to time two actual db.py CLI rebuilds and compare their bytes.
Synthetic engagement and cover-only preview fallbacks are fixture data, not
claims of captured viewer activity or original footage.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

from lxml import html

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / 'sites/bilibili'
sys.path.insert(0, str(SITE))
import db
from bilibili_capture_catalog import clean_title
from anti_laziness_gate import check_no_empty_detail_engagement


def verify(rebuild=False):
    builds = []
    if rebuild:
        for _ in range(2):
            start = time.perf_counter()
            subprocess.run([sys.executable, str(SITE / 'db.py')], check=True, capture_output=True, text=True)
            builds.append({'seconds': round(time.perf_counter() - start, 3),
                           'sha256': hashlib.sha256(db.SEED_DB.read_bytes()).hexdigest()})
        assert builds[0]['sha256'] == builds[1]['sha256']
        assert max(b['seconds'] for b in builds) < 5
    digest = hashlib.sha256(db.SEED_DB.read_bytes()).hexdigest()
    manifest = json.loads((SITE / 'seed_manifest.json').read_text())
    assert len(manifest['preserved_seed_bvids']) == 24
    assert set(manifest['preserved_seed_bvids']) <= {v['bvid'] for v in manifest['videos']}
    expected = {v['bvid']: v for v in manifest['videos']}
    for bvid in manifest['preserved_seed_bvids']:
        v = expected[bvid]
        assert v['owner_avatar'] == f"/static/avatars/{v['owner_mid']}.jpg"
        assert (SITE / v['owner_avatar'].lstrip('/')).is_file()
    assert all(clean_title(v['title']) for v in manifest['videos'] if v['bvid'] not in manifest['preserved_seed_bvids'])
    with sqlite3.connect(db.SEED_DB) as conn:
        conn.row_factory = sqlite3.Row
        videos = [dict(r) for r in conn.execute('''SELECT v.*,
            (SELECT count(*) FROM danmaku d WHERE d.bvid=v.bvid) AS dm,
            (SELECT count(*) FROM comments c WHERE c.bvid=v.bvid AND parent_id IS NULL) AS tops,
            (SELECT count(*) FROM comments c WHERE c.bvid=v.bvid AND parent_id IS NOT NULL) AS replies,
            (SELECT count(*) FROM video_frames f WHERE f.bvid=v.bvid) AS frames
            FROM videos v ORDER BY bvid''')]
        assert len(videos) == len(manifest['videos'])
        assert all(16 <= v['dm'] <= 24 and 6 <= v['tops'] <= 10 and 2 <= v['replies'] <= 4
                   and v['frames'] >= 4 and v['danmaku_count'] == expected[v['bvid']]['danmaku']
                   and min(v['likes'], v['coins'], v['favorites']) > 0 for v in videos)
        assert not conn.execute('''SELECT c.id FROM comments c LEFT JOIN comments p ON p.id=c.parent_id
            WHERE c.parent_id IS NOT NULL AND (p.id IS NULL OR p.parent_id IS NOT NULL OR p.bvid!=c.bvid)''').fetchall()
        assert not conn.execute('''SELECT d.id FROM danmaku d JOIN videos v ON v.bvid=d.bvid
            WHERE d.time_sec<2 OR d.time_sec>MAX(2,v.duration-3)''').fetchall()
        assert not conn.execute("SELECT bvid FROM videos WHERE title IN ('视频回顾','亲证')").fetchall()
        assert {r[0] for r in conn.execute('SELECT DISTINCT channel FROM videos')} == set(db.CHANNEL_DISCUSSIONS)
        avatars = [r[0] for r in conn.execute('SELECT DISTINCT author_avatar FROM comments')]
        assert len(avatars) > 1 and all(a.startswith('/static/avatars/up_') and (SITE / a.lstrip('/')).is_file() for a in avatars)
        for table, column in [('video_frames', 'src'), ('videos', 'cover')]:
            assert all((SITE / r[0].lstrip('/')).is_file() for r in conn.execute(f'SELECT DISTINCT {column} FROM {table}'))
        assert not conn.execute('''SELECT bvid FROM comments GROUP BY bvid
                                  HAVING COUNT(DISTINCT author_avatar)<6''').fetchall()
        assert not conn.execute('''SELECT bvid FROM danmaku GROUP BY bvid
                                  HAVING COUNT(DISTINCT mode)!=3 OR COUNT(DISTINCT color)!=5''').fetchall()
        totals = {'videos': len(videos), 'top_level_comments': sum(v['tops'] for v in videos),
                  'replies': sum(v['replies'] for v in videos), 'danmaku': sum(v['dm'] for v in videos),
                  'frames': sum(v['frames'] for v in videos), 'commenter_avatars': len(avatars)}
        totals['comments_including_replies'] = totals['top_level_comments'] + totals['replies']
        totals['cover_fallback_videos'] = conn.execute('''SELECT COUNT(*) FROM videos v WHERE NOT EXISTS
            (SELECT 1 FROM video_frames f WHERE f.bvid=v.bvid AND f.src!=v.cover)''').fetchone()[0]
        # Reproducible random-order sample, explicitly including two appended tail BVIDs.
        rank = lambda v: hashlib.sha256(('detail-audit:' + v['bvid']).encode()).digest()
        tail = sorted(manifest['videos'][-100:], key=rank)[:2]
        samples = tail + [v for v in sorted(videos, key=rank) if v['bvid'] not in {t['bvid'] for t in tail}][:3]
        checks = []
        original_runtime = db.RUNTIME_DB
        try:
            with tempfile.TemporaryDirectory(prefix='bili-engagement-') as temp:
                db.RUNTIME_DB = Path(temp) / 'app.db'
                shutil.copyfile(db.SEED_DB, db.RUNTIME_DB)
                import app as site
                site.app.testing = True
                client = site.app.test_client()
                for sample in samples:
                    bvid = sample['bvid']
                    comments = [dict(c) for c in conn.execute('SELECT * FROM comments WHERE bvid=?', (bvid,))]
                    dm = [dict(d) for d in conn.execute('SELECT * FROM danmaku WHERE bvid=? ORDER BY time_sec,id', (bvid,))]
                    for prefix in ['', '/m', '/desktop']:
                        route = f'{prefix}/video/{bvid}'
                        response = client.get(route)
                        assert response.status_code == 200, route
                        tree = html.fromstring(response.data)
                        text = tree.text_content()
                        assert all(c['content'] in text for c in comments), route
                        if prefix == '':
                            loaded = json.loads(tree.get_element_by_id('danmaku-data').text)
                            nested = tree.xpath('//article[@data-comment-id]//div[@class="reply-item"]')
                            listed = tree.xpath('//*[@id="dm-table-wrap"]/*')
                        else:
                            loaded = json.loads(tree.xpath('//*[@data-danmaku]/@data-danmaku')[0])
                            nested = (tree.xpath('//div[@class="m-sub-replies"]/div') if prefix == '/m'
                                      else tree.xpath('//*[@data-parent-id]//*[@data-reply-id]'))
                            listed = (tree.xpath('//*[@data-danmaku-id]') if prefix == '/m'
                                      else tree.xpath('//*[@id="d-dm-list"]/*'))
                        assert [d['id'] for d in loaded] == [d['id'] for d in dm], route
                        assert len(nested) == sum(c['parent_id'] is not None for c in comments), route
                        assert len(listed) == len(dm), (route, len(listed), len(dm))
                        checks.append({'route': route, 'status': 200, 'comments': len(comments),
                                       'nested_replies': len(nested), 'danmaku': len(loaded)})
                response = client.post('/_reset')
                assert response.status_code == 200
                assert hashlib.sha256(db.RUNTIME_DB.read_bytes()).hexdigest() == digest
        finally:
            db.RUNTIME_DB = original_runtime
    size = db.SEED_DB.stat().st_size
    assert size < 15_000_000
    return {'passed': True, 'totals': totals, 'coverage_percent': 100, 'seed_bytes': size,
            'seed_sha256': digest, 'builds': builds, 'reset_byte_identical': True,
            'detail_checks': checks, 'engagement_gate': check_no_empty_detail_engagement(db.SEED_DB)}


if __name__ == '__main__':
    report = verify('--rebuild' in sys.argv)
    (SITE / 'engagement_audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))
