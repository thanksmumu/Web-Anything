import ast
import hashlib
import json
import os
import sqlite3
import urllib.request
from pathlib import Path


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ['WEBHARBOR_BASE_URL']
PREFIX = str(REPORTS.relative_to(ROOT)) + '/'
CAPTURES = 'evidence/browser-worker/authorized-browser-export/routes/'


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def finalize():
    reports = {name: read(REPORTS / name) for name in ['hotel-detail-checks.json', 'hotel-repair-checks.json', 'hotel-responsive-checks.json', 'acceptance-checks.json', 'browser-replay.json']}
    assert all(report['status'] == 'passed' for report in reports.values())
    checks = []
    scripts = [path for path in BASE.rglob('*.py') if 'vendor' not in path.parts]
    for script in scripts:
        ast.parse(script.read_text())
    checks.append({'name': 'all_candidate_python_syntax', 'status': 'passed', 'files': len(scripts)})
    provenance = read(BASE / 'hotel-asset-provenance.json')
    for record in provenance['records']:
        assert digest(BASE / record['local_path']) == record['local_sha256'], record['local_path']
    checks.append({'name': 'localized_hotel_asset_hashes', 'status': 'passed', 'records': len(provenance['records']), 'unique_files': len({record['local_path'] for record in provenance['records']}), 'unresolved_references': len(provenance['unresolved_resources']), 'scope': 'Recorded selected assets only; unresolved resources remain an incomplete whole-site gate.'})
    routes = ['/hotels/126754829'] + ['/api/hotels/fragments/126754829-' + name for name in ['room', 'policy', 'facilities', 'location', 'reviews', 'room-518117764', 'room-518115874', 'room-518115897', 'room-518117804']]
    rows = []
    for route in routes:
        with urllib.request.urlopen(URL + route) as response:
            assert response.status == 200
            rows.append({'route': route, 'status': response.status, 'bytes': len(response.read())})
    checks.append({'name': 'detail_fragment_http', 'status': 'passed', 'routes': rows})
    seed_hash = digest(BASE / 'seed.db')
    assert seed_hash == '557e2d01fe990f017e9553093e2e21066a1ef4c704d0619c64e349d14b5f56f2'
    resets = []
    for index in range(2):
        request = urllib.request.Request(URL + '/api/reset', data=b'', method='POST')
        with urllib.request.urlopen(request) as response:
            assert response.status == 200
            reset = json.load(response)
        assert digest(BASE / 'instance.db') == digest(BASE / 'seed.db') == seed_hash
        with sqlite3.connect('file:' + str(BASE / 'instance.db') + '?mode=ro', uri=True) as database:
            assert database.execute('pragma integrity_check').fetchone()[0] == 'ok'
        resets.append({'index': index + 1, 'response': reset, 'seed_sha256': seed_hash, 'runtime_sha256': digest(BASE / 'instance.db'), 'sqlite_integrity': 'ok'})
    checks.append({'name': 'byte_identical_double_reset', 'status': 'passed', 'resets': resets})
    write(REPORTS / 'supplemental-checks.json', {'schema_version': 1, 'status': 'passed', 'checks': checks})
    manifest = read(ROOT / 'coverage-manifest.json')
    family = next(item for item in manifest['families'] if item['id'] == 'hotels')
    captures = ['sticky-rooms', 'policy-tab', 'facilities-drawer', 'location-drawer', 'reviews-settled', 'reviews-matching', 'expanded-rooms', 'policy-responsive-matching']
    captures += ['room-' + identifier for identifier in ['518117764', '518115874', '518115897', '518117804']]
    evidence = [CAPTURES + 'sitewide-hotel-126754829-' + name + '.json' for name in captures]
    assert all((ROOT / path).is_file() for path in evidence)
    family['source_evidence'] = list(dict.fromkeys(family['source_evidence'] + evidence))
    for state in ['detail', 'selection_price_dialogs', 'interaction_replay', 'desktop_visual_1920x992', 'responsive_visual']:
        family['required_states'][state]['interaction_checks'] = [PREFIX + 'hotel-detail-checks.json', PREFIX + 'hotel-responsive-checks.json', PREFIX + 'visual-comparison.json']
        family['required_states'][state]['source_evidence'] = list(dict.fromkeys(family['required_states'][state]['source_evidence'] + evidence))
    family['required_states']['interaction_replay']['coverage'] = '31 entry-to-detail browser steps, four public information drawers, expansion/collapse, five room detail dialogs, keyboard close, back-to-top and overview return. Full family controls remain incomplete.'
    family['required_states']['desktop_visual_1920x992']['coverage'] = 'Selected detail, drawer interiors and five room dialogs inspected; frozen/dynamic rate inventory differs and full visual acceptance remains partial.'
    family['required_states']['responsive_visual']['coverage'] = 'Selected detail and policy drawer at 1366x768 only; not all family states.'
    family['limitations'] = [
        'Full hotel map/filter/pagination/loading/empty/error/pre-booking review and visible-control closure remain incomplete.',
        'Four property detail pages and five source-captured room dialogs for 126754829 are implemented; unbounded inventory is not claimed as fully clickable.',
        'Review filters/sorting/pagination, useful/like mutations and gallery photo controls are not accepted as implemented by the public drawer replay.',
        'No hotel checkout or private guest/contact content was captured; no invented hotel pre-booking review is presented.',
        'Sticky navigation and back-to-top presentation are repaired. Frozen countdown/inventory text differs from later source captures; full-page visual acceptance remains partial.',
        'All recorded localized assets pass hash checks and tested pages have clean resource logs; 184 unresolved source resource references remain inventoried.',
        'Responsive evidence covers the selected detail and policy drawer at 1366x768, not every family or state.'
    ]
    family['checkpoint'] = {'report': PREFIX + 'hotel-detail-checks.json', 'status': 'bounded_detail_repair_passed_family_incomplete', 'source_route': 'https://hotels.ctrip.com/hotels/126754829.html', 'local_route': '/hotels/126754829', 'resolved': ['sticky section navigation', 'public information drawers', 'room expansion/collapse', 'four additional room-detail dialogs', 'back-to-top source container'], 'next_incomplete_states': ['hotel review/filter/gallery control closure', 'safe pre-booking review', 'required remaining product families']}
    family['detail_control_graph'] = [item['step'] for item in reports['hotel-detail-checks.json']['steps']]
    manifest['continuation_audit'] = {'prior_result_found': True, 'prior_result': 'sdk-output-auto-b2-1793877987/build-result.json', 'in_progress_evidence': 'sdk-output-auto-b3-1793882371', 'repair_package_found': False, 'resolved_gate': 'sticky hotel navigation and dependent public detail controls', 'first_incomplete_gate': 'full required hotel and sitewide state/control coverage', 'independent_verifier': 'next_controller_stage_not_invoked'}
    manifest['status'] = 'incomplete'
    write(ROOT / 'coverage-manifest.json', manifest)
    write(BASE / 'coverage-manifest.json', manifest)
    assert (ROOT / 'coverage-manifest.json').read_bytes() == (BASE / 'coverage-manifest.json').read_bytes()
    baseline = read(REPORTS / 'task-contract.json')
    if baseline.get('scope') != 'bounded_hotel_detail_repair':
        write(REPORTS / 'transport-task-contract.json', baseline)
    contract = {'schema_version': 1, 'site_id': manifest['site_id'], 'task_query_sha256': digest(BASE / 'task-query.txt'), 'status': 'incomplete', 'scope': 'bounded_hotel_detail_repair', 'replay_status': 'passed', 'steps': [item['step'] for item in reports['hotel-detail-checks.json']['steps']], 'terminal_expected_state': 'Return to public hotel overview after information drawer, room expansion and all five room-dialog paths; no upstream booking. Site-wide task completion remains incomplete.', 'evidence': PREFIX + 'hotel-detail-checks.json', 'grounding_boundary': 'Observed public presentation and local deterministic fixtures only. No private account or guest data; no real upstream mutation.'}
    write(REPORTS / 'task-contract.json', contract)
    print('Supplemental checks, matching manifests, 31-step contract and final double reset complete.')


if __name__ == '__main__':
    finalize()
