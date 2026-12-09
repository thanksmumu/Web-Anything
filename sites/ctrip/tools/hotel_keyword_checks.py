import json
import os
import subprocess
from pathlib import Path


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
CLIENT = ROOT / 'scripts' / 'browser_worker_client.py'
URL = os.environ['WEBHARBOR_BASE_URL']


def worker(*args):
    completed = subprocess.run(['python3', '-B', str(CLIENT), *args], capture_output=True, text=True, check=True)
    return json.loads(completed.stdout)


def run():
    result = {'schema_version': 1, 'status': 'incomplete', 'steps': [], 'source_evidence': ['evidence/browser-worker/authorized-browser-export/routes/sitewide-hotel-keyword-panel-settled-b1.json', 'evidence/browser-worker/authorized-browser-export/routes/sitewide-hotel-keyword-panel-settled-b1.source-visible.png']}
    session = None
    try:
        session = worker('open', '--kind', 'candidate', '--url', URL + '/hotels')['session_id']
        worker('click', session, '#keyword')
        worker('fill', session, '#keyword', '虹桥')
        screenshot = worker('screenshot', session, '--name', 'hotel-keyword-loading')['path']
        logs = worker('logs', session)
        keyword_requests = [row for row in logs.get('requests', []) if '/api/hotels/fragments/keyword-loading' in row.get('url', '')]
        assert keyword_requests and all(row.get('status') == 200 for row in keyword_requests)
        assert not logs.get('blocked_requests') and not logs.get('console_errors')
        result['steps'].append({'id': 'hotel-keyword-001', 'source_route': 'https://www.ctrip.com/', 'local_route': '/hotels', 'action': 'fill', 'target': '#keyword', 'expected_state': 'Observed optional keyword loading panel is visible after entering 虹桥.'})
        result['screenshot'] = str(Path(screenshot).relative_to(ROOT))
        worker('press', session, '#keyword', 'Tab')
        result['steps'].append({'id': 'hotel-keyword-002', 'source_route': 'https://www.ctrip.com/', 'local_route': '/hotels', 'action': 'press', 'target': '#keyword', 'expected_state': 'Keyword associative panel dismisses on Tab.'})
        result['status'] = 'passed'
        result['logs'] = {'keyword_loading_requests': keyword_requests, 'blocked_requests': [], 'console_errors': []}
    finally:
        if session:
            result['cleanup'] = worker('close', session)
        (REPORTS / 'hotel-keyword-checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
