import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

from browser_replay import worker
from hotel_repair_checks import current_audit


REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ['WEBHARBOR_BASE_URL']


def run():
    session = worker('open', '--kind', 'candidate', '--url', URL + '/')['session_id']
    result = {'schema_version': 1, 'status': 'running', 'session_id': session, 'steps': [], 'states': []}

    def perform(action, target, expected, value=None):
        before = worker('snapshot', session)
        worker(action, session, target, *([value] if value is not None else []))
        time.sleep(0.16)
        snapshot = worker('snapshot', session, '--max-actions', '180')
        assert expected in snapshot['body_text'], (target, expected)
        assert not snapshot['console_errors'], snapshot['console_errors']
        record = {'id': 'hotel-dates-' + str(len(result['steps']) + 1).zfill(3), 'source_route': 'https://www.ctrip.com/', 'local_route': before['url'].removeprefix(URL), 'action': action, 'target': target, 'expected_state': expected}
        if value is not None:
            record['value'] = value
        result['steps'].append({'step': record, 'status': 'passed', 'snapshot': snapshot})
        print(record['id'], target, flush=True)
        return snapshot

    def screenshot(name, source=None):
        time.sleep(0.2)
        snapshot, audit = current_audit(session)
        assert not audit['overflow'] and not audit['broken_images'], audit
        result['states'].append({'name': name, 'source_capture': source or 'sitewide-hotel-dateflow-' + name + '-b1', 'snapshot': snapshot, 'audit': audit, 'screenshot': worker('screenshot', session, '--name', 'hotel-dates-' + name)})

    def date(value, expected, action='click'):
        return perform(action, '#hotel-date-' + value, expected)

    try:
        perform('click', '#nav-hotels', '目的地')
        perform('click', '#hotel-checkin', '入住和退房时间均为酒店当地时间。')
        screenshot('open', 'sitewide-hotel-dates')
        perform('press', '#hotel-calendar-prev', '2026年11月', 'Enter')
        date('2026-11-12', '11月13日')
        screenshot('start-12')
        perform('press', '#hotel-date-2026-11-11', '11月12日', 'Enter')
        date('2026-11-15', '(3 晚)', 'hover')
        screenshot('hover-15')
        date('2026-11-15', '3晚')
        screenshot('range-12-15')
        perform('click', '#hotel-checkout', '(3 晚)')
        screenshot('reopen')
        date('2026-11-10', '5晚')
        screenshot('start-10')
        date('2026-11-10', '5晚')
        screenshot('same-start')
        date('2026-12-31', '房间只可预定最多31晚', 'hover')
        screenshot('max31-hover')
        date('2026-12-31', '房间只可预定最多31晚')
        screenshot('max31-click')
        date('2026-11-20', '(10 晚)', 'hover')
        screenshot('valid-recovery')
        date('2026-11-20', '10晚')
        screenshot('range-10-20')
        perform('click', '#hotel-checkin', '(10 晚)')
        perform('click', '#hotel-calendar-next', '年1月')
        screenshot('next')
        perform('click', '#hotel-calendar-prev', '2026年11月')
        perform('press', '#hotel-calendar-next', '年1月', 'Enter')
        date('2026-12-05', '12月6日')
        screenshot('start-dec5')
        date('2026-12-08', '3晚')
        screenshot('range-dec5-8')
        perform('click', '#hotel-checkout', '年1月')
        screenshot('reopen-december')
        date('2026-12-05', '3晚')
        screenshot('start-dec5-preserve')
        date('2027-01-03', '(29 晚)', 'hover')
        screenshot('hover-jan3')
        date('2027-01-03', '29晚')
        screenshot('range-cross-year')
        perform('click', '#hotel-checkout', '(29 晚)')
        screenshot('cross-year-reopen')
        perform('press', 'body', '(29 晚)', 'Escape')
        screenshot('escape')
        perform('click', '#_allSearchKeyword', '29晚')
        screenshot('outside-close')
        assert '入住和退房时间均为酒店当地时间。' not in worker('snapshot', session)['body_text']
        perform('fill', '#hotels-destination', '目的地', '上海')
        perform('click', '#hotel-search', '29晚')
        snapshot = worker('snapshot', session)
        values = urllib.parse.parse_qs(urllib.parse.urlsplit(snapshot['url']).query)
        assert values['checkin'] == ['2026-12-05'] and values['checkout'] == ['2027-01-03'], values
        assert '12月5日(周六)' in snapshot['body_text'] and '1月3日(周日)' in snapshot['body_text']
        worker('reload', session)
        assert '29晚' in worker('snapshot', session)['body_text']
        worker('back', session)
        assert worker('snapshot', session)['url'].endswith('/hotels')
        worker('goto', session, URL + '/hotels?checkin=2026-12-05&checkout=2027-01-03')
        perform('click', '#hotel-checkin', '(29 晚)')
        screenshot('query-restored', 'sitewide-hotel-dateflow-cross-year-reopen-b1')
        result['query_restore'] = {'query': values, 'snapshot': worker('snapshot', session)}
        perform('click', '#_allSearchKeyword', '29晚')
        worker('goto', session, URL + '/hotels?checkin=2026-11-10&checkout=2026-11-20')
        perform('click', '#hotel-checkin', '(10 晚)')
        perform('click', '#hotel-calendar-next', '年1月')
        date('2026-12-05', '12月6日')
        date('2027-01-05', '(31 晚)', 'hover')
        screenshot('boundary31-hover', 'sitewide-hotel-dateflow-boundary31-hover-matched-b1')
        date('2027-01-06', '房间只可预定最多31晚', 'hover')
        screenshot('boundary32-hover', 'sitewide-hotel-dateflow-boundary32-hover-matched-b1')
        date('2027-01-05', '31晚')
        screenshot('boundary31-selected', 'sitewide-hotel-dateflow-boundary31-selected-matched-b1')
        result['logs'] = worker('logs', session)
        assert not result['logs']['console_errors'] and not result['logs']['blocked_requests']
        assert all(item.get('status', 0) < 400 for item in result['logs']['requests'])
        assert all(urllib.parse.urlsplit(item['url']).hostname in ('127.0.0.1', 'localhost') for item in result['logs']['requests'])
        result['status'] = 'passed'
    except Exception as error:
        result['status'] = 'failed'
        result['error'] = str(error)
        result['diagnostic'] = worker('ask', session, 'Identify the exact calendar date, month, range, footer or validation state that failed. Do not infer success.')
        print('FAIL', str(error), flush=True)
    finally:
        (REPORTS / 'hotel-date-checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        worker('close', session)
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
