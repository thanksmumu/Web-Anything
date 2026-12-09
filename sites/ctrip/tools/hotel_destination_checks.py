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
        time.sleep(0.25)
        snapshot = worker('snapshot', session, '--max-actions', '180')
        assert expected in snapshot['body_text'], (target, expected)
        assert not snapshot['console_errors'], snapshot['console_errors']
        step = {'id': 'hotel-destination-' + str(len(result['steps']) + 1).zfill(3), 'source_route': 'https://www.ctrip.com/', 'local_route': before['url'].removeprefix(URL), 'action': action, 'target': target, 'expected_state': expected}
        if value is not None:
            step['value'] = value
        result['steps'].append({'step': step, 'status': 'passed', 'snapshot': snapshot})
        print(step['id'], target, flush=True)
        return snapshot

    def screenshot(name, capture):
        snapshot, audit = current_audit(session)
        assert not audit['overflow'] and not audit['broken_images'], audit
        result['states'].append({'name': name, 'source_capture': 'sitewide-hotel-destination-' + capture + '-b3', 'snapshot': snapshot, 'audit': audit, 'screenshot': worker('screenshot', session, '--name', 'hotel-destination-' + name)})

    def logs():
        data = worker('logs', session)
        assert not data['console_errors'] and not data['blocked_requests'], data
        assert all(row.get('status', 0) < 400 for row in data['requests'])
        assert all(urllib.parse.urlsplit(row['url']).hostname in ('localhost', '127.0.0.1') for row in data['requests'])
        return data

    try:
        session = worker('open', '--kind', 'candidate', '--url', URL + '/')['session_id']
        result['sessions'].append(session)
        perform('click', '#nav-hotels', '目的地/酒店名称')
        perform('click', '#hotel-search', '请提供目的的或酒店名称')
        screenshot('blank-search', 'blank-search')
        perform('click', '#hotels-destination', '国内热门城市')
        screenshot('open', 'open')
        perform('click', '#hotel-city-1', '预订酒店')
        screenshot('city-selected', 'city-selected-confirmed')
        perform('click', '#hotels-destination', '上海站, 上海, 中国')
        perform('fill', '#hotels-destination', '上海站, 上海, 中国', '上海')
        screenshot('shanghai', 'shanghai')
        perform('click', '#hotel-destination-option-0', '预订酒店')
        perform('click', '#hotel-search', '上海姚季酒店')
        assert 'destination=' in worker('snapshot', session)['url']
        result['contiguous_terminal_step'] = len(result['steps'])
        worker('back', session)
        perform('click', '#hotels-destination', '国内热门城市')
        perform('fill', '#hotels-destination', '抱歉，没有「」的相关搜索结果。', 'qxvjtest')
        screenshot('empty', 'empty-confirmed')
        perform('press', '#hotels-destination', '抱歉，没有', 'Escape')
        screenshot('escape', 'escape')
        perform('press', '#hotels-destination', '预订酒店', 'Tab')
        assert '抱歉，没有' not in worker('snapshot', session)['body_text']
        perform('click', '#hotels-destination', '抱歉，没有')
        perform('fill', '#hotels-destination', '上海站, 上海, 中国', '上海')
        perform('press', '#hotels-destination', '预订酒店', 'Enter')
        assert '/hotels/results' not in worker('snapshot', session)['url']
        perform('fill', '#hotels-destination', '国内热门城市', '')
        perform('click', '#hotel-history-0', '29晚')
        screenshot('history', 'history-selected')
        perform('click', '#hotels-destination', '抱歉，没有')
        perform('fill', '#hotels-destination', '国内热门城市', '')
        perform('click', '#_allSearchKeyword', '预订酒店')
        assert '国内热门城市' not in worker('snapshot', session)['body_text']
        result['desktop_logs'] = logs()
        worker('close', session)
        session = worker('open', '--kind', 'candidate', '--url', URL + '/hotels', '--width', '1366', '--height', '768')['session_id']
        result['sessions'].append(session)
        perform('click', '#hotels-destination', '国内热门城市')
        screenshot('responsive-open', 'responsive-open')
        perform('fill', '#hotels-destination', '上海站, 上海, 中国', '上海')
        screenshot('responsive-shanghai', 'responsive-shanghai')
        perform('click', '#hotel-destination-option-0', '预订酒店')
        result['responsive_logs'] = logs()
        result['status'] = 'passed'
    finally:
        if session:
            result['cleanup'] = worker('close', session)
        (REPORTS / 'hotel-destination-checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
