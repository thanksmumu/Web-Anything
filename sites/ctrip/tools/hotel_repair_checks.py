import hashlib
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

from browser_replay import worker


BASE = Path(__file__).resolve().parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ['WEBHARBOR_BASE_URL']
SOURCE = 'https://hotels.ctrip.com/hotels/126754829.html'
steps = [
    ('click', '#nav-hotels', '目的地', None, 'https://www.ctrip.com/'),
    ('fill', '#hotels-destination', '目的地', '上海', 'https://www.ctrip.com/'),
    ('click', '#hotel-search', '上海姚季酒店', None, 'https://www.ctrip.com/'),
    ('click', '#hotel-sort', '低价优先', None, 'https://hotels.ctrip.com/hotels/list'),
    ('click', '#hotel-sort-2', '登巴客栈', None, 'https://hotels.ctrip.com/hotels/list'),
    ('click', '#hotel-detail-126754829', '上海浦东新区浦建路1143号3楼', None, 'https://hotels.ctrip.com/hotels/list'),
    ('click', '#hotel-room-options', '房间详情', None, SOURCE),
    ('click', '#hotel-room-details', '该房型不可携带儿童入住', None, SOURCE),
    ('click', '#hotel-room-select', '房间详情', None, SOURCE),
    ('click', '#hotel-room-details', '该房型不可携带儿童入住', None, SOURCE),
    ('press', '#hotel-room-dialog', '房间详情', 'Escape', SOURCE),
]


def current_audit(session_id):
    worker('press', session_id, 'body', 'Shift')
    snapshot = worker('snapshot', session_id, '--max-actions', '150')
    parsed = urllib.parse.urlsplit(snapshot['url'])
    route = parsed.path + ('?' + parsed.query if parsed.query else '')
    for attempt in range(30):
        rows = json.load(urllib.request.urlopen(URL + '/api/runtime-audit'))
        matched = [row for row in rows if row['route'] == route]
        if matched:
            return snapshot, matched[-1]
        time.sleep(0.1)
    raise AssertionError('No audit for ' + route)


def run():
    session_id = worker('open', '--kind', 'candidate', '--url', URL + '/')['session_id']
    result = {'schema_version': 1, 'status': 'running', 'session_id': session_id, 'steps': [], 'history': [], 'routes': []}
    contract = []
    try:
        for index, (action, target, expected, value, source) in enumerate(steps, 1):
            before = worker('snapshot', session_id)
            record = {'id': 'hotel-' + str(index).zfill(3), 'source_route': source, 'local_route': before['url'].removeprefix(URL), 'action': action, 'target': target, 'expected_state': expected}
            if value is not None:
                record['value'] = value
            contract.append(record)
            arguments = [session_id, target] + ([value] if value is not None else [])
            worker(action, *arguments)
            time.sleep(0.15)
            snapshot = worker('snapshot', session_id, '--max-actions', '180')
            assert expected in snapshot['body_text'], (target, expected)
            assert not snapshot['console_errors'], snapshot['console_errors']
            if target == '#hotel-sort-2':
                assert 'sort=2' in snapshot['url']
            if target == '#hotel-detail-126754829':
                assert snapshot['url'].endswith('/hotels/126754829')
            evidence = {'step': record, 'status': 'passed', 'snapshot': snapshot}
            if target == '#hotel-room-details':
                assert any(item['label'] == '选择房间' for item in snapshot['actions'])
                evidence['screenshot'] = worker('screenshot', session_id, '--name', 'hotel-room-step-' + str(index))
            result['steps'].append(evidence)
            print(record['id'], action, target, flush=True)
        worker('back', session_id)
        snapshot = worker('snapshot', session_id)
        assert '/hotels/results?' in snapshot['url'] and 'sort=2' in snapshot['url']
        assert '低价优先' in snapshot['body_text']
        result['history'].append({'action': 'back', 'status': 'passed', 'snapshot': snapshot})
        worker('press', session_id, 'body', 'Alt+ArrowRight')
        snapshot = worker('snapshot', session_id)
        assert snapshot['url'].endswith('/hotels/126754829')
        result['history'].append({'action': 'forward', 'status': 'passed', 'snapshot': snapshot})
        routes = ['/', '/hotels', '/hotels/results?destination=%E4%B8%8A%E6%B5%B7&sort=2', '/hotels/15330994', '/hotels/6245432', '/hotels/131955233', '/hotels/126754829']
        for index, route in enumerate(routes):
            worker('goto', session_id, URL + route)
            time.sleep(0.3)
            snapshot, audit = current_audit(session_id)
            evidence = {'route': route, 'snapshot': snapshot, 'audit': audit, 'screenshot': worker('screenshot', session_id, '--name', 'hotel-final-route-' + str(index))}
            result['routes'].append(evidence)
            assert not snapshot['console_errors'], snapshot['console_errors']
            assert audit['width'] == 1920 and audit['height'] == 992
            assert not audit['overflow'], (route, audit)
            assert audit['broken_images'] == 0, (route, audit)
        logs = worker('logs', session_id)
        (REPORTS / 'hotel-final-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2))
        assert not logs['console_errors'] and not logs['blocked_requests']
        assert not [item for item in logs['requests'] if item.get('status', 0) and item['status'] >= 400]
        assert all(urllib.parse.urlsplit(item['url']).hostname in ('127.0.0.1', 'localhost') for item in logs['requests'])
        result['status'] = 'passed'
    except Exception as error:
        result['status'] = 'failed'
        result['error'] = str(error)
        result['diagnostic'] = worker('ask', session_id, 'Identify the exact visible failed control, missing resource or clipping state preventing the hotel repair acceptance. Do not infer success.')
        print('FAIL', str(error), flush=True)
    finally:
        result['contract_steps'] = contract
        result['task_query_sha256'] = hashlib.sha256((BASE / 'task-query.txt').read_bytes()).hexdigest()
        (REPORTS / 'hotel-repair-checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
        worker('close', session_id)
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
