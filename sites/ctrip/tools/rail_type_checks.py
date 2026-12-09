import ast
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from lxml import html


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
CLIENT = ROOT / 'scripts/browser_worker_client.py'
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5017')
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
CHECKS = {}
SESSIONS = []
SEED_HASHES = {name: hashlib.sha256((BASE / name).read_bytes()).hexdigest() for name in ('seed.db', 'search-seed.db', 'rail-seed.db')}


def write():
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / 'rail-type-checks.json').write_text(json.dumps({'schema_version': 1, 'scope': 'bounded public rail type control', 'checks': CHECKS}, ensure_ascii=False, indent=2) + '\n')


def check(name, callback):
    try:
        CHECKS[name] = {'status': 'passed', 'details': callback()}
    except Exception as error:
        CHECKS[name] = {'status': 'failed', 'error': str(error)}
    write()
    print(name, CHECKS[name]['status'], flush=True)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def worker(command, *arguments):
    result = subprocess.run([sys.executable, '-B', str(CLIENT), command, *map(str, arguments)], capture_output=True, text=True, timeout=90)
    require(result.returncode == 0, result.stderr[:500])
    return json.loads(result.stdout)


def http(path, method='GET', payload=None):
    request = urllib.request.Request(URL + path, method=method, data=payload)
    try:
        with OPENER.open(request, timeout=15) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def syntax():
    files = [path for path in BASE.rglob('*.py') if 'vendor' not in path.parts]
    for path in files:
        ast.parse(path.read_text())
    return {'python_files': len(files)}


def http_routes():
    paths = ['/', '/trains', '/trainbooking/shanghai-beijing', '/trains/results?origin=%E4%B8%8A%E6%B5%B7&destination=%E5%8C%97%E4%BA%AC&date=2026-11-05&trip=oneway', '/api/services/trains', '/_health']
    for path in paths:
        require(http(path)[0] == 200, path)
    catalogue = json.loads(http('/api/services/trains')[1])
    require(catalogue == json.loads((BASE / 'train-fixtures.json').read_text()), 'SQLite catalogue differs from preserved fixtures')
    with sqlite3.connect((BASE / 'rail-seed.db').as_uri() + '?mode=ro', uri=True) as connection:
        require(connection.execute('pragma integrity_check').fetchone()[0] == 'ok', 'Rail seed integrity')
        require(connection.execute('select count(*) from trains').fetchone()[0] == len(catalogue), 'Rail seed count')
    return {'routes': paths, 'train_count': len(catalogue), 'catalogue': 'read-only SQLite; preserved JSON parity'}


def audit(session_id, width, filtered):
    snapshot = worker('snapshot', session_id, '--max-actions', 100)
    route = urllib.parse.urlsplit(snapshot['url'])
    path = route.path + '?' + route.query
    for attempt in range(25):
        rows = json.loads(http('/api/runtime-audit')[1])
        matches = [row for row in rows if row['route'] == path and row['width'] == width and row.get('train_filters')]
        if matches:
            latest = matches[-1]
            selected = next(item for item in latest['train_filters'] if item['id'] == 'train-filter-GC')
            if selected['checked'] == str(filtered).lower():
                return {'url': snapshot['url'], 'viewport': snapshot['viewport'], 'scroll': snapshot['scroll'], 'rows': latest['rows'], 'summary': latest.get('train_summary'), 'filter': selected, 'scroll_width': latest['scroll_width'], 'overflow': latest['overflow'], 'broken_images': latest['broken_images'], 'console_errors': snapshot['console_errors']}
        time.sleep(0.15)
    raise AssertionError('Current checked-state audit missing')


def replay(width):
    opened = worker('open', '--kind', 'candidate', '--url', URL + '/trains', '--width', width, '--height', 992)
    session_id = opened['session_id']
    SESSIONS.append(session_id)
    worker('goto', session_id, URL + '/trainbooking/shanghai-beijing')
    worker('scroll', session_id, '--pixels', -10000)
    before = audit(session_id, width, False)
    before['screenshot'] = worker('screenshot', session_id, '--name', f'rail-type-1124-local{width}-before')
    worker('click', session_id, '#train-filter-GC')
    filtered = audit(session_id, width, True)
    filtered['screenshot'] = worker('screenshot', session_id, '--name', f'rail-type-1124-local{width}-filtered')
    worker('back', session_id)
    returned = worker('snapshot', session_id, '--max-actions', 5)
    returned['screenshot'] = worker('screenshot', session_id, '--name', f'rail-type-1124-local{width}-back')
    before_ids = [row['service'] for row in before['rows']]
    filtered_ids = [row['service'] for row in filtered['rows']]
    require(filtered_ids == [service for service in before_ids if service.startswith(('G', 'C'))], 'Type membership/order mismatch')
    require(len(filtered_ids) < len(before_ids), 'Filter did not remove any trains')
    require(filtered['url'] == before['url'], 'GC changed source-observed URL')
    require(urllib.parse.urlsplit(returned['url']).path == '/trains', 'Single Back did not return to rail-home predecessor')
    require('ifont-checked' in filtered['filter']['icon'], 'Captured checked icon missing')
    for state in (before, filtered):
        require(f"共{len(state['rows'])}车次" in state['summary'], 'Visible result count not synchronized')
    logs = worker('logs', session_id)
    external = [request for request in logs['requests'] if urllib.parse.urlsplit(request['url']).hostname not in ('127.0.0.1', 'localhost')]
    errors = [request for request in logs['requests'] if request.get('status', 0) >= 400]
    evidence = {'before': before, 'filtered': filtered, 'after_back': returned, 'requests': len(logs['requests']), 'external_requests': external, 'http_errors': errors, 'blocked_requests': logs['blocked_requests'], 'console_errors': logs['console_errors']}
    (REPORTS / f'local-{width}-replay.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n')
    require(not external and not errors and not logs['blocked_requests'] and not logs['console_errors'], 'Browser resource/console failure')
    require(all(state['broken_images'] == 0 and not state['console_errors'] for state in (before, filtered)), 'Broken image or console error')
    return {'before_count': len(before_ids), 'filtered_count': len(filtered_ids), 'single_back_rail_home': True, 'gc_preserves_url': True, 'external_requests': 0, 'resource_errors': 0, 'console_errors': 0, 'overflow': [state['scroll_width'] for state in (before, filtered)], 'evidence': f'local-{width}-replay.json'}


def local_denials():
    sys.path.insert(0, str(BASE))
    from app import app
    with app.test_client() as client:
        require(client.post('/signin', data={}).status_code == 403, 'Local auth boundary')
        require(client.post('/create-order', data={}).status_code == 400, 'Unreviewed mutation allowed')
        require(client.post('/orders/CT260001/cancel', data={}).status_code == 400, 'Unconfirmed cancellation allowed')
    return {'local_auth': 403, 'unreviewed_order': 400, 'unconfirmed_cancellation': 400, 'method': 'offline Flask test client; no account browser interface or successful transaction'}


def persistence():
    require(http('/api/global-search/history', 'DELETE')[0] == 200, 'Local history clear')
    with sqlite3.connect(BASE / 'search-instance.db') as connection:
        require(connection.execute('select count(*) from search_history').fetchone()[0] == 0, 'Clear not persisted')
    request = urllib.request.Request(URL + '/api/global-search/history', data=json.dumps({'keyword': '上海'}, ensure_ascii=False).encode(), headers={'Content-Type': 'application/json'}, method='POST')
    with OPENER.open(request, timeout=10) as response:
        require(response.status == 200, 'History restore')
    with sqlite3.connect(BASE / 'search-instance.db') as connection:
        require(connection.execute('select keyword from search_history').fetchall() == [('上海',)], 'Restore not persisted')
    return {'synthetic_public_search_history': 'clear and restore persisted across fresh SQLite connections'}


def resources():
    paths = set()
    for route in ('/', '/trains', '/trainbooking/shanghai-beijing'):
        document = html.fromstring(http(route)[1])
        for target in document.xpath('//script/@src | //link[@rel="stylesheet"]/@href | //img/@src'):
            if target.startswith('data:'):
                continue
            require(target.startswith('/'), 'External/nonlocal HTML resource: ' + target)
            paths.add(target)
    failures = [path for path in sorted(paths) if http(path)[0] != 200]
    require(not failures, str(failures))
    return {'html_resource_count': len(paths), 'broken': []}


def reset():
    rounds = []
    for number in (1, 2):
        require(http('/api/reset', 'POST', b'')[0] == 200, 'Reset response')
        row = {'round': number, 'databases': []}
        for seed, runtime in (('seed.db', 'instance.db'), ('search-seed.db', 'search-instance.db')):
            seed_bytes = (BASE / seed).read_bytes()
            runtime_bytes = (BASE / runtime).read_bytes()
            require(hashlib.sha256(seed_bytes).hexdigest() == SEED_HASHES[seed], 'Seed changed')
            require(seed_bytes == runtime_bytes, 'Reset byte inequality')
            with sqlite3.connect(BASE / runtime) as connection:
                require(connection.execute('pragma integrity_check').fetchone()[0] == 'ok', 'SQLite integrity')
            row['databases'].append({'seed': seed, 'runtime': runtime, 'sha256': hashlib.sha256(seed_bytes).hexdigest(), 'byte_identical': True})
        require(hashlib.sha256((BASE / 'rail-seed.db').read_bytes()).hexdigest() == SEED_HASHES['rail-seed.db'], 'Read-only catalogue changed')
        rounds.append(row)
    return {'rounds': rounds, 'rail_seed_immutable': True}


if __name__ == '__main__':
    try:
        for name, callback in [('syntax', syntax), ('http_routes_and_sqlite_catalogue', http_routes), ('local_auth_and_mutation_denials', local_denials), ('public_search_sqlite_persistence', persistence), ('bounded_html_resources', resources)]:
            check(name, callback)
        for width in (900, 1280, 1920):
            check(f'browser_replay_{width}', lambda width=width: replay(width))
    finally:
        for session_id in SESSIONS:
            worker('close', session_id)
        check('byte_identical_double_reset', reset)
