import hashlib
import json
import os
import urllib.request
from pathlib import Path

from browser_replay import worker
from color_managed_comparison import compare_screenshots

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
SOURCE = 'https://trains.ctrip.com/'


def run():
    checks = []
    steps = []
    comparisons = []
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']

    def record(name, passed, **details):
        checks.append({'name': name, 'status': 'passed' if passed else 'failed', **details})

    def act(command, target, expected, value=None):
        before = worker('snapshot', session)
        args = [session, target] + ([value] if value is not None else [])
        worker(command, *args)
        after = worker('snapshot', session)
        passed = expected in after['body_text'] or expected in after['url']
        row = {'id': 'train-calendar-%02d' % (len(steps) + 1), 'source_route': SOURCE, 'local_route': before['url'].replace(URL, ''), 'action': command, 'target': target, 'expected_state': expected, 'status': 'passed' if passed else 'failed'}
        if value is not None:
            row['value'] = value
        steps.append(row)
        if not passed:
            raise AssertionError(row)
        return after

    try:
        act('click', '#nav-trains', '国内火车票')
        act('click', '#nav-domestic-trains', '热门路线')
        act('fill', '#label-departStation', '热门路线', '上海')
        act('fill', '#label-arriveStation', '热门路线', '北京')
        act('fill', '#label-departDate', '热门路线', '2026-11-16')
        state = act('click', '#label-departDate ~ i', '2026年 11月')
        enabled = [row for row in state['actions'] if row['tag'] == 'li' and row.get('role') == 'button' and row['rect']['width'] == 50 and row['rect']['height'] == 50]
        record('past_days_not_actionable', len(enabled) == 46 and min(row['rect']['y'] for row in enabled if row['rect']['x'] < 1200) == 604)
        record('current_day_actionable', any(row['rect'] == {'x': 881, 'y': 604, 'width': 50, 'height': 50} for row in enabled))
        screenshot = worker('screenshot', session, '--name', 'train-calendar-final-b10')
        source = ROOT / 'evidence/browser-worker/9d6903b2fd00b0989fa2221b/train-calendar-date16-source-b10.png'
        output = REPORTS / 'train-calendar-desktop-side-by-side.png'
        comparison = compare_screenshots(source, screenshot['path'], output)
        comparisons.append({'source': str(source.relative_to(ROOT)), 'candidate': screenshot['path'], 'side_by_side': str(output.relative_to(ROOT)), 'viewport': [1920, 992], 'state': 'November 16, 2026 selected; anonymous; scrollY0; November/December months', 'status': 'awaiting_visual_inspection', 'color_management': comparison})
        previous = next(row for row in state['actions'] if row['label'] == '前两个月')['rect']
        following = next(row for row in state['actions'] if row['label'] == '后两个月')['rect']
        record('captured_desktop_arrow_geometry', previous == {'x': 815, 'y': 360, 'width': 48, 'height': 48} and following == {'x': 1549, 'y': 360, 'width': 48, 'height': 48}, previous=previous, following=following)
        act('click', '#train-calendar-next', '2027年 1月')
        state = worker('snapshot', session)
        record('booking_window_end', len([row for row in state['actions'] if row['tag'] == 'li' and row.get('role') == 'button' and row['rect']['width'] == 50 and row['rect']['height'] == 50]) == 2)
        act('click', '#train-calendar-previous', '2026年 11月')
        act('click', '#train-calendar-day-2026-11-20', '星期五')
        state = worker('snapshot', session)
        record('selection_closes_calendar', '2026年 11月' not in state['body_text'])
        act('click', '#label-departDate', '2026年 11月')
        act('press', '#label-departDate', '热门路线', 'Escape')
        record('escape_closes_calendar', '2026年 11月' not in worker('snapshot', session)['body_text'])
        act('press', '#label-departDate', '2026年 11月', 'ArrowDown')
        act('press', '#train-calendar-day-2026-11-21', '星期六', 'Enter')
        act('click', '#train-add-return', '返回日期')
        act('fill', '#label-returnDate', '返回日期', '2026-11-23')
        act('click', '#label-returnDate', '2026年 11月')
        state = worker('snapshot', session)
        record('return_not_before_departure', len([row for row in state['actions'] if row['tag'] == 'li' and row.get('role') == 'button' and row['rect']['width'] == 50 and row['rect']['height'] == 50]) == 41)
        act('click', '#train-calendar-day-2026-11-23', '星期一')
        act('click', '#train-submit', '价格排序')
        state = worker('snapshot', session)
        record('query_preserves_selected_dates', 'date=2026-11-21' in state['url'] and 'return_date=2026-11-23' in state['url'] and 'trip=round' in state['url'])
        act('click', '#label-departDate', '2026年 11月')
        act('click', '#train-calendar-day-2026-11-22', '星期日')
        worker('back', session)
        logs = worker('logs', session)
        failures = [row for row in logs['requests'] if (row.get('status') or 0) >= 400]
        external = [row for row in logs['requests'] if not row['url'].startswith(URL)]
        record('network_resources_console', not failures and not external and not logs['console_errors'] and not logs['blocked_requests'], http_failures=failures, external_requests=external, console_errors=logs['console_errors'], blocked_requests=logs['blocked_requests'])
        (REPORTS / 'train-calendar-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
    except Exception as error:
        record('calendar_replay', False, error=str(error))
    finally:
        worker('close', session)
    report = {'schema_version': 1, 'status': 'passed_interactions_visual_separate' if checks and all(row['status'] == 'passed' for row in checks) else 'failed', 'steps': steps, 'checks': checks, 'comparisons': comparisons, 'scope': 'Public train calendar only. Does not verify full train family or inherited passenger selector.'}
    (REPORTS / 'train-calendar-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    contract = {'schema_version': 1, 'site_id': 'www-ctrip-com-sitewide-full', 'task_query_sha256': hashlib.sha256((BASE / 'task-query.txt').read_bytes()).hexdigest(), 'steps': steps, 'terminal_expected_state': 'Round-trip dates selected and retained in result query; no upstream booking mutation.', 'replay_status': 'passed' if report['status'].startswith('passed') else 'failed', 'scope': report['scope']}
    (REPORTS / 'train-calendar-task-contract.json').write_text(json.dumps(contract, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'steps': len(steps), 'failures': [row['name'] for row in checks if row['status'] != 'passed']}))


if __name__ == '__main__':
    run()
