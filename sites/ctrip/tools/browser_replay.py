import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
WORKSPACE = BASE.parents[1]
CLIENT = Path(os.environ.get('WEBHARBOR_BROWSER_CLIENT', str(WORKSPACE / 'scripts/browser_worker_client.py')))
REPORTS = Path(os.environ.get('WEBHARBOR_REPORT_DIR', str(WORKSPACE / 'sdk-output-auto-b2-1793812279')))
REPORTS.mkdir(parents=True, exist_ok=True)
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
steps = []


def step(action, target, expected='', value=None, source='https://trains.ctrip.com/', observed=False):
    record = {'id': f'step-{len(steps) + 1:03d}', 'source_route': source, 'local_route': '', 'action': action, 'target': target, 'expected_state': expected, 'source_observed': observed}
    if value is not None:
        record['value'] = value
    steps.append(record)


step('click', '#header-signin', '账号密码登录', source='https://www.ctrip.com/', observed=True)
step('click', '#authorization-submit-0', 'authorization_required')
step('click', '#authorization-home', '预订酒店', observed=True)
step('click', '#nav-trains', '国内火车票', observed=True)
step('click', '#nav-domestic-trains', '热门路线', observed=True)
step('click', '#train-trip-oneway', '热门路线', observed=True)
step('fill', '#label-departStation', '热门路线', '上海', observed=True)
step('fill', '#label-arriveStation', '热门路线', '北京', observed=True)
step('fill', '#label-departDate', '热门路线', '2026-11-08', observed=True)
step('click', '#train-submit', '价格排序', observed=True)
step('click', '#train-sort-price', '¥553', observed=True)
step('click', '#train-filter-available', '筛选', observed=True)
step('click', '#train-filter-GC', '筛选', observed=True)
step('click', '#train-filter-reset-0', '筛选', observed=True)
step('click', '#train-sort-duration', '筛选', observed=True)
step('click', '#train-sort-time', '筛选', observed=True)
step('click', '#choose-G532', '选择席别 / 舱位', source='https://trains.ctrip.com/trainbooking/shanghai-beijing')
step('click', '#seat-0', '乘客信息')
step('click', '#add-passenger', '乘客姓名', source='https://trains.ctrip.com/webapp/train/booking', observed=True)
step('fill', '#passenger-name', '乘客信息', '测试旅客')
step('fill', '#passenger-document', '乘客信息', 'SIM000001')
step('fill', '#contact-phone', '乘客信息', '13800000000')
step('check', '#passenger-consent', '乘客信息')
step('click', '#review-price', '订单确认')
step('click', '#edit-passenger', '乘客信息')
step('check', '#passenger-consent', '乘客信息')
step('click', '#review-price', '订单确认')
step('click', '#confirm-order', 'SIM000003')
step('click', '#request-refund', '预计退款：¥533')
step('click', '#keep-order', '待出行')
step('click', '#request-refund', '预计退款：¥533')
step('check', '#refund-consent', '退票 / 取消确认')
step('click', '#confirm-refund', '已取消')
step('click', '#start-refund', '退款中')
step('click', '#complete-refund', '已退款')
step('click', '#back-orders', '我的订单')
step('fill', '#order-query', '我的订单', 'SIM000003')
step('select', '#order-status', '我的订单', '已退款')
step('click', '#filter-orders', 'SIM000003')
step('click', '#detail-SIM000003', '退款完成')
step('click', '#header-orders', '我的订单')
step('click', '#nav-flights', '国内/国际/中国港澳台', source='https://www.ctrip.com/', observed=True)
step('click', '#nav-domestic-flights', '国内、国际/中国港澳台', source='https://flights.ctrip.com/online/channel/domestic', observed=True)
step('fill', '#flight-origin', '国内、国际/中国港澳台', '上海')
step('fill', '#flight-destination', '国内、国际/中国港澳台', '北京')
step('fill', '#flight-date', '国内、国际/中国港澳台', '2026-11-12')
step('click', '#flight-trip-round', '返回日期', source='https://flights.ctrip.com/online/channel/domestic', observed=True)
step('fill', '#flight-return', '国内、国际/中国港澳台', '2026-11-14')
step('click', '#flight-cabin-menu', '经济舱', source='https://flights.ctrip.com/online/channel/domestic', observed=True)
step('click', '#flight-cabin-0', '乘客类型', source='https://flights.ctrip.com/online/channel/domestic', observed=True)
step('click', '#flight-submit', 'MU5101')
step('check', '#flight-available', 'MU5101')
step('select', '#flight-carrier', 'MU5101', '东方航空')
step('click', '#flight-sort-price', 'MU5101')
step('click', '#choose-MU5101', '选择席别 / 舱位')
step('click', '#seat-0', '填写乘客信息')
step('fill', '#passenger-name', '填写乘客信息', '测试乘客')
step('fill', '#passenger-document', '填写乘客信息', 'SIM000002')
step('fill', '#contact-phone', '填写乘客信息', '13900000000')
step('check', '#passenger-consent', '填写乘客信息')
step('click', '#review-price', '往返两程')
step('click', '#confirm-order', 'SIM000004')
step('click', '#back-orders', 'SIM000004')
step('click', '#brand-home', '预订酒店')


def worker(command, *arguments):
    result = subprocess.run([sys.executable, '-B', str(CLIENT), command, *arguments], capture_output=True, text=True, timeout=65)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return json.loads(result.stdout)


def run():
    request = urllib.request.Request(URL + '/api/reset', data=b'', method='POST')
    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request).read()
    opened = worker('open', '--kind', 'candidate', '--url', URL + '/')
    ident = opened['session_id']
    (REPORTS / 'replay-session.txt').write_text(ident)
    records = []
    status = 'failed'
    try:
        snapshot = worker('snapshot', ident)
        for record in steps:
            record['local_route'] = snapshot['url'].replace(URL, '')
            path = record['local_route'].split('?')[0]
            if path == '/':
                record['source_route'] = 'https://www.ctrip.com/'
            elif path == '/signin':
                record['source_route'] = 'https://passport.ctrip.com/user/login'
            elif path == '/trains':
                record['source_route'] = 'https://trains.ctrip.com/'
            elif path == '/trains/results':
                record['source_route'] = 'https://trains.ctrip.com/trainbooking/shanghai-beijing'
            elif path.startswith('/flights'):
                record['source_route'] = 'https://flights.ctrip.com/online/channel/domestic'
            record['grounding'] = 'public_source_observed_control' if record['source_observed'] else 'local_simulation_not_observed_upstream'
            arguments = [ident, record['target']]
            if 'value' in record:
                arguments.append(record['value'])
            result = worker(record['action'], *arguments)
            time.sleep(0.08)
            snapshot = worker('snapshot', ident)
            if record['expected_state'] not in snapshot.get('body_text', ''):
                raise AssertionError(record['id'] + ': missing ' + record['expected_state'])
            if snapshot.get('console_errors'):
                raise AssertionError(str(snapshot['console_errors']))
            records.append({'step_id': record['id'], 'status': 'passed', 'result': result, 'snapshot': snapshot})
            (REPORTS / 'browser-replay.json').write_text(json.dumps({'status': 'running', 'session_id': ident, 'steps': records}, ensure_ascii=False, indent=2))
            print(record['id'], record['action'], record['target'], flush=True)
            if record['target'] in ('#confirm-order', '#complete-refund'):
                records[-1]['screenshot'] = worker('screenshot', ident, '--name', record['id'])
        status = 'passed'
    except Exception as error:
        records.append({'status': 'failed', 'error': str(error), 'next_step': steps[len(records)], 'snapshot': worker('snapshot', ident)})
        worker('ask', ident, 'Identify the exact visible control and state preventing the current recorded local replay step. Do not infer success.')
        print(str(error), file=sys.stderr)
    finally:
        (REPORTS / 'browser-replay.json').write_text(json.dumps({'schema_version': 1, 'status': status, 'session_id': ident, 'steps': records}, ensure_ascii=False, indent=2))
        query = (BASE / 'task-query.txt').read_bytes()
        contract = {'schema_version': 1, 'site_id': 'www-ctrip-com-sitewide-full', 'task_query_sha256': hashlib.sha256(query).hexdigest(), 'status': status, 'steps': steps, 'terminal_expected_state': {'train_order': 'SIM000003 已退款，审计时间线完整', 'flight_order': 'SIM000004 待出行，往返日期已保存', 'handoff': 'runtime SQLite byte-identical to immutable seed after final reset'}, 'grounding_boundary': 'Public flight-home controls and read-only roundtrip search were observed in the b2 capture. Flight results remained unloaded. Steps after train selection, flight results/fare selection, booking, account orders and refunds are local simulations, not observed private upstream behavior.'}
        contract['task_query_basis'] = 'Exact frozen requirements.md bytes, copied to candidate/task-query.txt; controller run has no separately declared task query.'
        contract['source_route_semantics'] = 'Public source route or nearest public authorization boundary; simulated local steps do not assert an observed private upstream route.'
        (REPORTS / 'task-contract.json').write_text(json.dumps(contract, ensure_ascii=False, indent=2))
        worker('close', ident)
    return 0 if status == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
