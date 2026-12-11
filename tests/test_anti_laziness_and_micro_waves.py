"""Anti-stubbing gates: real SQLite/Flask fixtures, bounded packing and CLI contracts."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import sys

from flask import Flask, jsonify, request
import pytest

PIPELINE = Path(__file__).resolve().parents[1] / "tools" / "coupled-pipeline"
sys.path.insert(0, str(PIPELINE))
import anti_laziness_gate as gate
import capture_ingestor as ci
import wave_planner as wp


def families(count=20):
    return [{"id": f"feature_{i}", "routes": [f"/feature_{i}"], "in_page_states_count": i % 7,
             "risk_gates": [f"risk_{i}"], "depth_tier": "interactive_read"} for i in range(count)]


def rich_html():
    return '<main>' + ''.join(f'<p>Useful content for distinct feature number {i}</p>' for i in range(16)) + '</main>'


def test_micro_waves_exclusion_and_contract():
    noise = ["ir", "e", "huahuo", "mcn", "trends", "cool", "bdata", "basc", "cc", "protocal", "event"]
    source = families() + [{"id": n, "routes": [f"/{n}/home"]} for n in noise]
    source += [{"id": "home", "routes": ["/"]}]
    plan = wp.plan_waves_from_families("fixture", source, max_families_per_shard=3, max_weight_per_shard=40)
    shards = plan["wave2_parallel"]["shards"]
    assert len(shards) > 3
    assert all(len(s["families"]) <= 3 and s["complexity_weight"] <= 40 for s in shards)
    assert {f["id"] for f in plan["excluded_non_c_end_families"]} == set(noise)
    assert set(f for s in shards for f in s["owned_families"]) == {f["id"] for f in families()}
    assert all(s["anti_laziness_exit_gates"] == list(gate.GATE_NAMES) for s in shards)
    assert plan["disjoint_check"]["passed"] is True
    assert all(plan['disjoint_check'][k] == [] for k in ('collisions', 'family_collisions', 'route_collisions', 'risk_gate_collisions'))
    ingest = plan["wave1_5_ingest"]
    assert ingest["llm_calls"] == 0
    assert ingest["phase1"]["max_per_vertical"] == 3
    assert ingest["phase2"]["max_per_vertical"] == 0
    assert ingest["phase2"]["requires"] == "wave4_verifier_passed"
    assert wp.plan_waves_from_families("fixture", source)["wave2_parallel"]["shard_count"] == 3
    assert wp.plan_waves_from_families("fixture", source, exclude_non_c_end=False)["excluded_non_c_end_families"] == []


@pytest.mark.parametrize('bounds', [{"max_families_per_shard": 2}, {"max_weight_per_shard": 25}])
def test_individual_bounds_determinism_and_balance(bounds):
    plan = wp.plan_waves_from_families("fixture", families(), **bounds)
    assert plan == wp.plan_waves_from_families("fixture", families(), **bounds)
    shards = plan["wave2_parallel"]["shards"]
    for shard in shards:
        assert len(shard['families']) <= bounds.get('max_families_per_shard', 99)
        assert shard['complexity_weight'] <= bounds.get('max_weight_per_shard', 999)
    assert max(s['complexity_weight'] for s in shards) / min(s['complexity_weight'] for s in shards) < 2.5


def test_atomic_overweight_is_isolated_and_reported():
    fs = families(4) + [{"id": "huge", "routes": ["/huge"], "in_page_states_count": 100}]
    plan = wp.plan_waves_from_families("fixture", fs, max_weight_per_shard=30)
    assert plan['wave2_parallel']['oversized_families'] == ['huge']
    shard = next(s for s in plan['wave2_parallel']['shards'] if 'huge' in s['owned_families'])
    assert shard['owned_families'] == ['huge'] and shard['weight_limit_exceeded']
    assert plan['disjoint_check']['passed']


@pytest.mark.parametrize('limit', [0, -1, True, 2.5])
def test_invalid_limits(limit):
    with pytest.raises(ValueError):
        wp.plan_waves_from_families('fixture', families(), max_weight_per_shard=limit)


def test_empty_and_many_shards_and_prefix_safety():
    assert wp.plan_waves_from_families('empty', [], max_families_per_shard=1)['wave2_parallel']['shard_count'] == 0
    fs = families(30) + [{"id": "eventual", "routes": ['/eventual']}, {"id": "cooling", "routes": ['/cooling']}]
    p = wp.plan_waves_from_families('fixture', fs, max_families_per_shard=1)
    assert p['wave2_parallel']['shard_count'] == 32
    assert p['disjoint_check']['passed']
    assert len({s['shard_id'] for s in p['wave2_parallel']['shards']}) == 32


def test_cli_micro_and_legacy(tmp_path):
    graph = tmp_path / 'graph'
    graph.mkdir()
    (graph / 'graph.json').write_text(json.dumps({'templates': [{'activity': f['routes'][0]} for f in families(10)]}))
    out = tmp_path / 'plan.json'
    assert wp.main(['plan', '--graph-dir', str(graph), '--micro-shards', '--out', str(out)]) == 0
    p = json.loads(out.read_text())
    assert p['wave2_parallel']['shard_count'] == 4
    assert p['wave2_parallel']['max_weight_per_shard'] == 90
    assert wp.main(['plan', '--graph-dir', str(graph), '--out', str(out)]) == 0
    assert json.loads(out.read_text())['wave2_parallel']['shard_count'] == 3
    assert wp.main(['plan', '--graph-dir', str(graph), '--max-weight-per-shard', '0', '--out', str(out)]) == 2


def test_unbounded_hydration_includes_tail_route_files(tmp_path, monkeypatch):
    routes = tmp_path / 'capture' / 'authorized-browser-export' / 'routes'
    routes.mkdir(parents=True)
    site = tmp_path / 'site'
    site.mkdir()
    for i in range(7):
        (routes / f'books_{i}.dom.html').write_text(str(i))
    monkeypatch.setattr(ci, 'build_asset_index', lambda _: ({}, 7))
    monkeypatch.setattr(ci, '_extract_xhr_cards', lambda *a: {})
    monkeypatch.setattr(ci, '_extract_dom_cards', lambda html, *a: [{"title": f'Book {html}', 'asset_entry': {'path': html}}])
    monkeypatch.setattr(ci, 'materialize_image', lambda path, *a, **kw: (f'{path}.jpg', (100, 100)))
    assert ci.compile_catalog(tmp_path / 'capture', site, max_per_vertical=2)['stats']['entities_compiled'] == 2
    assert ci.compile_catalog(tmp_path / 'capture', site, max_per_vertical=0)['stats']['entities_compiled'] == 7
    with pytest.raises(ValueError):
        ci.compile_catalog(tmp_path / 'capture', site, max_per_vertical=-1)


def test_mega_stub_and_sparse_pages(tmp_path):
    mapping = {f'/m/{r}': 'mobile_subpage.html' for r in ['wallet', 'refund', 'scan', 'trips', 'settings']}
    r = gate.check_no_mega_stub(tmp_path, mapping, html_by_route={'/m/my': '<p>Coming soon</p>'})
    assert {f['code'] for f in r['findings']} == {'mega_stub', 'sparse_page'}
    assert r['passed'] is False
    clean = {f'/video/<int:item{i}>': 'video.html' for i in range(8)}
    clean.update({f'/search?keyword={i}': 'search.html' for i in range(8)})
    assert gate.check_no_mega_stub(tmp_path, clean, html_by_route={'/': rich_html()})['passed']
    assert gate.check_no_mega_stub(tmp_path, {}, html_by_route={'/': '<meta http-equiv="refresh" content="0;url=/home">'})['passed']
    assert not gate.check_no_mega_stub(tmp_path, {}, html_by_route={'/': rich_html() + '<style>hidden</style>'})['findings']


def test_static_html_and_ast_blueprint_mapping(tmp_path):
    (tmp_path / 'app.py').write_text('''from flask import Blueprint, render_template
bp = Blueprint('mobile', __name__, url_prefix='/m')
def render():
    return render_template('hub.html')
@bp.get('/one')
@bp.get('/two')
@bp.get('/three')
@bp.get('/four')
@bp.get('/five')
def hub():
    return render()
''')
    (tmp_path / 'index.html').write_text('<h1>Stub</h1>')
    r = gate.check_no_mega_stub(tmp_path)
    assert any(f['code'] == 'mega_stub' and '/m/five' in f['routes'] for f in r['findings'])
    assert any(f['code'] == 'sparse_page' for f in r['findings'])


def test_dead_entries_and_collapsed_routing():
    html = '''<div class="entry"><span>扫一扫 ›</span></div><div class="card">Travel</div>
    <div data-testid="placeholder">查看更多</div>
    <a href="/m/trips">扫一扫</a><a href="/m/trips">退款/售后</a><a href="/m/trips">旅行足迹</a>'''
    r = gate.check_no_dead_or_collapsed_entry({'/m/my': html})
    assert sum(f['code'] == 'dead_visual_entry' for f in r['findings']) == 3
    assert sum(f['code'] == 'collapsed_fallback' for f in r['findings']) == 1


def test_clean_interactive_entries_and_query_destinations():
    html = '''<a href="/scan"><span class="entry">扫一扫 ›</span></a>
    <button><span>退款 ›</span></button><div class="card"><a href="/trips">旅行足迹</a></div>
    <div onclick="go()">查看更多</div><div data-action="more">More ></div>
    <div hidden class="card">Hidden ›</div><script>查看更多 ></script>
    <a href="/search?q=a">A</a><a href="/search?q=b">B</a><a href="/search?q=c">C</a>
    <a href="/home">Home</a><a href="/home">Home</a><a href="/home"> Home </a>'''
    assert gate.check_no_dead_or_collapsed_entry({'/': html})['passed']


@pytest.fixture
def stateful_site(tmp_path):
    db = tmp_path / 'catalog.db'
    with sqlite3.connect(db) as c:
        c.execute('create table videos(id integer primary key, title text, owner_name text, views integer, duration integer)')
        c.executemany('insert into videos values (?, ?, ?, ?, ?)', [(i, f'Record number {i}', '真实作者', i * 100, 30 + i) for i in range(1, 21)])
        c.execute('create table state(value text)')
        c.execute("insert into state values ('before')")
    app = Flask(__name__)
    @app.get('/')
    def home():
        with sqlite3.connect(db) as c:
            value = c.execute('select value from state').fetchone()[0]
        return rich_html() + f'<p>{value}</p>'
    @app.post('/mutate')
    def mutate():
        with sqlite3.connect(db) as c:
            c.execute('update state set value=?', (request.json['value'],))
        return jsonify(ok=True)
    @app.post('/fake')
    def fake():
        return '<p>after</p>'
    @app.get('/search')
    def search():
        with sqlite3.connect(db) as c:
            rows = c.execute('select title from videos where title=?', (request.args['keyword'],)).fetchall()
        return ''.join(f'<a href="/video/{i}"><span>{r[0]}</span></a>' for i, r in enumerate(rows))
    @app.get('/hardcoded')
    def hardcoded():
        return '<h1>' + request.args['keyword'] + '</h1><p>Record number 1</p>'
    @app.get('/json-search')
    def json_search():
        with sqlite3.connect(db) as c:
            rows = c.execute('select title from videos where title=?', (request.args['keyword'],)).fetchall()
        return jsonify(results=[{'title': r[0]} for r in rows])
    return app, db


def probe(path='/mutate'):
    return {'route': '/', 'request': {'method': 'POST', 'path': path, 'json': {'value': 'after'}}, 'expect': {'text_contains': 'after'}}


def test_mutation_persists_across_reload(stateful_site):
    app, _ = stateful_site
    r = gate.check_mutation_reload_persistence('http://local', [probe()], client=app.test_client())
    assert r['passed'] and r['transport'] == 'flask_test_client'


def test_fake_mutation_and_noop_rejected(stateful_site):
    app, _ = stateful_site
    client = app.test_client()
    assert gate.check_mutation_reload_persistence('http://local', [probe('/fake')], client=client)['passed'] is False
    p = probe()
    p['expect']['text_contains'] = 'before'
    assert gate.check_mutation_reload_persistence('http://local', [p], client=client)['passed'] is False
    assert gate.check_mutation_reload_persistence('http://local', [], client=client)['passed'] is None


@pytest.mark.parametrize('search_path', ['/search', '/json-search'])
def test_real_mid_tail_catalog(stateful_site, search_path):
    app, db = stateful_site
    report = gate.check_no_hardcoded_catalog('http://local', db, search_path=search_path, client=app.test_client())
    assert report['passed'] and report['checked'] == 5
    assert min(s['offset'] for s in report['samples']) >= 10
    assert report['samples'][-1]['title'] == 'Record number 20'


def test_hardcoded_and_query_echo_rejected(stateful_site):
    app, db = stateful_site
    report = gate.check_no_hardcoded_catalog('http://local', db, search_path='/hardcoded', client=app.test_client())
    assert report['passed'] is False and len(report['findings']) == 5


def test_missing_or_tiny_catalog_is_not_pass(tmp_path, stateful_site):
    app, db = stateful_site
    client = app.test_client()
    assert gate.check_no_hardcoded_catalog('http://local', tmp_path/'missing.db', client=client)['passed'] is False
    with sqlite3.connect(db) as c:
        c.execute('delete from videos where id > 3')
    assert gate.check_no_hardcoded_catalog('http://local', db, client=client)['passed'] is None


def test_whole_scan_passes_clean_stateful_fixture(tmp_path, stateful_site):
    app, db = stateful_site
    report = gate.scan_site(tmp_path, client=app.test_client(), probes=[probe()], db_path=db)
    assert report['passed'] is True
    assert all(g['passed'] for g in report['gates'].values())


def test_cli_writes_incomplete_static_report(tmp_path):
    (tmp_path / 'index.html').write_text(rich_html())
    out = tmp_path / 'report.json'
    assert gate.main(['--site-dir', str(tmp_path), '--json-out', str(out)]) == 3
    report = json.loads(out.read_text())
    assert report['gates']['no_mega_stub']['passed']
    assert not report['passed']


def test_prescan_refines_overweight_with_evidence_and_no_loss(tmp_path):
    templates = []
    for i in range(12):
        templates.append({'template_id': f't{i}', 'activity': f'/games/topic{i}',
                          'in_page_states': [{'state_id': f's{i}', 'trigger_label': 'Open'}]})
    (tmp_path / 'graph.json').write_text(json.dumps({'templates': templates}))
    (tmp_path / 'risk_gates.json').write_text(json.dumps({'risk_gates': [
        {'route': f'/games/topic{i}', 'gate_id': f'g{i}'} for i in range(12)]}))
    p = wp.plan_waves_from_prescan(tmp_path, max_families_per_shard=3, max_weight_per_shard=30)
    shards = p['wave2_parallel']['shards']
    assert len(shards) > 1 and p['disjoint_check']['passed']
    assert p['wave2_parallel']['capacity_check']['passed']
    assert all(s['complexity_weight'] <= 30 for s in shards)
    assert {r for s in shards for r in s['owned_routes']} == {t['activity'] for t in templates}
    assert {g for s in shards for g in s['owned_risk_gates']} == {f'g{i}' for i in range(12)}
    assert sum(s['owned_in_page_states_count'] for s in shards) == 12
    assert {f['parent_family_id'] for s in shards for f in s['families']} == {'games'}
    assert {t for s in shards for f in s['families'] for t in f['template_ids']} == {f't{i}' for i in range(12)}


def test_shared_evidence_and_query_variants_not_split():
    units = [dict(routes=[f'/feature/view?q={i}'], template_ids=[f't{i}'], risk_gates=['shared'],
                  risk_gate_count=1, in_page_states_count=5) for i in range(4)]
    family = dict(id='feature', routes=[u['routes'][0] for u in units], template_ids=[f't{i}' for i in range(4)],
                  risk_gates=['shared'], risk_gate_count=4, in_page_states_count=20, route_units=units)
    p = wp.plan_waves_from_families('fixture', [family], max_weight_per_shard=15)
    assert p['wave2_parallel']['shard_count'] == 1
    assert not p['wave2_parallel']['capacity_check']['passed']
    assert p['disjoint_check']['passed']


def test_absolute_url_b2b_and_cli_opt_out(tmp_path):
    (tmp_path / 'graph.json').write_text(json.dumps({'templates': [
        {'activity': 'https://ir.example.com/home'}, {'activity': 'https://example.com/videos'},
        {'activity': 'https://example.com/events'}, {'activity': 'https://example.com/event/marketing'}]}))
    out = tmp_path / 'out.json'
    assert wp.main(['plan', '--graph-dir', str(tmp_path), '--micro-shards', '--out', str(out)]) == 0
    p = json.loads(out.read_text())
    assert {f['id'] for f in p['excluded_non_c_end_families']} == {'ir', 'event'}
    assert wp.main(['plan', '--graph-dir', str(tmp_path), '--no-exclude-b2b', '--out', str(out)]) == 0
    assert json.loads(out.read_text())['excluded_non_c_end_families'] == []


def test_failed_capacity_cli_is_gated(tmp_path):
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'families': families(1)}))
    assert wp.main(['plan', '--manifest', str(manifest), '--max-weight-per-shard', '1', '--out', str(tmp_path/'plan.json')]) == 2


def test_transport_errors_and_redirects_do_not_look_green(tmp_path, stateful_site):
    app, db = stateful_site
    from flask import redirect
    app.add_url_rule('/redirect', 'redirect', lambda: redirect('/'))
    r = gate.scan_site(tmp_path, client=app.test_client(), routes=['/missing', '/redirect'])
    assert r['fetch_errors'][0]['error'] == 'HTTP 404'
    assert r['redirects'] == ['/redirect']
    assert not r['passed']


def test_query_echo_json_and_hidden_dom_excluded():
    assert gate._result_values('{"keyword":"needle","results":[]}') == []
    html = '<h1>needle</h1><form><span>needle</span></form><div hidden>needle</div><p>Result <em>title</em></p>'
    values = gate._result_values(html)
    assert 'needle' not in values and 'Result title' in values


@pytest.mark.parametrize('empty_comments,empty_danmaku,passed', [(9, 9, False), (0, 0, True), (1, 1, True), (2, 0, False), (0, 2, False)])
def test_no_empty_detail_engagement(tmp_path, empty_comments, empty_danmaku, passed):
    db = tmp_path / 'engagement.db'
    with sqlite3.connect(db) as conn:
        conn.execute('CREATE TABLE videos(bvid TEXT PRIMARY KEY)')
        conn.executemany('INSERT INTO videos VALUES (?)', [(f'BV{i}',) for i in range(10)])
        for table, missing in [('comments', empty_comments), ('danmaku', empty_danmaku)]:
            conn.execute(f'CREATE TABLE {table}(bvid TEXT)')
            conn.executemany(f'INSERT INTO {table} VALUES (?)', [(f'BV{i}',) for i in range(missing, 10)])
            # Orphans must not inflate coverage.
            conn.execute(f'INSERT INTO {table} VALUES (?)', ('unknown',))
    result = gate.check_no_empty_detail_engagement(db)
    assert result['passed'] is passed
    assert result['checked'] == 10
    assert result['engagement']['comments']['empty_videos'] == empty_comments
    assert result['engagement']['danmaku']['empty_videos'] == empty_danmaku
    report = gate.run_anti_laziness_gate(tmp_path, db_path=db)
    assert report['gates']['no_empty_detail_engagement'] == result


def test_engagement_missing_table_empty_catalog_and_readonly(tmp_path):
    missing = tmp_path / 'missing.db'
    assert gate.check_no_empty_detail_engagement(missing)['passed'] is False
    assert not missing.exists()
    db = tmp_path / 'empty.db'
    with sqlite3.connect(db) as conn:
        conn.execute('CREATE TABLE videos(id INTEGER PRIMARY KEY)')
        conn.execute('CREATE TABLE comments(video_id INTEGER)')
    assert gate.check_no_empty_detail_engagement(db)['passed'] is False
    with sqlite3.connect(db) as conn:
        conn.execute('INSERT INTO videos VALUES (1)')
        conn.execute('INSERT INTO comments VALUES (1)')
    assert gate.check_no_empty_detail_engagement(db)['findings'] == [{'code': 'missing_engagement_table', 'table': 'danmaku'}]
    with pytest.raises(ValueError):
        gate.check_no_empty_detail_engagement(db, max_empty_ratio=-0.1)


def test_runtime_template_evidence_resolves_conditional_fallback(tmp_path):
    from flask import render_template
    from jinja2 import DictLoader
    (tmp_path / 'app.py').write_text('''
from flask import render_template
''' + '\n'.join(f'''
@app.get('/page{i}')
def page{i}():
    if logged_out:
        return render_template('guard.html')
    return render_template('page{i}.html')
''' for i in range(5)))
    app = Flask(__name__)
    app.jinja_loader = DictLoader({name: rich_html() for name in ['guard.html'] + [f'page{i}.html' for i in range(5)]})
    use_guard = [False]
    for i in range(5):
        app.add_url_rule(f'/page{i}', f'page{i}', lambda i=i: render_template('guard.html' if use_guard[0] else f'page{i}.html'))
    routes = [f'/page{i}' for i in range(5)]
    report = gate.scan_site(tmp_path, client=app.test_client(), routes=routes)
    assert report['gates']['no_mega_stub']['passed'] is True
    use_guard[0] = True
    report = gate.scan_site(tmp_path, client=app.test_client(), routes=routes)
    assert report['gates']['no_mega_stub']['passed'] is False
    assert gate.check_no_mega_stub(tmp_path)['passed'] is False


def test_no_meta_leak_gate_flags_boundary_disclaimers_and_allows_dev_workbench() -> None:
    bad = gate.check_no_meta_leak({
        "/love": "<main><p>本地公益体验：记录保存在本地，不向公益机构转账。</p></main>",
        "/triple": "<main><p>SQLite 实时保存</p></main>",
    })
    assert not bad["passed"]
    assert len(bad["findings"]) == 1
    assert bad["findings"][0]["route"] == "/love"
    clean = gate.check_no_meta_leak({
        "/love": "<main><p>公益助力说明：每次支持消耗 1 枚站内硬币。</p></main>",
    })
    assert clean["passed"]


def metadata_fixture(tmp_path):
    db = tmp_path / 'metadata.db'
    with sqlite3.connect(db) as conn:
        conn.execute('CREATE TABLE videos(id INTEGER PRIMARY KEY, owner_name TEXT, views INTEGER, duration INTEGER)')
        conn.executemany('INSERT INTO videos VALUES (?,?,?,?)',
                         [(i, '真实UP', 1000 + i, 300 + i) for i in range(100)])
        conn.execute('CREATE TABLE comments(content TEXT)')
    return db


@pytest.mark.parametrize('owner', ['创作者', 'UP主', '', '动画精选UP', '  创作者  ', None])
def test_placeholder_metadata_owner_boundary(tmp_path, owner):
    db = metadata_fixture(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute('UPDATE videos SET owner_name=? WHERE id<2', (owner,))
    assert gate.check_no_placeholder_metadata(db)['passed']
    with sqlite3.connect(db) as conn:
        conn.execute('UPDATE videos SET owner_name=? WHERE id=2', (owner,))
    report = gate.check_no_placeholder_metadata(db)
    assert not report['passed']
    assert report['findings'][0]['code'] == 'placeholder_owner'
    assert report['metadata']['placeholder_owner']['count'] == 3


@pytest.mark.parametrize('views', [0, -1, None])
def test_placeholder_metadata_view_boundary(tmp_path, views):
    db = metadata_fixture(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute('UPDATE videos SET views=? WHERE id<2', (views,))
    assert gate.check_no_placeholder_metadata(db)['passed']
    with sqlite3.connect(db) as conn:
        conn.execute('UPDATE videos SET views=? WHERE id=2', (views,))
    assert gate.check_no_placeholder_metadata(db)['findings'][0]['code'] == 'nonpositive_views'


@pytest.mark.parametrize('duration', [180, 60, 0])
def test_placeholder_metadata_any_dominant_duration(tmp_path, duration):
    db = metadata_fixture(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute('UPDATE videos SET duration=? WHERE id<25', (duration,))
    assert gate.check_no_placeholder_metadata(db)['passed']
    with sqlite3.connect(db) as conn:
        conn.execute('UPDATE videos SET duration=? WHERE id=25', (duration,))
    assert gate.check_no_placeholder_metadata(db)['findings'][0]['code'] == 'dominant_default_duration'


@pytest.mark.parametrize('phrase', gate.ROBOTIC_COMMENT_PHRASES)
def test_robotic_comment_rejected_even_once(tmp_path, phrase):
    db = metadata_fixture(tmp_path)
    with sqlite3.connect(db) as conn:
        conn.execute('INSERT INTO comments VALUES (?)', ('回复 @某人：' + phrase,))
    report = gate.check_no_placeholder_metadata(db)
    assert not report['passed']
    assert report['findings'] == [{'code': 'robotic_comment', 'phrase': phrase, 'count': 1}]


def test_metadata_gate_read_only_scan_wiring_and_errors(tmp_path):
    db = metadata_fixture(tmp_path)
    before = db.read_bytes()
    report = gate.scan_site(tmp_path, db_path=db)
    assert report['gates']['no_placeholder_metadata']['passed']
    assert db.read_bytes() == before
    missing = tmp_path / 'missing.db'
    assert gate.check_no_placeholder_metadata(missing)['passed'] is False
    assert not missing.exists()
    with sqlite3.connect(db) as conn:
        conn.execute('DELETE FROM videos')
    assert gate.check_no_placeholder_metadata(db)['findings'][0]['code'] == 'empty_video_catalog'
    with sqlite3.connect(db) as conn:
        conn.execute('DROP TABLE videos')
    assert gate.check_no_placeholder_metadata(db)['status'] == 'skipped'
