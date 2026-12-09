import json
import os
from pathlib import Path

from browser_replay import worker


REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')


def run():
    session = worker('open', '--kind', 'candidate', '--url', URL + '/vacations', '--width', '1920', '--height', '992')['session_id']
    checks = []
    logs = {}
    try:
        for key in ['Enter', 'Space']:
            worker('goto', session, URL + '/vacations')
            worker('fill', session, '#online-search-input-box', '上海')
            worker('press', session, '.main_search_btn', key)
            current = worker('snapshot', session)
            checks.append({'name': 'search_' + key, 'action': 'press', 'target': '.main_search_btn', 'value': key, 'expected_state': '/vacations/results?destination=上海', 'status': 'passed' if '/vacations/results?destination=' in current['url'] else 'failed'})
            worker('goto', session, URL + '/vacations/review')
            worker('press', session, '#vacation-review-back', key)
            current = worker('snapshot', session)
            checks.append({'name': 'review_back_' + key, 'action': 'press', 'target': '#vacation-review-back', 'value': key, 'expected_state': '/vacations/detail/p3541461?date=2026-11-09', 'status': 'passed' if current['url'] == URL + '/vacations/detail/p3541461?date=2026-11-09' else 'failed'})
        logs = worker('logs', session)
        failures = [item for item in logs['requests'] if (item.get('status') or 0) >= 400 or not item['url'].startswith(URL + '/')]
        checks.append({'name': 'network_console', 'status': 'passed' if not failures and not logs['blocked_requests'] and not logs['console_errors'] else 'failed', 'failures': failures, 'blocked_requests': logs['blocked_requests'], 'console_errors': logs['console_errors']})
    except Exception as error:
        checks.append({'name': 'replay_exception', 'status': 'failed', 'error': str(error)})
    finally:
        worker('close', session)
    report = {'schema_version': 1, 'status': 'passed' if checks and all(item['status'] == 'passed' for item in checks) else 'failed', 'session_closed': True, 'checks': checks}
    (REPORTS / 'vacation-keyboard-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'checks': len(checks)}))


if __name__ == '__main__':
    run()
