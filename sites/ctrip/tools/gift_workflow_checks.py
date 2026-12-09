import json
import os
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
sys.path.insert(0, str(BASE / 'tools'))
from browser_replay import worker

REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
SOURCE = 'https://lipin.ctrip.com/lipinonline/'
steps = []
checks = []
session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']


def act(action, target, expected, value=None, local='/', source='https://www.ctrip.com/'):
    before = worker('snapshot', session)
    args = [session, target]
    if value is not None:
        args.append(value)
    worker(action, *args)
    time.sleep(0.3)
    after = worker('snapshot', session)
    valid = expected in after.get('body_text', '') or expected in after['url']
    steps.append({'id': 'gift-%02d' % (len(steps) + 1), 'source_route': source, 'local_route': before['url'].replace(URL, ''), 'action': action, 'target': target, 'expected_state': expected, **({'value': value} if value is not None else {})})
    checks.append({'id': steps[-1]['id'], 'status': 'passed' if valid else 'failed', 'url': after['url'].replace(URL, ''), 'expected': expected, 'matched': valid})
    if not valid:
        raise AssertionError('Expected state missing: ' + expected + ' at ' + after['url'])
    return after


try:
    act('click', '#nav-gifts', '礼品卡', local='/', source='https://www.ctrip.com/')
    act('click', '#nav-gift-home', '热销榜', local='/gifts', source='https://www.ctrip.com/')
    act('click', '#gift-electronic-card-0', '选择面额及张数', local='/gifts', source=SOURCE)
    act('fill', '#gift-custom-amount', '共：¥0', '300', local='/gifts/virtual/471', source='https://lipin.ctrip.com/virtual/471')
    act('click', '#addCustom', '¥300', local='/gifts/virtual/471', source='https://lipin.ctrip.com/virtual/471')
    act('fill', '#gift-quantity-300', '¥600', '2', local='/gifts/virtual/471?custom=300', source='https://lipin.ctrip.com/virtual/471')
    act('click', '#goBooking', '网络不给力，请稍后再试', local='/gifts/virtual/471?custom=300&q300=2', source='https://lipin.ctrip.com/virtual/471')
    act('click', '#okBtn', '共：¥600', local='/gifts/virtual/471?state=error', source='https://lipin.ctrip.com/virtual/471')
    worker('back', session)
    time.sleep(0.25)
    back = worker('snapshot', session)
    back_ok = '网络不给力，请稍后再试' in back.get('body_text', '')
    checks.append({'id': 'gift-back', 'status': 'passed' if back_ok else 'failed', 'expected': 'source-observed error dialog on browser back'})
    worker('press', session, 'body', 'Alt+ArrowRight')
    time.sleep(0.3)
    forward = worker('snapshot', session)
    checks.append({'id': 'gift-forward', 'status': 'passed' if '网络不给力，请稍后再试' not in forward.get('body_text', '') and '共：¥600' in forward.get('body_text', '') else 'failed'})
    act('click', '#brand-home', '预订酒店', source='https://lipin.ctrip.com/virtual/471')
    act('click', '#nav-finance', '携程集团旗下金融科技服务平台', source='https://www.ctrip.com/')
    act('click', '#finance-slide-1', '资金周转 安全便捷', source='https://jr.ctrip.com/?clientSource=CTRIP&version=2.0')
    act('click', '#finance-personal-1', '先消费', source='https://jr.ctrip.com/?clientSource=CTRIP&version=2.0')
    act('click', '#finance-personal-2', '场景丰富', source='https://jr.ctrip.com/?clientSource=CTRIP&version=2.0')
    act('press', '#finance-personal-0', '安全便捷有保障', 'Enter', source='https://jr.ctrip.com/?clientSource=CTRIP&version=2.0')
except Exception as error:
    checks.append({'id': 'replay-error', 'status': 'failed', 'error': str(error)})
finally:
    logs = worker('logs', session)
    screenshot = worker('screenshot', session, '--name', 'gift-final-error-b3')
    worker('close', session)

request = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(URL + '/_health')
health = json.loads(request.read())
seed = BASE / 'seed.db'
runtime = BASE / 'instance.db'
seed_bytes = seed.read_bytes()
reset_checks = []
for index in range(2):
    response = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(URL + '/api/reset', data=b'{}', headers={'Content-Type': 'application/json'}, method='POST'))
    reset_ok = response.status == 200 and runtime.read_bytes() == seed_bytes
    integrity = sqlite3.connect(runtime).execute('PRAGMA integrity_check').fetchone()[0]
    reset_checks.append({'run': index + 1, 'status': 'passed' if reset_ok and integrity == 'ok' else 'failed', 'byte_identical': runtime.read_bytes() == seed_bytes, 'integrity_check': integrity})

evidence = {'schema_version': 1, 'site_id': 'www-ctrip-com-sitewide-full', 'status': 'passed' if all(row['status'] == 'passed' for row in checks) and all(row['status'] == 'passed' for row in reset_checks) and not logs['console_errors'] and not logs['blocked_requests'] and not [row for row in logs['requests'] if row.get('status', 0) >= 400 or not row['url'].startswith(URL)] else 'failed', 'checks': checks, 'resource_checks': {'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests'], 'failed_or_external_requests': [row for row in logs['requests'] if row.get('status', 0) >= 400 or not row['url'].startswith(URL)]}, 'reset_checks': reset_checks, 'health': health, 'screenshot': screenshot, 'steps': steps}
(REPORTS / 'gift-workflow-checks.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + chr(10))
print(json.dumps({'status': evidence['status'], 'replay_steps': len(steps), 'failed': [row['id'] for row in checks if row['status'] != 'passed'], 'reset': [row['status'] for row in reset_checks], 'screenshot': screenshot['path']}))
