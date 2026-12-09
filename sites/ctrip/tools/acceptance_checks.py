import ast
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from lxml import html

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / 'tools'))
import browser_replay
from browser_replay import worker

REPORTS = Path(os.environ.get('WEBHARBOR_REPORT_DIR', str(BASE.parents[1] / 'sdk-output-auto-b2-1793812279')))
REPORTS.mkdir(parents=True, exist_ok=True)
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
records = []
session_id = ''


class FixturePreconditionError(RuntimeError):
    pass


def http(path, data=None, method='GET'):
    request = urllib.request.Request(URL + path, data=data, method=method)
    try:
        response = OPENER.open(request, timeout=10)
        return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def check(name, callback):
    try:
        details = callback()
        records.append({'name': name, 'status': 'passed', 'details': details})
        print('PASS', name, flush=True)
    except FixturePreconditionError as error:
        records.append({'name': name, 'status': 'not_run', 'error': str(error)})
        print('NOT RUN', name, str(error), flush=True)
    except Exception as error:
        records.append({'name': name, 'status': 'failed', 'error': str(error), 'traceback': traceback.format_exc()})
        print('FAIL', name, str(error), flush=True)
    (REPORTS / 'acceptance-checks.json').write_text(json.dumps({'schema_version': 1, 'checks': records}, ensure_ascii=False, indent=2))


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def acceptance_status():
    if any(record['status'] == 'failed' for record in records):
        return 'failed'
    if any(record['status'] != 'passed' for record in records):
        return 'incomplete'
    return 'passed'


def action(command, selector='', value=None):
    arguments = [session_id]
    if selector:
        arguments.append(selector)
    if value is not None:
        arguments.append(value)
    result = worker(command, *arguments)
    time.sleep(0.23)
    return result


def goto(path):
    result = worker('goto', session_id, URL + path)
    time.sleep(0.3)
    return result


def snapshot():
    return worker('snapshot', session_id, '--max-actions', '500')


def expect(text):
    data = snapshot()
    require(text in data['body_text'], 'Missing text: ' + text)
    require(not data['console_errors'], str(data['console_errors']))
    return data


def audit():
    current = urllib.parse.urlsplit(snapshot()['url'])
    route = current.path + ('?' + current.query if current.query else '')
    for _ in range(20):
        time.sleep(0.1)
        rows = json.loads(http('/api/runtime-audit')[1])
        if rows and rows[-1]['route'] == route:
            return rows[-1]
    raise AssertionError('No current-page runtime audit for ' + route)


def syntax():
    paths = [BASE / 'app.py', BASE / 'workflows.py', *sorted((BASE / 'tools').glob('*.py'))]
    for path in paths:
        ast.parse(path.read_text())
    return {'python_files': len(paths), 'javascript': 'executed in browser with error/rejection capture'}


def http_routes():
    routes = ['/', '/trains', '/flights', '/signin', '/orders', '/orders/CT260001', '/orders/CT260002', '/orders/CT260001/refund', '/_health', '/api/state', '/api/services/trains', '/api/services/flights', '/trains/results?origin=上海&destination=北京&date=2026-11-08', '/flights/results?origin=上海&destination=北京&date=2026-11-08', '/select?kind=trains&o=上海&d=北京&date=2026-11-08&service=G532', '/passenger?kind=trains&o=上海&d=北京&date=2026-11-08&service=G532&seat=二等座']
    results = []
    for route in routes:
        encoded = urllib.parse.quote(route, safe='/:?=&')
        status, payload = http(encoded)
        require(status == 200 and len(payload) > 20, route + ': ' + str(status))
        results.append({'route': route, 'status': status, 'bytes': len(payload)})
    for route in ['/orders/UNKNOWN', '/api/services/bus', '/other/results']:
        require(http(route)[0] == 404, route + ' should be 404')
    require(http('/signin', b'identity=SIM-USER', 'POST')[0] == 403, 'No fabricated auth permitted')
    require(http('/create-order', b'', 'POST')[0] == 400, 'Review must precede order creation')
    require(http('/orders/CT260002/refund')[0] == 409, 'Completed trip must reject refund')
    require(http('/orders/CT260001/cancel', b'', 'POST')[0] == 400, 'Explicit confirmation required')
    return results


def resources():
    resources = set()
    external = []
    for path in (BASE / 'templates').glob('*.html'):
        root = html.fromstring(path.read_text())
        for element in root.xpath('//script[@src]|//img[@src]|//link[@rel="stylesheet"]'):
            value = element.get('src') or element.get('href')
            if value.startswith('/assets/'):
                resources.add(value)
            elif not value.startswith('data:'):
                external.append({'template': path.name, 'url': value})
    for path in (BASE / 'assets').rglob('*.css'):
        for match in re.finditer(r'url\(([^)]+)\)', path.read_text()):
            value = match[1].strip(' \n\t\'"')
            if value.startswith('/assets/'):
                resources.add(value.split('#')[0])
            elif not value.startswith('data:'):
                external.append({'css': path.name, 'url': value})
    require(not external, str(external))
    for resource in resources:
        require(http(resource)[0] == 200, 'Broken local resource ' + resource)
    return {'local_resources_checked': len(resources), 'external_references': external}


def validation():
    evidence = []
    goto('/trains?passenger_type=child')
    require(not any(field['id'] == 'train-passenger-type' for field in audit()['fields']), 'Source train search must not contain the invented passenger-type control')
    action('click', '#train-submit')
    evidence.append(expect('请输入出发城市和到达城市')['url'])
    action('fill', '#label-departStation', '上海')
    action('fill', '#label-arriveStation', '上海')
    action('click', '#train-submit')
    expect('出发城市和到达城市不能相同')
    action('fill', '#label-arriveStation', 'Mars')
    action('click', '#train-submit')
    expect('请输入有效城市')
    action('fill', '#label-arriveStation', '北京')
    action('fill', '#label-departDate', '2026-11-03')
    action('click', '#train-submit')
    expect('请选择有效出发')
    action('fill', '#label-departDate', '2026-11-08')
    action('click', '#train-trip-round')
    action('fill', '#label-returnDate', '2026-11-07')
    action('click', '#train-submit')
    expect('请选择有效出发')
    action('fill', '#label-returnDate', '2026-11-10')
    action('click', '#train-submit')
    require('trip=round' in snapshot()['url'] and 'passenger_type=child' in snapshot()['url'], 'Trip/type query preservation')
    action('click', '#choose-G532')
    expect('¥553')
    action('click', '#seat-0')
    action('click', '#add-passenger')
    action('click', '#review-price')
    require('/passenger?' in snapshot()['url'], 'Missing passenger fields must prevent review')
    action('fill', '#passenger-name', '测试旅客')
    action('fill', '#passenger-document', 'INVALID')
    action('fill', '#contact-phone', '123')
    action('check', '#passenger-consent')
    action('click', '#review-price')
    require('/passenger?' in snapshot()['url'], 'Invalid passenger fields must prevent review')
    fields = audit()['fields']
    require(any(not field['valid'] and field['id'] == 'passenger-document' for field in fields), 'Document invalid flag')
    require(any(not field['valid'] and field['id'] == 'contact-phone' for field in fields), 'Phone invalid flag')
    for route, text in [('/trains/results?origin=上海&destination=北京&date=not-a-date', '请选择有效日期'), ('/trains/results?origin=上海&destination=北京&date=2026-11-03', '不能早于今天'), ('/trains/results?origin=上海&destination=空城&date=2026-11-08', '暂未找到合适行程'), ('/trains/results?origin=上海&destination=故障&date=2026-11-08', '查询暂时失败')]:
        goto(urllib.parse.quote(route, safe='/:?=&'))
        evidence.append({'route': route, 'observed': text, 'url': expect(text)['url']})
    return evidence


def filters_history():
    goto('/trains/results?origin=%E4%B8%8A%E6%B5%B7&destination=%E5%8C%97%E4%BA%AC&date=2026-11-08')
    action('click', '#train-sort-price')
    prices = [row['price'] for row in audit()['rows']]
    require(len(prices) == 53 and prices == sorted(prices), '53 train price order')
    action('click', '#train-filter-available')
    require(len(audit()['rows']) < 53, 'Available filter must reduce count')
    action('click', '#train-filter-D')
    require(all(row['service'].startswith('D') for row in audit()['rows']), 'D trains only')
    before = snapshot()['url']
    action('back')
    require(snapshot()['url'] != before and 'type=D' not in snapshot()['url'], 'History back must restore filter URL')
    action('press', 'body', 'Alt+ArrowRight')
    require('type=D' in snapshot()['url'], 'History forward must restore type D')
    action('click', '#train-filter-reset-0')
    require(len(audit()['rows']) == 53, 'Reset must restore 53 rows')
    action('click', '#train-period-0')
    expect('暂无符合筛选条件的车次')
    require(len(audit()['rows']) == 0, 'Empty filter state')
    action('click', '#train-filter-reset-0')
    action('click', '#train-filter-expand')
    action('click', '#train-filter-上海虹桥')
    require('origin_station=' in snapshot()['url'], 'Origin station query')
    action('click', '#train-filter-reset-0')
    before_dates = snapshot()['url']
    action('click', '#train-date-next')
    expect('11-15')
    require(snapshot()['url'] == before_dates, 'Date paging must not change selected trip')
    action('press', '#train-date-previous', 'Enter')
    expect('11-04')
    require(snapshot()['url'] == before_dates, 'Previous dates must preserve trip query')
    action('click', '#train-day-5')
    require('date=2026-11-09' in snapshot()['url'], 'Date strip must navigate')
    goto('/flights/results?origin=%E4%B8%8A%E6%B5%B7&destination=%E5%8C%97%E4%BA%AC&date=2026-11-08')
    action('click', '#flight-sort-price')
    prices = [row['price'] for row in audit()['rows']]
    require(prices == sorted(prices), 'Flight price sort')
    action('check', '#flight-available')
    action('select', '#flight-carrier', '吉祥航空')
    expect('暂无符合筛选条件的航班')
    action('click', '#flight-filter-reset')
    require(len(audit()['rows']) == 3, 'Flight reset')
    return {'train_rows': 53, 'flight_rows': 3, 'history_back_forward': True, 'empty_filtered_states': True, 'expanded_station_filter': True, 'date_arrow_pointer_and_keyboard': True}


def keyboard_and_auth():
    goto('/trains')
    action('press', '#nav-trains', 'Tab')
    info = audit()
    require(info['focus_outline'] != 'none', 'Keyboard focus outline')
    goto('/signin')
    action('click', '#authorization-submit-0')
    expect('authorization_required')
    state = json.loads(http('/api/state')[1])
    require(state['authorization'] == 'boundary_only' and 'identity' not in state, 'No fabricated auth identity')
    require('SIM-USER' not in snapshot()['body_text'] and '演示登录' not in snapshot()['body_text'], 'No demo ceremony')
    return {'focus': info, 'authorization': state['authorization']}


def captured_flight_controls():
    goto('/flights')
    action('click', '#flight-tab-services')
    expect('国内机场大全')
    action('click', '#flight-service-0')
    expect('不连接真实账户或外部站点')
    action('click', '#mirror-dialog button')
    action('press', '#flight-tab-search', 'Enter')
    action('click', '#flight-submit')
    expect('请输入出发城市和到达城市')
    action('click', '#flight-origin')
    action('click', '#flight-origin-cities-tab-1')
    action('click', '#flight-origin-city-0')
    action('click', '#flight-destination')
    action('click', '#flight-destination-city-1')
    action('click', '#flight-swap')
    fields = {field['id']: field for field in audit()['fields']}
    require(fields['flight-origin']['value'] == '上海' and fields['flight-destination']['value'] == '北京', 'Captured city picker and swap')
    action('fill', '#flight-destination', '上海')
    action('press', '#flight-destination', 'Escape')
    action('click', '#flight-submit')
    expect('出发城市和到达城市不能相同')
    action('fill', '#flight-destination', 'Mars')
    action('press', '#flight-destination', 'Escape')
    action('click', '#flight-submit')
    expect('请输入有效城市')
    action('fill', '#flight-destination', '北京')
    action('press', '#flight-destination', 'Escape')
    action('fill', '#flight-date', '2026-11-03')
    action('click', '#flight-submit')
    expect('请选择有效日期')
    action('fill', '#flight-date', '')
    action('click', '#flight-submit')
    expect('请选择有效日期')
    action('fill', '#flight-date', '2026-11-12')
    action('click', '#flight-trip-oneway')
    require(not any(field['id'] == 'flight-return' for field in audit()['fields']), 'One-way hides return date')
    action('press', '#flight-add-return', 'Enter')
    action('fill', '#flight-return', '2026-11-11')
    action('click', '#flight-submit')
    expect('返回日期不能早于出发日期')
    action('fill', '#flight-return', '2026-11-14')
    action('press', '#flight-passenger-child', 'Space')
    action('click', '#flight-cabin-menu')
    action('click', '#flight-cabin-1')
    action('click', '#flight-submit')
    state = expect('MU5101')
    require('passenger_type=child' in state['url'] and 'trip=round' in state['url'] and 'cabin=economy' in state['url'], 'Child/trip/cabin query preservation')
    action('back')
    require('/flights?' in snapshot()['url'], 'Flight form browser back retains query')
    action('press', '#flight-origin', 'Tab')
    fields = {field['id']: field for field in audit()['fields']}
    require(fields['flight-origin']['value'] == '上海' and fields['flight-destination']['value'] == '北京' and fields['flight-return']['value'] == '2026-11-14', 'Flight browser back retains form values')
    for destination, message in [('空城','暂未找到合适行程'),('故障','查询暂时失败')]:
        goto(urllib.parse.quote('/flights/results?origin=上海&destination=' + destination + '&date=2026-11-12', safe='/:?=&'))
        expect(message)
        action('click', '#retry-search')
        require('/flights?' in snapshot()['url'], 'Failure retry retains form query')
    return {'city_picker': True, 'city_tab': True, 'swap': True, 'oneway_roundtrip': True, 'missing_same_invalid_past_return_validation': True, 'child_keyboard_toggle': True, 'cabin_query': True, 'history': True, 'empty_error_retry': True}


def generated_fixture_workflow():
    require(urllib.parse.urlsplit(URL).hostname in ('127.0.0.1', 'localhost'), 'Synthetic fixtures require a loopback server')
    require((BASE / '.isolated-check.json').is_file(), 'Generate fixtures only in a disposable synthetic-seed copy')
    require(browser_replay.BASE == BASE and browser_replay.URL == URL, 'Fixture and acceptance database/server identity')
    require(browser_replay.run() == 0, 'Generated fixture browser workflow failed')
    return {'fixture_ids': ['SIM000003', 'SIM000004'], 'generator': 'browser_replay', 'reset_before_generation': True}


def persisted_fixture_rows(database):
    expected_orders = {'SIM000003': ('已退款', 553), 'SIM000004': ('待出行', 1360)}
    expected_details = {'SIM000003': ('G532', '二等座', 'oneway', ''), 'SIM000004': ('MU5101', '经济舱', 'round', '2026-11-14')}
    with sqlite3.connect('file:' + str(database) + '?mode=ro', uri=True) as connection:
        require(connection.execute('pragma integrity_check').fetchone()[0] == 'ok', 'SQLite integrity')
        for ident, expected in expected_orders.items():
            row = connection.execute('select status,total,timeline from orders where id=?', (ident,)).fetchone()
            require(row is not None, ident + ' absent: run generated fixture workflow against this server/database before persistence; do not reset between them')
            require(row[:2] == expected, ident + ' status/total persisted')
            require('创建订单' in row[2], ident + ' creation timeline persisted')
            details = connection.execute('select service,seat,trip,return_date from booking_details where order_id=?', (ident,)).fetchone()
            require(details == expected_details[ident], ident + ' service/seat/trip/return date persisted')
    return {'fixture_ids': list(expected_orders), 'persisted_fields_verified': ['status', 'total', 'timeline', 'service', 'seat', 'trip', 'return_date'], 'runtime_sha256': hashlib.sha256(database.read_bytes()).hexdigest()}


def persistence():
    generated = any(record['name'] == 'generated_fixture_workflow' and record['status'] == 'passed' for record in records)
    if not generated or not (BASE / '.isolated-check.json').is_file():
        raise FixturePreconditionError('Requires the successful generated_fixture_workflow in the same disposable isolated database/server; use tools/isolated_acceptance_checks.py. No fixture generation or account navigation was attempted.')
    details = persisted_fixture_rows(BASE / 'instance.db')
    goto('/orders/SIM000003')
    action('reload')
    expect('退款完成')
    return details


def desktop_and_network():
    screenshot_records = []
    for name, route in [('home','/'),('train-home','/trains'),('train-results','/trains/results?origin=%E4%B8%8A%E6%B5%B7&destination=%E5%8C%97%E4%BA%AC&date=2026-11-08'),('signin','/signin'),('flights','/flights'),('orders','/orders')]:
        goto(route)
        info = audit()
        require(info['width'] == 1920 and info['height'] == 992, 'Desktop viewport')
        require(not info['overflow'] and info['broken_images'] == 0, name + ' overflow/broken image')
        require(info['disclosure_count'] == 1, name + ' requires one subtle badge only')
        image = worker('screenshot', session_id, '--name', name + '-acceptance')
        screenshot_records.append({'route': route, 'audit': info, 'screenshot': image})
    logs = worker('logs', session_id)
    require(not logs['console_errors'] and not logs['blocked_requests'], 'Browser console or blocked requests')
    failures = [row for row in logs['requests'] if row.get('status') and row['status'] >= 400]
    require(not failures, 'Broken request ' + str(failures[:3]))
    require(all(urllib.parse.urlparse(row['url']).hostname in ('127.0.0.1', 'localhost') for row in logs['requests']), 'External request')
    (REPORTS / 'acceptance-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2))
    (REPORTS / 'desktop-screenshots.json').write_text(json.dumps(screenshot_records, ensure_ascii=False, indent=2))
    (REPORTS / 'runtime-audits.json').write_text(json.dumps(json.loads(http('/api/runtime-audit')[1]), ensure_ascii=False, indent=2))
    return {'route_count': len(screenshot_records), 'request_count': len(logs['requests']), 'console_errors': 0, 'external_requests': 0, 'broken_resources': 0, 'overflow_routes': 0}


def run():
    global session_id
    if os.environ.get('WEBHARBOR_GENERATE_TEST_FIXTURES') == '1':
        check('generated_fixture_workflow', generated_fixture_workflow)
        if records[-1]['status'] != 'passed':
            (REPORTS / 'acceptance-checks.json').write_text(json.dumps({'schema_version': 1, 'status': 'failed', 'session_id': session_id, 'checks': records}, ensure_ascii=False, indent=2))
            return 1
    session_id = worker('open', '--kind', 'candidate', '--url', URL + '/')['session_id']
    (REPORTS / 'acceptance-session.txt').write_text(session_id)
    for name, callback in [('syntax',syntax),('http_routes',http_routes),('resources',resources),('validation',validation),('filters_sort_history',filters_history),('keyboard_auth_boundary',keyboard_and_auth),('captured_flight_controls',captured_flight_controls),('sqlite_persistence',persistence),('desktop_network_console',desktop_and_network)]:
        check(name, callback)
    status = acceptance_status()
    (REPORTS / 'acceptance-checks.json').write_text(json.dumps({'schema_version': 1, 'status': status, 'session_id': session_id, 'checks': records}, ensure_ascii=False, indent=2))
    return 0 if status == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
