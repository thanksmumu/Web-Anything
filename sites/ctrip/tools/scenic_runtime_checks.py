import ast
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from lxml import html


BASE = Path(__file__).resolve().parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ['WEBHARBOR_BASE_URL']
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def request(route, method='GET', data=None):
    encoded = json.dumps(data).encode() if data is not None else None
    with OPENER.open(urllib.request.Request(URL + route, data=encoded, method=method, headers={'Content-Type': 'application/json'}), timeout=10) as response:
        return response.status, response.read(), response.headers


def run():
    report = {'schema_version': 1, 'scope': 'bounded current-candidate syntax, public HTTP/resources, local authorization boundary and local search-history mutation/persistence; no source account or transaction actions', 'checks': []}

    def check(name, callback):
        try:
            detail = callback()
            report['checks'].append({'name': name, 'status': 'passed', 'details': detail})
        except Exception as error:
            report['checks'].append({'name': name, 'status': 'failed', 'error': type(error).__name__ + ': ' + str(error)})

    def syntax():
        files = list(BASE.glob('*.py')) + list((BASE / 'tools').glob('*.py'))
        for path in files:
            ast.parse(path.read_text(), filename=str(path))
        subprocess.run(['node', '--check', str(BASE / 'assets/mirror.js')], check=True, capture_output=True, timeout=15)
        return {'python_files': len(files), 'javascript': 'mirror.js'}

    def routes():
        rows = []
        for route in ['/_health', '/', '/trains', '/hotels', '/flights', '/guides/community', '/guides/shanghai', '/attractions/shanghai', '/attractions/shanghai/disneyland', '/attractions/shanghai/wildlife-park']:
            status, body, headers = request(route)
            assert status == 200 and body
            assert 'default-src \'self\'' in headers['Content-Security-Policy']
            rows.append({'route': route, 'http_status': status, 'bytes': len(body)})
        return rows

    def resources():
        resources = set()
        for route in ['/guides/community', '/guides/shanghai', '/attractions/shanghai/disneyland']:
            tree = html.fromstring(request(route)[1])
            for value in tree.xpath('//script/@src | //link[@rel="stylesheet"]/@href | //img/@src'):
                assert not value.startswith(('http:', 'https:', '//'))
                if value.startswith('/'):
                    resources.add(value)
        resources.add('/assets/guides/dded0608de5fdf19a8cd7058.jpg')
        for route in resources:
            assert request(route)[0] == 200
        return {'resource_count': len(resources), 'status_200': True, 'scope': 'rendered HTML resources plus corrected Zoo image; browser checks cover computed CSS requests'}

    def auth():
        assert request('/signin')[0] == 200
        state = json.loads(request('/api/state')[1])
        assert state['authorization'] == 'boundary_only' and 'identity' not in state
        assert 'SIM-USER' not in request('/signin')[1].decode()
        return {'authorization': state['authorization'], 'read_only_local_boundary': True, 'account_mutation': False}

    def mutation():
        request('/api/reset', 'POST')
        before = (BASE / 'search-instance.db').read_bytes()
        request('/api/global-search/history', 'POST', {'keyword': '上海'})
        after = (BASE / 'search-instance.db').read_bytes()
        assert before != after
        code = "import sqlite3,json; connection=sqlite3.connect('file:' + " + repr(str(BASE / 'search-instance.db')) + " + '?mode=ro', uri=True); print(json.dumps({'integrity':connection.execute('pragma integrity_check').fetchone()[0], 'count':connection.execute('select count(*) from search_history').fetchone()[0]}))"
        checked = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, text=True, check=True, timeout=10)
        persisted = json.loads(checked.stdout)
        assert persisted['integrity'] == 'ok' and persisted['count'] > 0
        history = json.loads(request('/api/global-search/history')[1])
        assert '上海' in str(history)
        return {'target': 'local synthetic global-search history only', 'bytes_changed': True, 'runtime_sha256': hashlib.sha256(after).hexdigest(), 'separate_process_sqlite': persisted, 'order_or_account_mutation': False}

    for name, callback in [('syntax', syntax), ('bounded_http_routes', routes), ('broken_resource_static', resources), ('local_auth_boundary', auth), ('sqlite_mutation_persistence', mutation)]:
        check(name, callback)
    report['status'] = 'passed' if all(item['status'] == 'passed' for item in report['checks']) else 'failed'
    (REPORTS / 'bounded-runtime-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
