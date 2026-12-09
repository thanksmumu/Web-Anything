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
        time.sleep(0.15)
        snapshot = worker('snapshot', session, '--max-actions', '150')
        assert expected in snapshot['body_text'], (target, expected)
        assert not snapshot['console_errors'], snapshot['console_errors']
        record = {'id': 'hotel-guests-' + str(len(result['steps']) + 1).zfill(3), 'source_route': 'https://www.ctrip.com/', 'local_route': before['url'].removeprefix(URL), 'action': action, 'target': target, 'expected_state': expected}
        if value is not None:
            record['value'] = value
        result['steps'].append({'step': record, 'status': 'passed', 'snapshot': snapshot})
        print(record['id'], target, flush=True)
        return snapshot

    def screenshot(name, source):
        time.sleep(0.25)
        snapshot, audit = current_audit(session)
        assert not audit['overflow'] and not audit['broken_images'], audit
        result['states'].append({'name': name, 'source_capture': source, 'snapshot': snapshot, 'audit': audit, 'screenshot': worker('screenshot', session, '--name', 'hotel-guests-' + name)})

    def disabled_controls(name, identifiers, expected):
        for identifier in identifiers:
            perform('press', '#' + identifier, expected, 'Enter')
        result.setdefault('disabled_controls', []).append({'name': name, 'identifiers': identifiers, 'unchanged_summary': expected, 'status': 'passed'})

    try:
        perform('click', '#nav-hotels', '目的地')
        perform('click', '#hotel-guests', '18岁及以上')
        screenshot('initial', 'sitewide-hotel-guests-open-b3')
        disabled_controls('minimum', ['hotel-guest-0-minus', 'hotel-guest-1-minus', 'hotel-guest-2-minus'], '1间, 1位')
        perform('click', '#hotel-guest-2-plus', '儿童年龄')
        screenshot('one-child', 'sitewide-hotel-guests-child-b3')
        perform('select', '#hotel-child-age-0', '儿童年龄', '8')
        perform('click', '#hotel-guest-2-minus', '1间, 1位')
        assert not any(item['tag'] == 'select' and item['label'].startswith('儿童') for item in worker('snapshot', session)['actions'])
        for position in ['0-plus', '0-plus', '1-plus', '0-minus', '1-minus']:
            perform('click', '#hotel-guest-' + position, '18岁及以上')
        screenshot('coupled-counts', 'sitewide-hotel-guests-room-adult-coupling-b3')
        perform('click', '#hotel-guest-2-plus', '儿童年龄')
        perform('select', '#hotel-child-age-0', '儿童年龄', '8')
        perform('click', '#hotel-guest-2-plus', '儿童年龄')
        perform('select', '#hotel-child-age-1', '儿童年龄', '12')
        screenshot('family-selected', 'sitewide-hotel-guests-family-selected-b3')
        perform('press', '#hotel-guests-done', '2间, 5位', 'Enter')
        screenshot('family-confirmed', 'sitewide-hotel-guests-family-confirmed-b3')
        perform('click', '#hotel-guests', '儿童年龄')
        perform('click', '#hotel-guests-done', '2间, 5位')
        perform('fill', '#hotels-destination', '目的地', '上海')
        perform('click', '#hotel-search', '2间, 3成人, 2儿童')
        values = urllib.parse.parse_qs(urllib.parse.urlsplit(worker('snapshot', session)['url']).query)
        assert all(values[key] == [value] for key, value in {'rooms': '2', 'adults': '3', 'children': '2', 'childages': '8,12'}.items()), values
        worker('reload', session)
        assert '2间, 3成人, 2儿童' in worker('snapshot', session)['body_text']
        worker('back', session)
        assert worker('snapshot', session)['url'].endswith('/hotels')
        worker('goto', session, URL + '/hotels?rooms=2&adults=3&children=2&childages=8%2C12')
        perform('click', '#hotel-guests', '2间, 5位')
        snapshot = worker('snapshot', session)
        ages = [item.get('value') for item in snapshot['actions'] if item['tag'] == 'select' and item['label'].startswith('儿童')]
        result['query_restore'] = {'values': values, 'snapshot': snapshot, 'age_values': ages}
        screenshot('query-restored', 'sitewide-hotel-guests-family-selected-b3')
        for _ in range(8):
            perform('click', '#hotel-guest-0-plus', '18岁及以上')
        disabled_controls('maximum-rooms', ['hotel-guest-0-plus', 'hotel-guest-1-minus'], '10间, 12位')
        screenshot('room-limit', 'sitewide-hotel-guests-room-limit-b3')
        for _ in range(22):
            perform('click', '#hotel-guest-1-plus', '18岁及以上')
        screenshot('adult-32', 'sitewide-hotel-guests-adult-limit-b3')
        for _ in range(10):
            perform('click', '#hotel-guest-2-plus', '儿童年龄')
        screenshot('children-12', 'sitewide-hotel-guests-child-limit-b3')
        perform('click', '#hotel-guests-done', '10间, 44位')
        result['logs'] = worker('logs', session)
        assert not result['logs']['console_errors'] and not result['logs']['blocked_requests']
        assert all(item.get('status', 0) < 400 for item in result['logs']['requests'])
        assert all(urllib.parse.urlsplit(item['url']).hostname in ('127.0.0.1', 'localhost') for item in result['logs']['requests'])
        result['status'] = 'passed'
    except Exception as error:
        result['status'] = 'failed'
        result['error'] = str(error)
        result['diagnostic'] = worker('ask', session, 'Identify the exact guest selector, selected age or count state that failed. Do not infer success.')
        print('FAIL', str(error), flush=True)
    finally:
        (REPORTS / 'hotel-guest-checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        worker('close', session)
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
