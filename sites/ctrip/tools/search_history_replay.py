import json
import os
import time
import urllib.request
from pathlib import Path

from lxml import html
from PIL import Image, ImageChops, ImageStat

from global_search_replay import worker


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5010')
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def api(route, method='GET', payload=None):
    data = json.dumps(payload).encode() if payload is not None else (b'' if method != 'GET' else None)
    request = urllib.request.Request(URL + route, data=data, method=method, headers={'Content-Type': 'application/json'})
    with OPENER.open(request, timeout=10) as response:
        content = response.read()
        return response.status, json.loads(content) if content and response.headers.get_content_type() == 'application/json' else content.decode()


def run():
    REPORTS.mkdir(exist_ok=True)
    records = []
    comparisons = []
    sessions = []
    status = 'failed'
    session_id = None

    def open_home():
        opened = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')
        sessions.append(opened['session_id'])
        return opened['session_id']

    def action(command, target=None, value=None, expected=None, route='/'):
        arguments = [session_id]
        if target is not None:
            arguments.append(target)
        if value is not None:
            arguments.append(value)
        result = worker(command, *arguments)
        time.sleep(.45)
        snapshot = worker('snapshot', session_id)
        if snapshot['url'].removeprefix(URL) != route:
            raise AssertionError('Wrong route: ' + snapshot['url'])
        if expected and expected not in snapshot['body_text']:
            raise AssertionError('Missing expected state: ' + expected)
        if snapshot.get('console_errors'):
            raise AssertionError('Console error: ' + str(snapshot['console_errors']))
        record = {'id': 'history-' + str(len(records) + 1).zfill(2), 'action': command, 'target': target, 'value': value, 'expected_route': route, 'expected_state': expected, 'status': 'passed', 'result': result, 'snapshot': snapshot}
        records.append(record)
        return record

    def popup_comparison(source_id, name):
        screenshot = worker('screenshot', session_id, '--name', name)
        source = json.loads((CAPTURES / (source_id + '.json')).read_text())
        popup = html.fromstring(source['html']).get_element_by_id('_allSearchResult')
        node_id = popup.get('data-webanything-node-id')
        expected = next(item['rect'] for item in source['computed_styles'] if item['node_id'] == node_id)
        audits = api('/api/runtime-audit')[1]
        audit = next(item for item in reversed(audits) if item['route'] == '/' and item['width'] == 1920 and item.get('global_search_popup'))
        actual = audit['global_search_popup']['rect']
        for dimension in ['x', 'y', 'width', 'height']:
            if abs(expected[dimension] - actual[dimension]) > 1:
                raise AssertionError('Popup geometry mismatch: ' + dimension + ' ' + str(actual))
        bounds = (int(expected['x']), int(expected['y']), int(expected['x'] + expected['width']), int(expected['y'] + expected['height']))
        source_image = Image.open(CAPTURES / (source_id + '.source-visible.png')).convert('RGB').crop(bounds)
        local_image = Image.open(screenshot['path']).convert('RGB').crop(bounds)
        combined = Image.new('RGB', (source_image.width * 2, source_image.height))
        combined.paste(source_image, (0, 0))
        combined.paste(local_image, (source_image.width, 0))
        path = REPORTS / (name + '-side-by-side.png')
        combined.save(path)
        comparisons.append({'name': name, 'scope': 'Popup region only, not homepage acceptance', 'source': str((CAPTURES / (source_id + '.source-visible.png')).relative_to(ROOT)), 'candidate': screenshot['path'], 'side_by_side': str(path.relative_to(ROOT)), 'source_rect': expected, 'candidate_rect': actual, 'mean_absolute_rgb_difference': sum(ImageStat.Stat(ImageChops.difference(source_image, local_image)).mean) / 3})

    try:
        api('/api/reset', 'POST')
        if api('/api/global-search/history')[1]['entries'] != [{'keyword': '上海', 'district': '中国'}]:
            raise AssertionError('History fixture missing')
        session_id = open_home()
        action('click', '#_allSearchKeyword', expected='历史搜索：')
        popup_comparison('global-search-empty-history-b2', 'empty-history-popup')
        action('press', '#_allSearchKeyword', 'Enter', '历史搜索：')
        action('press', '#_allSearchKeyword', 'Escape')
        action('fill', '#_allSearchKeyword', '上海', '上海的全部酒店')
        popup_comparison('global-search-shanghai-popup-b3', 'shanghai-history-popup')
        action('press', '#_allSearchKeyword', 'Tab', '上海的全部酒店')
        action('click', '#_search_history_upper a', expected='SHANGHAI', route='/guides/shanghai')
        action('back', expected='SHANGHAI', route='/guides/shanghai')
        session_id = open_home()
        action('click', '#_allSearchKeyword', expected='历史搜索：')
        action('click', '#global-search-clear-history')
        if api('/api/global-search/history')[1]['entries']:
            raise AssertionError('Local clear did not persist')
        action('reload')
        action('click', '#_allSearchKeyword')
        if '历史搜索：' in records[-1]['snapshot']['body_text']:
            raise AssertionError('Cleared history returned after reload')
        action('fill', '#_allSearchKeyword', '上海', '上海的全部酒店')
        if api('/api/global-search/suggestions?keyword=%E4%B8%8A%E6%B5%B7')[1].find('_search_history_upper') != -1:
            raise AssertionError('Cleared history row remains')
        action('click', '#_allSearchResult [type="district"]', expected='SHANGHAI', route='/guides/shanghai')
        action('back', expected='SHANGHAI', route='/guides/shanghai')
        if not api('/api/global-search/history')[1]['entries']:
            raise AssertionError('Selected Shanghai not remembered')
        session_id = open_home()
        action('click', '#_allSearchKeyword', expected='历史搜索：')
        for ident in sessions:
            logs = worker('logs', ident)
            if logs.get('console_errors') or logs.get('blocked_requests') or any(item.get('status', 0) >= 400 for item in logs.get('requests', [])):
                raise AssertionError('Browser resource/console failure')
        status = 'passed'
    except Exception as error:
        records.append({'status': 'failed', 'error': str(error)})
    finally:
        closes = [worker('close', ident) for ident in sessions]
        report = {'schema_version': 1, 'status': status, 'scope': 'Representative Shanghai search-history presentation/navigation plus deterministic local-only history mutations; source clear action was not submitted', 'steps': records, 'comparisons': comparisons, 'browser_close_results': closes, 'source_clear_behavior': 'not_verified_upstream; clear is a deterministic local fixture operation only'}
        (REPORTS / 'search-history-replay.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(status, records[-1].get('error', ''), flush=True)
    return 0 if status == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
