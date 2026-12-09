import json
import os
import time
import urllib.request
from pathlib import Path

from color_managed_comparison import compare_screenshots
from browser_replay import worker

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
ROUTE = '/vacations/detail/p3541461?state=error'


def run():
    checks = []
    session = worker('open', '--kind', 'candidate', '--url', URL + ROUTE, '--width', '1920', '--height', '992')['session_id']
    try:
        time.sleep(0.8)
        snapshot = worker('snapshot', session)
        assert '网络异常，请稍后重试。' in snapshot['body_text']
        screenshot = worker('screenshot', session, '--name', 'vacation-error-final-b2')
        source_path = ROOT / 'evidence/browser-worker/authorized-browser-export/routes/vacation-network-error-b2.source-visible.png'
        comparison = REPORTS / 'vacation-error-comparison.png'
        color_management = compare_screenshots(source_path, screenshot['path'], comparison)
        assert color_management['source']['dimensions'] == [1920, 992]
        checks.append({'name': 'vacation_error_desktop', 'status': 'awaiting_visual_inspection', 'source': str(source_path.relative_to(ROOT)), 'candidate': screenshot, 'comparison': str(comparison.relative_to(ROOT)), 'mean_absolute_channel_difference': color_management['mean_absolute_channel_difference'], 'color_management': color_management})
        audits = json.load(urllib.request.urlopen(URL + '/api/runtime-audit'))
        audit = [row for row in audits if row['route'] == ROUTE][-1]
        assert not audit['overflow'] and not audit['broken_images']
        checks.append({'name': 'vacation_error_geometry_resources', 'status': 'passed', 'audit': audit})
        for action in ['click', 'press']:
            if action == 'press':
                worker('goto', session, URL + ROUTE)
            worker(action, session, '#vacation-error-refresh', *(['Enter'] if action == 'press' else []))
            time.sleep(0.3)
            snapshot = worker('snapshot', session)
            assert snapshot['url'] == URL + '/vacations/detail/p3541461'
            assert '查询资源' in snapshot['body_text']
            checks.append({'name': 'vacation_error_retry_' + action, 'status': 'passed', 'target': '#vacation-error-refresh'})
        worker('goto', session, URL + ROUTE)
        worker('click', session, '#header-signin')
        assert worker('snapshot', session)['url'] == URL + '/signin'
        checks.append({'name': 'vacation_error_local_auth_boundary', 'status': 'passed', 'target': '#header-signin'})
        logs = worker('logs', session)
        (REPORTS / 'vacation-error-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
        failures = [row for row in logs['requests'] if row.get('status', 0) and row['status'] >= 400]
        external = [row for row in logs['requests'] if not row['url'].startswith(URL + '/')]
        assert not failures and not external and not logs['console_errors'] and not logs['blocked_requests'], str(logs['console_errors'])
        checks.append({'name': 'vacation_error_console_network', 'status': 'passed', 'request_count': len(logs['requests']), 'http_failures': failures, 'external_requests': external, 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests']})
    except Exception as error:
        checks.append({'name': 'vacation_error_replay', 'status': 'failed', 'error': str(error)})
    finally:
        worker('close', session)
    status = 'failed' if any(row['status'] == 'failed' for row in checks) else 'awaiting_visual_inspection'
    (REPORTS / 'vacation-error-checks.json').write_text(json.dumps({'schema_version': 1, 'status': status, 'checks': checks}, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': status, 'checks': len(checks)}, ensure_ascii=False))


if __name__ == '__main__':
    run()
