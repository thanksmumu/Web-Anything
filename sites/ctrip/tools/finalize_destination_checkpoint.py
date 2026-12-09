import argparse
import hashlib
import json
import os
import urllib.request
from datetime import datetime, timezone

import finalize_level_checkpoint as inherited


BASE = inherited.BASE
ROOT = inherited.ROOT
REPORTS = inherited.REPORTS
PREFIX = inherited.PREFIX
PRIOR = ROOT / 'sdk-output-auto-b2-1793931557'
read = inherited.read
write = inherited.write
digest = inherited.digest


def checks():
    provenance = read(BASE / 'hotel-destination-provenance.json')
    for record in provenance['records']:
        assert digest(ROOT / record['source_evidence']) == record['source_sha256']
        assert digest(BASE / record['local_path']) == record['local_sha256']
    for name in ['cities', 'shanghai', 'empty', 'error']:
        with urllib.request.urlopen(os.environ['WEBHARBOR_BASE_URL'] + '/api/hotels/fragments/destination-' + name) as response:
            content = response.read().decode()
            assert response.status == 200 and '<script' not in content and 'https://' not in content
    inherited.checks()
    supplemental = read(REPORTS / 'supplemental-checks.json')
    supplemental['checks'].append({'name': 'destination_fragment_provenance_resource_closure', 'status': 'passed', 'records': len(provenance['records']), 'new_external_dependencies': 0})
    write(REPORTS / 'supplemental-checks.json', supplemental)


def report():
    inherited.PRIOR = PRIOR
    inherited.CHECKS = ['hotel-keyword-checks.json', 'hotel-destination-checks.json'] + inherited.CHECKS
    inherited.VISUALS = ['destination-visual-comparison.json'] + inherited.VISUALS
    inherited.report()
    replay = read(REPORTS / 'hotel-destination-checks.json')
    evidence = list(dict.fromkeys(inherited.CAPTURES + state['source_capture'] + '.json' for state in replay['states']))
    manifest = read(ROOT / 'coverage-manifest.json')
    family = next(row for row in manifest['families'] if row['id'] == 'hotels')
    family['destination_control_checkpoint'] = {'status': 'implemented', 'source_evidence': evidence, 'candidate_routes': ['/', '/hotels', '/hotels/results'], 'interaction_checks': [PREFIX + 'hotel-destination-checks.json'], 'visual_checks': [PREFIX + 'destination-visual-comparison.json'], 'coverage': 'Official captured city/history and fifteen Shanghai suggestion rows, blank-search guard, no-match template, choice/dismissal, captured fictional search history, keyboard Enter/Tab and responsive presentation.', 'limitations': ['Only Shanghai suggestions are locally populated; other query inventories and destination-specific results remain unfinished.', 'Keyword validation, complete destination keyboard variants, query reload, full result filters/map/pagination and booking review remain incomplete.']}
    family['source_evidence'] = list(dict.fromkeys(family['source_evidence'] + evidence))
    family['required_states']['search_validation']['coverage'] = 'Date, guest, level and bounded destination controls replayed. Keyword and complete search/state closure remain pending.'
    family['limitations'] = list(dict.fromkeys(family['limitations'] + family['destination_control_checkpoint']['limitations']))
    manifest['continuation_audit']['resolved_gate'] = 'Bounded hotel destination public panel, blank guard and Shanghai suggestions'
    manifest['continuation_audit']['first_incomplete_gate'] = 'Remaining destination/keyword search closure and required hotel/sitewide workflows'
    write(ROOT / 'coverage-manifest.json', manifest)
    write(BASE / 'coverage-manifest.json', manifest)
    contract = {'schema_version': 1, 'site_id': manifest['site_id'], 'task_query_sha256': digest(BASE / 'task-query.txt'), 'status': 'incomplete', 'scope': 'bounded_hotel_destination_controls', 'replay_status': 'passed', 'steps': [row['step'] for row in replay['steps'][:replay['contiguous_terminal_step']]], 'terminal_expected_state': 'Choose the captured Shanghai city suggestion and search into the inherited fictional hotel results. Full sitewide completion remains incomplete.', 'evidence': PREFIX + 'hotel-destination-checks.json', 'source_evidence': evidence, 'grounding_boundary': 'Public destination controls; no upstream account mutation or private order/passenger/payment contents.'}
    write(REPORTS / 'task-contract.json', contract)
    write(REPORTS / 'hotel-destination-task-contract.json', {**contract, 'steps': [row['step'] for row in replay['steps']], 'replay_mode': 'segmented_checks_with_browser_back_and_responsive_session'})
    files = [{'path': str(path.relative_to(BASE)), 'bytes': path.stat().st_size, 'sha256': digest(path)} for path in sorted(BASE.rglob('*')) if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc']
    tree_hash = hashlib.sha256(json.dumps(files, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    freeze = read(REPORTS / 'candidate-freeze.json')
    freeze.update({'tree_sha256': tree_hash, 'file_count': len(files), 'files': files})
    write(REPORTS / 'candidate-freeze.json', freeze)
    old = {row['path']: row for row in read(PRIOR / 'candidate-freeze.json')['files']}
    changed = [row for row in files if old.get(row['path']) != row]
    write(REPORTS / 'changed-file-inventory.json', {'schema_version': 1, 'baseline': str((PRIOR / 'candidate-freeze.json').relative_to(ROOT)), 'changed_or_added': changed, 'removed': sorted(set(old) - {row['path'] for row in files})})
    result = read(REPORTS / 'build-result.json')
    result.update({'created_at': datetime.now(timezone.utc).isoformat(), 'checkpoint_status': 'bounded_destination_controls_replayed', 'changed_files': ['sites/www-ctrip-com-sitewide-full/' + row['path'] for row in changed], 'candidate_tree_sha256': tree_hash, 'coverage_manifest_sha256': digest(BASE / 'coverage-manifest.json'), 'limitations': family['limitations'] + ['Other required families, whole-site resources and visual fidelity remain incomplete.'], 'resumed_in_progress_evidence': 'sdk-output-auto-b3-1793933582'})
    result['evidence_paths'] += evidence + [PREFIX + 'hotel-destination-task-contract.json', 'evidence/hotel-destination-b3-source-notes.json', 'sites/www-ctrip-com-sitewide-full/hotel-destination-provenance.json']
    result['local_routes'] = list(dict.fromkeys(result['local_routes'] + ['/api/hotels/fragments/destination-' + name for name in ['cities', 'shanghai', 'empty', 'error']]))
    write(REPORTS / 'build-result.json', result)
    (REPORTS / 'build-notes.md').write_text('# Hotel destination continuation\n\nResumed and hash-verified the completed level-selector checkpoint without rebuilding or broad discovery. No repair package was present. Preserved official assets, Flask/SQLite fixtures, imported transport and existing hotel date/guest/level/detail/review behavior.\n\nReplaced the generic hotel city picker with captured official DOM/CSS for domestic/overseas cities, fictional public-search history, fifteen Shanghai city/station/landmark/airport/hotel suggestions, the empty-suggestion panel and exact blank-search validation. Choice, outside/Tab dismissal, source-retained Escape, Enter selection and captured recent-search restoration are replayed. Other destination queries use the captured empty template, not live inventory; destination-specific results and full query behavior remain unfinished.\n\nSource probes were limited to these concrete controls. An initial source session unexpectedly referenced a loopback candidate; it was closed and unrelated evidence was excluded. Transient/failed source attempts remain diagnostics. Accepted canonical captures and boundary notes are separately recorded. No private account/order/passenger/payment contents or upstream mutation was inspected.\n\nFresh destination desktop/responsive, preserved hotel controls, transport/auth/order mutation, SQLite persistence, HTTP, syntax, resource, console/network and overflow checks are recorded. Source/candidate visual comparisons remain partial, with account/default state, native focus/select controls, dynamic inventory and inherited transport/sign-in gaps unwaived. Only selected tested resources are closed; whole-site unresolved resources remain incomplete.\n\nAll required families and full hotel keyword/loading/error/map/filter/pagination/pre-booking coverage remain incomplete. The independent Verifier is the next controller stage, not a local blocker. Final double reset restores immutable seed bytes; owned browser sessions and temporary server are closed before hashing. No deploy or commit.\n')
    print('Fresh incomplete destination checkpoint', tree_hash)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['checks', 'report'])
    arguments = parser.parse_args()
    checks() if arguments.phase == 'checks' else report()
