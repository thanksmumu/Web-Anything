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
ROUTES = [('car-domestic', '/cars/rental'), ('car-transfer', '/cars/transfers'), ('car-charter', '/cars/charter')]


def run():
    checks = []
    steps = []
    comparisons = []
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']

    def step(action, target, expected, value=None):
        before = worker('snapshot', session)
        worker(action, session, target, *([value] if value is not None else []))
        time.sleep(0.4)
        snapshot = worker('snapshot', session)
        assert expected in snapshot['url'] + snapshot['body_text'], (target, expected)
        assert not snapshot['console_errors'], snapshot['console_errors']
        steps.append({'id': 'car-' + str(len(steps) + 1).zfill(3), 'source_route': 'https://car.ctrip.com/airport-transfers/landing', 'local_route': before['url'].removeprefix(URL), 'action': action, 'target': target, 'value': value, 'expected_state': expected, 'status': 'passed'})

    try:
        step('click', '#nav-cars', '/cars/rental')
        step('press', 'body', '预订酒店', 'Alt+ArrowLeft')
        worker('goto', session, URL + '/cars/transfers')
        time.sleep(0.4)
        step('click', '#nav-car-charter', '/cars/charter')
        step('press', 'body', '/cars/transfers', 'Alt+ArrowLeft')
        step('press', 'body', '/cars/charter', 'Alt+ArrowRight')
        step('click', '#nav-car-rental', '/cars/rental')
        step('press', 'body', '/cars/charter', 'Alt+ArrowLeft')
        step('click', '#header-signin', '扫码登录')
        step('press', 'body', '/cars/charter', 'Alt+ArrowLeft')
        step('click', '#brand-home', '预订酒店')
    except Exception as error:
        checks.append({'name': 'car_navigation_history_auth', 'status': 'failed', 'error': str(error)})
    else:
        checks.append({'name': 'car_navigation_history_auth', 'status': 'passed', 'steps': len(steps)})
    finally:
        logs = worker('logs', session)
        (REPORTS / 'car-navigation-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
        checks.append({'name': 'car_navigation_network_console', 'status': 'passed' if not logs['console_errors'] and not logs['blocked_requests'] and not any(row.get('status', 0) >= 400 or not row['url'].startswith(URL) for row in logs['requests']) else 'failed'})
        worker('close', session)
    for width, height in [(1920, 992), (1366, 768)]:
        for name, route in ROUTES:
            session = worker('open', '--kind', 'candidate', '--url', URL + route, '--width', str(width), '--height', str(height))['session_id']
            try:
                time.sleep(1)
                snapshot = worker('snapshot', session)
                image = worker('screenshot', session, '--name', name + '-' + str(width) + '-resume-b1')
                source = CAPTURES / (name + ('-responsive' if width == 1366 else '') + '-resume-b1.source-visible.png')
                output = REPORTS / (name + '-' + str(width) + '-comparison.png')
                diagnostic = compare_screenshots(source, image['path'], output)
                comparisons.append({'route': route, 'viewport': [width, height], 'source': str(source.relative_to(ROOT)), 'candidate': image['path'], 'side_by_side': str(output.relative_to(ROOT)), 'diagnostic': diagnostic, 'status': 'awaiting_visual_review'})
                logs = worker('logs', session)
                (REPORTS / (name + '-' + str(width) + '-logs.json')).write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
                audits = json.load(OPENER.open(URL + '/api/runtime-audit'))
                audit = [row for row in audits if row['route'] == route and row['width'] == width][-1]
                checks.append({'name': name + '_' + str(width) + '_resources_overflow_console', 'status': 'passed' if not audit['overflow'] and not audit['broken_images'] and not snapshot['console_errors'] and not logs['blocked_requests'] and not any(row.get('status', 0) >= 400 or not row['url'].startswith(URL) for row in logs['requests']) else 'failed', 'audit': audit})
            except Exception as error:
                checks.append({'name': name + '_' + str(width), 'status': 'failed', 'error': str(error)})
            finally:
                worker('close', session)
    report = {'schema_version': 1, 'status': 'passed_bounded_checks_visual_pending' if all(row['status'] == 'passed' for row in checks) else 'failed', 'checks': checks, 'steps': steps, 'comparisons': comparisons, 'limitations': ['Overseas rental remains blank at the official source; no local placeholder is fabricated.', 'Ancillary shared-shell controls and full family states are not declared verified by this bounded replay.']}
    (REPORTS / 'car-boundary-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'checks': [(row['name'], row['status']) for row in checks]}))


if __name__ == '__main__':
    run()
