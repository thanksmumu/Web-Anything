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
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'


def run():
    steps = []
    checks = []
    comparisons = []
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']

    def step(action, target, expected, value=None):
        arguments = [action, session, target]
        if value is not None:
            arguments.append(value)
        worker(*arguments)
        time.sleep(0.35)
        snapshot = worker('snapshot', session)
        assert expected in snapshot['url'] + snapshot['body_text'], (action, target, expected)
        assert not snapshot['console_errors'], snapshot['console_errors']
        steps.append({'id': len(steps) + 1, 'action': action, 'target': target, 'value': value, 'expected_state': expected, 'url': snapshot['url'], 'status': 'passed'})

    def capture(name, source):
        image = worker('screenshot', session, '--name', name)
        source_path = CAPTURES / (source + '.source-visible.png')
        output = REPORTS / (name + '-comparison.png')
        diagnostic = compare_screenshots(source_path, image['path'], output)
        comparisons.append({'state': name, 'source': str(source_path.relative_to(ROOT)), 'candidate': image['path'], 'side_by_side': str(output.relative_to(ROOT)), 'color_management': diagnostic, 'status': 'awaiting_visual_review'})

    try:
        step('click', '#nav-transport', '/buses')
        capture('bus-desktop-b6', 'bus-entry-b6')
        step('click', '#nav-ferries', '/ferries')
        capture('ferry-desktop-b6', 'ferry-entry-confirmed-b6')
        step('press', 'body', '/buses', 'Alt+ArrowLeft')
        step('press', 'body', '/ferries', 'Alt+ArrowRight')
        step('click', '#nav-buses', '/buses')
        step('click', '#header-signin', '扫码登录')
        step('press', 'body', '/buses', 'Alt+ArrowLeft')
        step('fill', '#_allSearchKeyword', '上海', '上海')
        step('click', '#search_button_global', '/guides/shanghai')
        step('press', 'body', '/buses', 'Alt+ArrowLeft')
        step('click', '#brand-home', '预订酒店')
        logs = worker('logs', session)
        (REPORTS / 'transport-boundary-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
        failures = [row for row in logs['requests'] if row.get('status', 0) >= 400]
        external = [row for row in logs['requests'] if not row['url'].startswith(URL)]
        checks.append({'name': 'desktop_network_console', 'status': 'passed' if not failures and not external and not logs['console_errors'] and not logs['blocked_requests'] else 'failed', 'http_failures': failures, 'external': external, 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests']})
    except Exception as error:
        checks.append({'name': 'desktop_route_click_replay', 'status': 'failed', 'error': str(error)})
    finally:
        worker('close', session)
    for family in ['bus', 'ferry']:
        route = '/buses' if family == 'bus' else '/ferries'
        session = worker('open', '--kind', 'candidate', '--url', URL + route, '--width', '1366', '--height', '768')['session_id']
        try:
            time.sleep(0.5)
            capture(family + '-responsive-b6', family + '-responsive-1366-b6')
            logs = worker('logs', session)
            checks.append({'name': family + '_responsive_network', 'status': 'passed' if not logs['console_errors'] and not logs['blocked_requests'] and not any(row.get('status', 0) >= 400 or not row['url'].startswith(URL) for row in logs['requests']) else 'failed'})
        finally:
            worker('close', session)
    audits = json.load(OPENER.open(URL + '/api/runtime-audit'))
    rows = [row for row in audits if row['route'] in ['/buses', '/ferries']]
    checks.append({'name': 'desktop_responsive_resources_overflow', 'status': 'passed' if rows and not any(row['overflow'] or row['broken_images'] for row in rows) else 'failed', 'audits': rows})
    report = {'schema_version': 1, 'status': 'passed_bounded_interactions_visual_separate' if checks and all(row['status'] == 'passed' for row in checks) else 'failed', 'steps': steps, 'checks': checks, 'comparisons': comparisons, 'scope': 'Observed public desktop QR-only boundaries; no app booking, account data, or blanket family verification.'}
    (REPORTS / 'transport-boundary-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'steps': len(steps), 'checks': [(row['name'], row['status']) for row in checks]}))


if __name__ == '__main__':
    run()
