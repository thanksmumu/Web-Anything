import argparse
import hashlib
import json
import os
import socket
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from finalize_guest_checkpoint import checks as inherited_checks


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
PREFIX = str(REPORTS.relative_to(ROOT)) + '/'
PRIOR = ROOT / 'sdk-output-auto-b3-1793904371'
URL = os.environ['WEBHARBOR_BASE_URL']
CAPTURES = 'evidence/browser-worker/authorized-browser-export/routes/'
CHECKS = ['hotel-date-checks.json', 'hotel-date-responsive-checks.json', 'hotel-guest-checks.json', 'hotel-guest-responsive-checks.json', 'hotel-review-checks.json', 'hotel-detail-checks.json', 'hotel-repair-checks.json', 'hotel-responsive-checks.json', 'home-responsive-checks.json', 'browser-replay.json', 'acceptance-checks.json', 'supplemental-checks.json']
VISUALS = ['date-visual-comparison.json', 'guest-visual-comparison.json', 'visual-comparison.json', 'review-visual-comparison.json', 'baseline-visual-comparison.json']


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checks():
    provenance = read(BASE / 'hotel-date-provenance.json')
    for record in provenance['records']:
        assert digest(ROOT / record['source_evidence']) == record['source_sha256']
        assert digest(BASE / record['local_path']) == record['local_sha256']
    with urllib.request.urlopen(URL + '/api/hotels/fragments/calendar') as response:
        content = response.read().decode('utf-8')
        assert response.status == 200 and 'c-calendar-month' in content
        assert '<script' not in content and 'https://' not in content
    inherited_checks()
    supplemental = read(REPORTS / 'supplemental-checks.json')
    supplemental['checks'].append({'name': 'calendar_fragment_provenance_http_resource_closure', 'status': 'passed', 'records': len(provenance['records']), 'route': '/api/hotels/fragments/calendar', 'external_resource_references': 0})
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
    dates = reports['hotel-date-checks.json']
    date_states = dates['states'] + reports['hotel-date-responsive-checks.json']['states']
    evidence = [CAPTURES + name + '.json' for name in dict.fromkeys([state['source_capture'] for state in date_states] + ['sitewide-hotel-dateflow-search-results-b1'])]
    manifest = read(ROOT / 'coverage-manifest.json')
    family = next(item for item in manifest['families'] if item['id'] == 'hotels')
    family['source_evidence'] = list(dict.fromkeys(family['source_evidence'] + evidence))
    family['date_control_checkpoint'] = {'status': 'implemented', 'source_evidence': evidence, 'candidate_routes': ['/hotels', '/hotels/results'], 'interaction_checks': [PREFIX + 'hotel-date-checks.json', PREFIX + 'hotel-date-responsive-checks.json'], 'visual_checks': [PREFIX + 'date-visual-comparison.json'], 'coverage': 'Captured two-month calendar structure, two-click ranges from either date entry, range/hover highlighting and footer, minimum-date/same-day guards, month navigation, 31-night validation/recovery and exact boundary, weekday/night summaries, year crossing, source-retained Escape behavior, outside dismissal and query/reload.', 'frozen_today': '2026-11-05', 'source_probe_months': ['2026-11', '2026-12', '2027-01'], 'exclusion': 'Representative arithmetic date template only; no claim to capture all future holiday/festival or result-page date-picker variants.'}
    search_index = next(index for index, record in enumerate(dates['steps']) if record['step']['target'] == '#hotel-search')
    family['date_control_graph'] = [record['step'] for record in dates['steps'][:search_index + 1]]
    for state in ['search_validation', 'interaction_replay', 'desktop_visual_1920x992', 'responsive_visual']:
        entry = family['required_states'][state]
        entry['source_evidence'] = list(dict.fromkeys(entry['source_evidence'] + evidence))
        entry['interaction_checks'] = list(dict.fromkeys(entry['interaction_checks'] + [PREFIX + 'hotel-date-checks.json', PREFIX + 'hotel-date-responsive-checks.json', PREFIX + 'date-visual-comparison.json']))
    family['required_states']['search_validation']['status'] = 'pending'
    family['required_states']['search_validation']['coverage'] = 'Guest minimum/room maximum/child ages plus date minimum, range, same-day and 31-night guards replayed with query persistence. Destination/star/keyword and full search validation remain pending.'
    family['limitations'] = list(dict.fromkeys([limitation.replace('destination/date/star validation', 'destination/star/keyword validation') for limitation in family['limitations']] + ['Calendar entry ranges, month navigation and 31-night error/recovery now have bounded source capture and replay. Destination/star/keyword validation, result-page date-picker controls, future holiday/festival variants and complete search state closure remain unverified.']))
    manifest['continuation_audit'] = {'prior_result_found': True, 'prior_result': str((PRIOR / 'build-result.json').relative_to(ROOT)), 'repair_package_found': False, 'resolved_gate': 'Hotel entry date calendar, date range validation and query summaries', 'first_incomplete_gate': 'Remaining hotel search/state/control closure and required sitewide families', 'independent_verifier': 'next_controller_stage_not_invoked'}
    manifest['continuation_regression_evidence'] = [{'report': PREFIX + name, 'status': reports[name]['status'], 'scope': 'Fresh bounded replay/check; does not establish whole-family or sitewide completion.'} for name in CHECKS]
    manifest['status'] = 'incomplete'
    write(ROOT / 'coverage-manifest.json', manifest)
    write(BASE / 'coverage-manifest.json', manifest)
    write(REPORTS / 'transport-task-contract.json', read(REPORTS / 'task-contract.json'))
    contract = {'schema_version': 1, 'site_id': manifest['site_id'], 'task_query_sha256': digest(BASE / 'task-query.txt'), 'status': 'incomplete', 'scope': 'bounded_hotel_date_controls', 'replay_status': 'passed', 'steps': family['date_control_graph'], 'terminal_expected_state': 'Public hotel result summary 12月5日(周六) to 1月3日(周日), 29晚; local query checkin=2026-12-05 and checkout=2027-01-03 retained through reload. Sitewide Full completion remains incomplete.', 'evidence': PREFIX + 'hotel-date-checks.json', 'source_result_evidence': CAPTURES + 'sitewide-hotel-dateflow-search-results-b1.json', 'grounding_boundary': 'Public hotel date/search presentation only. Frozen local date remains November 5; no private booking, passenger, payment or account contents, no upstream mutation.'}
    write(REPORTS / 'task-contract.json', contract)
    for source, destination in [('hotel-detail-checks.json', 'hotel-detail-task-contract.json'), ('hotel-review-checks.json', 'hotel-review-task-contract.json'), ('hotel-guest-checks.json', 'hotel-guest-task-contract.json')]:
        source_evidence = 'sitewide-hotel-guests-search-retry-b3.json' if source == 'hotel-guest-checks.json' else 'sitewide-hotel-126754829-complete-assets.json'
        write(REPORTS / destination, {**contract, 'scope': source.removesuffix('-checks.json'), 'steps': [row['step'] for row in reports[source]['steps']], 'terminal_expected_state': 'Complete the bounded captured hotel control replay; whole-site completion remains incomplete.', 'evidence': PREFIX + source, 'source_result_evidence': CAPTURES + source_evidence, 'grounding_boundary': 'Source-observed public hotel presentation and local fixtures only; no private data or upstream mutation.'})
    files = [{'path': str(path.relative_to(BASE)), 'bytes': path.stat().st_size, 'sha256': digest(path)} for path in sorted(BASE.rglob('*')) if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc']
    tree_hash = hashlib.sha256(json.dumps(files, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    write(REPORTS / 'candidate-freeze.json', {'schema_version': 1, 'site_id': manifest['site_id'], 'status': 'checkpoint_hashed', 'release_status': 'not_accepted', 'created_at': datetime.now(timezone.utc).isoformat(), 'tree_sha256': tree_hash, 'tree_hash_basis': 'SHA256 canonical JSON records; Python bytecode excluded', 'file_count': len(files), 'files': files})
    old = {entry['path']: entry for entry in read(PRIOR / 'candidate-freeze.json')['files']}
    changed = [entry for entry in files if old.get(entry['path']) != entry]
    removed = sorted(set(old) - {entry['path'] for entry in files})
    write(REPORTS / 'changed-file-inventory.json', {'schema_version': 1, 'baseline': str((PRIOR / 'candidate-freeze.json').relative_to(ROOT)), 'changed_or_added': changed, 'removed': removed})
    result = read(PRIOR / 'build-result.json')
    result.update({'status': 'incomplete', 'checkpoint_status': 'bounded_date_controls_replayed', 'changed_files': ['sites/www-ctrip-com-sitewide-full/' + entry['path'] for entry in changed], 'checks': [{'name': name.removesuffix('.json'), 'status': reports[name]['status'], 'evidence': PREFIX + name} for name in CHECKS] + [{'name': 'visual_acceptance', 'status': 'partial', 'evidence': [PREFIX + name for name in VISUALS]}, {'name': 'full_required_coverage', 'status': 'incomplete', 'evidence': 'coverage-manifest.json'}, {'name': 'cleanup_reset_final_hash', 'status': 'passed', 'evidence': [PREFIX + 'cleanup-checks.json', PREFIX + 'candidate-freeze.json']}, {'name': 'independent_verifier_and_release', 'status': 'not_run', 'details': 'Next controller stage, not a local Builder blocker.'}], 'evidence_paths': [PREFIX + name for name in CHECKS + VISUALS] + [PREFIX + name for name in ['task-contract.json', 'transport-task-contract.json', 'hotel-detail-task-contract.json', 'hotel-review-task-contract.json', 'hotel-guest-task-contract.json', 'cleanup-checks.json', 'cleanup-browser-sessions.json', 'candidate-freeze.json', 'changed-file-inventory.json', 'build-notes.md']] + evidence, 'limitations': family['limitations'] + ['Remaining required product families are unfinished; no blanket auth or not-applicable exclusion.', 'Whole-site resource closure remains incomplete; inherited unresolved references are not waived.', 'Transport downstream mutations use fictional local fixtures, not source private order contents.'], 'coverage_manifest_sha256': digest(BASE / 'coverage-manifest.json'), 'candidate_tree_sha256': tree_hash, 'prior_completed_result': str((PRIOR / 'build-result.json').relative_to(ROOT)), 'final_reset_completed': True, 'temporary_servers_stopped': True})
    source_result = read(ROOT / (CAPTURES + 'sitewide-hotel-dateflow-search-results-b1.json'))['source_url']
    result['source_routes'] = list(dict.fromkeys(result['source_routes'] + [source_result]))
    result['evidence_paths'] += ['sites/www-ctrip-com-sitewide-full/hotel-date-provenance.json', 'evidence/hotel-dates-b1-canonical-source-actions.json', 'evidence/hotel-dates-b1-boundary-responsive-actions.json', 'evidence/hotel-dates-b1-matched-source-actions.json']
    write(REPORTS / 'build-result.json', result)
    (REPORTS / 'build-notes.md').write_text('# Hotel date-selector continuation\n\nResumed the latest completed b3 guest-selector checkpoint without broad discovery or a rebuild. Preserved the imported transport fixtures, SQLite bytes, official assets, hotel details, guest ages and 64-state public review implementation.\n\nRepaired the entry calendar using its captured DOM and official CSS: two-click range behavior from either date entry, minimum and same-day guards, selected/hovered ranges, live footer, exact 31-night validation and recovery, month navigation, cross-year arithmetic, weekday/night labels, source-retained Escape behavior and outside-click dismissal. Selected dates propagate to the local result summary and survive query reload.\n\nSource probes are bounded to concrete missing calendar interactions at November/December 2026 and January 2027. A populated public source search confirms December 5 to January 3 and 29 nights. No account/private order/passenger/payment content, final booking action or media payload was captured. Failed exploratory/test attempts remain diagnostics, not accepted states.\n\nFresh date desktop/responsive and inherited guest, detail, review, history, auth, transport mutation, SQLite persistence, resource, overflow, console and isolation checks are recorded. Matched visual comparisons remain partial for whole-page fidelity; the frozen November 5 baseline is retained rather than silently replacing it with the later live default date.\n\nDestination/star/keyword validation, result-page date controls, future holiday/festival variants, hotel loading/empty/error, map/filter/pagination, other review controls and safe pre-booking depth remain unfinished, along with required remaining sitewide families. Overall status remains incomplete for these substantive gates, not because the independent Verifier is next.\n\nFinal double reset restores immutable seed bytes. All owned browser sessions and the temporary server are stopped before the final candidate hash. No deploy or commit.\n')
    print('Wrote fresh incomplete date checkpoint:', tree_hash)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['checks', 'report'])
    arguments = parser.parse_args()
    checks() if arguments.phase == 'checks' else report()
