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
URL = 'http://127.0.0.1:5002'
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def run():
    results = []
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']
    try:
        manifest = json.loads((BASE / 'coverage-manifest.json').read_text())
        routes = sorted({route for family in manifest['families'] for route in family['candidate_routes'] if '<' not in route})
        for route in routes:
            encoded = urllib.request.quote(route, safe='/:?=&')
            response = OPENER.open(URL + encoded)
            payload = response.read()
            if response.headers.get_content_type() == 'text/html':
                worker('goto', session, URL + encoded)
                time.sleep(0.35)
                snapshot = worker('snapshot', session)
                audits = json.loads(OPENER.open(URL + '/api/runtime-audit').read())
                current = snapshot['url'].replace(URL, '')
                matching = [row for row in audits if row['route'] == current]
                audit = matching[-1] if matching else {}
                results.append({'route': route, 'status': 'passed' if audit and not audit['overflow'] and audit['broken_images'] == 0 and not snapshot['console_errors'] else 'failed', 'audit': audit})
            else:
                results.append({'route': route, 'status': 'passed', 'bytes': len(payload), 'content_type': response.headers.get_content_type()})
        logs = worker('logs', session)
        failures = [row for row in logs['requests'] if row.get('status', 0) and row['status'] >= 400]
        external = [row for row in logs['requests'] if not row['url'].startswith(URL)]
        results.append({'name': 'declared_route_network', 'status': 'passed' if not failures and not external and not logs['console_errors'] and not logs['blocked_requests'] else 'failed', 'http_failures': failures, 'external_requests': external, 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests']})
    finally:
        worker('close', session)
    session = worker('open', '--kind', 'candidate', '--url', URL + '/vacations', '--width', '900', '--height', '992')['session_id']
    try:
        time.sleep(0.5)
        snapshot = worker('snapshot', session)
        image = worker('screenshot', session, '--name', 'vacation-responsive-900-b2')
        source_path = ROOT / 'evidence/browser-worker/authorized-browser-export/routes/vacation-responsive-900-b2.source-visible.png'
        output = REPORTS / 'vacation-responsive-900-comparison.png'
        color_management = compare_screenshots(source_path, image['path'], output)
        audits = json.loads(OPENER.open(URL + '/api/runtime-audit').read())
        audit = [row for row in audits if row['route'] == '/vacations' and row['width'] == 900][-1]
        results.append({'name': 'vacation_responsive_900', 'status': 'failed' if audit['overflow'] or audit['broken_images'] or snapshot['console_errors'] else 'passed', 'audit': audit, 'screenshot': image, 'source': str(source_path.relative_to(ROOT)), 'side_by_side': str(output.relative_to(ROOT)), 'mean_absolute_channel_difference': color_management['mean_absolute_channel_difference'], 'color_management': color_management, 'scope': 'Representative vacation landing only; full responsive acceptance requires no clipping or overflow.'})
    finally:
        worker('close', session)
    report = {'schema_version': 1, 'status': 'passed' if all(row['status'] == 'passed' for row in results) else 'failed', 'checks': results}
    (REPORTS / 'vacation-repair-gates.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'failures': [row.get('route', row.get('name')) for row in results if row['status'] != 'passed'], 'checks': len(results)}))


if __name__ == '__main__':
    run()
