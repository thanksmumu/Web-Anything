import ast
import hashlib
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

from color_managed_comparison import compare_screenshots

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
sys.path.insert(0, str(BASE / 'tools'))
from browser_replay import worker

REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = 'http://127.0.0.1:5002'
SOURCE = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def run():
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']
    steps = []
    shots = []
    audits = []
    checks = []

    def record(action, target, expected, value=None, source='https://vacations.ctrip.com/'):
        before = worker('snapshot', session)
        arguments = [session, target]
        if value is not None:
            arguments.append(value)
        result = worker(action, *arguments)
        time.sleep(0.3)
        after = worker('snapshot', session)
        passed = expected in after.get('body_text', '') or expected in after['url']
        item = {'id': 'vacation-%02d' % (len(steps) + 1), 'source_route': source, 'local_route': before['url'].replace(URL, ''), 'action': action, 'target': target, 'expected_state': expected, 'status': 'passed' if passed else 'failed', 'result': result}
        if value is not None:
            item['value'] = value
        steps.append(item)
        if not passed:
            worker('ask', session, 'Identify the visible state preventing the recorded vacation replay step.')
            raise AssertionError(item)

    def capture(name, source_name, offset=0):
        if offset:
            worker('scroll', session, '--pixels', str(offset))
        time.sleep(0.7)
        screenshot = worker('screenshot', session, '--name', 'vacation-final-' + name)
        rows = json.loads(OPENER.open(URL + '/api/runtime-audit').read())
        route = worker('snapshot', session)['url'].replace(URL, '')
        matching = [row for row in rows if row['route'] == route]
        audit = matching[-1] if matching else {}
        audits.append(audit)
        source_path = SOURCE / (source_name + '.source-visible.png')
        output = REPORTS / ('vacation-final-' + name + '-comparison.png')
        color_management = compare_screenshots(source_path, screenshot['path'], output)
        assert color_management['source']['dimensions'] == [1920, 992]
        shots.append({'name': name, 'route': route, 'source': str(source_path.relative_to(ROOT)), 'candidate': screenshot, 'side_by_side': str(output.relative_to(ROOT)), 'scroll_y': offset, 'mean_absolute_channel_difference': color_management['mean_absolute_channel_difference'], 'color_management': color_management, 'status': 'awaiting_visual_inspection'})

    try:
        record('click', '#nav-vacations', '/vacations')
        capture('home', 'vacation-home-settled-b1')
        record('fill', '#online-search-input-box', '旅游', '上海')
        record('click', '.main_search_btn', '/vacations/results')
        capture('results', 'vacation-shanghai-results-b3', 92)
        record('press', 'body', '/vacations', 'Alt+ArrowLeft')
        record('click', 'a[href="/vacations/detail/p3541461"]:has-text("苏州")', '查询资源')
        capture('detail', 'vacation-tour-detail-b3')
        record('click', '[data-testid="test_search_btn"]', '查询资源')
        record('click', '.detail_calendar [id^="dev-103803-date-click-2026-11-09-"]', '下一步', source='https://vacations.ctrip.com/travel/detail/p3541461/?city=2')
        capture('selected', 'vacation-availability-selected-b1')
        record('click', '[data-testid="test_confirm_btn"]', '/vacations/review', source='https://vacations.ctrip.com/travel/detail/p3541461/?city=2')
        capture('review', 'vacation-safe-review-b1')
        record('click', '#vacation-review-back', '下一步')
        checks.append({'name': 'vacation_route_control_replay', 'status': 'passed', 'steps': len(steps)})
        logs = worker('logs', session)
        (REPORTS / 'vacation-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
        failures = [row for row in logs['requests'] if row.get('status', 0) and row['status'] >= 400]
        external = [row for row in logs['requests'] if not row['url'].startswith(URL)]
        checks.append({'name': 'vacation_console_network_http', 'status': 'passed' if not logs['console_errors'] and not logs['blocked_requests'] and not failures and not external else 'failed', 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests'], 'http_failures': failures, 'external_requests': external})
        checks.append({'name': 'vacation_overflow', 'status': 'passed' if all(not row.get('overflow', True) for row in audits) else 'failed'})
        broken = [{'route': row['route'], 'broken_images': row.get('broken_images'), 'sources': row.get('broken_image_sources')} for row in audits if row.get('broken_images')]
        checks.append({'name': 'vacation_broken_resources', 'status': 'failed' if broken else 'passed', 'failures': broken})
        for path in [BASE / 'vacations.py', BASE / 'tools/prepare_vacations.py', Path(__file__)]:
            ast.parse(path.read_text())
        checks.append({'name': 'vacation_python_syntax', 'status': 'passed'})
    except Exception as error:
        checks.append({'name': 'vacation_replay', 'status': 'failed', 'error': str(error)})
    finally:
        worker('close', session)
        report = {'schema_version': 1, 'status': 'passed' if checks and all(row['status'] == 'passed' for row in checks) else 'failed', 'checks': checks, 'steps': steps, 'screenshots': shots, 'audits': audits}
        (REPORTS / 'vacation-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps({'status': report['status'], 'checks': checks}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    run()
