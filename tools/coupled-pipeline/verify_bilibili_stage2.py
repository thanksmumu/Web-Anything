"""Repeatable Stage 2 checks against a disposable copy of the Bilibili seed.

Does not alter the anti-laziness verifier or the user's runtime database. Browser
visual fidelity is a separate gate and is never inferred from these HTTP checks.
"""
from __future__ import annotations
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter
from urllib.parse import urlencode, urlsplit
from lxml import html

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / 'sites/bilibili'
sys.path[:0] = [str(SITE), str(Path(__file__).resolve().parent)]
import anti_laziness_gate as gate
import db


def verify():
    seed_hash=hashlib.sha256(db.SEED_DB.read_bytes()).hexdigest()
    original_runtime=db.RUNTIME_DB
    with tempfile.TemporaryDirectory(prefix='bili-stage2-') as temp:
        db.RUNTIME_DB=Path(temp)/'app.db'
        shutil.copyfile(db.SEED_DB,db.RUNTIME_DB)
        import app as site
        site.app.testing=True
        client=site.app.test_client()
        manifest=json.loads((SITE/'seed_manifest.json').read_text())
        cat=json.loads((SITE/'captured_catalog.json').read_text())
        first=manifest['videos'][0]
        routes={r.rule for r in site.app.url_map.iter_rules() if '<' not in r.rule and 'GET' in r.methods and not r.rule.startswith(('/api/','/_','/static','/favicon'))}
        routes.update(['/channel/动画','/channel/游戏','/search?page=2','/?page=2','/?offset=30','/live/210000','/live/local354672109','/bubble/home/音乐','/html/community.html','/blackroom/notice/rules','/customer-service/recover',
            '/account/answer','/passport/account/security', '/list/favorites', '/topic/134242', '/match/detail/37893',
            '/video/'+first['bvid'], '/m/video/'+first['bvid'], '/desktop/video/'+first['bvid'],
            '/space/'+str(first['owner_mid']), '/opus/1131342502318571529'])
        routes.update('/creator/'+x for x in ['upload','upload-manager','data','comment','income'])
        manga=site._manga_catalog_data()[0]['mc_id']; routes.add('/manga/detail/'+manga)
        for vertical,items in cat['verticals'].items():
            routes.add('/catalog/'+vertical+'/'+items[0]['id'])
        rendered={}; errors=[]; broken=[]; duplicate_cards=[]
        for route in sorted(routes):
            try:
                response=client.get(route)
                if response.status_code!=200:
                    errors.append(dict(route=route,status=response.status_code));continue
                body=response.get_data(as_text=True);rendered[route]=body
                tree=html.fromstring(body)
                for im in tree.xpath('//img'):
                    src=im.get('src','')
                    if not src.startswith('/static/') or not (SITE/src.lstrip('/')).is_file():broken.append(dict(route=route,src=src))
                # Card covers; avatar links may legitimately recur for multiple posts by one author.
                hrefs=Counter(a.get('href') for a in tree.xpath('//a[.//img]') if any('/covers/' in im.get('src','') or '/captured/' in im.get('src','') for im in a.xpath('.//img')))
                duplicate_cards.extend(dict(route=route,href=k,count=v) for k,v in hrefs.items() if v>1)
            except Exception as exc:errors.append(dict(route=route,error=str(exc)))
        probes=[
            dict(name='opus_like',route='/opus',request=dict(path='/api/opus/1131342502318571528/like',json={}),expect=dict(text_contains='点赞 (1)')),
            dict(name='opus_comment',route='/opus',request=dict(path='/api/opus/1131342502318571528/comment',json={'content':'Stage2 持久化评论 20261211'}),expect=dict(text_contains='Stage2 持久化评论 20261211')),
            dict(name='love_donate',route='/love',request=dict(path='/api/love/donate',json={'project_id':'poetry'}),expect=dict(text_contains='累计支持 1 次')),
            dict(name='pay_recharge',route='/pay',request=dict(path='/api/pay/recharge',json={'amount':7}),expect=dict(text_contains='+7 B币')),
            dict(name='judgement_vote',route='/judgement',request=dict(path='/api/judgement/vote',json={'case_id':'JC-9041','verdict':'guilty'}),expect=dict(text_contains='已投票')),
        ]
        # Run the unmodified gate entrypoint. Record its single authorized guard exemption separately.
        scan=gate.scan_site(SITE, client=client, routes=sorted(rendered), probes=probes, db_path=db.RUNTIME_DB,table='videos',title_column='title')
        mega=scan['gates']['no_mega_stub']
        exemptions=[f for f in mega['findings'] if f.get('code')=='mega_stub' and f.get('template')=='auth_required.html']
        real_mega=[f for f in mega['findings'] if f not in exemptions]
        # Check persistent SQL changes, ownership boundaries, and fresh-client reads.
        with sqlite3.connect(db.RUNTIME_DB) as conn:
            sql_state={
                'opus_likes':conn.execute('SELECT count(*) FROM opus_likes').fetchone()[0],
                'opus_comments':conn.execute('SELECT count(*) FROM opus_comments').fetchone()[0],
                'donations':conn.execute('SELECT count(*) FROM charity_donations').fetchone()[0],
                'coins':conn.execute('SELECT coins FROM users WHERE uid=?',(db.DEFAULT_ACTIVE_UID,)).fetchone()[0],
                'b_coins':conn.execute('SELECT b_coins FROM users WHERE uid=?',(db.DEFAULT_ACTIVE_UID,)).fetchone()[0],
                'votes':conn.execute('SELECT count(*) FROM judgement_votes').fetchone()[0],
            }
        assert sql_state==dict(opus_likes=1,opus_comments=1,donations=1,coins=49,b_coins=13,votes=1),sql_state
        assert 'Stage2 持久化评论 20261211' in site.app.test_client().get('/opus').get_data(as_text=True)
        before=client.get('/creator/upload-manager').get_data(as_text=True)
        publication=client.post('/api/creator/publish',json={'title':'Stage2 发布与删除验证','channel':'知识','cover':first['cover']})
        assert publication.status_code==200
        bvid=publication.json['bvid']
        assert 'Stage2 发布与删除验证' not in before
        assert 'Stage2 发布与删除验证' in client.get('/creator/upload-manager').get_data(as_text=True)
        assert client.post('/api/creator/delete/'+first['bvid']).status_code==403
        assert client.post('/api/creator/delete/'+bvid).status_code==200
        assert 'Stage2 发布与删除验证' not in client.get('/creator/upload-manager').get_data(as_text=True)
        with sqlite3.connect(db.RUNTIME_DB) as conn:
            assert conn.execute('SELECT count(*) FROM videos WHERE bvid=?',(bvid,)).fetchone()[0]==0
        assert client.post('/api/link/room',json={'title':'Stage2 直播标题','area':'知识'}).status_code==200
        assert 'Stage2 直播标题' in client.get('/live/local354672109').get_data(as_text=True)
        assert client.post('/api/manga/shelf/'+manga,json={'chapter':7}).status_code==200
        assert '第 7 话' in client.get('/manga/account-center').get_data(as_text=True)
        # Every SQLite video must be reachable from non-overlapping home pages.
        seen=set(); pages=(len(manifest['videos'])+29)//30
        for page in range(1,pages+1):
            tree=html.fromstring(client.get('/?page='+str(page)).data)
            bvids={a.get('href').split('/video/')[1].split('?')[0] for a in tree.xpath('//a[.//img][starts-with(@href,"/video/")]')}
            assert not seen & bvids, ('duplicate_page',page)
            seen.update(bvids)
        assert seen=={v['bvid'] for v in manifest['videos']},len(seen)
        # Every captured entity is reachable, across all sixteen directories.
        for vertical,items in cat['verticals'].items():
            for item in items:
                response=client.get('/catalog/'+vertical+'/'+item['id'])
                assert response.status_code==200,(vertical,item['id'])
                assert item['title'] in html.fromstring(response.data).text_content()
        # Budget exhaustion is atomic and cannot overdraw charity coins.
        with sqlite3.connect(db.RUNTIME_DB) as conn:conn.execute('UPDATE users SET coins=0 WHERE uid=?',(db.DEFAULT_ACTIVE_UID,))
        assert client.post('/api/love/donate',json={'project_id':'poetry'}).status_code==400
        client.set_cookie('bili_logged_out','1')
        assert client.post('/api/opus/1131342502318571528/like').status_code==401
        assert client.post('/api/love/donate').status_code==401
        assert client.post('/api/creator/delete/'+first['bvid']).status_code==401
        assert client.get('/creator').status_code==200
        assert hashlib.sha256(db.SEED_DB.read_bytes()).hexdigest()==seed_hash
        assert db.reset_runtime_db()==seed_hash
        passed=not(errors or broken or duplicate_cards or real_mega) and all(scan['gates'][key]['passed'] for key in ['no_dead_or_collapsed_entry','mutation_reload_persistence','no_hardcoded_catalog'])
        result=dict(passed=passed,route_count=len(routes),route_errors=errors,broken_local_images=broken,duplicate_card_hrefs=duplicate_cards,raw_gate_report=scan,
            authorized_guard_exemptions=exemptions,real_mega_stub_findings=real_mega,sqlite_persistence=sql_state,
            workflows={'creator_publish_delete':True,'creator_ownership_guard':True,'opus_new_client_reload':True,'charity_no_overdraft':True,'live_room_update':True,'manga_reading_history':True,'logged_out_mutation_guards':True},
            paginated_videos=len(seen),captured_detail_routes=sum(map(len,cat['verticals'].values())),seed_sha256=seed_hash,reset_byte_identical=True,
            browser_visual_gate={'status':'blocked','reason':'Sandbox denies local socket bind and Chromium launch; HTTP checks are not browser visual acceptance.'})
        db.RUNTIME_DB=original_runtime
        return result

if __name__=='__main__':
    result=verify()
    (SITE/'stage2_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='raw_gate_report'},ensure_ascii=False,indent=2))
    raise SystemExit(0 if result['passed'] else 1)
