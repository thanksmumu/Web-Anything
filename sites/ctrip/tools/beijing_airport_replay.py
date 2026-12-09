import hashlib
import json
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORT = ROOT / 'sdk-output-auto-b1-1795461567'
EVIDENCE = ROOT / 'evidence/airport-beijing-1123'
CLIENT = ROOT / 'scripts/browser_worker_client.py'
URL = 'http://127.0.0.1:5023'
SOURCE = 'https://flights.ctrip.com'
STEPS = []
for code, identity, sample in [('pek', '北京首都国际机场', '空港1路'), ('pkx', '北京大兴国际机场', '兴航城1路')]:
    landing = '/flights/airports/' + code
    source_landing = '/booking/airport-' + code
    for label, route, source_route, expected, selector, source_selector in [
        ('directory airport', landing, source_landing, identity, '.d_hot a[href="' + landing + '"]', '.d_hot a[href="airport-' + code + '"]'),
        ('机场简介', landing + '/jichangjianjie.html', source_landing + '/jichangjianjie.html', identity, '.tab_box_title a[href="' + landing + '/jichangjianjie.html"]', '.tab_box_title li:nth-child(2) a'),
        ('机场交通', landing + '/jichangjiaotong.html', source_landing + '/jichangjiaotong.html', '公交/地铁/出租', '.tab_box_title a[href="' + landing + '/jichangjiaotong.html"]', '.tab_box_title li:nth-child(3) a'),
        ('机场首页', landing, source_landing, identity, '.tab_box_title a[href="' + landing + '"]', '.tab_box_title li:first-child a'),
        ('更多机场>>', '/flights/airports', '/booking/airport-guides.html', '热门机场', '.p_crumb a[href="/flights/airports"]', '.p_crumb a[href="/booking/airport-guides.html"]'),
    ]:
        STEPS.append({'id': 'step-' + str(len(STEPS) + 1), 'source_route': SOURCE + source_route, 'local_route': route, 'action': 'click', 'target': selector, 'source_target': source_selector, 'expected_state': expected, 'label': label})


expanded = []
for step in STEPS:
    expanded.append(step)
    if step['label'] == '机场交通':
        code = step['local_route'].split('/')[3]
        tabs = [('公交/地铁/出租', '空港1路' if code == 'pek' else '兴航城1路'), ('机场大巴/长途汽车', '廊坊城市航站楼线')]
        tabs += [('摆渡车', '免费摆渡车（T3至T2）')] if code == 'pek' else [('城际', '京雄城际'), ('网约车', '[网约车]')]
        for position, (label, expected) in enumerate(tabs, 1):
            selector = 'label[for="testTabRadio' + str(position) + '"]'
            expanded.append({**step, 'target': selector, 'source_target': selector, 'expected_state': expected, 'label': label})
STEPS = [{**step, 'id': 'step-' + str(index)} for index, step in enumerate(expanded, 1)]


def worker(action, *arguments):
    result = subprocess.run([sys.executable, '-B', str(CLIENT), action, *arguments], capture_output=True, text=True, timeout=90)
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    return json.loads(result.stdout)


def run():
    contract = {'schema_version': 1, 'site_id': 'www-ctrip-com-sitewide-full', 'task_query_sha256': hashlib.sha256((REPORT / 'task-query.txt').read_bytes()).hexdigest(), 'task_query_basis': 'Exact current scoped-continuation paragraph in report/task-query.txt; original candidate task query preserved.', 'entry_source_route': SOURCE + '/booking/airport-guides.html', 'entry_local_route': '/flights/airports', 'steps': STEPS, 'terminal_expected_state': 'Airport directory restored after both distinct Beijing airport introductions and ground-transport sections; no authentication, timetable, or transaction.'}
    (REPORT / 'task-contract.json').write_text(json.dumps(contract, ensure_ascii=False, indent=2) + '\n')
    records = []
    screenshots = []
    sessions = []
    status = 'failed'
    try:
        for kind, width in [('source', 1920), ('source', 900), ('candidate', 1920), ('candidate', 900), ('candidate', 1280)]:
            origin = SOURCE if kind == 'source' else URL
            entry = '/booking/airport-guides.html' if kind == 'source' else '/flights/airports'
            session = worker('open', '--kind', kind, '--url', origin + entry, '--width', str(width), '--height', '992')['session_id']
            sessions.append(session)
            for step in STEPS:
                selector = step['source_target'] if kind == 'source' else step['target']
                if step['label'] == '更多机场>>':
                    state = worker('snapshot', session, '--max-actions', '180')
                    target_route = SOURCE + '/booking/airport-guides.html' if kind == 'source' else URL + '/flights/airports'
                    actions = [action for action in state['actions'] if action['label'] == '机票查询' and action.get('href') == target_route]
                    assert len(actions) == 1, actions
                    selector = actions[0]['selector'] if kind == 'source' else 'a[href="/flights/airports"]:has-text("机票查询")'
                    if kind == 'candidate':
                        step['target'] = selector
                worker('click', session, selector)
                state = worker('snapshot', session, '--max-actions', '180')
                route = step['source_route'] if kind == 'source' else URL + step['local_route']
                assert state['url'] == route, (state['url'], route)
                assert step['expected_state'] in state['body_text'], step['id']
                if kind == 'candidate':
                    assert not state['console_errors'] and not state['blocked_requests'], state
                records.append({'id': step['id'], 'kind': kind, 'width': width, 'action': 'click', 'target': selector, 'url': state['url'], 'expected_state': step['expected_state'], 'status': 'passed'})
                if kind == 'candidate' and width in [1920, 900] and step['label'] in ['机场简介', '公交/地铁/出租']:
                    name = 'beijing-' + step['local_route'].split('/')[3] + '-' + ('introduction' if step['label'] == '机场简介' else 'transport') + '-' + str(width)
                    screenshots.append({'route': step['local_route'], 'width': width, **worker('screenshot', session, '--name', name)})
                if kind == 'source' and step['label'] == '公交/地铁/出租':
                    code = step['local_route'].split('/')[3]
                    name = 'airport-guide-' + code + '-1123-transport-selected-' + str(width)
                    capture = worker('capture', session, '--route-id', name, '--max-actions', '45', '--max-assets', '0')
                    (EVIDENCE / (name + '.json')).write_text(json.dumps(capture, ensure_ascii=False, indent=2))
                print(kind, width, step['id'], 'passed', flush=True)
            if kind == 'candidate':
                worker('back', session)
                state = worker('snapshot', session, '--max-actions', '20')
                assert state['url'] == URL + '/flights/airports/pkx'
                worker('press', session, 'body', 'Alt+ArrowRight')
                state = worker('snapshot', session, '--max-actions', '20')
                assert state['url'] == URL + '/flights/airports'
                records.append({'kind': kind, 'width': width, 'action': 'back-forward', 'status': 'passed'})
                logs = worker('logs', session)
                bad = [request for request in logs['requests'] if not request['url'].startswith(URL + '/') or request.get('status', 200) >= 400]
                assert not bad and not logs['console_errors'] and not logs['blocked_requests'], bad
                (REPORT / ('beijing-browser-logs-' + str(width) + '.json')).write_text(json.dumps(logs, ensure_ascii=False, indent=2))
            worker('close', session)
            sessions.remove(session)
        status = 'passed'
    except Exception as error:
        records.append({'status': 'failed', 'error': str(error)})
    finally:
        for session in sessions:
            worker('close', session)
        contract['steps'] = STEPS
        (REPORT / 'task-contract.json').write_text(json.dumps(contract, ensure_ascii=False, indent=2) + '\n')
        (REPORT / 'beijing-task-replay.json').write_text(json.dumps({'schema_version': 1, 'status': status, 'scope': 'Two airport landing -> introduction -> ground transport -> landing -> directory paths at 1920/900/1280; public source replay at 1920/900; all seven airport-specific transportation radio sections exercised', 'steps': records, 'screenshots': screenshots}, ensure_ascii=False, indent=2) + '\n')
    return 0 if status == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
