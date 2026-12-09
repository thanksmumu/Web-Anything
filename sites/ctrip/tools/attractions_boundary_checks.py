import hashlib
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
    checks = []
    steps = []
    comparisons = []
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']
    try:
        for action, target, value, expected in [
            ('click', '#nav-attractions', None, '/attractions'),
            ('press', 'body', 'Alt+ArrowLeft', '/'),
            ('press', 'body', 'Alt+ArrowRight', '/attractions'),
        ]:
            before = worker('snapshot', session)
            worker(action, session, target, *([value] if value else []))
            time.sleep(0.5)
            snapshot = worker('snapshot', session)
            passed = snapshot['url'] == URL + expected and not snapshot['console_errors']
            steps.append({'id': 'attractions-' + str(len(steps) + 1), 'source_route': 'https://www.ctrip.com/' if action == 'click' else 'https://huodong.ctrip.com/things-to-do/web-home?newheader=1', 'local_route': before['url'].removeprefix(URL), 'action': action, 'target': target, 'value': value, 'expected_state': expected, 'status': 'passed' if passed else 'failed'})
        checks.append({'name': 'attractions_navigation_history', 'status': 'passed' if all(row['status'] == 'passed' for row in steps) else 'failed'})
        logs = worker('logs', session)
        (REPORTS / 'attractions-navigation-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
        checks.append({'name': 'attractions_navigation_network_console', 'status': 'passed' if not logs['console_errors'] and not logs['blocked_requests'] and all(row['url'].startswith(URL) and row.get('status', 0) < 400 for row in logs['requests']) else 'failed'})
    finally:
        worker('close', session)
    for width, capture in [(1920, 'b7-attractions-source-boundary'), (900, 'b7-attractions-responsive-900'), (1440, 'b7-attractions-width-1440'), (1441, 'b7-attractions-width-1441')]:
        session = worker('open', '--kind', 'candidate', '--url', URL + '/attractions', '--width', str(width), '--height', '992')['session_id']
        try:
            time.sleep(0.6)
            snapshot = worker('snapshot', session)
            image = worker('screenshot', session, '--name', 'b7-attractions-repaired-' + str(width))
            source = CAPTURES / (capture + '.source-visible.png')
            output = REPORTS / ('attractions-' + str(width) + '-comparison.png')
            diagnostic = compare_screenshots(source, image['path'], output)
            comparisons.append({'viewport': [width, 992], 'source': str(source.relative_to(ROOT)), 'candidate': image['path'], 'side_by_side': str(output.relative_to(ROOT)), 'diagnostic': diagnostic, 'status': 'awaiting_visual_review'})
            logs = worker('logs', session)
            (REPORTS / ('attractions-' + str(width) + '-logs.json')).write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
            audits = json.load(OPENER.open(URL + '/api/runtime-audit'))
            audit = [row for row in audits if row['route'] == '/attractions' and row['width'] == width][-1]
            resources_ok = not audit['broken_images'] and not snapshot['console_errors'] and not logs['blocked_requests'] and all(row['url'].startswith(URL) and row.get('status', 0) < 400 for row in logs['requests'])
            checks.append({'name': 'attractions_resources_console_' + str(width), 'status': 'passed' if resources_ok else 'failed', 'audit': audit})
            checks.append({'name': 'attractions_overflow_' + str(width), 'status': 'failed' if audit['overflow'] else 'passed', 'source_min_width': 1080})
            expected_asset = 'd0c869f640b7a1b58975cbc2.png' if width <= 1440 else '816bcf317db2da05800fb845.png'
            requests = [row['url'] for row in logs['requests']]
            checks.append({'name': 'attractions_official_variant_' + str(width), 'status': 'passed' if any(expected_asset in request for request in requests) else 'failed', 'expected_asset': expected_asset})
        finally:
            worker('close', session)
    report = {'schema_version': 1, 'site_id': 'www-ctrip-com-sitewide-full', 'status': 'failed' if any(row['status'] == 'failed' for row in checks) else 'awaiting_visual_review', 'checks': checks, 'steps': steps, 'comparisons': comparisons, 'limitations': ['Strict 900px no-overflow fails: official source min-width1080 is retained.', 'App-only landing is not proof of downstream ticket workflow coverage.']}
    (REPORTS / 'attractions-boundary-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'failures': [row['name'] for row in checks if row['status'] == 'failed']}))


if __name__ == '__main__':
    run()
