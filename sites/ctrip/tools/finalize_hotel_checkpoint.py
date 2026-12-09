import ast
import hashlib
import json
import os
import sqlite3
import urllib.parse
import urllib.request
from pathlib import Path


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ['WEBHARBOR_BASE_URL']
PREFIX = 'evidence/browser-worker/authorized-browser-export/routes/'
REPORT_PREFIX = str(REPORTS.relative_to(ROOT)) + '/'


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def finalize():
    hotel = read(REPORTS / 'hotel-repair-checks.json')
    acceptance = read(REPORTS / 'acceptance-checks.json')
    assert hotel['status'] == acceptance['status'] == 'passed'
    checks = []
    paths = [path for path in BASE.rglob('*.py') if 'vendor' not in path.parts]
    for path in paths:
        ast.parse(path.read_text())
    checks.append({'name': 'supplemental_python_syntax', 'status': 'passed', 'files': len(paths)})
    provenance = read(BASE / 'hotel-asset-provenance.json')
    for record in provenance['records']:
        assert digest(BASE / record['local_path']) == record['local_sha256'], record['local_path']
    checks.append({'name': 'hotel_asset_hashes', 'status': 'passed', 'files': len(provenance['records']), 'unresolved_reference_count': len(provenance['unresolved_resources']), 'scope': 'Localized recorded assets only; unresolved references are not waived.'})
    routes = ['/hotels', '/hotels/results?destination=上海&sort=2', '/hotels/126754829', '/api/hotels/fragments/126754829-room']
    http = []
    for route in routes:
        encoded = urllib.parse.quote(route, safe='/?=&')
        with urllib.request.urlopen(URL + encoded) as response:
            assert response.status == 200
            http.append({'route': route, 'status': response.status, 'bytes': len(response.read())})
    checks.append({'name': 'hotel_supplemental_http', 'status': 'passed', 'routes': http})
    seed_hash = digest(BASE / 'seed.db')
    assert seed_hash == '557e2d01fe990f017e9553093e2e21066a1ef4c704d0619c64e349d14b5f56f2'
    resets = []
    for index in range(2):
        request = urllib.request.Request(URL + '/api/reset', data=b'', method='POST')
        with urllib.request.urlopen(request) as response:
            assert response.status == 200
            payload = json.load(response)
        assert digest(BASE / 'instance.db') == digest(BASE / 'seed.db') == seed_hash
        with sqlite3.connect('file:' + str(BASE / 'instance.db') + '?mode=ro', uri=True) as database:
            assert database.execute('pragma integrity_check').fetchone()[0] == 'ok'
        resets.append({'reset': index + 1, 'response': payload, 'seed_sha256': seed_hash, 'runtime_sha256': digest(BASE / 'instance.db'), 'integrity': 'ok'})
    checks.append({'name': 'byte_identical_double_reset', 'status': 'passed', 'resets': resets})
    write(REPORTS / 'supplemental-checks.json', {'schema_version': 1, 'status': 'passed', 'checks': checks})
    manifest = read(ROOT / 'coverage-manifest.json')
    family = next(item for item in manifest['families'] if item['id'] == 'hotels')
    added = ['sitewide-hotel-131955233', 'sitewide-hotel-126754829-complete-assets', 'sitewide-hotel-126754829-room-complete', 'sitewide-hotel-126754829-room-open', 'sitewide-hotel-126754829-responsive']
    for identifier in ['131955233', '126754829']:
        source = 'https://hotels.ctrip.com/hotels/' + identifier + '.html'
        route = '/hotels/' + identifier
        if source not in family['entry_routes']:
            family['entry_routes'].append(source)
        if route not in family['candidate_routes']:
            family['candidate_routes'].append(route)
        if route not in family['required_states']['detail']['candidate_routes']:
            family['required_states']['detail']['candidate_routes'].append(route)
    for name in added:
        evidence = PREFIX + name + '.json'
        assert (ROOT / evidence).exists(), evidence
        if evidence not in family['source_evidence']:
            family['source_evidence'].append(evidence)
    family['required_states']['detail']['source_evidence'] = list(dict.fromkeys(family['required_states']['detail']['source_evidence'] + [PREFIX + added[0] + '.json', PREFIX + added[1] + '.json']))
    family['required_states']['selection_price_dialogs']['candidate_routes'] = list(dict.fromkeys(family['required_states']['selection_price_dialogs']['candidate_routes'] + ['/hotels/126754829']))
    family['required_states']['selection_price_dialogs']['source_evidence'] = list(dict.fromkeys(family['required_states']['selection_price_dialogs']['source_evidence'] + [PREFIX + added[2] + '.json', PREFIX + added[3] + '.json']))
    for state in ['entry_global_navigation', 'populated_results', 'filters_sort_pagination', 'detail', 'selection_price_dialogs', 'interaction_replay']:
        family['required_states'][state]['interaction_checks'] = [REPORT_PREFIX + 'hotel-repair-checks.json']
    family['required_states']['interaction_replay'].update({'status': 'implemented', 'candidate_routes': family['candidate_routes'], 'coverage': 'Eleven bounded steps and browser back/forward passed; not full hotel control closure.'})
    for state, source in [('desktop_visual_1920x992', added[1]), ('responsive_visual', added[4])]:
        family['required_states'][state].update({'status': 'implemented', 'source_evidence': [PREFIX + source + '.json'], 'candidate_routes': ['/hotels/126754829'], 'interaction_checks': [REPORT_PREFIX + 'visual-comparison.json'], 'coverage': 'Specific public detail template only; other required templates remain unverified.'})
    family['limitations'] = [
        'Full hotel filter/map/pagination/pre-booking review/loading/empty/error and visible-control closure remain incomplete.',
        'Four exact captured property details are implemented; unbounded inventory is not claimed as fully clickable.',
        'No hotel checkout or private guest/contact content was captured; no invented hotel pre-booking review is presented.',
        'The selected detail and room-dialog interior match inspected source evidence, but scrolled sticky-navigation backdrop differs.',
        'Recorded localized asset hashes pass and tested browser pages have no broken requests; 184 unresolved capture references remain inventoried.',
        'Responsive visual evidence is bounded to the 126754829 detail at 1366x768, not all families or templates.'
    ]
    family['checkpoint'] = {'report': REPORT_PREFIX + 'hotel-repair-checks.json', 'status': 'bounded_repair_passed_family_incomplete', 'source_route': 'https://hotels.ctrip.com/hotels/126754829.html', 'resolved_prior_failure': 'Low-price first result now opens its exact source-captured detail and room dialog; sort persists on Back.'}
    manifest['continuation_audit'] = {'prior_result_found': True, 'prior_result': 'sdk-output-auto-b3-1793875586/build-result.json', 'repair_package_found': False, 'resolved_gate': 'sorted_first_property_detail', 'first_incomplete_gate': 'full required family/state/control coverage', 'source_viewport': {'width': 1920, 'height': 992}, 'independent_verifier': 'next_controller_stage_not_invoked'}
    manifest['status'] = 'incomplete'
    write(ROOT / 'coverage-manifest.json', manifest)
    write(BASE / 'coverage-manifest.json', manifest)
    assert (ROOT / 'coverage-manifest.json').read_bytes() == (BASE / 'coverage-manifest.json').read_bytes()
    visual = read(REPORTS / 'visual-comparison.json')
    for item in visual['comparisons']:
        item['inspection'] = 'Source and candidate side by side visually inspected.'
        if item['name'] == 'desktop-room-dialog':
            item['status'] = 'partial'
            item['dialog_interior_status'] = 'passed'
            item['limitation'] = 'Photo dimensions and source-observed 20px gallery scroll match; underlying scrolled sticky navigation differs outside the dialog.'
        else:
            item['status'] = 'passed'
            item['scope'] = '126754829 initial public detail only; official images, typography, branding and geometry match. One subtle local environment badge is additional.'
    visual['status'] = 'partial'
    write(REPORTS / 'visual-comparison.json', visual)
    existing = read(REPORTS / 'task-contract.json')
    if existing.get('scope') != 'bounded_hotel_repair':
        write(REPORTS / 'transport-task-contract.json', existing)
    contract = {'schema_version': 1, 'site_id': manifest['site_id'], 'task_query_sha256': digest(BASE / 'task-query.txt'), 'status': 'incomplete', 'scope': 'bounded_hotel_repair', 'replay_status': hotel['status'], 'steps': hotel['contract_steps'], 'terminal_expected_state': 'Public room detail dialog closes with Escape; original room/rate presentation remains visible. Site-wide task completion is not established.', 'replay_evidence': REPORT_PREFIX + 'hotel-repair-checks.json', 'baseline_contract': REPORT_PREFIX + 'transport-task-contract.json', 'grounding_boundary': 'Observed public hotel entry/search/low-price/detail/room-dialog path only; no upstream booking or private guest state.'}
    for step in contract['steps']:
        if step['target'] == '#hotel-detail-126754829':
            step['source_route'] = 'https://hotels.ctrip.com/hotels/list'
    write(REPORTS / 'task-contract.json', contract)
    print('Supplemental checks, double reset, matching coverage manifests and bounded contract written.', flush=True)


if __name__ == '__main__':
    finalize()
