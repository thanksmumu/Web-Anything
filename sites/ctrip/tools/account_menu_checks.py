import hashlib
import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

from browser_replay import worker
from color_managed_comparison import compare_screenshots

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'


def run():
    checks = []
    steps = []
    comparisons = []
    links = json.loads((BASE / 'account-menu-provenance.json').read_text())['links']
    labels = [link['label'] for link in links]
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']

    def record(name, passed, **details):
        checks.append({'name': name, 'status': 'passed' if passed else 'failed', **details})

    def snapshot():
        return worker('snapshot', session)

    def act(action, target, expected, source='https://www.ctrip.com/', value=None, task_step=False):
        before = snapshot()
        arguments = [session, target] + ([value] if value is not None else [])
        worker(action, *arguments)
        time.sleep(0.25)
        after = snapshot()
        passed = expected in after['url'] or expected in after.get('body_text', '')
        record(action + ' ' + target, passed, result_url=after['url'])
        if task_step:
            steps.append({'id': 'account-%02d' % (len(steps) + 1), 'source_route': source, 'local_route': before['url'].replace(URL, ''), 'action': action, 'target': target, 'expected_state': expected, 'status': 'passed' if passed else 'failed'})
        return after

    def compare(name, source_name):
        image = worker('screenshot', session, '--name', name + '-b8')
        source = CAPTURES / (source_name + '.source-visible.png')
        output = REPORTS / (name + '-comparison.png')
        metrics = compare_screenshots(source, image['path'], output)
        comparisons.append({'name': name, 'source': str(source.relative_to(ROOT)), 'candidate': image, 'side_by_side': str(output.relative_to(ROOT)), 'metrics': metrics, 'visual_status': 'requires_visual_inspection'})

    def geometry(name, source_name, state):
        source = json.loads((CAPTURES / (source_name + '.json')).read_text())
        expected = {item['label'].strip(): item['rect'] for item in source['actions'] if item['label'].strip() in labels}
        actual = {item['label'].strip(): item['rect'] for item in state['actions'] if item['label'].strip() in labels}
        record(name, expected == actual and len(actual) == 6, expected=expected, actual=actual)
        return actual

    try:
        state = act('click', '#header-orders', '火车票订单', task_step=True)
        geometry('desktop_menu_geometry', 'account-orders-menu-click-b8', state)
        compare('account-menu-desktop', 'account-orders-menu-click-b8')
        act('click', '#account-order-domestictrain', '账号密码登录', task_step=True)
        record('order_boundary_route', snapshot()['url'] == URL + '/signin?order_type=domestictrain')
        compare('account-orders-auth', 'account-orders-auth-boundary-b8')
        worker('back', session)
        record('browser_back_home', snapshot()['url'] == URL + '/')
        worker('press', session, 'body', 'Alt+ArrowRight')
        record('browser_forward_boundary', '/signin?order_type=domestictrain' in snapshot()['url'])
        worker('goto', session, URL + '/')
        act('press', '#header-orders', '火车票订单', value='Enter')
        act('press', '#header-orders', '火车票订单', value='ArrowDown')
        act('press', '#account-order-flight', '我的订单', value='Escape')
        record('escape_closes_menu', not any(item['label'].strip() in labels for item in snapshot()['actions']))
        for link in links:
            worker('goto', session, URL + '/')
            act('hover', '#header-orders', '火车票订单')
            act('click', link['target'], '账号密码登录', link['source_route'])
            record('boundary_' + link['target'], snapshot()['url'] == URL + link['local_route'])
        logs = worker('logs', session)
        external = [item for item in logs['requests'] if urlsplit(item['url']).hostname not in ('127.0.0.1', 'localhost')]
        failures = [item for item in logs['requests'] if (item.get('status') or 0) >= 400]
        record('network_resources_console', not external and not failures and not logs['blocked_requests'] and not logs['console_errors'], external_requests=external, http_failures=failures, console_errors=logs['console_errors'], blocked_requests=logs['blocked_requests'])
        (REPORTS / 'account-menu-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
    finally:
        worker('close', session)
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '900', '--height', '992')['session_id']
    try:
        worker('hover', session, '#header-orders')
        state = snapshot()
        actual = geometry('responsive900_menu_geometry', 'account-orders-menu-responsive900-b8', state)
        record('responsive900_controls_inside_viewport', all(item['x'] >= 0 and item['x'] + item['width'] <= 900 for item in actual.values()), geometry=actual, limitation='The official fixed-width header can clip on narrow viewports; matching it does not waive responsive acceptance.')
        compare('account-menu-responsive900', 'account-orders-menu-responsive900-b8')
    finally:
        worker('close', session)
    task_passed = len(steps) == 2 and all(step['status'] == 'passed' for step in steps)
    contract = {'schema_version': 1, 'site_id': 'www-ctrip-com-sitewide-full', 'task_query_sha256': hashlib.sha256((BASE / 'task-query.txt').read_bytes()).hexdigest(), 'scope': 'Bounded anonymous header to train-order authorization boundary, not sitewide completion.', 'steps': steps, 'terminal_expected_state': 'Source-observed account-password login boundary at /signin?order_type=domestictrain; no authentication submitted.', 'replay_status': 'passed' if task_passed else 'failed'}
    (REPORTS / 'task-contract.json').write_text(json.dumps(contract, ensure_ascii=False, indent=2) + '\n')
    report = {'schema_version': 1, 'status': 'passed' if all(item['status'] == 'passed' for item in checks) else 'failed', 'scope': 'Anonymous orders menu only; responsive and full-site failures are not waived.', 'checks': checks, 'comparisons': comparisons}
    (REPORTS / 'account-menu-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'checks': len(checks), 'failures': [item['name'] for item in checks if item['status'] != 'passed']}))


if __name__ == '__main__':
    run()
