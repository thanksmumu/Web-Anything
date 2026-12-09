import ast
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

from browser_replay import worker

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ['WEBHARBOR_BASE_URL']
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
FIRST_ROW = ['上海迪士尼度假区', '上海野生动物园', '豫园']


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def snapshot(session):
    return worker('snapshot', session, '--max-actions', '45')


def audit(width, route):
    for attempt in range(30):
        rows = json.load(OPENER.open(URL + '/api/runtime-audit'))
        matches = [row for row in rows if row['width'] == width and row['route'] == route]
        if matches:
            return matches[-1]
        time.sleep(0.1)
    raise AssertionError('No runtime audit for ' + route)


def viewport(width):
    result = {'viewport': [width, 992], 'status': 'failed', 'actions': []}
    session = worker('open', '--kind', 'candidate', '--url', URL + '/guides/community', '--width', str(width), '--height', '992')['session_id']
    try:
        for action, target in [
            ('hover', '.city-selector-tab-item:has-text("国内（含港澳台）")'),
            ('click', '.city-selector-tab-main-city-list-item[title="上海"]'),
        ]:
            worker(action, session, target)
            state = snapshot(session)
            expected = '/guides/community' if action == 'hover' else '/guides/shanghai'
            require(urllib.parse.urlsplit(state['url']).path == expected, 'Category/destination route')
            if action == 'hover':
                require(any(item['label'] == '上海' and item['rect']['width'] == 112 for item in state['actions']), 'Domestic category expanded')
            result['actions'].append({'action': action, 'target': target, 'url': state['url'], 'status': 'passed'})
        worker('scroll', session, '--pixels', '650')
        before = snapshot(session)
        time.sleep(0.6)
        details = audit(width, '/guides/shanghai')
        first_row = details['guide_rows'][0]
        require([card['title'] for card in first_row] == FIRST_ROW, 'Same-edition first-row order')
        require(all(abs(card['rect']['width'] - 380) <= 1 and abs(card['rect']['height'] - 372) <= 1 for card in first_row), 'Source-native 380x372 cards')
        require(all(len(row) == 3 for row in details['guide_rows']), 'Three cards in each retained row')
        source_path = ROOT / ('evidence/scenic-public-1126/source-shanghai-' + str(width) + '.json')
        source = json.loads(source_path.read_text()) if source_path.exists() else None
        result['guide_audit'] = details
        result['overflow'] = {'status': 'failed' if details['overflow'] else 'passed', 'scroll_width': details['scroll_width'], 'viewport': width}
        result['before'] = {key: before[key] for key in ('url', 'title', 'scroll', 'viewport')}
        if source:
            require(before['title'] == source['title'], 'Matched source guide title')
            source_card = next(item for item in source['actions'] if '1412255.html' in (item.get('href') or ''))
            local_card = next(item for item in before['actions'] if item['label'].startswith('上海迪士尼度假区'))
            result['source_card'] = source_card
            result['card_geometry_deltas'] = {key: local_card['rect'][key] - source_card['rect'][key] for key in ('x', 'y', 'width', 'height')}
        result['screenshot'] = worker('screenshot', session, '--name', 'scenic-repaired-shanghai-' + str(width) + '-1126')
        target = 'a[data-source-href="https://you.ctrip.com/sight/shanghai2/1412255.html?poiType=3"]'
        worker('click', session, target)
        detail = snapshot(session)
        require(urllib.parse.urlsplit(detail['url']).path == '/attractions/shanghai/disneyland', 'Public POI 1412255 route')
        require('上海上海迪士尼度假区游玩攻略简介' in detail['title'], 'Native public detail title')
        require(all(label in detail['body_text'] for label in ['地址', '开放时间', '介绍']), 'Public informational detail sections')
        result['actions'].append({'action': 'click', 'target': target, 'url': detail['url'], 'title': detail['title'], 'status': 'passed'})
        worker('back', session)
        returned = snapshot(session)
        for attempt in range(20):
            if returned['title'] == before['title'] and returned['scroll']['y'] == before['scroll']['y']:
                break
            time.sleep(0.1)
            returned = snapshot(session)
        result['returned'] = {key: returned[key] for key in ('url', 'title', 'scroll', 'viewport')}
        require(urllib.parse.urlsplit(returned['url']).path == '/guides/shanghai', 'Native return URL')
        require(returned['title'] == before['title'] and returned['scroll']['y'] == before['scroll']['y'], 'Return title and vertical scroll')
        result['actions'].append({'action': 'back', 'target': 'browser', 'url': returned['url'], 'scroll': returned['scroll'], 'status': 'passed'})
        worker('press', session, 'body', 'Alt+ArrowRight')
        require(urllib.parse.urlsplit(snapshot(session)['url']).path == '/attractions/shanghai/disneyland', 'Native forward POI route')
        worker('back', session)
        result['forward_return'] = 'passed'
        result['returned'] = {key: returned[key] for key in ('url', 'title', 'scroll', 'viewport')}
        logs = worker('logs', session)
        result['runtime'] = {
            'request_count': len(logs['requests']),
            'external_requests': [item['url'] for item in logs['requests'] if urllib.parse.urlsplit(item['url']).hostname not in ('127.0.0.1', 'localhost')],
            'broken_resources': [item for item in logs['requests'] if item.get('status', 0) >= 400],
            'blocked_requests': logs['blocked_requests'],
            'console_errors': logs['console_errors'],
        }
        require(not any(result['runtime'][key] for key in ('external_requests', 'broken_resources', 'blocked_requests', 'console_errors')), 'Clean bounded browser resources/network/console')
        require(details['broken_images'] == 0, 'No broken guide images')
        result['status'] = 'passed'
    except Exception as error:
        result['error'] = type(error).__name__ + ': ' + str(error)
    finally:
        worker('close', session)
    return result


def run():
    REPORTS.mkdir(parents=True, exist_ok=True)
    report = {'schema_version': 1, 'scope': 'public domestic category, Shanghai guide, first-row geometry, POI 1412255 and native history only; not whole-site acceptance', 'viewports': []}
    for path in BASE.glob('*.py'):
        ast.parse(path.read_text(), filename=str(path))
    report['syntax'] = 'passed'
    report['http'] = []
    for route in ['/_health', '/guides/community', '/guides/shanghai', '/attractions/shanghai', '/attractions/shanghai/disneyland', '/attractions/shanghai/oriental-pearl']:
        with OPENER.open(URL + route) as response:
            require(response.status == 200, 'HTTP ' + route)
            report['http'].append({'route': route, 'status': response.status})
    for width in (900, 1280, 1920):
        row = viewport(width)
        report['viewports'].append(row)
        report['status'] = 'failed' if any(item['status'] != 'passed' for item in report['viewports']) else 'passed'
        (REPORTS / 'scenic-public-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        print(width, row['status'], row.get('error', ''), flush=True)
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
