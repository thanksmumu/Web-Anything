import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path

from browser_replay import worker

BASE = Path(__file__).resolve().parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def run():
    checks = []
    steps = []
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']

    def record(name, passed, **details):
        checks.append({'name': name, 'status': 'passed' if passed else 'failed', **details})

    def act(command, target, expected, value=None):
        before = worker('snapshot', session)
        worker(command, session, target, *([value] if value is not None else []))
        time.sleep(0.35)
        after = worker('snapshot', session)
        passed = expected in after['body_text'] or expected in after['url']
        row = {'id': 'date-state-%02d' % (len(steps) + 1), 'source_route': 'https://trains.ctrip.com/', 'local_route': before['url'].replace(URL, ''), 'action': command, 'target': target, 'expected_state': expected, 'status': 'passed' if passed else 'failed'}
        if value is not None:
            row['value'] = value
        steps.append(row)
        if not passed:
            raise AssertionError(row)
        return after

    def values():
        time.sleep(0.8)
        state = worker('snapshot', session)
        rows = json.load(OPENER.open(URL + '/api/runtime-audit'))
        audit = [row for row in rows if row['route'] == state['url'].replace(URL, '')][-1]
        return {field['id']: field['value'] for field in audit['fields']}, audit

    try:
        act('click', '#nav-trains', '国内火车票')
        act('click', '#nav-domestic-trains', '热门路线')
        act('click', '#train-add-return', '返回日期')
        fields, audit = values()
        record('source_observed_default_departure', fields.get('label-departDate') == '2026-11-16', fields=fields)
        record('source_observed_default_return', fields.get('label-returnDate') == '2026-11-18')
        act('click', '#label-departDate ~ i', '2026年 11月')
        act('click', '#train-calendar-day-2026-11-20', '星期五')
        fields, audit = values()
        record('source_observed_departure_updates_return', fields.get('label-departDate') == '2026-11-20' and fields.get('label-returnDate') == '2026-11-22', fields=fields)
        act('click', '#label-returnDate', '2026年 11月')
        act('click', '#train-calendar-day-2026-11-24', '星期二')
        fields, audit = values()
        record('explicit_return_selection_preserved', fields.get('label-returnDate') == '2026-11-24' and fields.get('label-departDate') == '2026-11-20')
        act('fill', '#label-departStation', '热门路线', '上海')
        act('fill', '#label-arriveStation', '热门路线', '北京')
        act('click', '#train-submit', '价格排序')
        fields, audit = values()
        record('roundtrip_query_dates_retained', fields.get('label-departDate') == '2026-11-20' and fields.get('label-returnDate') == '2026-11-24', route=audit['route'])
        record('desktop_no_overflow_or_broken_images', not audit['overflow'] and audit['broken_images'] == 0, audit=audit)
        logs = worker('logs', session)
        failures = [row for row in logs['requests'] if (row.get('status') or 0) >= 400]
        external = [row for row in logs['requests'] if not row['url'].startswith(URL)]
        record('network_resources_console', not failures and not external and not logs['console_errors'] and not logs['blocked_requests'], http_failures=failures, external_requests=external, console_errors=logs['console_errors'], blocked_requests=logs['blocked_requests'])
        (REPORTS / 'train-date-state-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
    except Exception as error:
        record('date_state_replay', False, error=str(error))
    finally:
        worker('close', session)
    status = 'passed' if checks and all(row['status'] == 'passed' for row in checks) else 'failed'
    report = {'schema_version': 1, 'status': status, 'steps': steps, 'checks': checks, 'scope': 'Default and selected train dates only; no family-wide fidelity claim.'}
    (REPORTS / 'train-date-state-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    contract = {'schema_version': 1, 'site_id': 'www-ctrip-com-sitewide-full', 'task_query_sha256': hashlib.sha256((BASE / 'task-query.txt').read_bytes()).hexdigest(), 'steps': steps, 'terminal_expected_state': 'Round-trip results retain November20 departure and November24 explicit return without upstream mutation.', 'replay_status': status, 'scope': report['scope']}
    (REPORTS / 'train-date-state-task-contract.json').write_text(json.dumps(contract, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': status, 'steps': len(steps), 'failures': [row['name'] for row in checks if row['status'] != 'passed']}))


if __name__ == '__main__':
    run()
