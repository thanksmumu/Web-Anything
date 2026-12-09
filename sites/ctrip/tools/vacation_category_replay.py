import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image
from lxml import html

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
CLIENT = ROOT / 'scripts/browser_worker_client.py'
REPORT = ROOT / 'sdk-output-auto-b1-1795476225'
EVIDENCE = ROOT / 'evidence/vacation-category-1124'
URL = 'http://127.0.0.1:5025'
SOURCE = 'https://vacations.ctrip.com/'
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
STEPS = [
    ('open-category', '.catalog_list dt a', '全部产品', 'menu_open'),
    ('choose-departure-group', '.catalog_list dd a[data-id="64"]', '出发地参团', 'selected'),
    ('reopen-category', '.catalog_list dt a', '出发地参团', 'selected_open'),
    ('restore-all-products', '.catalog_list dd a[data-id="126"]', '全部产品', 'returned'),
]


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def worker(command, *arguments):
    result = subprocess.run([sys.executable, '-B', str(CLIENT), command, *arguments], capture_output=True, text=True, timeout=95)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout)[-2000:])
    return json.loads(result.stdout)


def summarize_capture(result):
    path = Path(result['snapshot_path'])
    data = json.loads(path.read_text())
    document = html.fromstring(data['html'])
    summary = {}
    for name, selector in {'document': '//html', 'body': '//body', 'catalog': '//*[contains(concat(" ", normalize-space(@class), " "), " catalog_list ")]', 'heading': '//*[contains(concat(" ", normalize-space(@class), " "), " catalog_list ")]/dt/a'}.items():
        nodes = document.xpath(selector)
        if nodes:
            node = nodes[0]
            computed = next(row for row in data['computed_styles'] if row['node_id'] == node.get('data-webanything-node-id'))
            summary[name] = {'rect': computed['rect'], 'style': {key: computed['style'][key] for key in ['display', 'width', 'minWidth', 'position', 'overflowX', 'zIndex']}}
    summary['hit_tested_menu_actions'] = [row for row in data['actions'] if row['label'] in ['全部产品', '出发地参团', '目的地参团']]
    summary['capture'] = str(path.relative_to(ROOT))
    return summary


def replay(kind, width, suffix):
    session = worker('open', '--kind', kind, '--url', SOURCE if kind == 'source' else URL + '/vacations', '--width', str(width), '--height', '992')['session_id']
    records = []
    try:
        for step_id, target, expected, state in STEPS:
            worker('click', session, target)
            time.sleep(0.8)
            snapshot = worker('snapshot', session, '--max-actions', '95')
            heading = next((row for row in snapshot['actions'] if row['label'] == expected and row['rect']['y'] == 82), None)
            assert heading, (kind, width, step_id, expected)
            assert snapshot['url'] == (SOURCE if kind == 'source' else URL + '/vacations')
            shot = worker('screenshot', session, '--name', f'vacation-category-{suffix}-{kind}-{width}-{state}')
            record = {'id': step_id, 'kind': kind, 'width': width, 'viewport': snapshot['viewport'], 'scroll': snapshot['scroll'], 'action': 'click', 'target': target, 'expected_label': expected, 'heading': heading, 'body_text': snapshot['body_text'], 'screenshot': shot, 'status': 'passed'}
            if state == 'selected_open':
                if kind == 'source':
                    capture = worker('capture', session, '--route-id', f'vacation-category-{suffix}-{kind}-{width}-{state}', '--max-actions', '65', '--max-assets', '1', '--max-asset-bytes', '1')
                    record['geometry'] = summarize_capture(capture)
                else:
                    record['geometry'] = {'menu_actions': [row for row in snapshot['actions'] if row['label'] in ['全部产品', '出发地参团', '目的地参团']]}
                full = worker('screenshot', session, '--name', f'vacation-category-{suffix}-{kind}-{width}-document', '--full-page')
                record['document_screenshot'] = full
                record['document_dimensions'] = list(Image.open(full['path']).size)
                record['document_width'] = record['document_dimensions'][0]
            records.append(record)
        logs = worker('logs', session)
        save(EVIDENCE / f'{suffix}-{kind}-{width}-logs.json', logs)
        if kind == 'candidate':
            bad = [row for row in logs['requests'] if not row['url'].startswith(URL + '/') or row.get('status', 200) >= 400]
            assert not bad and not logs['console_errors'] and not logs['blocked_requests'], {'bad': bad[:5], 'console_errors': logs['console_errors']}
        save(EVIDENCE / f'{suffix}-{kind}-{width}.json', {'schema_version': 1, 'steps': records, 'status': 'passed', 'boundary': 'Guest category selection and return only; no search, authentication, app handoff, or transaction.'})
        print(kind, width, suffix, '4 clicks passed', flush=True)
    finally:
        worker('close', session)


def run_candidate(suffix):
    stop = REPORT / f'server-{suffix}.stop'
    identity = REPORT / f'server-{suffix}-identity.json'
    assert not stop.exists()
    with (REPORT / f'server-{suffix}.log').open('w') as output:
        server = subprocess.Popen([sys.executable, '-B', str(BASE / 'tools/run_check_server.py'), '--port', '5025', '--stop-file', str(stop), '--identity-file', str(identity), '--block-outbound'], stdout=output, stderr=subprocess.STDOUT)
        try:
            for attempt in range(80):
                try:
                    with OPENER.open(URL + '/_health', timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError('Owned candidate server did not start')
            save(REPORT / f'server-{suffix}-ownership.json', {'pid': server.pid, 'base_url': URL, 'candidate': str(BASE), 'outbound_disabled': True})
            for width in [900, 1280, 1920]:
                replay('candidate', width, suffix)
            if suffix in ['repaired', 'final']:
                import airport_final_checks as checks
                checks.URL = URL
                results = []
                for name, function in [('syntax', checks.syntax), ('local_auth_mutation_denials', checks.local_auth_denials), ('sqlite_mutation_persistence', checks.persistence), ('resource_integrity_external_references', checks.resources), ('byte_identical_double_reset', checks.reset)]:
                    try:
                        results.append({'name': name, 'status': 'passed', 'details': function()})
                    except Exception as error:
                        results.append({'name': name, 'status': 'failed', 'error': str(error)})
                routes = []
                for route in ['/vacations', '/vacations/results?destination=上海', '/hotels', '/trains', '/flights/airports/hgh', '/flights/airports/szx', '/_health']:
                    status, payload, headers = checks.request(route)
                    routes.append({'route': route, 'status': status, 'bytes': len(payload)})
                results.append({'name': 'bounded_http_regression', 'status': 'passed' if all(row['status'] == 200 for row in routes) else 'failed', 'details': routes})
                save(REPORT / 'vacation-runtime-audits.json', json.loads(checks.request('/api/runtime-audit')[1]))
                save(REPORT / 'bounded-checks.json', {'schema_version': 1, 'checks': results})
        finally:
            stop.touch()
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server.terminate()
                server.wait(timeout=5)
            save(REPORT / f'server-{suffix}-cleanup.json', {'pid': server.pid, 'returncode': server.returncode, 'stopped': server.poll() is not None})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('kind', choices=['source', 'candidate'])
    parser.add_argument('--suffix', default='before')
    arguments = parser.parse_args()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    if arguments.kind == 'source':
        for width in [900, 1280, 1920]:
            replay('source', width, arguments.suffix)
    else:
        run_candidate(arguments.suffix)
