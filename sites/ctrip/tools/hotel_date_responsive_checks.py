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
    session = worker('open', '--kind', 'candidate', '--url', URL + '/hotels?checkin=2026-11-12&checkout=2026-11-13', '--width', '1366', '--height', '768')['session_id']
    result = {'schema_version': 1, 'status': 'running', 'session_id': session, 'states': []}
    try:
        worker('click', session, '#hotel-checkin')
        worker('click', session, '#hotel-date-2026-11-12')
        for name, target, expected in [('hover', '#hotel-date-2026-11-15', '(3 晚)'), ('error', '#hotel-date-2026-12-31', '房间只可预定最多31晚')]:
            if name == 'error':
                worker('click', session, '#hotel-date-2026-11-15')
                worker('click', session, '#hotel-checkout')
                worker('click', session, '#hotel-date-2026-11-12')
            worker('hover', session, target)
            time.sleep(0.35)
            snapshot = worker('snapshot', session, '--max-actions', '180')
            assert expected in snapshot['body_text'], (name, expected)
            assert not snapshot['console_errors']
            assert snapshot['viewport'] == {'width': 1366, 'height': 768}
            screenshot = worker('screenshot', session, '--name', 'hotel-dates-responsive-' + name)
            worker('press', session, 'body', 'Shift')
            time.sleep(0.3)
            audits = json.load(urllib.request.urlopen(URL + '/api/runtime-audit'))
            audit = next(item for item in reversed(audits) if item['route'].startswith('/hotels?checkin=2026-11-12') and item['width'] == 1366)
            assert not audit['overflow'] and not audit['broken_images'], audit
            result['states'].append({'name': 'responsive-' + name, 'source_capture': 'sitewide-hotel-dateflow-responsive-' + name + '-matched-b1', 'snapshot': snapshot, 'audit': audit, 'screenshot': screenshot})
        worker('click', session, '#_allSearchKeyword')
        result['logs'] = worker('logs', session)
        assert not result['logs']['console_errors'] and not result['logs']['blocked_requests']
        assert all(item.get('status', 0) < 400 for item in result['logs']['requests'])
        assert all(urllib.parse.urlsplit(item['url']).hostname in ('127.0.0.1', 'localhost') for item in result['logs']['requests'])
        result['status'] = 'passed'
    except Exception as error:
        result['status'] = 'failed'
        result['error'] = str(error)
        result['diagnostic'] = worker('ask', session, 'Identify the exact responsive calendar geometry, date range or validation failure without inferring success.')
    finally:
        (REPORTS / 'hotel-date-responsive-checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        worker('close', session)
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
