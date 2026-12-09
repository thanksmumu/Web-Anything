import json
import subprocess
import sys
from pathlib import Path

from lxml import html

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORT = ROOT / 'sdk-output-auto-b1-1795454520'
URL = 'http://127.0.0.1:5023'
CLIENT = ROOT / 'scripts/browser_worker_client.py'
PAGES = json.loads((BASE / 'airport-guide-provenance.json').read_text())['pages']


def worker(action, *arguments):
    result = subprocess.run([sys.executable, '-B', str(CLIENT), action, *arguments], capture_output=True, text=True, timeout=90)
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    return json.loads(result.stdout)


def run():
    records = []
    screenshots = []
    sessions = []
    status = 'failed'
    try:
        for width in [1920, 900]:
            session = worker('open', '--kind', 'candidate', '--url', URL + '/flights', '--width', str(width), '--height', '992')['session_id']
            sessions.append(session)

            def step(action, target, route, expected, source_route=None):
                worker(action, session, *([target] if target else []))
                snapshot = worker('snapshot', session, '--max-actions', '200')
                assert snapshot['url'] == URL + route, snapshot['url']
                assert expected in snapshot['body_text'], expected
                assert not snapshot['console_errors'], snapshot['console_errors']
                assert not snapshot['blocked_requests'], snapshot['blocked_requests']
                records.append({'width': width, 'action': action, 'target': target, 'local_route': route, 'source_route': source_route, 'expected_state': expected, 'status': 'passed'})
                return snapshot

            step('click', '#nav-airport-guides', '/flights/airports', '热门机场', PAGES[0]['source_route'])
            screenshots.append(worker('screenshot', session, '--name', 'airport-list-replay-' + str(width)))
            step('click', '.all_airport .tab_box_hd li:nth-child(2) a', '/flights/airports', '国际/中国港澳台地区机场')
            snapshot = worker('snapshot', session, '--max-actions', '200')
            assert '阿尔山\n伊尔施机场' not in snapshot['body_text'], 'Domestic directory remains visible'
            step('click', '.all_airport .tab_box_hd li:first-child a', '/flights/airports', '伊尔施机场')
            for page in PAGES[1:21]:
                route = page['local_route']
                document = html.fromstring((BASE / 'templates' / page['template']).read_text())
                heading = ' '.join(document.xpath('//h1')[0].text_content().split())
                snapshot = step('click', '.d_hot a[href="' + route + '"]', route, heading, page['source_route'])
                introduction = document.xpath('//*[contains(concat(" ",@class," ")," seo_intro ")]')
                if introduction:
                    expected = ''.join(introduction[0].text_content().split())
                    assert expected in ''.join(snapshot['body_text'].split()), route + ' missing substantive introduction'
                if route.endswith('/sha'):
                    screenshots.append(worker('screenshot', session, '--name', 'airport-sha-replay-' + str(width)))
                step('back', None, '/flights/airports', '热门机场')
            for code in ['sha', 'pvg']:
                step('click', '.d_hot a[href="/flights/airports/' + code + '"]', '/flights/airports/' + code, '机场简介')
                for suffix, label in [('jichangjianjie', '机场简介'), ('jichangjiaotong', '机场交通'), ('jichangdianhua', '机场电话')]:
                    route = '/flights/airports/' + code + '/' + suffix + '.html'
                    page = next(page for page in PAGES if page['local_route'] == route)
                    step('click', 'a:text-is("' + label + '")', route, label, page['source_route'])
                step('click', 'a:text-is("更多机场>>")', '/flights/airports', '热门机场')
            step('click', '.d_hot a[href="/flights/airports/sha"]', '/flights/airports/sha', '上海虹桥国际机场')
            step('click', 'a:text-is("上海浦东机场")', '/flights/airports/pvg', '上海浦东国际机场')
            step('click', 'a:text-is("更多机场>>")', '/flights/airports', '热门机场')
            worker('press', session, 'body', 'Alt+ArrowLeft')
            assert worker('snapshot', session)['url'].endswith('/flights/airports/pvg')
            worker('press', session, 'body', 'Alt+ArrowRight')
            assert worker('snapshot', session)['url'].endswith('/flights/airports')
            records.append({'width': width, 'action': 'back-forward', 'status': 'passed'})
            logs = worker('logs', session)
            (REPORT / ('airport-browser-logs-' + str(width) + '.json')).write_text(json.dumps(logs, ensure_ascii=False, indent=2))
            assert not logs.get('console_errors') and not logs.get('blocked_requests'), logs
        status = 'passed'
    except Exception as error:
        records.append({'status': 'failed', 'error': str(error)})
    finally:
        for session in sessions:
            worker('close', session)
        report = {'schema_version': 1, 'status': status, 'scope': '20 public airport introductions, six Shanghai information subpages and collection navigation at two widths; not whole-site acceptance', 'steps': records, 'screenshots': screenshots}
        (REPORT / 'airport-guides-replay.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': status, 'actions': len(records), 'last': records[-1]}))
    return 0 if status == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
