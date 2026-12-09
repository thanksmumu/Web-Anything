import argparse
import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import rail_type_checks as baseline


SOURCE_HOME = 'https://trains.ctrip.com/'
SOURCE_ROUTE = SOURCE_HOME + 'trainbooking/shanghai-beijing'
SOURCE_FILTER = '.select-type li:has-text("高铁(G/C)")'
LOCAL_FILTER = '#train-filter-GC'


def persist(name, data):
    destination = baseline.REPORTS / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def snapshot(session_id, source=False):
    value = baseline.worker('snapshot', session_id, '--max-actions', 100)
    result = {key: value[key] for key in ('url', 'title', 'viewport', 'scroll')}
    if source:
        text = value.get('body_text', '').split('中转方案推荐')[0]
        result['identities'] = re.findall(r'(?m)^[GCDZTKVLY]\d+\s*$', text)
        result['identities'] = [identity.strip() for identity in result['identities']]
        result['anonymous_boundary'] = '登录可查看余票/票价' in text
    else:
        result['console_errors'] = value['console_errors']
    return result


def screenshot(session_id, name):
    result = baseline.worker('screenshot', session_id, '--name', 'rail-history-1125-' + name)
    path = Path(result['path'])
    return {'path': str(path.relative_to(baseline.ROOT)), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def run_source(width):
    session_id = baseline.worker('open', '--kind', 'source', '--url', SOURCE_HOME, '--width', width, '--height', 992)['session_id']
    baseline.SESSIONS.append(session_id)
    baseline.worker('goto', session_id, SOURCE_ROUTE)
    baseline.worker('scroll', session_id, '--pixels', -10000)
    before = snapshot(session_id, True)
    before['screenshot'] = screenshot(session_id, f'source-{width}-before')
    baseline.worker('click', session_id, SOURCE_FILTER)
    baseline.worker('scroll', session_id, '--pixels', -10000)
    filtered = snapshot(session_id, True)
    filtered['screenshot'] = screenshot(session_id, f'source-{width}-filtered')
    baseline.worker('back', session_id)
    returned = snapshot(session_id, True)
    result = {'entry_mode': 'same-tab direct route navigation with rail-home predecessor', 'before': before, 'filtered': filtered, 'after_back': returned}
    persist(f'source-{width}-history.json', result)
    baseline.require(before['url'] == filtered['url'] == SOURCE_ROUTE, 'Source changed canonical route')
    baseline.require(returned['url'] == SOURCE_HOME, 'Source single Back did not reach rail home')
    baseline.require(filtered['identities'] == [identity for identity in before['identities'] if identity.startswith(('G', 'C'))], 'Source GC membership/order')
    baseline.worker('close', session_id)
    baseline.SESSIONS.remove(session_id)
    direct_id = baseline.worker('open', '--kind', 'source', '--url', SOURCE_ROUTE, '--width', width, '--height', 992)['session_id']
    baseline.SESSIONS.append(direct_id)
    baseline.worker('click', direct_id, SOURCE_FILTER)
    baseline.worker('back', direct_id)
    direct = snapshot(direct_id, True)
    result['fresh_direct_after_back'] = direct
    baseline.require(direct['url'] == 'about:blank', 'Fresh direct source acquired filter history')
    persist(f'source-{width}-history.json', result)
    baseline.worker('close', direct_id)
    baseline.SESSIONS.remove(direct_id)
    return {'single_back': returned['url'], 'fresh_direct_back': direct['url'], 'before_count': len(before['identities']), 'filtered_count': len(filtered['identities'])}


def run_local(width):
    session_id = baseline.worker('open', '--kind', 'candidate', '--url', baseline.URL + '/trains', '--width', width, '--height', 992)['session_id']
    baseline.SESSIONS.append(session_id)
    baseline.worker('goto', session_id, baseline.URL + '/trainbooking/shanghai-beijing')
    baseline.worker('scroll', session_id, '--pixels', -10000)
    before = baseline.audit(session_id, width, False)
    before['screenshot'] = screenshot(session_id, f'local-{width}-before')
    baseline.worker('click', session_id, LOCAL_FILTER)
    baseline.worker('scroll', session_id, '--pixels', -10000)
    filtered = baseline.audit(session_id, width, True)
    filtered['screenshot'] = screenshot(session_id, f'local-{width}-filtered')
    baseline.worker('back', session_id)
    returned = snapshot(session_id)
    result = {'entry_mode': 'same-tab direct route navigation with rail-home predecessor', 'before': before, 'filtered': filtered, 'after_back': returned}
    persist(f'local-{width}-history.json', result)
    baseline.require(before['url'] == filtered['url'], 'GC filter changed URL')
    baseline.require(urlsplit(returned['url']).path == '/trains', 'Single Back did not reach rail home')
    before_keys = [(row['service'], row['time'], row['price']) for row in before['rows']]
    filtered_keys = [(row['service'], row['time'], row['price']) for row in filtered['rows']]
    baseline.require(filtered_keys == [key for key in before_keys if key[0].startswith(('G', 'C'))], 'GC identity/order changed')
    baseline.require(len(before_keys) == 53 and len(filtered_keys) == 44, 'Fixture membership changed')
    baseline.require('ifont-checked' in filtered['filter']['icon'], 'Checked icon lost')
    for state in (before, filtered):
        baseline.require(f"共{len(state['rows'])}车次" in state['summary'], 'Summary mismatch')
        baseline.require(state['broken_images'] == 0, 'Broken images')
    logs = baseline.worker('logs', session_id)
    external = [request for request in logs['requests'] if urlsplit(request['url']).hostname not in ('127.0.0.1', 'localhost')]
    failures = [request for request in logs['requests'] if request.get('status', 0) >= 400]
    result['runtime'] = {'requests': len(logs['requests']), 'external': external, 'http_errors': failures, 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests']}
    baseline.require(not external and not failures and not logs['console_errors'] and not logs['blocked_requests'], 'Runtime resources/console/network')
    baseline.worker('close', session_id)
    baseline.SESSIONS.remove(session_id)
    direct_id = baseline.worker('open', '--kind', 'candidate', '--url', baseline.URL + '/trainbooking/shanghai-beijing', '--width', width, '--height', 992)['session_id']
    baseline.SESSIONS.append(direct_id)
    baseline.audit(direct_id, width, False)
    baseline.worker('click', direct_id, LOCAL_FILTER)
    baseline.audit(direct_id, width, True)
    baseline.worker('back', direct_id)
    result['fresh_direct_after_back'] = snapshot(direct_id)
    baseline.require(result['fresh_direct_after_back']['url'] == 'about:blank', 'Fresh direct candidate acquired GC history')
    baseline.worker('close', direct_id)
    baseline.SESSIONS.remove(direct_id)
    baseline.require('/trains/results?' in before['url'], 'Canonical local result route changed')
    in_site = baseline.worker('open', '--kind', 'candidate', '--url', baseline.URL + '/trains', '--width', width, '--height', 992)['session_id']
    baseline.SESSIONS.append(in_site)
    target = 'a[data-source-href="https://trains.ctrip.com/trainbooking/shanghai-beijing"]'
    baseline.worker('click', in_site, target)
    for attempt in range(12):
        in_site_arrived = snapshot(in_site)
        if urlsplit(in_site_arrived['url']).path == '/trains/results':
            break
        time.sleep(0.25)
    result['local_in_site'] = {'target': target, 'arrived': in_site_arrived, 'source_anchor_target': '_blank'}
    if urlsplit(in_site_arrived['url']).path == '/trains/results':
        baseline.audit(in_site, width, False)
        baseline.worker('click', in_site, LOCAL_FILTER)
        in_site_filtered = baseline.audit(in_site, width, True)
        baseline.worker('back', in_site)
        in_site_back = snapshot(in_site)
        result['local_in_site'].update({'filtered_url': in_site_filtered['url'], 'after_back': in_site_back})
        baseline.require(in_site_back['url'] == in_site_filtered['url'], 'Popup acquired spurious GC history')
        baseline.audit(in_site, width, True)
    else:
        result['local_in_site']['limitation'] = 'Worker remains attached to the rail-home parent of the native target=_blank link. Popup controls not replayed; no equivalence claim for this branch.'
    baseline.worker('close', in_site)
    baseline.SESSIONS.remove(in_site)
    persist(f'local-{width}-history.json', result)
    return {'before_count': len(before_keys), 'filtered_count': len(filtered_keys), 'single_back': returned['url'], 'fresh_direct_back': result['fresh_direct_after_back']['url'], 'local_in_site': result['local_in_site'], 'external_requests': len(external), 'console_errors': len(logs['console_errors']), 'scroll_width': before['scroll_width'], 'overflow': before['overflow']}


def availability_regression(width):
    session_id = baseline.worker('open', '--kind', 'candidate', '--url', baseline.URL + '/trainbooking/shanghai-beijing', '--width', width, '--height', 992)['session_id']
    baseline.SESSIONS.append(session_id)
    before = baseline.audit(session_id, width, False)
    baseline.worker('click', session_id, LOCAL_FILTER)
    baseline.audit(session_id, width, True)
    baseline.worker('click', session_id, LOCAL_FILTER)
    toggled = baseline.audit(session_id, width, False)
    baseline.require(before['rows'] == toggled['rows'] and before['url'] == toggled['url'], 'GC toggle failed to restore row identity')
    baseline.worker('click', session_id, '#train-filter-available')
    available = baseline.audit(session_id, width, False)
    baseline.require('available=true' in available['url'], 'Inherited availability URL behavior changed')
    fixtures = json.loads((baseline.BASE / 'train-fixtures.json').read_text())
    baseline.require([row['service'] for row in available['rows']] == [row['service'] for row in fixtures if row['available']], 'Inherited availability membership changed')
    baseline.worker('back', session_id)
    returned = baseline.audit(session_id, width, False)
    baseline.require(returned['url'] == before['url'] and returned['rows'] == before['rows'], 'Inherited availability Back behavior changed')
    persist(f'local-{width}-availability-regression.json', {'scope': 'local regression only; no new upstream availability inference', 'before': before, 'after_gc_toggle': toggled, 'available': available, 'after_back': returned})
    baseline.worker('close', session_id)
    baseline.SESSIONS.remove(session_id)
    return {'gc_toggle_exact_identity': True, 'availability_url_and_membership_unchanged': True, 'availability_back_unchanged': True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', action='store_true')
    parser.add_argument('--widths', nargs='+', type=int, default=[900, 1280, 1920])
    arguments = parser.parse_args()
    try:
        if not arguments.source:
            for name, callback in [('syntax', baseline.syntax), ('http_routes_and_sqlite_catalogue', baseline.http_routes), ('local_auth_and_mutation_denials', baseline.local_denials), ('public_search_sqlite_persistence', baseline.persistence), ('bounded_html_resources', baseline.resources)]:
                baseline.check(name, callback)
        for width in arguments.widths:
            baseline.check(('source' if arguments.source else 'local') + f'_gc_history_{width}', lambda width=width: run_source(width) if arguments.source else run_local(width))
            if not arguments.source:
                baseline.check(f'availability_regression_{width}', lambda width=width: availability_regression(width))
    finally:
        for session_id in baseline.SESSIONS:
            baseline.worker('close', session_id)
        if not arguments.source:
            baseline.check('byte_identical_double_reset', baseline.reset)
        persist('rail-history-checks.json', {'schema_version': 1, 'scope': 'GC history only; no passenger/account/transaction actions', 'mode': 'source' if arguments.source else 'local', 'checks': baseline.CHECKS})
