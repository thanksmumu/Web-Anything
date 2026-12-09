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
    checks = []
    comparisons = []
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']

    def step(action, target, expected, value=None):
        before = worker('snapshot', session)
        arguments = [session, target]
        if value is not None:
            arguments.append(value)
        worker(action, *arguments)
        time.sleep(0.4)
        after = worker('snapshot', session)
        passed = expected in after['body_text'] or expected in after['url']
        steps.append({'id': 'calendar-%02d' % (len(steps) + 1), 'source_route': SOURCE if steps else 'https://www.ctrip.com/', 'local_route': before['url'].replace(URL, ''), 'action': action, 'target': target, 'value': value, 'expected_state': expected, 'status': 'passed' if passed else 'failed'})
        assert passed, steps[-1]

    def capture(name, reference):
        image = worker('screenshot', session, '--name', 'ai-calendar-final-' + name + '-b5')
        source = ROOT / reference
        output = REPORTS / ('ai-calendar-' + name + '-comparison.png')
        colors = compare_screenshots(source, image['path'], output)
        comparisons.append({'name': name, 'source': reference, 'candidate': image, 'comparison': str(output.relative_to(ROOT)), 'color_management': colors, 'status': 'awaiting_visual_inspection'})

    def source(name):
        return 'evidence/browser-worker/authorized-browser-export/routes/ai-planner-' + name + '-b5.source-visible.png'

    try:
        step('click', '#nav-ai-planner', '/ai-planner')
        step('click', '#ai-dates', '灵活时间')
        step('click', '#ai-calendar-tab', '2026年11月')
        capture('entry', source('calendar'))
        step('click', '[role="checkbox"][aria-label^="2026年11月20日"]', '11月20日 周五 - 请选择')
        capture('start', source('calendar-start'))
        step('click', '[role="checkbox"][aria-label^="2026年11月23日"]', '11月20日 周五 - 11月23日 周一 (4 天)')
        capture('range', source('calendar-range'))
        step('click', '#ai-calendar-next', '2026年12月')
        capture('next', source('calendar-next'))
        step('click', '#ai-calendar-previous', '2026年11月')
        step('click', '#ai-calendar-done', 'state=selected')
        capture('confirmed', source('calendar-confirmed'))
        assert '11月20日 周五 - 11月23日 周一 (4 天)' in worker('snapshot', session)['body_text']
        step('click', '#ai-dates', '2026年11月')
        step('click', '#ai-flexible-tab', '灵活时间')
        step('click', '#ai-day-3', '3 天')
        step('click', '#ai-month-12', '12月的任意日期(3 天）')
        capture('month', source('flexible-month'))
        step('click', '#ai-days-done', 'state=selected')
        capture('month-confirmed', source('flexible-confirmed'))
        step('click', '#ai-dates', '灵活时间')
        step('click', '#ai-month-11', '11月的任意日期(3 天）')
        step('click', '#ai-day-3', '11月的任意日期')
        step('fill', '#ai-custom-days', '11月的任意日期(10 天）', '10')
        step('fill', '#ai-custom-days', '11月的任意日期(10 天）', '0')
        step('fill', '#ai-custom-days', '11月的任意日期(31 天）', '31')
        step('click', '#ai-days-increase', '11月的任意日期(32 天）')
        step('fill', '#ai-custom-days', '输入时间超过最大天数限制', '99')
        capture('limit', 'evidence/browser-worker/f7538aded83d83df10749d97/questions/e64fd11c3bb03081.png')
        step('fill', '#ai-custom-days', '11月的任意日期(60 天）', '60')
        capture('custom', 'evidence/browser-worker/f7538aded83d83df10749d97/questions/ccf88f11403de89c.png')
        step('click', '#ai-days-decrease', '11月的任意日期(59 天）')
        step('fill', '#ai-custom-days', '11月的任意日期(90 天）', '90')
        step('fill', '#ai-custom-days', '输入时间超过最大天数限制', '91')
        step('click', '#ai-days-done', 'state=selected')
        assert '11月的任意日期(90 天）' in worker('snapshot', session)['body_text']
        step('press', 'body', '灵活时间', 'Alt+ArrowLeft')
        step('press', 'body', 'state=selected', 'Alt+ArrowRight')
        logs = worker('logs', session)
        (REPORTS / 'ai-calendar-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
        failures = [row for row in logs['requests'] if row.get('status', 0) >= 400]
        external = [row for row in logs['requests'] if not row['url'].startswith(URL)]
        checks.append({'name': 'calendar_console_network', 'status': 'passed' if not failures and not external and not logs['console_errors'] and not logs['blocked_requests'] else 'failed', 'http_failures': failures, 'external_requests': external, 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests']})
        audits = json.loads(OPENER.open(URL + '/api/runtime-audit').read())
        rows = [row for row in audits if row['route'].startswith('/ai-planner')]
        checks.append({'name': 'calendar_desktop_resources_overflow', 'status': 'passed' if rows and not any(row['overflow'] or row['broken_images'] for row in rows) else 'failed', 'audits': rows})
    except Exception as error:
        checks.append({'name': 'calendar_replay', 'status': 'failed', 'error': str(error)})
    finally:
        worker('close', session)
    report = {'schema_version': 1, 'status': 'passed_interactions_visual_separate' if checks and all(row['status'] == 'passed' for row in checks) and all(row['status'] == 'passed' for row in steps) else 'failed', 'steps': steps, 'checks': checks, 'comparisons': comparisons, 'scope': 'Bounded anonymous date/calendar selection. This does not verify the AI family or generated-itinerary output.'}
    (REPORTS / 'ai-calendar-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'steps': len(steps), 'checks': checks[:1]}))


if __name__ == '__main__':
    run()
