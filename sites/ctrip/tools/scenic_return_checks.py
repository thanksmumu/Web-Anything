import hashlib
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

from browser_replay import worker


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
EVIDENCE = ROOT / os.environ.get('WEBHARBOR_SCENIC_EVIDENCE', 'evidence/scenic-return-1126-repair')
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
SOURCE = 'https://you.ctrip.com'
POI = 'https://you.ctrip.com/sight/shanghai2/1412255.html?poiType=3'
CATEGORY = '.city-selector-tab-item:has-text("国内（含港澳台）")'
SHANGHAI = '.city-selector-tab-main-city-list-item[title="上海"]'


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def state(session):
    return worker('snapshot', session, '--max-actions', '55')


def frame(snapshot):
    return {key: snapshot[key] for key in ('url', 'title', 'viewport', 'scroll')}


def screenshot(session, name):
    result = worker('screenshot', session, '--name', name)
    path = Path(result['path'])
    image = Image.open(path).convert('RGB')
    destination = EVIDENCE / (name + '.webp')
    image.save(destination, lossless=True)
    assert Image.open(destination).convert('RGB').tobytes() == image.tobytes()
    record = {'path': str(destination.relative_to(ROOT)), 'png_sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'webp_sha256': hashlib.sha256(destination.read_bytes()).hexdigest(), 'pixel_identical': True}
    path.unlink()
    return record


def http(url, data=None):
    request = urllib.request.Request(url, data=data, method='POST' if data is not None else 'GET')
    with OPENER.open(request, timeout=10) as response:
        return response.read()


def evaluate_return(record):
    diagnostic = record.get('same_tab_diagnostic', {})
    before = diagnostic.get('before', {}).get('scroll', {})
    returned = diagnostic.get('returned', {}).get('scroll', {})
    diagnostic['vertical_restore_status'] = 'passed' if before.get('y') == returned.get('y') and 'y' in returned else 'failed'
    record['native_popup_closure_status'] = 'not_run'
    if diagnostic['vertical_restore_status'] == 'failed':
        record['status'] = 'failed'
        record['error'] = 'Same-tab diagnostic vertical return differs: ' + str(before.get('y')) + ' -> ' + str(returned.get('y'))
    return record


def case(kind, width, entry, local):
    origin = SOURCE if kind == 'source' else local
    community = origin + ('/' if kind == 'source' else '/guides/community')
    guide = origin + ('/place/shanghai2.html' if kind == 'source' else '/guides/shanghai')
    detail = POI if kind == 'source' else origin + '/attractions/shanghai/disneyland'
    record = {'kind': kind, 'width': width, 'entry': entry, 'status': 'failed'}
    session = worker('open', '--kind', kind, '--url', community if entry == 'category' else guide, '--width', str(width), '--height', '992')['session_id']
    try:
        if entry == 'category':
            worker('hover', session, CATEGORY)
            expanded = state(session)
            record['category'] = {'frame': frame(expanded), 'shanghai': next(item for item in expanded['actions'] if item['label'] == '上海')}
            worker('click', session, SHANGHAI)
            record['category_after_click'] = frame(state(session))
            reached = record['category_after_click']['url']
            assert reached in (community, guide), 'Unexpected category destination: ' + reached
            record['category_popup_close'] = 'not_run: worker client cannot select or close an individual child tab'
            if reached == community:
                worker('goto', session, guide)
                record['guide_entry_method'] = 'explicit observed URL in opener; not certified popup switch'
            else:
                record['guide_entry_method'] = 'worker-visible guide reached by native category click; child-tab identity unavailable'
        worker('scroll', session, '--pixels', '650')
        time.sleep(0.5)
        before = state(session)
        record['before'] = frame(before)
        record['cards'] = [item for item in before['actions'] if any(label in item['label'] for label in ('上海迪士尼度假区4.7', '上海动物园4.8', '上海海昌海洋公园4.6'))]
        if kind == 'source':
            assert any('25506.html' in (item.get('href') or '') for item in record['cards'])
        if entry == 'direct' and os.environ.get('WEBHARBOR_SCENIC_SCREENSHOTS', '1') == '1':
            record['screenshot'] = screenshot(session, kind + '-guide-' + str(width))
        if kind == 'candidate':
            audits = json.loads(http(local + '/api/runtime-audit'))
            matching = [item for item in audits if item['route'] == '/guides/shanghai' and item['width'] == width]
            record['runtime'] = matching[-1]
            rows = record['runtime']['guide_rows']
            assert [[item['title'] for item in row] for row in rows] == [['上海迪士尼度假区', '上海野生动物园', '豫园'], ['东方明珠', '上海动物园', '外滩']]
            assert rows[1][1]['source_href'] == 'https://you.ctrip.com/sight/shanghai2/25506.html?poiType=3'
            assert 'dded0608de5fdf19a8cd7058.jpg' in rows[1][1]['background_image']
            record['zoo_detail_control_status'] = 'passed' if rows[1][1]['href'] else 'failed: captured public detail is not implemented locally'
            assert all(item['target'] == '_blank' for row in rows for item in row if item['href'])
            assert not record['runtime']['broken_images']
            record['overflow_status'] = 'failed' if record['runtime']['overflow'] else 'passed'
        selector = 'a[' + ('href' if kind == 'source' else 'data-source-href') + '="' + POI + '"]'
        worker('click', session, selector)
        record['after_native_card_click'] = frame(state(session))
        clicked_url = record['after_native_card_click']['url']
        assert clicked_url in (guide, detail), 'Unexpected attraction destination: ' + clicked_url
        record['card_popup_close'] = 'not_run: no worker child-tab selection/close command; source retains guide while candidate worker adopts detail tab'
        record['same_tab_diagnostic'] = {'method': 'explicit guide goto, observed public POI goto, native Back; diagnostic only, not popup closure or card-click completion'}
        worker('goto', session, guide)
        worker('scroll', session, '--pixels', '650')
        time.sleep(0.5)
        record['same_tab_diagnostic']['before'] = frame(state(session))
        worker('goto', session, detail)
        detail_state = state(session)
        assert '上海上海迪士尼度假区游玩攻略简介' in detail_state['title']
        record['same_tab_diagnostic']['detail'] = frame(detail_state)
        worker('back', session)
        time.sleep(0.5)
        record['same_tab_diagnostic']['returned'] = frame(state(session))
        assert record['same_tab_diagnostic']['returned']['url'] == guide
        logs = worker('logs', session)
        if kind == 'candidate':
            broken = [item for item in logs['requests'] if (item.get('status') or 0) >= 400]
            external = [item['url'] for item in logs['requests'] if urllib.parse.urlsplit(item['url']).hostname not in ('127.0.0.1', 'localhost')]
            record['resource_gate'] = {'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests'], 'broken_requests': broken, 'external_requests': external, 'request_count': len(logs['requests'])}
            assert not any(record['resource_gate'][key] for key in ('console_errors', 'blocked_requests', 'broken_requests', 'external_requests'))
        record['status'] = 'passed'
        evaluate_return(record)
    except Exception as error:
        record['error'] = type(error).__name__ + ': ' + str(error)
    finally:
        record['context_closed'] = worker('close', session).get('closed')
        save(EVIDENCE / (kind + '-' + entry + '-' + str(width) + '.json'), record)
    return record


def run():
    REPORTS.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    report = {'schema_version': 1, 'scope': 'Shanghai guide card identity, native opener behavior and separate same-tab history diagnostic; not filtered scenic-list or booking acceptance', 'cases': []}
    for width in (900, 1280, 1920):
        for entry in (('category', 'direct') if width != 1920 else ('direct',)):
            record = case('source', width, entry, '')
            report['cases'].append(record)
            print('source', width, entry, record['status'], record.get('error', ''), flush=True)
    with socket.socket() as reservation:
        reservation.bind(('127.0.0.1', 0))
        port = reservation.getsockname()[1]
    url = 'http://127.0.0.1:' + str(port)
    stop = REPORTS / 'scenic-server.stop'
    identity = REPORTS / 'scenic-server-identity.json'
    seeds = {name: hashlib.sha256((BASE / name).read_bytes()).hexdigest() for name in ('seed.db', 'search-seed.db')}
    with (REPORTS / 'scenic-server.log').open('w') as output:
        server = subprocess.Popen([sys.executable, '-B', str(BASE / 'tools/run_check_server.py'), '--port', str(port), '--stop-file', str(stop), '--identity-file', str(identity), '--block-outbound'], stdout=output, stderr=subprocess.STDOUT)
        try:
            for attempt in range(100):
                try:
                    http(url + '/_health')
                    break
                except OSError:
                    time.sleep(0.1)
            for width in (900, 1280, 1920):
                for entry in (('category', 'direct') if width != 1920 else ('direct',)):
                    record = case('candidate', width, entry, url)
                    report['cases'].append(record)
                    print('candidate', width, entry, record['status'], record.get('error', ''), flush=True)
            environment = dict(os.environ, WEBHARBOR_BASE_URL=url, PYTHONDONTWRITEBYTECODE='1')
            with (REPORTS / 'bounded-runtime.log').open('w') as output:
                checked = subprocess.run([sys.executable, '-B', str(BASE / 'tools/scenic_runtime_checks.py')], env=environment, stdout=output, stderr=subprocess.STDOUT, timeout=120)
            report['runtime_returncode'] = checked.returncode
        finally:
            resets = []
            try:
                for number in (1, 2):
                    http(url + '/api/reset', b'')
                    pairs = []
                    for seed, runtime in [('seed.db', 'instance.db'), ('search-seed.db', 'search-instance.db')]:
                        with sqlite3.connect(BASE / runtime) as connection:
                            integrity = connection.execute('pragma integrity_check').fetchone()[0]
                        seed_hash = hashlib.sha256((BASE / seed).read_bytes()).hexdigest()
                        pairs.append({'seed': seed, 'runtime': runtime, 'sha256': seed_hash, 'immutable': seed_hash == seeds[seed], 'byte_identical': (BASE / seed).read_bytes() == (BASE / runtime).read_bytes(), 'integrity': integrity})
                    resets.append({'round': number, 'databases': pairs})
                report['final_reset'] = resets
            finally:
                stop.touch()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.terminate()
                    server.wait(timeout=5)
                stop.unlink(missing_ok=True)
                report['server_stopped'] = server.poll() is not None
    report['comparisons'] = []
    for width in (900, 1280):
        for entry in ('category', 'direct'):
            source, candidate = [next(item for item in report['cases'] if item['kind'] == kind and item['width'] == width and item['entry'] == entry) for kind in ('source', 'candidate')]
            fields = ('before', 'after_native_card_click')
            comparison = {'width': width, 'entry': entry, 'scrolls': {field: {kind: item.get(field, {}).get('scroll') for kind, item in [('source', source), ('candidate', candidate)]} for field in fields}}
            comparison['native_worker_page_match'] = ('/1412255.html' in source.get('after_native_card_click', {}).get('url', '')) == ('/disneyland' in candidate.get('after_native_card_click', {}).get('url', ''))
            comparison['scroll_match'] = all(source.get(field, {}).get('scroll', {}).get(axis) == candidate.get(field, {}).get('scroll', {}).get(axis) for field in fields for axis in ('x', 'y'))
            comparison['same_tab_diagnostic_return'] = {kind: item.get('same_tab_diagnostic', {}).get('returned', {}).get('scroll') for kind, item in [('source', source), ('candidate', candidate)]}
            report['comparisons'].append(comparison)
    report['status'] = 'incomplete'
    report['popup_workflow_status'] = 'not_run: child-tab close/reselection is unsupported by the allowed browser client; no same-tab Back substituted for popup closure'
    save(REPORTS / 'scenic-return-checks.json', report)
    return 0 if all(item['status'] == 'passed' for item in report['cases']) and report.get('runtime_returncode') == 0 else 1


if __name__ == '__main__':
    raise SystemExit(run())
