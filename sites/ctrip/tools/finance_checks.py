import json
import os
import sys
import time
import urllib.request
from pathlib import Path
from lxml import html
BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
sys.path.insert(0, str(BASE / 'tools'))
from browser_replay import worker
from color_managed_comparison import compare_screenshots
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
SOURCES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
SOURCE = 'https://jr.ctrip.com/?clientSource=CTRIP&version=2.0'
checks = []
steps = []
comparisons = []

def audit(route, width=1920):
    rows = json.loads(urllib.request.urlopen(URL + '/api/runtime-audit').read())
    matching = [row for row in rows if row['route'] == route and row['width'] == width and 'finance_geometry' in row]
    if not matching:
        raise AssertionError('Missing finance audit: ' + route)
    return matching[-1]

def resources(session, name):
    logs = worker('logs', session)
    failures = [row for row in logs['requests'] if row.get('status', 0) >= 400 or not row['url'].startswith(URL)]
    checks.append({'id': name, 'status': 'passed' if not failures and not logs['blocked_requests'] and not logs['console_errors'] else 'failed', 'http_or_external': failures, 'blocked_requests': logs['blocked_requests'], 'console_errors': logs['console_errors']})

session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']
try:
    worker('click', session, '#nav-finance')
    time.sleep(0.6)
    snapshot = worker('snapshot', session)
    checks.append({'id': 'finance-global-entry', 'status': 'passed' if snapshot['url'] == URL + '/finance' else 'failed'})
    steps.append({'id': 'finance-entry', 'source_route': 'https://www.ctrip.com/', 'local_route': '/', 'action': 'click', 'target': '#nav-finance', 'expected_state': '携程金融-分期借款助力旅行'})
    for control, slide, tab, expected in [
        ('#finance-slide-0', '0', '信用贷', '携程金融'),
        ('#finance-slide-next', '1', '信用贷', '资金周转 安全便捷'),
        ('#finance-slide-previous', '0', '信用贷', '携程金融'),
        ('#finance-slide-1', '1', '信用贷', '资金周转 安全便捷'),
        ('#finance-slide-2', '2', '信用贷', '个性化融资方案'),
        ('#finance-personal-1', '2', '拿去花|信用购', '先消费'),
        ('#finance-personal-2', '2', '联名卡', '场景丰富'),
        ('#finance-personal-0', '2', '信用贷', '资金周转'),
    ]:
        before = worker('snapshot', session)
        worker('click', session, control)
        time.sleep(0.45)
        snapshot = worker('snapshot', session)
        state = audit(snapshot['url'].replace(URL, ''))
        passed = state['finance_slide'] == slide and state['finance_tab'] == tab and (expected in state['finance_panel'] or expected in snapshot['body_text'])
        checks.append({'id': control[1:], 'status': 'passed' if passed else 'failed', 'slide': state['finance_slide'], 'tab': state['finance_tab'], 'expected': expected})
        steps.append({'id': control[1:], 'source_route': SOURCE, 'local_route': before['url'].replace(URL, ''), 'action': 'click', 'target': control, 'expected_state': expected})
    worker('reload', session)
    time.sleep(0.5)
    state = audit(worker('snapshot', session)['url'].replace(URL, ''))
    checks.append({'id': 'finance-query-reload', 'status': 'passed' if state['finance_slide'] == '2' and state['finance_tab'] == '信用贷' else 'failed'})
    resources(session, 'finance-workflow-resources')
finally:
    worker('close', session)

samples = [
    ('entry', '/finance', 'finance-entry', 1920, None),
    ('slide1', '/finance?slide=0', 'finance-slide1', 1920, None),
    ('credit', '/finance?slide=0', 'finance-credit', 1920, '#finance-personal-1'),
    ('card', '/finance?slide=1', 'finance-card', 1920, '#finance-personal-2'),
    ('responsive900', '/finance', 'finance-home-900', 900, None),
]
for name, route, capture, width, target in samples:
    session = worker('open', '--kind', 'candidate', '--url', URL + route, '--width', str(width), '--height', '992')['session_id']
    try:
        time.sleep(1)
        if target:
            worker('click', session, target)
            time.sleep(0.6)
        snapshot = worker('snapshot', session)
        state = audit(snapshot['url'].replace(URL, ''), width)
        shot = worker('screenshot', session, '--name', 'finance-' + name + '-b3')
        resources(session, 'finance-' + name + '-resources')
        checks.append({'id': 'finance-' + name + '-overflow-images', 'status': 'passed' if not state['overflow'] and not state['broken_images'] else 'failed', 'audit': state})
        source = json.loads((SOURCES / (capture + '-b3-1794255287.json')).read_text())
        root = html.fromstring(source['html'])
        styles = {node['node_id']: node for node in source['computed_styles']}
        geometry = []
        for selector, box in state['finance_geometry'].items():
            nodes = root.find_class(selector[1:])
            if not nodes:
                continue
            reference = styles.get(nodes[0].get('data-webanything-node-id'))
            if reference:
                maximum = max(abs(box[key] - reference['rect'][key]) for key in ['x', 'y', 'width', 'height'])
                geometry.append({'selector': selector, 'source': reference['rect'], 'candidate': box, 'maximum_difference': maximum, 'status': 'passed' if maximum <= 1 else 'failed'})
        pair = REPORTS / ('finance-' + name + '-comparison.png')
        visual = compare_screenshots(SOURCES / (capture + '-b3-1794255287.source-visible.png'), shot['path'], pair)
        comparisons.append({'name': name, 'route': route, 'source': 'evidence/browser-worker/authorized-browser-export/routes/' + capture + '-b3-1794255287.json', 'candidate': shot, 'side_by_side': str(pair.relative_to(ROOT)), 'geometry': geometry, 'pixel_diagnostic': visual, 'status': 'passed_geometry_pixel_diagnostic' if geometry and all(row['status'] == 'passed' for row in geometry) else 'failed_geometry'})
    finally:
        worker('close', session)

report = {'schema_version': 1, 'site_id': 'www-ctrip-com-sitewide-full', 'status': 'passed_scoped_landing' if all(row['status'] == 'passed' for row in checks) and all(row['status'] == 'passed_geometry_pixel_diagnostic' for row in comparisons) else 'failed', 'scope': 'Observed public finance landing, hero and personal-finance tabs only. Not business travel, financial applications, account information, calculators or transactions.', 'checks': checks, 'steps': steps, 'comparisons': comparisons}
(REPORTS / 'finance-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10))
print(json.dumps({'status': report['status'], 'failed_checks': [row['id'] for row in checks if row['status'] != 'passed'], 'visual': [(row['name'], row['status'], row['pixel_diagnostic']['mean_absolute_channel_difference']) for row in comparisons]}))
