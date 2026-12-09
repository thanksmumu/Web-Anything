import json
import os
from pathlib import Path

from browser_replay import URL, worker

REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
SOURCE = 'evidence/browser-worker/authorized-browser-export/routes/'


def run():
    session = worker('open', '--kind', 'candidate', '--url', URL + '/vacations', '--width', '1920', '--height', '992')['session_id']
    checks = []
    steps = []
    screenshots = []

    def act(action, target, expected, value=None):
        before = worker('snapshot', session)
        arguments = [session, target]
        if value is not None:
            arguments.append(value)
        worker(action, *arguments)
        after = worker('snapshot', session)
        labels = [item['label'] for item in after['actions']]
        if expected == 'menu-open':
            passed = '全部产品' in labels and '出发地参团' in labels
        elif expected == 'selected':
            passed = '出发地参团' in labels and '全部产品' not in labels
        elif expected == 'restored':
            passed = '全部产品' in labels and '出发地参团' not in labels
        else:
            passed = expected in after['body_text']
        step = {'id': 'vacation-catalog-%02d' % (len(steps) + 1), 'source_route': 'https://vacations.ctrip.com/', 'local_route': before['url'].replace(URL, ''), 'action': action, 'target': target, 'expected_state': expected, 'status': 'passed' if passed else 'failed'}
        if value is not None:
            step['value'] = value
        steps.append(step)
        assert passed, step
        return after

    try:
        opened = act('click', '.catalog_list dt a', 'menu-open')
        source = json.loads((REPORTS.parent / SOURCE / 'vacation-product-menu-resume-20261114.json').read_text())
        geometry = []
        for label in ['全部产品', '出发地参团']:
            upstream = next(item for item in source['actions'] if item.get('label') == label)
            local = next(item for item in opened['actions'] if item['label'] == label)
            geometry.append({'label': label, 'source': upstream['rect'], 'candidate': local['rect'], 'equal': upstream['rect'] == local['rect']})
        checks.append({'name': 'captured_control_geometry', 'status': 'passed' if all(item['equal'] for item in geometry) else 'failed', 'controls': geometry})
        screenshots.append(worker('screenshot', session, '--name', 'b8-catalog-open-replay'))
        act('click', '.catalog_list dd a[data-id="64"]', 'selected')
        screenshots.append(worker('screenshot', session, '--name', 'b8-catalog-selected-replay'))
        act('press', '.catalog_list dt a', 'menu-open', 'Enter')
        act('press', '.catalog_list dd a[data-id="126"]', 'restored', 'Enter')
        act('click', '.catalog_list dt a', 'menu-open')
        act('press', '.catalog_list dt a', 'restored', 'Escape')
        act('click', '.catalog_list dt a', 'menu-open')
        act('click', '.catalog_list dd a[data-id="64"]', 'selected')
        act('fill', '#online-search-input-box', '旅游', '上海')
        act('click', '.main_search_btn', '网络不给力，请稍后重试')
        screenshots.append(worker('screenshot', session, '--name', 'b8-catalog-group-boundary-replay'))
        checks.append({'name': 'source_observed_selection_and_group_error', 'status': 'passed'})
        logs = worker('logs', session)
        (REPORTS / 'vacation-catalog-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
        external = [item for item in logs['requests'] if not item['url'].startswith(URL)]
        failures = [item for item in logs['requests'] if item.get('status', 0) >= 400]
        checks.append({'name': 'console_network_resources', 'status': 'passed' if not logs['console_errors'] and not logs['blocked_requests'] and not external and not failures else 'failed', 'console_errors': logs['console_errors'], 'external_requests': external, 'http_failures': failures})
    except Exception as error:
        checks.append({'name': 'catalog_replay', 'status': 'failed', 'error': str(error)})
        worker('ask', session, 'What visible state prevents the vacation product menu replay?')
    finally:
        worker('close', session)
        report = {'schema_version': 1, 'status': 'passed' if checks and all(item['status'] == 'passed' for item in checks) else 'failed', 'steps': steps, 'checks': checks, 'screenshots': screenshots, 'source_evidence': [SOURCE + name + '.json' for name in ['vacation-product-menu-resume-20261114', 'vacation-category-selected-resume-20261114', 'vacation-group-results-resume-20261114']], 'scope': 'Observed menu expansion, departure-group selection, restoration, keyboard behavior and Shanghai group-search error boundary only; other category result families remain incomplete.'}
        (REPORTS / 'vacation-catalog-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
