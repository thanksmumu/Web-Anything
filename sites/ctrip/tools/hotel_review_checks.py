import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

from lxml import html

from browser_replay import worker
from hotel_repair_checks import steps as entry_steps


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ['WEBHARBOR_BASE_URL']
SOURCE = 'https://hotels.ctrip.com/hotels/126754829.html'


def run():
    session_id = worker('open', '--kind', 'candidate', '--url', URL + '/')['session_id']
    result = {'schema_version': 1, 'status': 'running', 'session_id': session_id, 'steps': [], 'states': []}

    def perform(action, target, expected, value=None):
        before = worker('snapshot', session_id)
        route = before['url'].removeprefix(URL)
        source = 'https://www.ctrip.com/' if route in ('/', '/hotels') else 'https://hotels.ctrip.com/hotels/list' if route.startswith('/hotels/results') else SOURCE
        worker(action, session_id, target, *([value] if value is not None else []))
        time.sleep(0.2)
        snapshot = worker('snapshot', session_id, '--max-actions', '250')
        assert expected in snapshot['body_text'], (target, expected)
        assert not snapshot['console_errors'], snapshot['console_errors']
        step = {'id': 'hotel-review-' + str(len(result['steps']) + 1).zfill(3), 'source_route': source, 'local_route': route, 'action': action, 'target': target, 'expected_state': expected}
        if value is not None:
            step['value'] = value
        result['steps'].append({'step': step, 'status': 'passed', 'snapshot': snapshot})
        return snapshot

    try:
        for action, target, expected, value, source in entry_steps[:6]:
            perform(action, target, expected, value)
        perform('click', '#hotel-overview-reviews', '真实住客评价')
        captures = json.loads((ROOT / 'evidence/hotel-b2-review-state-captures.json').read_text())
        assert len(captures['records']) == 64
        for state in captures['records']:
            sort_index, tag_index = state['sort'], state['tag']
            perform('click', '#hotel-review-sort', '低分优先')
            perform('click', '#hotel-review-sort-' + str(sort_index), state['sort_label'])
            if tag_index:
                perform('click', '#hotel-review-tag-' + str(tag_index), state['tag_label'])
            fragment = urllib.request.urlopen(URL + f'/api/hotels/fragments/126754829-reviews-s{sort_index}-t{tag_index}').read()
            document = html.fromstring(fragment.decode('utf-8'))
            names = document.xpath('.//div[contains(@class,"yCIHzFRsP6Tzk7Kia6Qo")]/text()')
            snapshot = worker('snapshot', session_id, '--max-actions', '250')
            assert names and names[0] in snapshot['body_text'], (sort_index, tag_index, names[:1])
            assert snapshot['viewport'] == {'width': 1920, 'height': 992}
            time.sleep(0.6)
            screenshot = worker('screenshot', session_id, '--name', f'hotel-review-s{sort_index}-t{tag_index}')
            result['states'].append({'sort': sort_index, 'tag': tag_index, 'sort_label': state['sort_label'], 'tag_label': state['tag_label'], 'first_public_reviewer': names[0], 'source_capture': state['capture'], 'screenshot': screenshot, 'status': 'passed'})
            print('review', sort_index, tag_index, flush=True)
        perform('click', '#hotel-review-tag-0', '最相关')
        perform('press', '#hotel-review-sort', '低分优先', 'Enter')
        perform('press', '#hotel-review-sort-1', '最近入住', 'Enter')
        perform('click', '#hotel-review-tag-0', '最相关')
        perform('press', '#hotel-info-drawer', '查看更多选项', 'Escape')
        perform('click', '#hotel-overview-reviews', '真实住客评价')
        perform('click', '#hotel-drawer-close', '查看更多选项')
        worker('press', session_id, 'body', 'Shift')
        time.sleep(0.2)
        audits = json.load(urllib.request.urlopen(URL + '/api/runtime-audit'))
        current = [audit for audit in audits if audit['route'] == '/hotels/126754829']
        assert current and all(not audit['overflow'] and not audit['broken_images'] for audit in current)
        result['runtime_audits'] = current
        result['logs'] = worker('logs', session_id)
        assert not result['logs']['console_errors'] and not result['logs']['blocked_requests']
        assert all(item.get('status', 0) < 400 for item in result['logs']['requests'])
        assert all(urllib.parse.urlsplit(item['url']).hostname in ('127.0.0.1', 'localhost') for item in result['logs']['requests'])
        result['status'] = 'passed'
    except Exception as error:
        result['status'] = 'failed'
        result['error'] = str(error)
        result['diagnostic'] = worker('ask', session_id, 'Identify the visible review control or state that failed, including any broken image, error, or clipping. Do not infer success.')
        print('FAIL', str(error), flush=True)
    finally:
        (REPORTS / 'hotel-review-checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        worker('close', session_id)
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
