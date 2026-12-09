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
URL = 'http://127.0.0.1:5002'
SOURCE = 'https://www.ctrip.com/webapp/tripmap/tripplanner?source=c_online_homepage'
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def run():
    steps = []
    comparisons = []
    checks = []
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']

    def step(action, target, expected, value=None):
        before = worker('snapshot', session)
        arguments = [session, target]
        if value is not None:
            arguments.append(value)
        worker(action, *arguments)
        time.sleep(0.7)
        after = worker('snapshot', session)
        passed = expected in after['body_text'] or expected in after['url']
        steps.append({'id': 'ai-%02d' % (len(steps) + 1), 'source_route': SOURCE if steps else 'https://www.ctrip.com/', 'local_route': before['url'].replace(URL, ''), 'action': action, 'target': target, 'value': value, 'expected_state': expected, 'status': 'passed' if passed else 'failed'})
        assert passed, steps[-1]

    def capture(name, source_name):
        time.sleep(0.5)
        image = worker('screenshot', session, '--name', 'ai-final-' + name + '-b4')
        source = ROOT / ('evidence/browser-worker/authorized-browser-export/routes/ai-planner-' + source_name + '-b4.source-visible.png')
        output = REPORTS / ('ai-' + name + '-comparison.png')
        colors = compare_screenshots(source, image['path'], output)
        comparisons.append({'name': name, 'source': str(source.relative_to(ROOT)), 'candidate': image, 'comparison': str(output.relative_to(ROOT)), 'color_management': colors, 'status': 'awaiting_visual_inspection'})

    try:
        step('click', '#nav-ai-planner', '/ai-planner')
        capture('entry', 'entry')
        step('click', '#ai-plan', '目的地')
        assert any(action.get('label') == '请输入一个目的地' for action in worker('snapshot', session)['actions'])
        capture('validation', 'validation-observed')
        step('fill', '#ai-destination', '没有找到相关结果', '上海')
        capture('empty', 'destination-empty')
        step('click', '#ai-plan', '目的地')
        step('click', '#ai-preferences', '最多可输入1000字')
        capture('preferences', 'preferences')
        step('fill', '#ai-preferences-input', '4/1000', '亲子旅行')
        step('click', '#ai-preferences-clear', '0/1000')
        step('fill', '#ai-preferences-input', '4/1000', '亲子旅行')
        step('click', '#ai-preferences-done', '我的线路')
        step('click', '#ai-preferences', '4/1000')
        step('press', 'body', '我的线路', 'Escape')
        step('click', '#ai-dates', '灵活时间')
        capture('dates', 'dates')
        step('click', '#ai-day-3', '3 天')
        step('click', '#ai-days-done', '3 天')
        capture('selected', 'three-days')
        step('click', '#ai-departure', '定位')
        capture('departure', 'departure')
        step('press', 'body', '我的线路', 'Escape')
        step('click', '#ai-manual-create', '/signin')
        step('press', 'body', '/ai-planner', 'Alt+ArrowLeft')
        step('click', '#ai-signin', '/signin')
        logs = worker('logs', session)
        (REPORTS / 'ai-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
        failures = [row for row in logs['requests'] if row.get('status', 0) >= 400]
        external = [row for row in logs['requests'] if not row['url'].startswith(URL)]
        checks.append({'name': 'ai_console_network', 'status': 'failed' if failures or external or logs['console_errors'] or logs['blocked_requests'] else 'passed', 'http_failures': failures, 'external_requests': external, 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests']})
        audits = json.loads(OPENER.open(URL + '/api/runtime-audit').read())
        rows = [row for row in audits if row['route'].startswith('/ai-planner')]
        checks.append({'name': 'ai_desktop_resources_overflow', 'status': 'failed' if any(row['overflow'] or row['broken_images'] for row in rows) else 'passed', 'audits': rows})
    except Exception as error:
        checks.append({'name': 'ai_replay', 'status': 'failed', 'error': str(error)})
    finally:
        worker('close', session)
    responsive = worker('open', '--kind', 'candidate', '--url', URL + '/ai-planner', '--width', '900', '--height', '992')['session_id']
    try:
        time.sleep(0.7)
        image = worker('screenshot', responsive, '--name', 'ai-responsive-900-b4')
        source = ROOT / 'evidence/browser-worker/authorized-browser-export/routes/ai-planner-responsive-900-b4.source-visible.png'
        output = REPORTS / 'ai-responsive-900-comparison.png'
        colors = compare_screenshots(source, image['path'], output)
        rows = json.loads(OPENER.open(URL + '/api/runtime-audit').read())
        audit = [row for row in rows if row['route'] == '/ai-planner' and row['width'] == 900][-1]
        checks.append({'name': 'ai_responsive_900', 'status': 'failed' if audit['overflow'] or audit['broken_images'] else 'passed', 'audit': audit})
        comparisons.append({'name': 'responsive-900', 'source': str(source.relative_to(ROOT)), 'candidate': image, 'comparison': str(output.relative_to(ROOT)), 'color_management': colors, 'status': 'awaiting_visual_inspection'})
    finally:
        worker('close', responsive)
    report = {'schema_version': 1, 'status': 'failed' if any(row['status'] == 'failed' for row in checks) else 'passed_interactions_visual_pending', 'steps': steps, 'checks': checks, 'comparisons': comparisons, 'limitations': ['Map data/search requests are blocked upstream. Map, alternate departure selections, location and generated itinerary controls are not closed; no family verification claimed.', 'This replay compares the three-day selection; the separate calendar replay covers range and month states. Responsive overflow is still an acceptance failure.']}
    (REPORTS / 'ai-planner-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'steps': len(steps), 'checks': checks}, ensure_ascii=False))


if __name__ == '__main__':
    run()
