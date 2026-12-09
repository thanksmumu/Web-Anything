import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

from browser_replay import worker
from hotel_repair_checks import steps as entry_steps


REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ['WEBHARBOR_BASE_URL']
SOURCE = 'https://hotels.ctrip.com/hotels/126754829.html'
steps = [
    ('click', '#hotel-room-options', '房间详情', None, None),
    ('click', '#hotel-room-details', '该房型不可携带儿童入住', None, 'room-dialog'),
    ('click', '#hotel-room-select', '房间详情', None, None),
    ('click', '#hotel-section-rooms', '房间详情', None, None),
    ('click', '#hotel-section-policy', '仅限18-60岁的客人办理入住', None, 'policy'),
    ('click', '#hotel-drawer-facilities', '更多设施', None, 'facilities'),
    ('click', '#hotel-drawer-location', '交通', None, 'location'),
    ('click', '#hotel-drawer-reviews', '真实住客评价', None, 'reviews'),
    ('press', '#hotel-info-drawer', '房间详情', 'Escape', None),
    ('click', '#hotel-section-policy', '仅限18-60岁的客人办理入住', None, None),
    ('click', '#hotel-drawer-close', '房间详情', None, None),
    ('click', '#hotel-expand-rooms', '收起', None, 'expanded-rooms'),
]
for identifier in ['518117764', '518115874', '518115897', '518117804']:
    steps.extend([
        ('click', '#hotel-room-details-' + identifier, '选择房间', None, 'room-' + identifier),
        ('click', '#hotel-room-select', '房间详情', None, None),
    ])
steps.extend([
    ('click', '#hotel-expand-rooms', '查看其他房型', None, None),
    ('click', '#hotel-back-top', '查看更多选项', None, None),
    ('click', '#hotel-room-options', '房间详情', None, None),
    ('click', '#hotel-section-select-room', '房间详情', None, None),
    ('click', '#hotel-section-overview', '查看更多选项', None, 'overview-return'),
])


def run():
    session_id = worker('open', '--kind', 'candidate', '--url', URL + '/')['session_id']
    result = {'schema_version': 1, 'status': 'running', 'session_id': session_id, 'steps': [], 'screenshots': {}}
    try:
        workflow = [(action, target, expected, value, None) for action, target, expected, value, source in entry_steps[:6]] + steps
        for index, (action, target, expected, value, screenshot) in enumerate(workflow, 1):
            before = worker('snapshot', session_id)
            route = before['url'].removeprefix(URL)
            source = 'https://www.ctrip.com/' if route in ('/', '/hotels') else 'https://hotels.ctrip.com/hotels/list' if route.startswith('/hotels/results') else SOURCE
            arguments = [session_id, target] + ([value] if value else [])
            worker(action, *arguments)
            time.sleep(0.3)
            snapshot = worker('snapshot', session_id, '--max-actions', '200')
            assert expected in snapshot['body_text'], (target, expected)
            assert not snapshot['console_errors'], snapshot['console_errors']
            assert snapshot['viewport'] == {'width': 1920, 'height': 992}
            if target == '#hotel-section-rooms':
                tab = next(item for item in snapshot['actions'] if item['label'] == '房间' and item['tag'] == 'h2')
                assert tab['rect']['y'] == 4 and snapshot['scroll']['y'] > 1000
            if target in ('#hotel-drawer-close', '#hotel-info-drawer'):
                assert not any(item['label'] == '关闭' for item in snapshot['actions'])
            record = {'id': 'hotel-detail-' + str(index).zfill(3), 'source_route': source, 'local_route': route, 'action': action, 'target': target, 'expected_state': expected}
            if value:
                record['value'] = value
            result['steps'].append({'step': record, 'snapshot': snapshot, 'status': 'passed'})
            if screenshot:
                result['screenshots'][screenshot] = worker('screenshot', session_id, '--name', 'hotel-detail-' + screenshot)
            print(record['id'], target, flush=True)
        assert snapshot['scroll']['y'] == 0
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
        result['diagnostic'] = worker('ask', session_id, 'Identify the visible failed drawer or room control, resource error, or layout clipping. Do not infer success.')
        print('FAIL', str(error), flush=True)
    finally:
        (REPORTS / 'hotel-detail-checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        worker('close', session_id)
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
