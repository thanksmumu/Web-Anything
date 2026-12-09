import hashlib
import json
from pathlib import Path

from beijing_airport_replay import worker

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORT = ROOT / 'sdk-output-auto-b1-1795465649'
URL = 'http://127.0.0.1:5023'
SOURCE = 'https://flights.ctrip.com'
STEPS = []
for code, identity, samples in [
    ('can', '广州白云国际机场', ['空港2路支线', '佛山汽车站线', 'T2网约车', '城际列车', '跨区取车接驳免费专线']),
    ('ctu', '成都双流国际机场', ['S15路', '暂无数据', '机场电瓶车（安检内）']),
]:
    landing = '/flights/airports/' + code
    source_landing = SOURCE + '/booking/airport-' + code
    def step(label, route, source_route, target, source_target, expected):
        STEPS.append({'id': 'step-' + str(len(STEPS) + 1), 'source_route': source_route, 'local_route': route, 'action': 'click', 'target': target, 'source_target': source_target, 'expected_state': expected, 'label': label, 'airport': code})
    step('directory airport', landing, source_landing, '.d_hot a[href="' + landing + '"]', '.d_hot a[href="airport-' + code + '"]', identity)
    step('机场简介', landing + '/jichangjianjie.html', source_landing + '/jichangjianjie.html', '.tab_box_title li:nth-child(2) a', '.tab_box_title li:nth-child(2) a', '白云国际机场简介' if code == 'can' else '双流国际机场简介')
    step('机场交通', landing + '/jichangjiaotong.html', source_landing + '/jichangjiaotong.html', '.tab_box_title li:nth-child(3) a', '.tab_box_title li:nth-child(3) a', '公交/地铁/出租')
    for position, sample in enumerate(samples, 1):
        selector = 'label[for="testTabRadio' + str(position) + '"]'
        step('transport-' + str(position), landing + '/jichangjiaotong.html', source_landing + '/jichangjiaotong.html', selector, selector, sample)
    step('机场首页', landing, source_landing, '.tab_box_title li:first-child a', '.tab_box_title li:first-child a', identity)
    step('directory return', '/flights/airports', SOURCE + '/booking/airport-guides.html', 'a[href="/flights/airports"]:has-text("机票查询")', 'a[href="/booking/airport-guides.html"]:has-text("机票查询")', '热门机场')


def run(kinds=('source', 'candidate')):
    contract = {'schema_version': 1, 'site_id': 'www-ctrip-com-sitewide-full', 'task_query_sha256': hashlib.sha256((REPORT / 'task-query.txt').read_bytes()).hexdigest(), 'task_query_basis': 'Exact current scoped continuation paragraph in task-query.txt; original candidate query preserved.', 'entry_source_route': SOURCE + '/booking/airport-guides.html', 'entry_local_route': '/flights/airports', 'steps': STEPS, 'terminal_expected_state': 'Directory restored after CAN and CTU introduction and all eight city-specific transport tabs; no phone directory, timetable, booking or account action.'}
    (REPORT / 'task-contract.json').write_text(json.dumps(contract, ensure_ascii=False, indent=2) + '\n')
    previous = json.loads((REPORT / 'airport-task-replay.json').read_text()) if kinds == ('candidate',) else {}
    records = [row for row in previous.get('steps', []) if row.get('kind') == 'source']
    screenshots = [row for row in previous.get('screenshots', []) if row.get('kind') == 'source']
    sessions = []
    status = 'failed'
    try:
        for kind in kinds:
            for width in [1920, 900, 1280]:
                entry = SOURCE + '/booking/airport-guides.html' if kind == 'source' else URL + '/flights/airports'
                session = worker('open', '--kind', kind, '--url', entry, '--width', str(width), '--height', '992')['session_id']
                sessions.append(session)
                for item in STEPS:
                    selector = item['source_target'] if kind == 'source' else item['target']
                    worker('click', session, selector)
                    state = worker('snapshot', session, '--max-actions', '95')
                    expected_url = item['source_route'] if kind == 'source' else URL + item['local_route']
                    assert state['url'] == expected_url, (state['url'], expected_url)
                    assert item['expected_state'] in state['body_text'], item['id'] + ' missing visible content'
                    if kind == 'candidate':
                        assert not state['console_errors'] and not state['blocked_requests'], state['console_errors']
                    records.append({'id': item['id'], 'kind': kind, 'width': width, 'action': 'click', 'target': selector, 'url': state['url'], 'expected_state': item['expected_state'], 'status': 'passed', 'visible_body_sha256': hashlib.sha256(state['body_text'].encode()).hexdigest(), 'scroll': state['scroll'], 'tab_bounds': [control for control in state['actions'] if control['label'] in ['机场首页', '机场简介', '机场交通']]})
                    if item['label'] in ['机场简介', 'transport-1']:
                        name = 'can-ctu-1124-' + item['airport'] + '-' + ('introduction' if item['label'] == '机场简介' else 'ground') + '-' + str(width)
                        shot = worker('screenshot', session, '--name', name)
                        screenshots.append({'kind': kind, 'route': item['local_route'], 'width': width, **shot})
                    print(kind, width, item['id'], 'passed', flush=True)
                if kind == 'candidate':
                    worker('back', session)
                    state = worker('snapshot', session, '--max-actions', '12')
                    assert state['url'] == URL + '/flights/airports/ctu'
                    worker('press', session, 'body', 'Alt+ArrowRight')
                    state = worker('snapshot', session, '--max-actions', '12')
                    assert state['url'] == URL + '/flights/airports'
                    records.append({'kind': kind, 'width': width, 'action': 'back-forward', 'status': 'passed'})
                    logs = worker('logs', session)
                    bad = [row for row in logs['requests'] if not row['url'].startswith(URL + '/') or row.get('status', 200) >= 400]
                    assert not bad and not logs['console_errors'] and not logs['blocked_requests'], bad
                    (REPORT / ('airport-browser-logs-' + str(width) + '.json')).write_text(json.dumps(logs, ensure_ascii=False, indent=2) + '\n')
                worker('close', session)
                sessions.remove(session)
        status = 'passed'
    except Exception as error:
        records.append({'status': 'failed', 'error': str(error)})
        print('FAILED', error, flush=True)
    finally:
        for session in sessions:
            worker('close', session)
        (REPORT / 'airport-task-replay.json').write_text(json.dumps({'schema_version': 1, 'status': status, 'scope': 'CAN/CTU source and candidate entry/section/native-tabs/back at 1920/900/1280; not whole-site acceptance.', 'steps': records, 'screenshots': screenshots}, ensure_ascii=False, indent=2) + '\n')
    return 0 if status == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
