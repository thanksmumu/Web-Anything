import ast
import hashlib
import json
import re
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from lxml import html

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORT = ROOT / 'sdk-output-auto-b1-1795454520'
URL = 'http://127.0.0.1:5023'
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
CHECKS = []


def request(route, data=None, method='GET', headers=None):
    encoded = urllib.parse.quote(route, safe='/:?=&%')
    query = urllib.request.Request(URL + encoded, data=data, method=method, headers=headers or {})
    try:
        with OPENER.open(query, timeout=20) as response:
            return response.status, response.read(), dict(response.headers)
    except urllib.error.HTTPError as error:
        return error.code, error.read(), dict(error.headers)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(name, function):
    try:
        details = function()
        CHECKS.append({'name': name, 'status': 'passed', 'details': details})
    except Exception as error:
        CHECKS.append({'name': name, 'status': 'failed', 'error': str(error)})
    print(CHECKS[-1]['name'], CHECKS[-1]['status'], flush=True)
    (REPORT / 'airport-bounded-final-checks.json').write_text(json.dumps({'schema_version': 1, 'scope': 'Bounded airport collection plus inherited representative HTTP/resource/auth-denial regression; not whole-site browser acceptance', 'checks': CHECKS}, ensure_ascii=False, indent=2) + '\n')


def syntax():
    paths = [path for path in BASE.rglob('*.py') if 'vendor' not in path.parts]
    for path in paths:
        ast.parse(path.read_text())
    assert 'app = Flask' in (BASE / 'app.py').read_text()
    return {'python_files': len(paths), 'export': 'app.py:app', 'javascript': 'Executed by browser replay; no console errors'}


def http_routes():
    pages = json.loads((BASE / 'airport-guide-provenance.json').read_text())['pages']
    routes = [page['local_route'] for page in pages] + ['/', '/flights', '/trains', '/hotels', '/vacations', '/guides/shanghai', '/guides/shanghai/disneyland', '/help', '/customer-service', '/signin', '/_health', '/trains/results?origin=上海&destination=北京&date=2026-11-08']
    results = []
    for route in routes:
        code, payload, headers = request(route)
        assert code == 200 and len(payload) > 20, (route, code)
        assert "connect-src 'self'" in headers['Content-Security-Policy']
        results.append({'route': route, 'status': code, 'bytes': len(payload)})
    assert request('/flights/airports/not-captured')[0] == 404
    return {'routes': results, 'unknown_detail': 404, 'csp': 'self-only runtime resources and form-action'}


def content_fidelity():
    results = []
    for page in json.loads((BASE / 'airport-guide-provenance.json').read_text())['pages']:
        source = html.fromstring(json.loads((ROOT / page['source_capture']).read_text())['html'])
        local = html.fromstring(request(page['local_route'])[1].decode('utf-8'))
        for node in source.xpath('//script|//style|//iframe|//video|//audio|//noscript'):
            node.drop_tree()
        for node in local.xpath('//script|//style|//*[contains(concat(" ",@class," ")," sim-label ")]'):
            node.drop_tree()
        source_text = ''.join(source.xpath('//body')[0].text_content().split())
        local_text = ''.join(local.xpath('//body')[0].text_content().split())
        assert source_text == local_text, page['local_route'] + ' public body content differs'
        results.append({'route': page['local_route'], 'normalized_body_characters': len(local_text), 'sha256': hashlib.sha256(local_text.encode()).hexdigest()})
    return {'matching_public_body_text': results, 'normalization': 'Decode UTF-8, remove non-content scripts/styles and local environment badge, ignore whitespace; no substantive public text excluded'}


def local_auth_denials():
    initial = {name: digest(BASE / name) for name in ['instance.db', 'search-instance.db']}
    routes = [('/signin', 403), ('/create-order', 400), ('/orders/CT260001/cancel', 400)]
    for route, expected in routes:
        assert request(route, b'', 'POST')[0] == expected
    assert {name: digest(BASE / name) for name in initial} == initial
    return {'denials': routes, 'database_unchanged': True, 'scope': 'Loopback negative safety tests only; no source authentication/order action'}


def persistence():
    assert request('/api/global-search/history', method='DELETE')[0] == 200
    assert json.loads(request('/api/global-search/history')[1])['entries'] == []
    payload = json.dumps({'keyword': '上海'}, ensure_ascii=False).encode()
    assert request('/api/global-search/history', payload, 'POST', {'Content-Type': 'application/json'})[0] == 200
    entries = json.loads(request('/api/global-search/history')[1])['entries']
    with sqlite3.connect(BASE / 'search-instance.db') as connection:
        rows = connection.execute('select keyword, district from search_history').fetchall()
    assert entries == [{'keyword': '上海', 'district': '中国'}] and rows == [('上海', '中国')]
    return {'mutation': 'DELETE then POST local fictional public search keyword', 'new_http_request_reads_persisted_value': True, 'independent_sqlite_connection_reads_committed_value': True, 'rows': rows}


def resources():
    local_resources = set()
    external = []
    for path in (BASE / 'templates').glob('*.html'):
        document = html.fromstring(path.read_bytes())
        for element in document.xpath('//script[@src]|//img[@src]|//link[@rel="stylesheet"]'):
            value = element.get('src') or element.get('href')
            if value.startswith('/assets/'):
                local_resources.add(value)
            elif not value.startswith('data:'):
                external.append({'template': path.name, 'url': value})
    for path in (BASE / 'assets').rglob('*.css'):
        for match in re.finditer(r'url\(([^)]+)\)', path.read_text(errors='ignore')):
            value = match[1].strip(' \n\t\'"')
            if value.startswith('/assets/'):
                local_resources.add(value.split('#')[0])
            elif not value.startswith('data:'):
                external.append({'css': str(path.relative_to(BASE)), 'url': value})
    broken = [route for route in sorted(local_resources) if request(route)[0] != 200]
    assert not external and not broken, {'external': external[:10], 'broken': broken[:10]}
    assets = []
    for record in json.loads((BASE / 'airport-guide-provenance.json').read_text())['records']:
        path = BASE / record['local_path']
        assert path.exists()
        local_hash = digest(path)
        if record['kind'] != 'stylesheet':
            assert local_hash == record['sha256'], path.name
        assets.append({'path': record['local_path'], 'sha256': local_hash, 'source_sha256': record['sha256'], 'stylesheet_localized': record['kind'] == 'stylesheet'})
    return {'local_resources_http_checked': len(local_resources), 'external_runtime_references': external, 'broken_resources': broken, 'airport_asset_integrity': assets}


def browser_audits():
    replay = json.loads((REPORT / 'airport-guides-replay.json').read_text())
    assert replay['status'] == 'passed'
    results = []
    for width in [1920, 900]:
        logs = json.loads((REPORT / ('airport-browser-logs-' + str(width) + '.json')).read_text())
        bad = [entry for entry in logs['requests'] if urllib.parse.urlsplit(entry['url']).hostname not in ['127.0.0.1', 'localhost'] or entry.get('status', 200) >= 400]
        assert not logs['console_errors'] and not logs['blocked_requests'] and not bad, bad[:5]
        results.append({'width': width, 'recorded_requests': len(logs['requests']), 'bad_requests': bad, 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests'], 'log_scope': 'Worker retains at most 500 requests; whole replay additionally checks console and blocked request state after every action'})
    audits = json.loads(request('/api/runtime-audit')[1])
    airport = [row for row in audits if row.get('heading_rect') and row['route'].startswith('/flights/airports')]
    assert airport and not any(row['broken_images'] for row in airport)
    (REPORT / 'airport-runtime-geometry.json').write_text(json.dumps({'schema_version': 1, 'audits': airport}, ensure_ascii=False, indent=2) + '\n')
    return {'replay_records': len(replay['steps']), 'logs': results, 'broken_images': 0, 'runtime_geometry_evidence': 'airport-runtime-geometry.json'}


def overflow():
    rows = json.loads((REPORT / 'airport-runtime-geometry.json').read_text())['audits']
    failures = sorted({(row['width'], row['route'], row['scroll_width']) for row in rows if row['scroll_width'] > row['width']})
    assert not failures, {'overflow_cases': failures, 'reason': 'Source fixed width does not waive responsive acceptance; not masked or clamped'}
    return {'status': 'no overflow'}


def reset():
    seeds = {name: digest(BASE / name) for name in ['seed.db', 'search-seed.db']}
    rounds = []
    for number in [1, 2]:
        assert request('/api/reset', b'', 'POST')[0] == 200
        databases = []
        for seed, runtime in [('seed.db', 'instance.db'), ('search-seed.db', 'search-instance.db')]:
            with sqlite3.connect(BASE / runtime) as connection:
                integrity = connection.execute('pragma integrity_check').fetchone()[0]
            assert integrity == 'ok' and (BASE / seed).read_bytes() == (BASE / runtime).read_bytes()
            assert digest(BASE / seed) == seeds[seed]
            databases.append({'seed': seed, 'runtime': runtime, 'seed_sha256': seeds[seed], 'runtime_sha256': digest(BASE / runtime), 'byte_identical': True, 'integrity': integrity})
        rounds.append({'round': number, 'databases': databases})
    return {'endpoint': 'POST /api/reset', 'rounds': rounds, 'immutable_seeds_unchanged': True}


if __name__ == '__main__':
    for name, function in [('syntax', syntax), ('http_routes', http_routes), ('public_content_fidelity', content_fidelity), ('local_auth_mutation_denials', local_auth_denials), ('sqlite_search_mutation_persistence', persistence), ('resources_integrity_external_refs', resources), ('browser_route_click_network_console', browser_audits), ('overflow', overflow), ('final_double_reset', reset)]:
        check(name, function)
    print(json.dumps({'passed': sum(row['status'] == 'passed' for row in CHECKS), 'failed': sum(row['status'] == 'failed' for row in CHECKS)}))
