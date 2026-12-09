import json
import os
import subprocess
import sys
import time
from pathlib import Path


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5010')
CLIENT = ROOT / 'scripts/browser_worker_client.py'


def worker(action, *arguments):
    result = subprocess.run([sys.executable, '-B', str(CLIENT), action, *arguments], capture_output=True, text=True, timeout=90)
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    return json.loads(result.stdout)


def run():
    opened = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')
    ident = opened['session_id']
    (REPORTS / 'global-search-session.txt').write_text(ident)
    records = []
    status = 'failed'
    steps = [
        ('fill', '#_allSearchKeyword', '上海', '/', '上海的全部酒店'),
        ('press', '#_allSearchKeyword', 'Escape', '/', None),
        ('fill', '#_allSearchKeyword', '上海', '/', '上海的全部酒店'),
        ('press', '#_allSearchKeyword', 'Tab', '/', '上海的全部酒店'),
        ('fill', '#_allSearchKeyword', '上海', '/', '上海的全部酒店'),
        ('click', '#search_button_global', None, '/guides/shanghai', 'SHANGHAI'),
        ('click', 'a[href="/guides/shanghai/disneyland"]', None, '/guides/shanghai/disneyland', '扫码前往微信小程序'),
        ('back', None, None, '/guides/shanghai', 'SHANGHAI'),
        ('reload', None, None, '/guides/shanghai', 'SHANGHAI'),
        ('back', None, None, '/', '预订酒店'),
        ('fill', '#_allSearchKeyword', '上海', '/', '上海的全部酒店'),
        ('press', '#_allSearchKeyword', 'Enter', '/guides/shanghai', 'SHANGHAI'),
    ]
    try:
        for index, (action, target, value, route, expected) in enumerate(steps):
            arguments = [ident]
            if target:
                arguments.append(target)
            if value is not None:
                arguments.append(value)
            result = worker(action, *arguments)
            time.sleep(0.35)
            snapshot = worker('snapshot', ident)
            if snapshot['url'].removeprefix(URL) != route:
                raise AssertionError('Wrong route: ' + snapshot['url'])
            if expected and expected not in snapshot['body_text']:
                raise AssertionError('Missing state: ' + expected)
            if action == 'press' and value == 'Escape':
                visible_districts = [item for item in snapshot['actions'] if item.get('label') == '上海 中国']
                if visible_districts:
                    raise AssertionError('Suggestions remained visible after dismissal')
            if snapshot.get('console_errors'):
                raise AssertionError(str(snapshot['console_errors']))
            record = {'id': 'global-search-' + str(index + 1).zfill(2), 'action': action, 'target': target, 'value': value, 'expected_route': route, 'expected_state': expected, 'status': 'passed', 'result': result, 'snapshot': snapshot}
            if index in [0, 5, 6]:
                record['screenshot'] = worker('screenshot', ident, '--name', record['id'])
            records.append(record)
        logs = worker('logs', ident)
        (REPORTS / 'global-search-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2))
        if logs.get('console_errors') or logs.get('blocked_requests'):
            raise AssertionError('Browser console/network failure')
        failed_resources = [item for item in logs['requests'] if item.get('status', 0) >= 400]
        if failed_resources:
            raise AssertionError(str(failed_resources))
        status = 'passed'
    except Exception as error:
        records.append({'status': 'failed', 'error': str(error)})
    finally:
        report = {'schema_version': 1, 'status': status, 'scope': 'Representative Shanghai global search to public destination and sight QR boundary only', 'session_id': ident, 'steps': records}
        (REPORTS / 'global-search-replay.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(status)
    return 0 if status == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
