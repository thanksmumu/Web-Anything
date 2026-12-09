import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

from browser_replay import worker

REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
records = []
sessions = []


def audit(session_id, route, width):
    for attempt in range(30):
        time.sleep(.15)
        rows = json.loads(OPENER.open(URL + '/api/runtime-audit').read())
        matches = [row for row in rows if row['route'] == route and row['width'] == width]
        if matches:
            row = matches[-1]
            assert not row['overflow'] and row['broken_images'] == 0, row
            return row
    raise AssertionError('Missing runtime audit')


try:
    session_id = worker('open', '--kind', 'candidate', '--url', URL)['session_id']
    sessions.append(session_id)
    for selector in ['#home-hotels-next', '#home-hotels-next', '#home-hotels-next', '#home-hotels-previous', '#home-hotels-previous', '#home-hotels-previous']:
        worker('click', session_id, selector)
    for index in range(4):
        worker('press', session_id, '#home-guide-slide-' + str(index), 'Enter')
        for position in range(3):
            worker('press', session_id, '#home-guide-hotel-' + str(index) + '-' + str(position), 'Enter')
            state = worker('snapshot', session_id)
            assert any(action['label'] == '关闭' for action in state['actions']), 'Missing guide preview'
            worker('press', session_id, '#mirror-dialog button', 'Enter')
    for index in range(4):
        worker('press', session_id, '#home-promotion-slide-' + str(index), 'Enter')
        worker('press', session_id, '#home-promotion-' + str(index), 'Enter')
        assert '酒店活动展示' in worker('snapshot', session_id)['body_text']
        worker('press', session_id, '#mirror-dialog button', 'Enter')
    worker('press', session_id, '#home-hotel-0', 'Enter')
    assert '3356条点评' in worker('snapshot', session_id)['body_text']
    worker('press', session_id, '#mirror-dialog button', 'Enter')
    logs = worker('logs', session_id)
    assert not logs['console_errors'] and not logs['blocked_requests'], logs
    records.append({'name': 'homepage_added_controls', 'status': 'passed', 'guides': 4, 'guide_previews': 12, 'promotions': 4, 'carousel_navigation': True, 'keyboard': True})
    worker('reload', session_id)
    records.append({'name': 'home_desktop', 'audit': audit(session_id, '/', 1920), 'screenshot': worker('screenshot', session_id, '--name', 'home-final-desktop')})
    worker('close', session_id)
    sessions.remove(session_id)
    session_id = worker('open', '--kind', 'candidate', '--url', URL, '--width', '1440', '--height', '992')['session_id']
    sessions.append(session_id)
    for name, route in [('home', '/'), ('train', '/trains'), ('train-results', '/trains/results?origin=上海&destination=北京&date=2026-11-08'), ('flight', '/flights'), ('passenger', '/passenger?kind=trains&o=上海&d=北京&date=2026-11-08&service=G532&seat=二等座'), ('orders', '/orders')]:
        route = urllib.parse.quote(route, safe='/:?=&')
        worker('goto', session_id, URL + route)
        state = worker('snapshot', session_id)
        assert not state['console_errors'], state['console_errors']
        records.append({'name': name, 'route': route, 'audit': audit(session_id, route, 1440), 'screenshot': worker('screenshot', session_id, '--name', name + '-responsive-final')})
    logs = worker('logs', session_id)
    assert not logs['console_errors'] and not logs['blocked_requests'], logs
    assert all(urllib.parse.urlsplit(row['url']).hostname in ('localhost', '127.0.0.1') for row in logs['requests'])
    assert not any(row.get('status', 0) >= 400 for row in logs['requests'])
    (REPORTS / 'home-responsive-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2))
    status = 'passed'
except Exception as error:
    status = 'failed'
    records.append({'status': 'failed', 'error': str(error)})
finally:
    for session_id in sessions:
        worker('close', session_id)
    (REPORTS / 'home-responsive-checks.json').write_text(json.dumps({'schema_version': 1, 'status': status, 'records': records}, ensure_ascii=False, indent=2))
raise SystemExit(0 if status == 'passed' else 1)
