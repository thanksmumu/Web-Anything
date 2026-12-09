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
    session = worker('open', '--kind', 'candidate', '--url', URL + '/hotels?rooms=2&adults=3&children=2&childages=8%2C12', '--width', '1366', '--height', '768')['session_id']
    result = {'schema_version': 1, 'status': 'running', 'session_id': session}
    try:
        worker('click', session, '#hotel-guests')
        time.sleep(0.4)
        result['snapshot'] = worker('snapshot', session)
        assert '2间, 5位' in result['snapshot']['body_text'] and '儿童年龄' in result['snapshot']['body_text']
        assert result['snapshot']['viewport'] == {'width': 1366, 'height': 768}
        result['screenshot'] = worker('screenshot', session, '--name', 'hotel-guests-responsive')
        worker('press', session, 'body', 'Shift')
        time.sleep(0.3)
        audits = json.load(urllib.request.urlopen(URL + '/api/runtime-audit'))
        result['audit'] = next(item for item in reversed(audits) if item['route'].startswith('/hotels?rooms=2') and item['width'] == 1366)
        assert not result['audit']['overflow'] and not result['audit']['broken_images']
        worker('click', session, '#hotel-guests-done')
        assert '2间, 5位' in worker('snapshot', session)['body_text']
        result['logs'] = worker('logs', session)
        assert not result['logs']['console_errors'] and not result['logs']['blocked_requests']
        assert all(item.get('status', 0) < 400 for item in result['logs']['requests'])
        assert all(urllib.parse.urlsplit(item['url']).hostname in ('127.0.0.1', 'localhost') for item in result['logs']['requests'])
        result['status'] = 'passed'
    except Exception as error:
        result['status'] = 'failed'
        result['error'] = str(error)
        result['diagnostic'] = worker('ask', session, 'Identify the responsive hotel guest panel failure without inferring success.')
    finally:
        (REPORTS / 'hotel-guest-responsive-checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        worker('close', session)
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
