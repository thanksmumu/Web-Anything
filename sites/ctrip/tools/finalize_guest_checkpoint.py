import argparse
import hashlib
import json
import os
import socket
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from finalize_review_checkpoint import checks as baseline_checks


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
PREFIX = str(REPORTS.relative_to(ROOT)) + '/'
PRIOR = ROOT / 'sdk-output-auto-b2-1793899687'
URL = os.environ['WEBHARBOR_BASE_URL']
CAPTURES = 'evidence/browser-worker/authorized-browser-export/routes/'
CHECKS = ['hotel-guest-checks.json', 'hotel-guest-responsive-checks.json', 'hotel-review-checks.json', 'hotel-detail-checks.json', 'hotel-repair-checks.json', 'hotel-responsive-checks.json', 'browser-replay.json', 'acceptance-checks.json', 'supplemental-checks.json']
VISUALS = ['guest-visual-comparison.json', 'visual-comparison.json', 'review-visual-comparison.json']


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checks():
    provenance = read(BASE / 'hotel-guest-provenance.json')
    for record in provenance['records']:
        assert digest(ROOT / record['source_evidence']) == record['source_sha256']
        assert digest(BASE / record['local_path']) == record['local_sha256']
    with urllib.request.urlopen(URL + '/api/hotels/fragments/guest-ages') as response:
        content = response.read().decode('utf-8')
        assert response.status == 200 and 'hs_childage_S4H1M' in content
        assert '<script' not in content and 'https://' not in content
    baseline_checks()
    supplemental = read(REPORTS / 'supplemental-checks.json')
    supplemental['checks'].append({'name': 'guest_fragment_provenance_http_resource_closure', 'status': 'passed', 'records': len(provenance['records']), 'route': '/api/hotels/fragments/guest-ages', 'external_resource_references': 0})
    write(REPORTS / 'supplemental-checks.json', supplemental)


def report():
    reports = {name: read(REPORTS / name) for name in CHECKS}
    assert all(item['status'] == 'passed' for item in reports.values())
    assert all(read(REPORTS / name)['status'] in ('partial', 'passed') for name in VISUALS)
    assert (BASE / 'seed.db').read_bytes() == (BASE / 'instance.db').read_bytes()
    port = int(URL.rsplit(':', 1)[1])
    with socket.socket() as probe:
        assert probe.connect_ex(('127.0.0.1', port)) != 0, 'Temporary writer still running'
    assert read(REPORTS / 'cleanup-browser-sessions.json')['status'] == 'passed'
    write(REPORTS / 'cleanup-checks.json', {'schema_version': 1, 'status': 'passed', 'port': port, 'listening': False, 'seed_sha256': digest(BASE / 'seed.db'), 'runtime_sha256': digest(BASE / 'instance.db'), 'browser_sessions': PREFIX + 'cleanup-browser-sessions.json'})
    guest = reports['hotel-guest-checks.json']
    evidence = [CAPTURES + name + '.json' for name in dict.fromkeys([state['source_capture'] for state in guest['states']] + ['sitewide-hotel-guests-responsive-b3', 'sitewide-hotel-guests-search-retry-b3'])]
    manifest = read(ROOT / 'coverage-manifest.json')
    family = next(item for item in manifest['families'] if item['id'] == 'hotels')
    family['source_evidence'] = list(dict.fromkeys(family['source_evidence'] + evidence))
    family['guest_control_checkpoint'] = {'status': 'implemented', 'source_evidence': evidence, 'candidate_routes': ['/hotels', '/hotels/results'], 'interaction_checks': [PREFIX + 'hotel-guest-checks.json', PREFIX + 'hotel-guest-responsive-checks.json'], 'visual_checks': [PREFIX + 'guest-visual-comparison.json'], 'coverage': 'Child ages <1 through 17, room/adult coupling, 10-room boundary, live count summary, pointer/keyboard confirmation, query persistence and reload. Not full hotel search validation.', 'bounded_counts_observed': {'rooms': 10, 'adults': 32, 'children': 12}, 'upper_limits_not_established': ['adults', 'children']}
    search_index = next(index for index, record in enumerate(guest['steps']) if record['step']['target'] == '#hotel-search')
    family['guest_control_graph'] = [record['step'] for record in guest['steps'][:search_index + 1]]
    for state in ['search_validation', 'interaction_replay', 'desktop_visual_1920x992', 'responsive_visual']:
        entry = family['required_states'][state]
        entry['source_evidence'] = list(dict.fromkeys(entry['source_evidence'] + evidence))
        entry['interaction_checks'] = list(dict.fromkeys(entry['interaction_checks'] + [PREFIX + 'hotel-guest-checks.json', PREFIX + 'hotel-guest-responsive-checks.json', PREFIX + 'guest-visual-comparison.json']))
    family['required_states']['search_validation']['candidate_routes'] = ['/hotels', '/hotels/results']
    family['required_states']['search_validation']['coverage'] = 'Guest minimum/room maximum constraints and age/count query propagation replayed. Date/destination/star/keyword validation and full search closure remain pending.'
    family['required_states']['search_validation']['status'] = 'pending'
    family['limitations'] = list(dict.fromkeys(family['limitations'] + ['Guest counts/ages have bounded source capture and browser replay. Adult/child upper limits, global cross-entry persistence, source empty/error handling, destination/date/star validation and full hotel search control closure remain unverified.']))
    manifest['continuation_audit'] = {'prior_result_found': True, 'prior_result': str((PRIOR / 'build-result.json').relative_to(ROOT)), 'repair_package_found': False, 'resolved_gate': 'Hotel guest/child-age controls and actionable confirmation target', 'first_incomplete_gate': 'Remaining hotel search/state/control closure and required sitewide families', 'independent_verifier': 'next_controller_stage_not_invoked'}
    manifest['status'] = 'incomplete'
    write(ROOT / 'coverage-manifest.json', manifest)
    write(BASE / 'coverage-manifest.json', manifest)
    transport_contract = read(REPORTS / 'task-contract.json')
    write(REPORTS / 'transport-task-contract.json', transport_contract)
    steps = []
    for record in guest['steps']:
        steps.append(record['step'])
        if record['step']['target'] == '#hotel-search':
            break
    contract = {'schema_version': 1, 'site_id': manifest['site_id'], 'task_query_sha256': digest(BASE / 'task-query.txt'), 'status': 'incomplete', 'scope': 'bounded_hotel_guest_controls', 'replay_status': 'passed', 'steps': steps, 'terminal_expected_state': 'Public hotel result summary 2间, 3成人, 2儿童 with ages 8,12 retained in the local query. Sitewide Full completion remains incomplete.', 'evidence': PREFIX + 'hotel-guest-checks.json', 'source_result_evidence': CAPTURES + 'sitewide-hotel-guests-search-retry-b3.json', 'grounding_boundary': 'Public guest-form controls and result summary only. No private passenger, booking, payment or account data, and no upstream mutation.'}
    write(REPORTS / 'task-contract.json', contract)
    for source, destination in [('hotel-detail-checks.json', 'hotel-detail-task-contract.json'), ('hotel-review-checks.json', 'hotel-review-task-contract.json')]:
        write(REPORTS / destination, {**contract, 'scope': source.removesuffix('-checks.json'), 'steps': [row['step'] for row in reports[source]['steps']], 'terminal_expected_state': 'Return to the public hotel overview after the bounded detail/review replay.', 'evidence': PREFIX + source, 'source_result_evidence': CAPTURES + 'sitewide-hotel-126754829-complete-assets.json', 'grounding_boundary': 'Public hotel detail, room and review presentation only; no private account or passenger data or upstream mutation.'})
    files = [{'path': str(path.relative_to(BASE)), 'bytes': path.stat().st_size, 'sha256': digest(path)} for path in sorted(BASE.rglob('*')) if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc']
    tree_hash = hashlib.sha256(json.dumps(files, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    write(REPORTS / 'candidate-freeze.json', {'schema_version': 1, 'site_id': manifest['site_id'], 'status': 'checkpoint_hashed', 'release_status': 'not_accepted', 'created_at': datetime.now(timezone.utc).isoformat(), 'tree_sha256': tree_hash, 'tree_hash_basis': 'SHA256 canonical JSON records; Python bytecode excluded', 'file_count': len(files), 'files': files})
    old = {entry['path']: entry for entry in read(PRIOR / 'candidate-freeze.json')['files']}
    changed = [entry for entry in files if old.get(entry['path']) != entry]
    removed = sorted(set(old) - {entry['path'] for entry in files})
    write(REPORTS / 'changed-file-inventory.json', {'schema_version': 1, 'baseline': str((PRIOR / 'candidate-freeze.json').relative_to(ROOT)), 'changed_or_added': changed, 'removed': removed})
    result = read(PRIOR / 'build-result.json')
    result.update({'status': 'incomplete', 'checkpoint_status': 'bounded_guest_controls_replayed', 'changed_files': ['sites/www-ctrip-com-sitewide-full/' + entry['path'] for entry in changed], 'checks': [{'name': name.removesuffix('.json'), 'status': reports[name]['status'], 'evidence': PREFIX + name} for name in CHECKS] + [{'name': 'visual_acceptance', 'status': 'partial', 'evidence': [PREFIX + name for name in VISUALS]}, {'name': 'full_required_coverage', 'status': 'incomplete', 'evidence': 'coverage-manifest.json'}, {'name': 'cleanup_reset_final_hash', 'status': 'passed', 'evidence': [PREFIX + 'cleanup-checks.json', PREFIX + 'candidate-freeze.json']}, {'name': 'independent_verifier_and_release', 'status': 'not_run', 'details': 'Next controller stage, not a blocker for local Builder checks.'}], 'evidence_paths': [PREFIX + name for name in CHECKS + VISUALS] + [PREFIX + name for name in ['task-contract.json', 'transport-task-contract.json', 'hotel-detail-task-contract.json', 'hotel-review-task-contract.json', 'cleanup-checks.json', 'cleanup-browser-sessions.json', 'candidate-freeze.json', 'changed-file-inventory.json', 'build-notes.md']] + evidence, 'limitations': family['limitations'] + ['Remaining required product families are unfinished; no blanket auth or not-applicable exclusion.', 'Whole-site resource closure remains incomplete: historical unresolved references are preserved, not waived.', 'Transport downstream mutations use fictional local fixtures, not observed source-authenticated order contents.'], 'coverage_manifest_sha256': digest(BASE / 'coverage-manifest.json'), 'candidate_tree_sha256': tree_hash, 'prior_completed_result': str((PRIOR / 'build-result.json').relative_to(ROOT)), 'final_reset_completed': True, 'temporary_servers_stopped': True})
    result['local_routes'] = list(dict.fromkeys(result['local_routes'] + ['/api/hotels/fragments/guest-ages']))
    result['source_routes'] = list(dict.fromkeys(result['source_routes'] + [read(ROOT / (CAPTURES + 'sitewide-hotel-guests-search-retry-b3.json'))['source_url']]))
    result['evidence_paths'] += ['sites/www-ctrip-com-sitewide-full/hotel-guest-provenance.json', 'evidence/hotel-b3-guest-path-actions.json', 'evidence/hotel-b3-guests-responsive-final-actions.json']
    write(REPORTS / 'build-result.json', result)
    (REPORTS / 'build-notes.md').write_text('# Hotel guest-selector continuation\n\nResumed the completed b2 checkpoint without rebuilding the candidate or reopening broad source discovery. Preserved transport fixtures, official assets, hotel details, room dialogs and the 64-state public review implementation.\n\nRestored source-captured child-age selectors, live summaries, a ten-room limit, room-linked adult minimums, exact expanded-arrow/underline presentation and actionable pointer/keyboard confirmation. Counts and ages propagate through the local search query and survive reload. The source family search was retried after an initially blank result and then rendered the observed 2-room/3-adult/2-child summary; query-type access was not treated as categorically blocked. No upstream booking, account mutation, private passenger data or media payload was captured.\n\nFresh desktop/responsive guest replay and preserved detail, review, history, auth, transport-mutation, SQLite persistence, resource, console and isolation regressions are recorded here. Visual reports remain partial for whole-page fidelity; the repaired guest panel uses the exact captured DOM/CSS and official SVG geometry. Failed test/probe attempts remain diagnostics, not pass evidence.\n\nDate/destination/star validation, hotel loading/empty/error, map/filter/pagination, remaining review controls and safe pre-booking depth remain unfinished, along with required remaining sitewide families. Adult/child upper limits and global cross-entry persistence were not established. Overall status is incomplete for these substantive gates, not because the independent Verifier is next.\n\nFinal double reset restores immutable seed bytes; all owned browser sessions and the temporary server are closed before candidate hashing. No deploy or commit.\n')
    print('Wrote fresh incomplete guest checkpoint:', tree_hash)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['checks', 'report'])
    arguments = parser.parse_args()
    checks() if arguments.phase == 'checks' else report()
