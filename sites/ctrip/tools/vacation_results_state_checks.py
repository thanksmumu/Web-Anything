import json
import os
import time
import urllib.request
from pathlib import Path

from browser_replay import worker
from color_managed_comparison import compare_screenshots


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def run():
    checks = []
    comparisons = []
    for state in ['error', 'loading']:
        route = '/vacations/results?state=' + state
        session = worker('open', '--kind', 'candidate', '--url', URL + route, '--width', '1920', '--height', '992')['session_id']
        try:
            time.sleep(0.6)
            snapshot = worker('snapshot', session)
            expected = '网络不给力，请稍后重试' if state == 'error' else '上海+苏州+杭州+乌镇5日4晚跟团游'
            assert expected in snapshot['body_text']
            image = worker('screenshot', session, '--name', 'vacation-results-' + state + '-b3')
            source = ROOT / ('evidence/browser-worker/authorized-browser-export/routes/vacation-results-' + state + '-b3.source-visible.png')
            output = REPORTS / ('vacation-results-' + state + '-comparison.png')
            colors = compare_screenshots(source, image['path'], output)
            comparisons.append({'state': state, 'route': route, 'source': str(source.relative_to(ROOT)), 'candidate': image, 'comparison': str(output.relative_to(ROOT)), 'color_management': colors, 'status': 'awaiting_visual_inspection'})
            audits = json.loads(OPENER.open(URL + '/api/runtime-audit').read())
            audit = [row for row in audits if row['route'] == route][-1]
            assert not audit['overflow'] and not audit['broken_images']
            checks.append({'name': state + '_desktop_geometry_resources', 'status': 'passed', 'audit': audit})
            worker('click', session, '#header-signin')
            assert worker('snapshot', session)['url'] == URL + '/signin'
            checks.append({'name': state + '_auth_boundary', 'status': 'passed', 'target': '#header-signin'})
            worker('goto', session, URL + route)
            worker('click', session, '#nav-vacations')
            assert worker('snapshot', session)['url'] == URL + '/vacations'
            checks.append({'name': state + '_vacation_return', 'status': 'passed', 'target': '#nav-vacations'})
            worker('press', session, 'body', 'Alt+ArrowLeft')
            assert worker('snapshot', session)['url'] == URL + route
            checks.append({'name': state + '_history_return', 'status': 'passed'})
            logs = worker('logs', session)
            (REPORTS / ('vacation-results-' + state + '-logs.json')).write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
            failures = [row for row in logs['requests'] if row.get('status', 0) and row['status'] >= 400]
            external = [row for row in logs['requests'] if not row['url'].startswith(URL + '/')]
            assert not failures and not external and not logs['console_errors'] and not logs['blocked_requests']
            checks.append({'name': state + '_console_network', 'status': 'passed', 'requests': len(logs['requests']), 'http_failures': failures, 'external_requests': external, 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests']})
        except Exception as error:
            checks.append({'name': state + '_replay', 'status': 'failed', 'error': str(error)})
        finally:
            worker('close', session)
    report = {'schema_version': 1, 'status': 'failed' if any(row['status'] == 'failed' for row in checks) else 'passed_interactions_visual_pending', 'checks': checks, 'comparisons': comparisons, 'limitations': ['Loading remains a stable source-observed partially loaded boundary. No invented timeout/completion is added.', 'Captured official group_list_pc font is missing; loading-page pagination and service glyph fidelity is still failed.', 'Only named auth, return and history controls are checked; full results filter/sort/pagination control closure is not claimed.']}
    (REPORTS / 'vacation-results-state-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'checks': len(checks)}))


if __name__ == '__main__':
    run()
