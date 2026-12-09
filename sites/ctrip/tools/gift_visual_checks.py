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
checks = []
comparisons = []
samples = [
    ('home', '/gifts', 'gift-entry-b2-1794245129', 1920),
    ('detail', '/gifts/virtual/471', 'gift-electronic-detail-b2-1794245129', 1920),
    ('selected', '/gifts/virtual/471?q200=1', 'gift-electronic-selected-b2-1794245129', 1920),
    ('error', '/gifts/virtual/471?q200=1&state=error', 'gift-purchase-error-boundary-b2-1794245129', 1920),
    ('custom', '/gifts/virtual/471?custom=300&q300=1&q200=100', 'gift-custom-300-b3-1794255287', 1920),
    ('invalid', '/gifts/virtual/471?custom=300&q300=1&q200=100', 'gift-custom-invalid-b3-1794255287', 1920),
    ('responsive900', '/gifts', 'gift-home-900-b3-1794255287', 900),
]
for name, route, source_name, width in samples:
    session = worker('open', '--kind', 'candidate', '--url', URL + route, '--width', str(width), '--height', '992')['session_id']
    try:
        time.sleep(1.2)
        if name == 'invalid':
            worker('fill', session, '#gift-custom-amount', '99')
            worker('press', session, '#gift-custom-amount', 'Tab')
            time.sleep(0.4)
        snapshot = worker('snapshot', session)
        shot = worker('screenshot', session, '--name', 'gift-visual-' + name + '-b3')
        logs = worker('logs', session)
        audits = json.loads(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(URL + '/api/runtime-audit').read())
        matching = [row for row in audits if row['route'].split('?')[0] == route.split('?')[0] and row['width'] == width and 'gift_geometry' in row]
        audit = matching[-1] if matching else {}
        source = json.loads((SOURCES / (source_name + '.json')).read_text())
        root = html.fromstring(source['html'])
        styles = {node['node_id']: node for node in source['computed_styles']}
        geometry = []
        for selector, box in audit.get('gift_geometry', {}).items():
            if selector.startswith('#'):
                nodes = root.xpath('//*[@id=' + json.dumps(selector[1:]) + ']')
            else:
                nodes = root.xpath('//*[contains(concat(" ",normalize-space(@class)," "),' + json.dumps(' ' + selector[1:] + ' ') + ')]')
            if not nodes:
                continue
            reference = styles.get(nodes[0].get('data-webanything-node-id'))
            if not reference:
                continue
            differences = {key: abs(box[key] - reference['rect'][key]) for key in ['x', 'y', 'width', 'height']}
            geometry.append({'selector': selector, 'source': reference['rect'], 'candidate': box, 'maximum_difference': max(differences.values()), 'status': 'passed' if max(differences.values()) <= 1 else 'failed'})
        pair = REPORTS / ('gift-' + name + '-comparison.png')
        visual = compare_screenshots(SOURCES / (source_name + '.source-visible.png'), shot['path'], pair)
        comparisons.append({'name': name, 'route': route, 'source': str((SOURCES / (source_name + '.source-visible.png')).relative_to(ROOT)), 'candidate': shot, 'side_by_side': str(pair.relative_to(ROOT)), 'color_management': visual, 'geometry': geometry, 'status': 'passed_geometry_pixel_diagnostic' if geometry and all(row['status'] == 'passed' for row in geometry) else 'failed_geometry'})
        checks.append({'name': name + '_resources_console_network', 'status': 'passed' if audit and not audit['broken_images'] and not snapshot['console_errors'] and not logs['blocked_requests'] and not [row for row in logs['requests'] if row.get('status', 0) >= 400 or not row['url'].startswith(URL)] else 'failed', 'audit': audit, 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests'], 'http_or_external': [row for row in logs['requests'] if row.get('status', 0) >= 400 or not row['url'].startswith(URL)]})
        checks.append({'name': name + '_no_overflow', 'status': 'passed' if audit and not audit['overflow'] else 'failed', 'width': width, 'scroll_width': audit.get('scroll_width')})
    finally:
        worker('close', session)
report = {'schema_version': 1, 'site_id': 'www-ctrip-com-sitewide-full', 'status': 'passed' if all(row['status'] == 'passed' for row in checks) and all(row['status'] == 'passed_geometry_pixel_diagnostic' for row in comparisons) else 'failed', 'scope': 'Captured gift-card subset; pixel metrics are diagnostics, not a family acceptance waiver.', 'checks': checks, 'comparisons': comparisons}
(REPORTS / 'gift-visual-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10))
print(json.dumps({'status': report['status'], 'failures': [row['name'] for row in checks if row['status'] != 'passed'], 'visual': [(row['name'], row['status'], row['color_management']['mean_absolute_channel_difference']) for row in comparisons]}))
