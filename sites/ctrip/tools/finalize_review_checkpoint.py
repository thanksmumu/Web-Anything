import argparse
import ast
import hashlib
import json
import os
import socket
import sqlite3
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
PREFIX = str(REPORTS.relative_to(ROOT)) + '/'
PRIOR = ROOT / 'sdk-output-auto-b1-1793896796'
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5033')


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checks():
    rows = []
    scripts = [path for path in BASE.rglob('*.py') if 'vendor' not in path.parts]
    for path in scripts:
        ast.parse(path.read_text())
    rows.append({'name': 'all_candidate_python_syntax', 'status': 'passed', 'files': len(scripts)})
    for name in ['asset-provenance.json', 'hotel-asset-provenance.json', 'hotel-review-asset-provenance.json']:
        provenance = read(BASE / name)
        assets = provenance.get('records', provenance.get('assets', []))
        checked = 0
        for asset in assets:
            if 'local_sha256' in asset:
                assert digest(BASE / asset['local_path']) == asset['local_sha256'], asset['local_path']
                checked += 1
        rows.append({'name': name, 'status': 'passed', 'hash_checked_records': checked, 'unresolved_references': len(provenance.get('unresolved_resources', [])), 'scope': 'Recorded selected assets; does not waive unresolved whole-site resources.'})
    routes = ['/hotels/126754829'] + [f'/api/hotels/fragments/126754829-reviews-s{sort}-t{tag}' for sort in range(4) for tag in range(16)]
    for route in routes:
        with urllib.request.urlopen(URL + route) as response:
            assert response.status == 200 and response.read(), route
    rows.append({'name': 'review_fragment_http', 'status': 'passed', 'routes': routes})
    review_assets = read(BASE / 'hotel-review-asset-provenance.json')
    assert not review_assets['unresolved_resources'], review_assets['unresolved_resources']
    rows.append({'name': 'review_selected_resource_closure', 'status': 'passed', 'unresolved_references': 0})
    hashes = []
    seed = digest(BASE / 'seed.db')
    assert seed == '557e2d01fe990f017e9553093e2e21066a1ef4c704d0619c64e349d14b5f56f2'
    for index in range(2):
        request = urllib.request.Request(URL + '/api/reset', data=b'', method='POST')
        with urllib.request.urlopen(request) as response:
            assert response.status == 200
        assert digest(BASE / 'instance.db') == seed
        with sqlite3.connect('file:' + str(BASE / 'instance.db') + '?mode=ro', uri=True) as connection:
            assert connection.execute('pragma integrity_check').fetchone()[0] == 'ok'
        hashes.append({'reset': index + 1, 'seed_sha256': seed, 'runtime_sha256': digest(BASE / 'instance.db'), 'integrity': 'ok'})
    rows.append({'name': 'byte_identical_double_reset', 'status': 'passed', 'resets': hashes})
    write(REPORTS / 'supplemental-checks.json', {'schema_version': 1, 'status': 'passed', 'checks': rows})


def report():
    checks_names = ['hotel-review-checks.json', 'hotel-detail-checks.json', 'hotel-repair-checks.json', 'hotel-responsive-checks.json', 'browser-replay.json', 'acceptance-checks.json', 'supplemental-checks.json']
    reports = {name: read(REPORTS / name) for name in checks_names}
    assert all(item['status'] == 'passed' for item in reports.values())
    for name in ['visual-comparison.json', 'review-visual-comparison.json']:
        assert read(REPORTS / name)['status'] in ('partial', 'passed'), 'Complete visual inspection before freezing'
    assert (BASE / 'seed.db').read_bytes() == (BASE / 'instance.db').read_bytes()
    port = int(URL.rsplit(':', 1)[1])
    with socket.socket() as probe:
        assert probe.connect_ex(('127.0.0.1', port)) != 0, 'Temporary writer still running'
    cleanup = read(REPORTS / 'cleanup-browser-sessions.json')
    assert cleanup['status'] == 'passed'
    write(REPORTS / 'cleanup-checks.json', {'schema_version': 1, 'status': 'passed', 'port': port, 'listening': False, 'seed_sha256': digest(BASE / 'seed.db'), 'runtime_sha256': digest(BASE / 'instance.db'), 'browser_sessions': PREFIX + 'cleanup-browser-sessions.json'})
    captures = read(ROOT / 'evidence/hotel-b2-review-state-captures.json')
    evidence = [str(Path(record['capture']['snapshot_path']).relative_to(ROOT)) for record in captures['records']]
    manifest = read(ROOT / 'coverage-manifest.json')
    family = next(item for item in manifest['families'] if item['id'] == 'hotels')
    family['source_evidence'] = list(dict.fromkeys(family['source_evidence'] + evidence))
    family['review_control_matrix'] = {'status': 'implemented', 'source_evidence': evidence, 'source_asset_evidence': 'evidence/hotel-b2-review-asset-captures.json', 'responsive_source_evidence': 'evidence/browser-worker/authorized-browser-export/routes/sitewide-hotel-126754829-review-responsive-b2.json', 'candidate_route': '/hotels/126754829', 'captured_states': len(captures['records']), 'interaction_checks': [PREFIX + 'hotel-review-checks.json', PREFIX + 'hotel-responsive-checks.json'], 'visual_checks': [PREFIX + 'review-visual-comparison.json'], 'scope': '16 public review tags and four sort modes, drawer opening/closing; not pagination, room/traveler filters, gallery, reply expansion or useful votes.'}
    for state in ['filters_sort_pagination', 'interaction_replay', 'desktop_visual_1920x992']:
        entry = family['required_states'][state]
        entry['source_evidence'] = list(dict.fromkeys(entry['source_evidence'] + evidence))
        entry['interaction_checks'] = list(dict.fromkeys(entry['interaction_checks'] + [PREFIX + 'hotel-review-checks.json', PREFIX + 'review-visual-comparison.json']))
    family['required_states']['filters_sort_pagination']['coverage'] = 'Hotel list sorting plus 16 review tags and four review sort modes; map/list filters and pagination remain incomplete.'
    family['required_states']['interaction_replay']['coverage'] = 'Fresh detail, history, responsive and 64-state review browser replays. Full hotel control closure remains incomplete.'
    family['required_states']['responsive_visual']['source_evidence'].append('evidence/browser-worker/authorized-browser-export/routes/sitewide-hotel-126754829-review-responsive-b2.json')
    family['required_states']['responsive_visual']['interaction_checks'] = [PREFIX + 'hotel-responsive-checks.json', PREFIX + 'review-visual-comparison.json']
    family['required_states']['responsive_visual']['coverage'] = 'Selected detail, policy and review drawers at 1366x768; not every family/state.'
    family['limitations'] = [item for item in family['limitations'] if not item.startswith('Review filters/sorting/pagination')]
    family['limitations'].append('Review tags and sort modes have bounded 64-state capture/replay. Room/traveler filters, pagination, gallery, expansion, useful votes and deselection edge states remain incomplete.')
    manifest['continuation_audit'] = {'prior_result_found': True, 'prior_result': str((PRIOR / 'build-result.json').relative_to(ROOT)), 'repair_package_found': False, 'resolved_gate': 'Public review tag/sort controls', 'first_incomplete_gate': 'Full hotel workflow/control coverage and remaining required families', 'independent_verifier': 'next_controller_stage_not_invoked'}
    manifest['status'] = 'incomplete'
    write(ROOT / 'coverage-manifest.json', manifest)
    write(BASE / 'coverage-manifest.json', manifest)
    replay = reports['hotel-review-checks.json']
    transport_contract = REPORTS / 'task-contract.json'
    if transport_contract.exists():
        previous_contract = read(transport_contract)
        if previous_contract.get('scope') != 'bounded_hotel_review_controls':
            write(REPORTS / 'transport-task-contract.json', previous_contract)
    contract = {'schema_version': 1, 'site_id': manifest['site_id'], 'task_query_sha256': digest(BASE / 'task-query.txt'), 'status': 'incomplete', 'scope': 'bounded_hotel_review_controls', 'replay_status': 'passed', 'steps': [item['step'] for item in replay['steps']], 'terminal_expected_state': 'Return to public hotel overview after all captured review tags and sorting, reset tag and close drawer; no upstream booking or account mutation. Site-wide completion remains incomplete.', 'evidence': PREFIX + 'hotel-review-checks.json'}
    write(REPORTS / 'task-contract.json', contract)
    write(REPORTS / 'hotel-detail-task-contract.json', {'schema_version': 1, 'site_id': manifest['site_id'], 'task_query_sha256': digest(BASE / 'task-query.txt'), 'steps': [item['step'] for item in reports['hotel-detail-checks.json']['steps']], 'terminal_expected_state': 'Public hotel overview', 'replay_status': 'passed', 'status': 'incomplete', 'evidence': PREFIX + 'hotel-detail-checks.json'})
    files = [{'path': str(path.relative_to(BASE)), 'bytes': path.stat().st_size, 'sha256': digest(path)} for path in sorted(BASE.rglob('*')) if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc']
    tree_hash = hashlib.sha256(json.dumps(files, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    write(REPORTS / 'candidate-freeze.json', {'schema_version': 1, 'site_id': manifest['site_id'], 'status': 'checkpoint_hashed', 'release_status': 'not_accepted', 'created_at': datetime.now(timezone.utc).isoformat(), 'tree_sha256': tree_hash, 'tree_hash_basis': 'SHA256 canonical JSON records; Python bytecode excluded', 'file_count': len(files), 'files': files})
    old = {entry['path']: entry for entry in read(PRIOR / 'candidate-freeze.json')['files']}
    changed = [entry for entry in files if old.get(entry['path']) != entry]
    removed = sorted(set(old) - {entry['path'] for entry in files})
    write(REPORTS / 'changed-file-inventory.json', {'schema_version': 1, 'baseline': str((PRIOR / 'candidate-freeze.json').relative_to(ROOT)), 'changed_or_added': changed, 'removed': removed})
    result = read(PRIOR / 'build-result.json')
    result.update({'status': 'incomplete', 'checkpoint_status': 'bounded_review_controls_replayed', 'changed_files': ['sites/www-ctrip-com-sitewide-full/' + entry['path'] for entry in changed], 'checks': [{'name': name.removesuffix('.json'), 'status': reports[name]['status'], 'evidence': PREFIX + name} for name in checks_names] + [{'name': 'visual_acceptance', 'status': 'partial', 'evidence': [PREFIX + 'visual-comparison.json', PREFIX + 'review-visual-comparison.json']}, {'name': 'full_required_coverage', 'status': 'incomplete', 'evidence': 'coverage-manifest.json'}, {'name': 'cleanup_reset_final_hash', 'status': 'passed', 'evidence': [PREFIX + 'cleanup-checks.json', PREFIX + 'candidate-freeze.json']}, {'name': 'independent_verifier_and_release', 'status': 'not_run', 'details': 'Next controller stage, not a blocker for local Builder checks.'}], 'evidence_paths': [PREFIX + name for name in checks_names] + [PREFIX + name for name in ['visual-comparison.json', 'review-visual-comparison.json', 'task-contract.json', 'cleanup-checks.json', 'cleanup-browser-sessions.json', 'candidate-freeze.json', 'changed-file-inventory.json', 'build-notes.md']] + ['evidence/hotel-b2-review-state-captures.json'], 'limitations': family['limitations'] + ['Other required families remain pending; no blanket auth or not-applicable exclusion.', 'All sitewide selected resources and tested-route cleanliness are not whole-site resource closure.', 'Local transport mutations remain fictional fixtures, not proof of source-authenticated downstream UX.'], 'coverage_manifest_sha256': digest(BASE / 'coverage-manifest.json'), 'candidate_tree_sha256': tree_hash, 'prior_completed_result': str((PRIOR / 'build-result.json').relative_to(ROOT)), 'final_reset_completed': True, 'temporary_servers_stopped': True})
    result['local_routes'] = list(dict.fromkeys(result['local_routes'] + [f'/api/hotels/fragments/126754829-reviews-s{sort}-t{tag}' for sort in range(4) for tag in range(16)]))
    result['evidence_paths'] += ['evidence/hotel-b2-review-asset-captures.json', PREFIX + 'hotel-detail-task-contract.json', PREFIX + 'transport-task-contract.json']
    write(REPORTS / 'build-result.json', result)
    (REPORTS / 'build-notes.md').write_text('# Hotel review control continuation\n\nResumed the previous completed b1 checkpoint without a broad rebuild. Preserved imported transport, SQLite seed, captured hotel detail, drawers and room-dialog implementations. Source inspection was limited to the inert public review tags and sorting, with failed transitions retained as diagnostics rather than accepted evidence. No source booking, vote, post, private account or payment action was performed.\n\nImplemented the source-captured 16 review tags and four sort modes using 64 localized public review result fragments and hash-recorded official photos. The overview review entry now opens the same shared drawer. Fresh real-browser replay covers the entry-to-detail path, result state transitions, reset tag and drawer return controls. Transport mutations, persistence, detail/history, responsive, resource, console and isolation checks were rerun. Visual comparisons remain partial, not a whole-site pass.\n\nRoom/traveler review filters, pagination, gallery, reply expansion, useful votes, deselection edge cases, hotel map/list filters and safe pre-booking review remain unfinished. Required remaining families and unresolved capture resources are not waived. See coverage-manifest.json and both visual comparison reports. Overall status is incomplete because the product coverage and fidelity gates remain unfinished, not because the next-stage independent Verifier has not run.\n\nFinal double reset restores immutable seed bytes, temporary server and owned browser sessions are closed, and candidate-freeze.json hashes the checkpoint. No deploy, commit, external runtime dependency, credential export or independent Verifier invocation.\n')
    print('Wrote fresh incomplete checkpoint reports and candidate freeze:', tree_hash)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['checks', 'report'])
    arguments = parser.parse_args()
    checks() if arguments.phase == 'checks' else report()
