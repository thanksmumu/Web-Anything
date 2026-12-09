import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

from browser_replay import worker


REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ['WEBHARBOR_BASE_URL']


def run():
    session_id = worker('open', '--kind', 'candidate', '--url', URL + '/hotels/126754829', '--width', '1366', '--height', '768')['session_id']
    result = {'schema_version': 1, 'status': 'running', 'session_id': session_id, 'states': []}
    try:
        for state in ['overview', 'policy', 'reviews']:
            if state == 'policy':
                worker('click', session_id, '#hotel-room-options')
                worker('click', session_id, '#hotel-section-rooms')
                worker('click', session_id, '#hotel-section-policy')
            if state == 'reviews':
                worker('click', session_id, '#hotel-drawer-reviews')
            time.sleep(0.3)
            snapshot = worker('snapshot', session_id, '--max-actions', '180')
            assert not snapshot['console_errors']
            assert snapshot['viewport'] == {'width': 1366, 'height': 768}
            if state == 'policy':
                assert '仅限18-60岁的客人办理入住' in snapshot['body_text']
            if state == 'reviews':
                assert '真实住客评价' in snapshot['body_text']
            screenshot = worker('screenshot', session_id, '--name', 'hotel-responsive-' + state)
            worker('press', session_id, 'body', 'Shift')
            time.sleep(0.2)
            audits = json.load(urllib.request.urlopen(URL + '/api/runtime-audit'))
            audit = next(item for item in reversed(audits) if item['route'] == '/hotels/126754829' and item['width'] == 1366)
            assert not audit['overflow'] and not audit['broken_images']
            result['states'].append({'name': state, 'snapshot': snapshot, 'screenshot': screenshot, 'audit': audit, 'status': 'passed'})
            if state == 'reviews':
                worker('click', session_id, '#hotel-review-sort')
                worker('click', session_id, '#hotel-review-sort-3')
                worker('click', session_id, '#hotel-review-tag-15')
                worker('click', session_id, '#hotel-review-tag-0')
        worker('press', session_id, '#hotel-info-drawer', 'Escape')
        result['logs'] = worker('logs', session_id)
        assert not result['logs']['console_errors'] and not result['logs']['blocked_requests']
        assert all(item.get('status', 0) < 400 for item in result['logs']['requests'])
        assert all(urllib.parse.urlsplit(item['url']).hostname in ('127.0.0.1', 'localhost') for item in result['logs']['requests'])
        result['status'] = 'passed'
    except Exception as error:
        result['status'] = 'failed'
        result['error'] = str(error)
        result['diagnostic'] = worker('ask', session_id, 'Identify the public responsive drawer or detail clipping/resource/control failure without inferring success.')
    finally:
        (REPORTS / 'hotel-responsive-checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        worker('close', session_id)
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
