import json
import os
from pathlib import Path

from browser_replay import URL, worker
from color_managed_comparison import compare_screenshots


REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
ROOT = Path(__file__).resolve().parents[3]
SOURCE = 'evidence/browser-worker/authorized-browser-export/routes/vacation-hangzhou-search-error-b5-20261115'


def run():
    session = worker('open', '--kind', 'candidate', '--url', URL + '/vacations', '--width', '1920', '--height', '992')['session_id']
    steps = []
    checks = []
    images = {}

    def act(action, target, expected, value=None):
        before = worker('snapshot', session)
        arguments = [session, target]
        if value is not None:
            arguments.append(value)
        worker(action, *arguments)
        after = worker('snapshot', session)
        passed = after['url'] == URL + '/vacations' if expected == 'empty_search_stays_home' else expected in after['body_text']
        record = {'id': 'vacation-search-%02d' % (len(steps) + 1), 'source_route': 'https://vacations.ctrip.com/', 'local_route': before['url'].replace(URL, ''), 'action': action, 'target': target, 'expected_state': expected, 'status': 'passed' if passed else 'failed'}
        if value is not None:
            record['value'] = value
        steps.append(record)
        assert passed, record
        return after

    try:
        act('fill', '#online-search-input-box', 'empty_search_stays_home', '')
        act('click', '.main_search_btn', 'empty_search_stays_home')
        act('fill', '#online-search-input-box', 'empty_search_stays_home', '杭州')
        result = act('click', '.main_search_btn', '网络不给力，请稍后重试')
        checks.append({'name': 'hangzhou_query_preserved', 'status': 'passed' if 'destination=%E6%9D%AD%E5%B7%9E' in result['url'] and 'state=error' in result['url'] else 'failed'})
        images['candidate'] = worker('screenshot', session, '--name', 'vacation-hangzhou-search-error-b5')
        images['comparison'] = compare_screenshots(ROOT / (SOURCE + '.source-visible.png'), images['candidate']['path'], REPORTS / 'vacation-hangzhou-search-comparison.png')
        images['status'] = 'awaiting_visual_inspection'
        worker('back', session)
        act('fill', '#online-search-input-box', 'empty_search_stays_home', '杭州')
        act('press', '#online-search-input-box', '网络不给力，请稍后重试', 'Enter')
        logs = worker('logs', session)
        failures = [item for item in logs['requests'] if item.get('status', 0) >= 400]
        external = [item for item in logs['requests'] if not item['url'].startswith(URL)]
        checks.append({'name': 'console_network_resources', 'status': 'passed' if not logs['console_errors'] and not logs['blocked_requests'] and not external and not failures else 'failed', 'console_errors': logs['console_errors'], 'external_requests': external, 'http_failures': failures})
    except Exception as error:
        checks.append({'name': 'vacation_search_replay', 'status': 'failed', 'error': str(error)})
    finally:
        worker('close', session)
    report = {'schema_version': 1, 'status': 'passed' if checks and all(item['status'] == 'passed' for item in checks) else 'failed', 'steps': steps, 'checks': checks, 'images': images, 'source_evidence': [SOURCE + '.json', SOURCE + '.source-visible.png', 'evidence/browser-worker/dcff8b2c94655c578c5414e2/questions/dc86bd33f35c145d.json'], 'scope': 'Empty query remains on home; Hangzhou query reaches the source-observed network-error template. Other non-Shanghai queries reuse this deterministic error fixture, not claimed upstream observations.'}
    (REPORTS / 'vacation-search-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'steps': len(steps), 'checks': checks}, ensure_ascii=False))
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
