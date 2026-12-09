import argparse
import hashlib
import json
import os
import socket
from datetime import datetime, timezone
from pathlib import Path

from finalize_date_checkpoint import CHECKS as DATE_CHECKS
from finalize_date_checkpoint import VISUALS as DATE_VISUALS
from finalize_date_checkpoint import checks as inherited_checks


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
PREFIX = str(REPORTS.relative_to(ROOT)) + '/'
PRIOR = ROOT / 'sdk-output-auto-b1-1793909575'
CHECKS = ['hotel-level-checks.json'] + DATE_CHECKS
VISUALS = ['level-visual-comparison.json'] + DATE_VISUALS
CAPTURES = 'evidence/browser-worker/authorized-browser-export/routes/'


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checks():
    provenance = read(BASE / 'hotel-level-provenance.json')
    for record in provenance['records']:
        assert digest(ROOT / record['source_evidence']) == record['source_sha256']
        assert digest(BASE / record['local_path']) == record['local_sha256']
    inherited_checks()
    supplemental = read(REPORTS / 'supplemental-checks.json')
    supplemental['checks'].append({'name': 'hotel_level_source_runtime_provenance', 'status': 'passed', 'records': len(provenance['records']), 'new_external_dependencies': 0})
    write(REPORTS / 'supplemental-checks.json', supplemental)


def report():
    reports = {name: read(REPORTS / name) for name in CHECKS}
    assert all(row['status'] == 'passed' for row in reports.values())
    assert all(read(REPORTS / name)['status'] in ('partial', 'passed') for name in VISUALS)
    assert (BASE / 'seed.db').read_bytes() == (BASE / 'instance.db').read_bytes()
    port = int(os.environ['WEBHARBOR_BASE_URL'].rsplit(':', 1)[1])
    with socket.socket() as probe:
        assert probe.connect_ex(('127.0.0.1', port)) != 0
    assert read(REPORTS / 'cleanup-browser-sessions.json')['status'] == 'passed'
    write(REPORTS / 'cleanup-checks.json', {'schema_version': 1, 'status': 'passed', 'port': port, 'listening': False, 'seed_sha256': digest(BASE / 'seed.db'), 'runtime_sha256': digest(BASE / 'instance.db'), 'browser_sessions': PREFIX + 'cleanup-browser-sessions.json'})
    level = reports['hotel-level-checks.json']
    evidence = [CAPTURES + state['source_capture'] + '.json' for state in level['states']]
    manifest = read(ROOT / 'coverage-manifest.json')
    family = next(row for row in manifest['families'] if row['id'] == 'hotels')
    family['source_evidence'] = list(dict.fromkeys(family['source_evidence'] + evidence))
    family['level_control_checkpoint'] = {'status': 'implemented', 'source_evidence': evidence, 'candidate_routes': ['/hotels', '/hotels/results'], 'interaction_checks': [PREFIX + 'hotel-level-checks.json'], 'visual_checks': [PREFIX + 'level-visual-comparison.json'], 'coverage': 'Source-observed level multi-select, all option labels, official checkmark/arrow, ascending summary, deselection, reset/confirm/outside dismissal, Escape-retained open panel, starlist query/reload; result level checkboxes/removable chips, local fixture filtering, keyboard and history.', 'limitations': ['Result inventory/counts use inherited deterministic fixtures and do not match live counts.', 'Other hotel filters, destination/keyword validation, complete search state templates and pre-booking remain unfinished.']}
    search_index = next(index for index, row in enumerate(level['steps']) if row['step']['target'] == '#hotel-search')
    family['level_control_graph'] = [row['step'] for row in level['steps'][:search_index + 1]]
    for state in ['search_validation', 'interaction_replay', 'desktop_visual_1920x992', 'responsive_visual', 'filters_sort_pagination']:
        if state not in family['required_states']:
            continue
        entry = family['required_states'][state]
        entry['source_evidence'] = list(dict.fromkeys(entry.get('source_evidence', []) + evidence))
        entry['interaction_checks'] = list(dict.fromkeys(entry.get('interaction_checks', []) + [PREFIX + 'hotel-level-checks.json', PREFIX + 'level-visual-comparison.json']))
    family['required_states']['search_validation']['status'] = 'pending'
    family['required_states']['search_validation']['coverage'] = 'Bounded date, guest and level controls implemented/replayed. Destination/keyword validation and full search state/control closure remain pending.'
    family['limitations'] = list(dict.fromkeys([row.replace('destination/star/keyword validation', 'destination/keyword validation').replace('Destination/star/keyword validation', 'Destination/keyword validation') for row in family['limitations']] + family['level_control_checkpoint']['limitations']))
    manifest['continuation_audit'] = {'prior_result_found': True, 'prior_result': str((PRIOR / 'build-result.json').relative_to(ROOT)), 'repair_package_found': False, 'resolved_gate': 'Hotel level selector multi-select, source checkmarks, query propagation and bounded result filtering', 'first_incomplete_gate': 'Destination/keyword validation and remaining hotel/sitewide safe workflow closure', 'independent_verifier': 'next_controller_stage_not_invoked'}
    manifest['continuation_regression_evidence'] = [{'report': PREFIX + name, 'status': reports[name]['status'], 'scope': 'Fresh bounded replay/check; not full-family or sitewide acceptance.'} for name in CHECKS]
    manifest['status'] = 'incomplete'
    write(ROOT / 'coverage-manifest.json', manifest)
    write(BASE / 'coverage-manifest.json', manifest)
    write(REPORTS / 'transport-task-contract.json', read(REPORTS / 'task-contract.json'))
    contract = {'schema_version': 1, 'site_id': manifest['site_id'], 'task_query_sha256': digest(BASE / 'task-query.txt'), 'status': 'incomplete', 'scope': 'bounded_hotel_level_controls', 'replay_status': 'passed', 'steps': family['level_control_graph'], 'terminal_expected_state': 'Search with ascending starlist=4,5 and render selected level chips/checkboxes with the matching inherited fictional inventory. Full sitewide completion remains incomplete.', 'evidence': PREFIX + 'hotel-level-checks.json', 'source_result_evidence': CAPTURES + 'sitewide-hotel-level-results-b2.json', 'grounding_boundary': 'Public level controls and deterministic local inventory only. No private account/passenger/order data or upstream mutation.'}
    write(REPORTS / 'task-contract.json', contract)
    write(REPORTS / 'hotel-level-task-contract.json', {**contract, 'steps': [row['step'] for row in level['steps']], 'replay_mode': 'segmented_bounded_checks', 'replay_limitations': 'All recorded actions were replayed, but the supplemental sequence includes unrecorded direct query restoration and a separate responsive session. Only task-contract.json declares the contiguous entry-to-search path.'})
    for source, destination, source_evidence in [('hotel-date-checks.json', 'hotel-date-task-contract.json', 'sitewide-hotel-dateflow-search-results-b1.json'), ('hotel-guest-checks.json', 'hotel-guest-task-contract.json', 'sitewide-hotel-guests-search-retry-b3.json'), ('hotel-detail-checks.json', 'hotel-detail-task-contract.json', 'sitewide-hotel-126754829-complete-assets.json'), ('hotel-review-checks.json', 'hotel-review-task-contract.json', 'sitewide-hotel-126754829-complete-assets.json')]:
        write(REPORTS / destination, {**contract, 'scope': source.removesuffix('-checks.json'), 'steps': [row['step'] for row in reports[source]['steps']], 'terminal_expected_state': 'Complete the bounded hotel control replay; full sitewide task remains incomplete.', 'evidence': PREFIX + source, 'source_result_evidence': CAPTURES + source_evidence})
    files = [{'path': str(path.relative_to(BASE)), 'bytes': path.stat().st_size, 'sha256': digest(path)} for path in sorted(BASE.rglob('*')) if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc']
    tree_hash = hashlib.sha256(json.dumps(files, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    write(REPORTS / 'candidate-freeze.json', {'schema_version': 1, 'site_id': manifest['site_id'], 'status': 'checkpoint_hashed', 'release_status': 'not_accepted', 'created_at': datetime.now(timezone.utc).isoformat(), 'tree_sha256': tree_hash, 'tree_hash_basis': 'SHA256 canonical JSON records; Python bytecode excluded', 'file_count': len(files), 'files': files})
    old = {row['path']: row for row in read(PRIOR / 'candidate-freeze.json')['files']}
    changed = [row for row in files if old.get(row['path']) != row]
    removed = sorted(set(old) - {row['path'] for row in files})
    write(REPORTS / 'changed-file-inventory.json', {'schema_version': 1, 'baseline': str((PRIOR / 'candidate-freeze.json').relative_to(ROOT)), 'changed_or_added': changed, 'removed': removed})
    result = read(PRIOR / 'build-result.json')
    result['created_at'] = datetime.now(timezone.utc).isoformat()
    result['resumed_in_progress_evidence'] = 'sdk-output-auto-b2-1793920788'
    contracts = ['task-contract.json', 'transport-task-contract.json', 'hotel-level-task-contract.json', 'hotel-date-task-contract.json', 'hotel-guest-task-contract.json', 'hotel-detail-task-contract.json', 'hotel-review-task-contract.json']
    result.update({'status': 'incomplete', 'checkpoint_status': 'bounded_level_controls_replayed', 'changed_files': ['sites/www-ctrip-com-sitewide-full/' + row['path'] for row in changed], 'checks': [{'name': name.removesuffix('.json'), 'status': reports[name]['status'], 'evidence': PREFIX + name} for name in CHECKS] + [{'name': 'visual_acceptance', 'status': 'partial', 'evidence': [PREFIX + name for name in VISUALS]}, {'name': 'full_required_coverage', 'status': 'incomplete', 'evidence': 'coverage-manifest.json'}, {'name': 'cleanup_reset_final_hash', 'status': 'passed', 'evidence': [PREFIX + 'cleanup-checks.json', PREFIX + 'candidate-freeze.json']}, {'name': 'independent_verifier_and_release', 'status': 'not_run', 'details': 'Next controller stage; not a local Builder blocker.'}], 'limitations': family['limitations'] + ['Other required families remain unfinished without blanket auth/not-applicable exclusions.', 'Whole-site visual and unresolved-resource acceptance remain incomplete.'], 'evidence_paths': [PREFIX + name for name in CHECKS + VISUALS + contracts + ['cleanup-checks.json', 'cleanup-browser-sessions.json', 'candidate-freeze.json', 'changed-file-inventory.json', 'build-notes.md']] + evidence + ['evidence/hotel-level-b2-source-actions.json', 'evidence/hotel-level-b2-responsive-source-actions.json', 'evidence/hotel-level-b2-result-logs.json', 'sites/www-ctrip-com-sitewide-full/hotel-level-provenance.json'], 'coverage_manifest_sha256': digest(BASE / 'coverage-manifest.json'), 'candidate_tree_sha256': tree_hash, 'prior_completed_result': str((PRIOR / 'build-result.json').relative_to(ROOT)), 'final_reset_completed': True, 'temporary_servers_stopped': True})
    result['source_routes'] = list(dict.fromkeys(result['source_routes'] + [read(ROOT / (CAPTURES + 'sitewide-hotel-level-results-b2.json'))['source_url']]))
    write(REPORTS / 'build-result.json', result)
    (REPORTS / 'build-notes.md').write_text('# Hotel level-selector continuation\n\nResumed the latest date checkpoint after verifying its candidate freeze and seed bytes; no repair package was present. No broad discovery or rebuild. Preserved all imported transport, hotel, guest/date/review code, official assets, fixtures and source evidence.\n\nThe first bounded search-control repair replaces incorrect single-select behavior with source-observed level multi-select. Official SVG checkmarks, open arrow and underline, ascending summary, reset, confirm, Escape retention and outside dismissal now match the captured control structure. Search preserves starlist; existing source-classed result checkboxes and removable chips filter the inherited deterministic inventory. Keyboard, reload and browser history are replayed.\n\nSource probes stayed on public hotel presentation; no upstream booking/account mutation or private identity/order data was inspected. Result query POSTs were permitted; logs are recorded without claiming a generic read-only limitation. A transient result capture retained a stale count during loading, so it is not proof of final result-count fidelity. Live counts/inventory differ from frozen local fixtures.\n\nFresh bounded date, guest, detail, review, history, transport/auth/order mutation, SQLite persistence, homepage/responsive, syntax/HTTP/resource/console/network/overflow checks are recorded. Fresh source/candidate comparisons remain partial: account presentation, dynamic promotional inventory, focus rings, sticky backdrops and inherited transport/sign-in details remain unwaived.\n\nDestination/keyword validation, full hotel loading/empty/error/map/filter/pagination and safe pre-booking workflow plus remaining required families remain incomplete. Overall status is incomplete for these substantive coverage/fidelity gaps, not because the independent Verifier is the next controller stage.\n\nFinal double reset restores the immutable seed byte-for-byte. Owned sessions and temporary server are closed before candidate freeze. No deploy, commit, independent Verifier invocation or external runtime dependency.\n')
    print('Wrote fresh incomplete level checkpoint:', tree_hash)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['checks', 'report'])
    arguments = parser.parse_args()
    checks() if arguments.phase == 'checks' else report()
