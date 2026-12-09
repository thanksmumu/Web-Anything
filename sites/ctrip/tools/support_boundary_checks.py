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
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']
    try:
        worker('press', session, '#header-customer-service', 'Enter')
        worker('press', session, '#header-customer-service', 'ArrowDown')
        time.sleep(0.3)
        state = worker('snapshot', session)
        label = '访问客服中心'
        visible = [row for row in state['actions'] if row['label'].strip() == label]
        source = json.loads((ROOT / 'evidence/browser-worker/authorized-browser-export/routes/account-customer-service-menu-b10.json').read_text())
        reference = [row['rect'] for row in source['actions'] if row.get('label', '').strip() == label]
        actual = [row['rect'] for row in visible]
        checks.append({'name': 'menu_keyboard_and_geometry', 'status': 'passed' if actual == reference and len(actual) == 1 else 'failed', 'source': reference, 'candidate': actual})
        shot = worker('screenshot', session, '--name', 'support-menu-keyboard-b3')
        pair = REPORTS / 'support-menu-comparison.png'
        comparison = compare_screenshots(ROOT / 'evidence/browser-worker/authorized-browser-export/routes/account-customer-service-menu-b10.source-visible.png', shot['path'], pair)
        checks.append({'name': 'menu_visual', 'status': 'awaiting_visual_inspection', 'side_by_side': str(pair.relative_to(ROOT)), 'candidate': shot, 'color_management': comparison})
        worker('press', session, '#customer-service-menu a', 'Escape')
        closed = worker('snapshot', session)
        checks.append({'name': 'menu_escape', 'status': 'passed' if not any(row['label'].strip() == label for row in closed['actions']) else 'failed'})
        worker('press', session, '#header-customer-service', 'ArrowDown')
        worker('press', session, '#customer-service-menu a', 'Enter')
        checks.append({'name': 'menu_keyboard_navigation', 'status': 'passed' if worker('snapshot', session)['url'] == URL + '/customer-service' else 'failed'})
        logs = worker('logs', session)
        issues = [row for row in logs['requests'] if row.get('status', 0) >= 400 or not row['url'].startswith(URL)]
        checks.append({'name': 'menu_resources', 'status': 'passed' if not issues and not logs['console_errors'] and not logs['blocked_requests'] else 'failed', 'issues': issues, 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests']})
    finally:
        worker('close', session)
    responsive = worker('open', '--kind', 'candidate', '--url', URL + '/help', '--width', '900', '--height', '992')['session_id']
    try:
        for route in ['/help', '/customer-service']:
            worker('goto', responsive, URL + route)
            time.sleep(0.8)
            rows = json.load(OPENER.open(URL + '/api/runtime-audit'))
            audit = [row for row in rows if row['route'] == route and row['width'] == 900][-1]
            shot = worker('screenshot', responsive, '--name', 'support-900-' + route.strip('/') + '-b3')
            checks.append({'name': route + '_responsive_900', 'status': 'failed' if audit['overflow'] or audit['broken_images'] else 'passed', 'audit': audit, 'candidate': shot, 'limitation': 'No responsive source comparison passed; desktop legacy fixed-width geometry is not waived.'})
    finally:
        worker('close', responsive)
    html = OPENER.open(URL + '/help/search?keyword=%3Cimg%20src%3Dx%3E').read().decode()
    checks.append({'name': 'keyword_html_escaping', 'status': 'passed' if '&lt;img src=x&gt;' in html and '<img src=x>' not in html else 'failed'})
    report = {'schema_version': 1, 'status': 'failed' if any(row['status'] == 'failed' for row in checks) else 'awaiting_visual_inspection', 'checks': checks}
    (REPORTS / 'support-boundary-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10))
    print(json.dumps({'status': report['status'], 'failures': [row['name'] for row in checks if row['status'] == 'failed']}))


if __name__ == '__main__':
    run()
