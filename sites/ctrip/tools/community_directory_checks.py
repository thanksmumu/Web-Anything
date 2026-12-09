import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

from browser_replay import worker

BASE = Path(__file__).resolve().parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ['WEBHARBOR_BASE_URL']
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
RECORDS = []


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def audit(session, width):
    time.sleep(0.5)
    for attempt in range(20):
        current = worker('snapshot', session, '--max-actions', '5')
        require(urllib.parse.urlsplit(current['url']).path == '/guides/community', 'Visible directory route')
        require(not current['console_errors'], 'Directory console is clean')
        rows = json.load(OPENER.open(URL + '/api/runtime-audit'))
        if rows and rows[-1]['width'] == width and rows[-1]['route'] == '/guides/community':
            require(rows[-1]['broken_images'] == 0, 'No broken visible directory images')
            return rows[-1]
        time.sleep(0.1)
    raise AssertionError('Fresh directory audit route and viewport not received')


def check_page(session, width, expected):
    details = audit(session, width)
    carousel = details['community_carousel']
    require(abs(carousel['scroll_left'] - expected * carousel['page_width']) <= 1, 'Carousel page offset')
    require(carousel['previous_disabled'] == str(expected == 0).lower(), 'Previous boundary')
    require(carousel['next_disabled'] == str(expected == 1).lower(), 'Next boundary')
    require(len(carousel['pages']) == 2, 'Two source-observed card groups')
    require(len(carousel['pages'][expected]['titles']) == (3 if expected == 0 else 2), 'Source card count')
    return details


def run_viewport(width):
    session = worker('open', '--kind', 'candidate', '--url', URL + '/attractions/shanghai/oriental-pearl', '--width', str(width), '--height', '992')['session_id']
    row = {'viewport': [width, 992], 'actions': [], 'status': 'failed'}
    try:
        worker('click', session, 'a[href="/guides/community"]')
        row['actions'].append({'action': 'click', 'target': 'a[href="/guides/community"]', 'audit': check_page(session, width, 0)})
        worker('click', session, '.city-exhibition-bottom-arrow.right')
        row['actions'].append({'action': 'click', 'target': '.city-exhibition-bottom-arrow.right', 'audit': check_page(session, width, 1)})
        worker('scroll', session, '--pixels', '-10000')
        row['next_screenshot'] = worker('screenshot', session, '--name', 'community-carousel-repaired-' + str(width))
        row['next_snapshot'] = {key: value for key, value in worker('snapshot', session, '--max-actions', '45').items() if key in ('url', 'title', 'scroll', 'viewport', 'console_errors')}
        worker('press', session, '#community-stories-next', 'Enter')
        row['actions'].append({'action': 'press', 'target': '#community-stories-next', 'value': 'Enter', 'audit': check_page(session, width, 1)})
        worker('click', session, '.city-exhibition-bottom-arrow.left')
        row['actions'].append({'action': 'click', 'target': '.city-exhibition-bottom-arrow.left', 'audit': check_page(session, width, 0)})
        worker('press', session, '#community-stories-next', 'Enter')
        row['actions'].append({'action': 'press', 'target': '#community-stories-next', 'value': 'Enter', 'audit': check_page(session, width, 1)})
        worker('back', session)
        returned = worker('snapshot', session, '--max-actions', '35')
        require(urllib.parse.urlsplit(returned['url']).path == '/attractions/shanghai/oriental-pearl', 'Native Back returns to original POI')
        row['actions'].append({'action': 'back', 'target': 'browser', 'url': returned['url']})
        logs = worker('logs', session)
        external = [item['url'] for item in logs['requests'] if urllib.parse.urlsplit(item['url']).hostname not in ('127.0.0.1', 'localhost')]
        broken = [item for item in logs['requests'] if item.get('status', 0) >= 400]
        row['runtime'] = {'requests': len(logs['requests']), 'external_requests': external, 'broken_resources': broken, 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests']}
        require(not external and not broken and not logs['console_errors'] and not logs['blocked_requests'], 'Clean bounded route resources, network and console')
        row['overflow'] = {'status': 'failed' if any(item.get('audit', {}).get('overflow') for item in row['actions']) else 'passed', 'measured_scroll_widths': sorted({item['audit']['scroll_width'] for item in row['actions'] if 'audit' in item})}
        row['status'] = 'passed'
    except Exception as error:
        row['error'] = str(error)
    finally:
        worker('close', session)
        RECORDS.append(row)
        (REPORTS / 'community-directory-checks.json').write_text(json.dumps({'schema_version': 1, 'scope': 'directory carousel and original POI return only', 'viewports': RECORDS}, ensure_ascii=False, indent=2) + '\n')
        print(width, row['status'], row.get('error', ''), flush=True)


def run():
    REPORTS.mkdir(parents=True, exist_ok=True)
    for width in (900, 1280, 1920):
        run_viewport(width)
    return 0 if all(row['status'] == 'passed' for row in RECORDS) else 1


if __name__ == '__main__':
    raise SystemExit(run())
