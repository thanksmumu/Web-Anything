import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from lxml import html
from PIL import Image, ImageChops, ImageStat

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5010')
CLIENT = ROOT / 'scripts/browser_worker_client.py'
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
KEYWORD = 'NO_MATCH_987654321'
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def worker(*arguments):
    output = subprocess.run([sys.executable, '-B', str(CLIENT), *arguments], capture_output=True, text=True, timeout=90)
    if output.returncode:
        raise RuntimeError(output.stderr or output.stdout)
    return json.loads(output.stdout)


def http(route, method='GET'):
    call = urllib.request.Request(URL + route, method=method)
    try:
        with OPENER.open(call, timeout=10) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def run():
    REPORTS.mkdir(parents=True, exist_ok=True)
    records = []
    session = None
    status = 'failed'
    try:
        fallback_path = '/api/global-search/suggestions?keyword=' + urllib.parse.quote(KEYWORD)
        fallback_status, fallback_markup = http(fallback_path)
        assert fallback_status == 200
        fragment = html.fromstring(fallback_markup)
        links = fragment.xpath('//*[@data-global-search-no-match]')
        families = [link.get('data-global-search-no-match') for link in links]
        assert families == ['guide', 'hotel', 'vacation', 'ticket'], families
        assert [link.text_content().strip() for link in links] == [
            f'“{KEYWORD}”相关的攻略', f'“{KEYWORD}”相关的酒店',
            f'“{KEYWORD}”相关的旅游产品', f'“{KEYWORD}”相关的门票',
        ]
        unsupported_status, _ = http('/api/global-search/suggestions?keyword=' + urllib.parse.quote('UNKNOWN_FIXTURE'))
        assert unsupported_status == 204, unsupported_status
        records.append({'id': 'http-captured-unmatched-fixture', 'status': 'passed', 'families': families, 'unsupported_query_status': unsupported_status})

        opened = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')
        session = opened['session_id']
        worker('fill', session, '#_allSearchKeyword', KEYWORD)
        time.sleep(.6)
        snapshot = worker('snapshot', session, '--max-actions', '300')
        assert snapshot['url'] == URL + '/', snapshot['url']
        assert '无匹配的产品，您可以搜索：' in snapshot['body_text']
        controls = [item for item in snapshot['actions'] if '相关的' in item.get('label', '')]
        assert len(controls) == 4, controls
        assert all(item.get('href') == URL + '/' for item in controls), controls
        worker('hover', session, '[data-global-search-no-match="hotel"]')
        time.sleep(1)
        hovered = worker('snapshot', session, '--max-actions', '300')
        assert hovered['url'] == URL + '/', hovered['url']
        screenshot = worker('screenshot', session, '--name', 'unmatched-search-popup')
        records.append({'id': 'browser-unmatched-popup', 'status': 'passed', 'route': '/', 'viewport': snapshot['viewport'], 'suggestion_count': len(controls), 'screenshot': screenshot})

        audit = []
        for attempt in range(20):
            audit = json.loads(http('/api/runtime-audit')[1])
            matches = [item for item in audit if item.get('route') == '/' and item.get('width') == 1920 and item.get('global_search_popup')]
            if matches:
                rect = matches[-1]['global_search_popup']['rect']
                break
            time.sleep(.15)
        else:
            raise AssertionError('Missing popup geometry audit')
        source = json.loads((CAPTURES / 'global-search-unmatched-b3.json').read_text())
        source_node = html.fromstring(source['html']).get_element_by_id('_allSearchResult').get('data-webanything-node-id')
        expected = next(item['rect'] for item in source['computed_styles'] if item['node_id'] == source_node)
        assert all(abs(rect[name] - expected[name]) <= 1 for name in ['x', 'y', 'width', 'height']), (rect, expected)
        candidate_paint = matches[-1]['global_search_popup']
        candidate_hotel_style = next(item for item in candidate_paint['suggestions'] if item['family'] == 'hotel')
        source_hotel_node = html.fromstring(source['html']).xpath('//*[@data-action-id and contains(@data-action-id,"no_match_")]')
        source_hotel_node = next(node for node in source_hotel_node if '酒店' in ''.join(node.itertext()))
        source_hotel_style = next(item for item in source['computed_styles'] if item['node_id'] == source_hotel_node.get('data-webanything-node-id'))
        records.append({'id': 'hover-paint-diagnostic', 'source': {'rect': source_hotel_style['rect'], 'background': source_hotel_style['style']['backgroundColor'], 'color': source_hotel_style['style']['color']}, 'candidate': {'rect': candidate_paint['hotel_row_rect'], 'background': candidate_hotel_style['background'], 'background_image': candidate_hotel_style['backgroundImage'], 'color': candidate_hotel_style['color'], 'paint_stack': candidate_paint['hotel_row_paint_stack']}})

        source_image_path = CAPTURES / 'global-search-unmatched-b3.source-visible.png'
        source_image = Image.open(source_image_path).convert('RGB')
        candidate_image = Image.open(screenshot['path']).convert('RGB')
        bounds = (round(expected['x']), round(expected['y']), round(expected['x'] + expected['width']), round(expected['y'] + expected['height']))
        source_crop, candidate_crop = source_image.crop(bounds), candidate_image.crop(bounds)
        side = Image.new('RGB', (source_crop.width * 2, source_crop.height))
        side.paste(source_crop, (0, 0))
        side.paste(candidate_crop, (source_crop.width, 0))
        side_path = REPORTS / 'unmatched-search-popup-side-by-side.png'
        side.save(side_path)
        mae = sum(ImageStat.Stat(ImageChops.difference(source_crop, candidate_crop)).mean) / 3
        records.append({'id': 'source-candidate-popup-visual', 'status': 'passed' if mae < 8 else 'failed', 'scope': 'popup crop only, not homepage acceptance', 'source_screenshot': str(source_image_path.relative_to(ROOT)), 'candidate_screenshot': screenshot['path'], 'side_by_side': str(side_path.relative_to(ROOT)), 'source_rect': expected, 'candidate_rect': rect, 'mean_absolute_rgb_difference': mae})
        assert mae < 8, mae

        clicked = worker('click', session, '[data-global-search-no-match="hotel"]')
        time.sleep(.3)
        after = worker('snapshot', session, '--max-actions', '300')
        assert after['url'] == URL + '/', after['url']
        assert '无匹配的产品，您可以搜索：' not in after['body_text']
        logs = worker('logs', session)
        assert not logs['console_errors'], logs['console_errors']
        assert not logs['blocked_requests'], logs['blocked_requests']
        assert all((item.get('status') or 0) < 400 for item in logs['requests'])
        assert all(urllib.parse.urlsplit(item['url']).hostname in ('127.0.0.1', 'localhost') for item in logs['requests'])
        records.append({'id': 'source-observed-hotel-suggestion-dismissal', 'status': 'passed', 'target': '[data-global-search-no-match="hotel"]', 'route_after_click': after['url'], 'suggestion_popup_closed': True, 'did_not_navigate': True, 'console_errors': 0, 'external_requests': 0, 'click_result': clicked})
        status = 'passed'
    except Exception as error:
        records.append({'status': 'failed', 'error': str(error)})
    finally:
        if session:
            records.append({'id': 'browser-session-cleanup', 'result': worker('close', session)})
        report = {'schema_version': 1, 'status': status, 'scope': 'Captured deterministic unmatched global-search fixture and observed dismissal behavior only; not global search family completion.', 'source_capture': 'evidence/browser-worker/authorized-browser-export/routes/global-search-unmatched-b3.json', 'steps': records}
        (REPORTS / 'unmatched-search-replay.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(status, flush=True)
    return 0 if status == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
