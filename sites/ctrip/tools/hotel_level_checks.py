import json
import os
import time
import urllib.parse
from pathlib import Path

from browser_replay import worker
from hotel_repair_checks import current_audit


REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ['WEBHARBOR_BASE_URL']


def run():
    result = {'schema_version': 1, 'status': 'running', 'steps': [], 'states': [], 'sessions': []}
    session = None

    def perform(action, target, expected, value=None):
        before = worker('snapshot', session)
        worker(action, session, target, *([value] if value is not None else []))
        time.sleep(0.2)
        snapshot = worker('snapshot', session, '--max-actions', '180')
        assert expected in snapshot['body_text'], (target, expected)
        assert not snapshot['console_errors'], snapshot['console_errors']
        route = before['url'].removeprefix(URL)
        step = {'id': 'hotel-level-' + str(len(result['steps']) + 1).zfill(3), 'source_route': 'https://hotels.ctrip.com/hotels/list' if route.startswith('/hotels/results') else 'https://www.ctrip.com/', 'local_route': route, 'action': action, 'target': target, 'expected_state': expected}
        if value is not None:
            step['value'] = value
        result['steps'].append({'step': step, 'status': 'passed', 'snapshot': snapshot})
        print(step['id'], target, flush=True)
        return snapshot

    def screenshot(name):
        snapshot, audit = current_audit(session)
        assert not audit['overflow'] and not audit['broken_images'], audit
        result['states'].append({'name': name, 'source_capture': 'sitewide-hotel-level-' + name + '-b2', 'snapshot': snapshot, 'audit': audit, 'screenshot': worker('screenshot', session, '--name', 'hotel-level-' + name)})

    def clean_logs():
        logs = worker('logs', session)
        assert not logs['console_errors'] and not logs['blocked_requests'], logs
        assert all(row.get('status', 0) < 400 for row in logs['requests'])
        assert all(urllib.parse.urlsplit(row['url']).hostname in ('127.0.0.1', 'localhost') for row in logs['requests'])
        return logs

    try:
        session = worker('open', '--kind', 'candidate', '--url', URL + '/')['session_id']
        result['sessions'].append(session)
        perform('click', '#nav-hotels', '酒店级别')
        perform('click', '#hotel-stars', '二星（钻）及以下')
        screenshot('open')
        for name, value, expected in [('four', 4, '四星（钻）'), ('four-five', 5, '四星（钻）、五星（钻）'), ('five', 4, '五星（钻）'), ('none', 5, '不限'), ('two', 2, '二星（钻）及以下'), ('two-three', 3, '二星（钻）及以下、三星（钻）')]:
            perform('click', '#hotel-stars-' + str(value), expected)
            screenshot(name)
        perform('click', '#hotel-stars-done', '二星（钻）及以下、三星（钻）')
        screenshot('confirmed')
        perform('click', '#hotel-stars', '确定')
        perform('click', '#hotel-stars-reset', '不限')
        screenshot('reset')
        perform('click', '#hotel-stars-5', '五星（钻）')
        perform('click', '#hotel-stars-4', '四星（钻）、五星（钻）')
        screenshot('reverse-order')
        perform('press', 'body', '确定', 'Escape')
        screenshot('escape')
        perform('click', '#_allSearchKeyword', '四星（钻）、五星（钻）')
        screenshot('outside')
        perform('fill', '#hotels-destination', '目的地', '上海')
        snapshot = perform('click', '#hotel-search', '找到2家酒店')
        assert urllib.parse.parse_qs(urllib.parse.urlsplit(snapshot['url']).query)['starlist'] == ['4,5']
        assert '上海姚季酒店' not in snapshot['body_text']
        assert '4钻/星|高档' in snapshot['body_text'] and '5钻/星|豪华' in snapshot['body_text']
        screenshot('results')
        worker('reload', session)
        assert '找到2家酒店' in worker('snapshot', session)['body_text']
        perform('click', '#hotel-star-filter-4', '找到1家酒店')
        screenshot('result-five')
        perform('click', '#hotel-stars-clear', '上海姚季酒店')
        screenshot('result-cleared')
        worker('back', session)
        assert '找到1家酒店' in worker('snapshot', session)['body_text']
        worker('press', session, 'body', 'Alt+ArrowRight')
        assert '上海姚季酒店' in worker('snapshot', session)['body_text']
        result['history_status'] = 'passed'
        perform('press', '#hotel-star-filter-3', '找到4家酒店', 'Enter')
        perform('click', '#hotel-sort', '低价优先')
        perform('click', '#hotel-sort-2', '找到4家酒店')
        assert 'starlist=3' in worker('snapshot', session)['url']
        perform('press', '#hotel-star-remove-3', '上海姚季酒店', 'Enter')
        worker('goto', session, URL + '/hotels?starlist=5,4,4,99')
        perform('click', '#hotel-stars', '四星（钻）、五星（钻）')
        perform('press', '#hotel-stars-4', '五星（钻）', 'Enter')
        perform('press', '#hotel-stars-reset', '不限', 'Enter')
        perform('press', '#hotel-stars-done', '不限', 'Enter')
        result['desktop_logs'] = clean_logs()
        worker('close', session)
        session = worker('open', '--kind', 'candidate', '--url', URL + '/hotels', '--width', '1366', '--height', '768')['session_id']
        result['sessions'].append(session)
        perform('click', '#hotel-stars', '二星（钻）及以下')
        screenshot('responsive-open')
        perform('click', '#hotel-stars-4', '四星（钻）')
        perform('click', '#hotel-stars-5', '四星（钻）、五星（钻）')
        screenshot('responsive-selected')
        perform('click', '#hotel-stars-done', '四星（钻）、五星（钻）')
        screenshot('responsive-confirmed')
        result['responsive_logs'] = clean_logs()
        result['status'] = 'passed'
    except Exception as error:
        result['status'] = 'failed'
        result['error'] = str(error)
        if session:
            result['diagnostic'] = worker('ask', session, 'Identify the exact failed hotel-level control, query, filter, or geometry; do not infer success.')
        print('FAIL', error, flush=True)
    finally:
        if session:
            worker('close', session)
        (REPORTS / 'hotel-level-checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
