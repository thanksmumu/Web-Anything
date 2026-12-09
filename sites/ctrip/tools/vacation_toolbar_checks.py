import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path

from browser_replay import worker
from color_managed_comparison import compare_screenshots

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
SOURCE = ROOT / 'evidence/browser-worker/authorized-browser-export/routes/vacation-toolbar-scrolled-b12-20261116'


def run():
    checks = []
    steps = []
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']

    def record(name, passed, **details):
        checks.append({'name': name, 'status': 'passed' if passed else 'failed', **details})

    def act(command, target, expected, value=None):
        before = worker('snapshot', session)
        if command == 'scroll':
            worker('scroll', session, '--pixels', str(value))
        else:
            worker(command, session, target, *([value] if value is not None else []))
        time.sleep(0.65)
        after = worker('snapshot', session)
        visible = any(row['label'] == '回到顶端' for row in after['actions'])
        if expected == 'scrolled_toolbar_visible':
            passed = after['scroll']['y'] == 1200 and visible
        elif expected == 'returned_to_top_without_navigation':
            passed = after['scroll']['y'] == 0 and not visible and after['url'] == before['url']
        else:
            passed = expected in after['body_text']
        row = {'id': 'vacation-toolbar-%02d' % (len(steps) + 1), 'source_route': 'https://vacations.ctrip.com/', 'local_route': before['url'].replace(URL, ''), 'action': command, 'target': target, 'expected_state': expected, 'status': 'passed' if passed else 'failed'}
        if value is not None:
            row['value'] = value
        steps.append(row)
        if not passed:
            evidence = worker('ask', session, 'Why is the public local vacation back-to-top control not reaching its expected state? Report scroll position and visible toolbar controls only.')
            row['observed_scroll'] = after['scroll']
            row['toolbar_actions'] = [item for item in after['actions'] if '顶端' in item['label']]
            row['evidence_path'] = evidence.get('evidence_path')
            raise AssertionError(row)
        return after

    try:
        act('click', '#nav-vacations', '全部产品')
        state = worker('snapshot', session)
        record('hidden_at_top', not any(row['label'] == '回到顶端' for row in state['actions']) and state['scroll']['y'] == 0)
        act('hover', '.main_search_btn', '全部产品')
        state = act('scroll', 'body', 'scrolled_toolbar_visible', 1200)
        actual = next(row['rect'] for row in state['actions'] if row['label'] == '回到顶端')
        source = json.loads(SOURCE.with_suffix('.json').read_text())
        expected = next(row['rect'] for row in source['actions'] if row['label'] == '回到顶端')
        record('official_toolbar_geometry', actual == expected, source=expected, candidate=actual)
        shot = worker('screenshot', session, '--name', 'vacation-toolbar-scrolled-b12')
        comparison = compare_screenshots(str(SOURCE) + '.source-visible.png', shot['path'], REPORTS / 'vacation-toolbar-desktop-side-by-side.png')
        record('desktop_matched_viewport', comparison['source']['dimensions'] == [1920, 992] and comparison['candidate']['dimensions'] == [1920, 992], candidate=shot, comparison=comparison, visual_acceptance='Manual review required; whole vacation family not verified.')
        act('click', '#btnToTop', 'returned_to_top_without_navigation')
        record('mouse_returns_to_same_page_top', True)
        act('fill', '#online-search-input-box', '全部产品', '上海')
        act('hover', '.main_search_btn', '全部产品')
        act('scroll', 'body', 'scrolled_toolbar_visible', 1200)
        act('press', '#btnToTop', 'returned_to_top_without_navigation', 'Enter')
        state = worker('snapshot', session)
        record('keyboard_enter_preserves_search_state', any(row.get('value') == '上海' for row in state['actions']) or any(row.get('value') == '上海' for row in json.loads(urllib.request.urlopen(URL + '/api/runtime-audit').read())[-1]['fields']))
        act('hover', '.main_search_btn', '全部产品')
        act('scroll', 'body', 'scrolled_toolbar_visible', 1200)
        act('press', '#btnToTop', 'returned_to_top_without_navigation', 'Space')
        record('keyboard_space_returns_to_top', True)
        logs = worker('logs', session)
        failures = [row for row in logs['requests'] if (row.get('status') or 0) >= 400]
        external = [row for row in logs['requests'] if not row['url'].startswith(URL)]
        record('network_resources_console', not failures and not external and not logs['console_errors'] and not logs['blocked_requests'], http_failures=failures, external_requests=external, console_errors=logs['console_errors'], blocked_requests=logs['blocked_requests'])
        (REPORTS / 'vacation-toolbar-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
    except Exception as error:
        record('toolbar_replay', False, error=str(error))
    finally:
        worker('close', session)
    status = 'passed_interactions_visual_separate' if checks and all(row['status'] == 'passed' for row in checks) else 'failed'
    report = {'schema_version': 1, 'status': status, 'checks': checks, 'steps': steps, 'scope': 'Source-observed scrolled back-to-top control only; no responsive or family-wide pass. Visibility sampled at top and1200; exact threshold not claimed.'}
    (REPORTS / 'vacation-toolbar-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    contract = {'schema_version': 1, 'site_id': 'www-ctrip-com-sitewide-full', 'task_query_sha256': hashlib.sha256((BASE / 'task-query.txt').read_bytes()).hexdigest(), 'steps': steps, 'terminal_expected_state': 'Vacation homepage returns to scrollY0 at same URL; toolbar hides and search input survives; no upstream mutation.', 'replay_status': 'passed' if status.startswith('passed') else 'failed', 'scope': report['scope']}
    (REPORTS / 'vacation-toolbar-task-contract.json').write_text(json.dumps(contract, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': status, 'steps': len(steps), 'failures': [row['name'] for row in checks if row['status'] != 'passed']}))


if __name__ == '__main__':
    run()
