import hashlib
import json
from pathlib import Path

import responsive_checkpoint_report as checkpoint
from checkpoint_report import write


BASE = checkpoint.BASE
ROOT = checkpoint.ROOT
REPORTS = checkpoint.REPORTS
PREFIX = checkpoint.PREFIX
CAPTURES = checkpoint.CAPTURES
PREVIOUS = ROOT / 'sdk-output-auto-b1-1794040785'


def run():
    checkpoint.PREVIOUS = PREVIOUS
    checkpoint.run()
    history = checkpoint.read(REPORTS / 'search-history-replay.json')
    manifest = checkpoint.read(BASE / 'coverage-manifest.json')
    global_shell = next(item for item in manifest['families'] if item['id'] == 'global-shell-home')
    evidence = [CAPTURES + name + '.json' for name in ['global-search-empty-history-b2', 'global-search-empty-submit-b2', 'global-search-history-row-b2', 'global-search-unmatched-b2']]
    search = global_shell['global_search_checkpoint']
    search['evidence'] = list(dict.fromkeys(search['evidence'] + evidence))
    search['checks'] = list(dict.fromkeys(search['checks'] + [PREFIX + 'search-history-replay.json']))
    search['limitations'] = ['Other suggestion families and unmatched-query destination workflows remain incomplete.', 'History/district navigation was observed to leave Back at the guide; local links use a new page. This does not establish every search-control navigation variant.', 'History clear was not clicked upstream. Its local SQLite mutation is deterministic fixture behavior, not a verified upstream state transition.']
    global_shell['search_history_checkpoint'] = {'status': 'implemented', 'scope': 'Shanghai empty/focused history, typed history row, empty submit and representative history/district destination navigation', 'source_evidence': evidence, 'candidate_routes': ['/', '/api/global-search/suggestions', '/api/global-search/history', '/guides/shanghai'], 'checks': [PREFIX + 'search-history-replay.json'], 'local_fixture_mutations': ['clear local history', 'remember Shanghai selection', 'persistence across reload', 'deterministic reset'], 'source_clear_behavior': 'unverified; not submitted upstream'}
    validation = global_shell['required_states']['search_validation']
    validation['source_evidence'] = list(dict.fromkeys(validation['source_evidence'] + evidence))
    validation['interaction_checks'] = list(dict.fromkeys(validation['interaction_checks'] + [PREFIX + 'search-history-replay.json']))
    validation['remaining'] = 'Exact Shanghai and empty-submit/history path implemented. Captured unmatched fallback offers four product-family destinations that remain incomplete locally; no family-wide validation pass.'
    global_shell['required_states']['empty'].update({'status': 'captured', 'source_evidence': [CAPTURES + 'global-search-unmatched-b2.json'], 'candidate_routes': [], 'interaction_checks': [], 'remaining': 'Source unmatched query shows guide/hotel/vacation/ticket fallback links, not a blank generic error. Their full destination paths are not yet implemented.'})
    write(ROOT / 'coverage-manifest.json', manifest)
    write(BASE / 'coverage-manifest.json', manifest)
    visuals = checkpoint.read(REPORTS / 'visual-comparisons.json')
    visuals['comparisons'] += history['comparisons']
    visuals['remaining_failures'] = [item.replace(' and search history row', '') for item in visuals['remaining_failures']]
    visuals['history_assessment'] = 'Restored history popup and typed-history row match the frozen representative source DOM/CSS. Popup-region side-by-side evidence does not accept the inherited homepage or other suggestion controls.'
    write(REPORTS / 'visual-comparisons.json', visuals)
    contract = checkpoint.read(REPORTS / 'task-contract.json')
    contract['steps'] = [step for step in contract['steps'] if not step['id'].startswith('history-')]
    for index, record in enumerate(history['steps']):
        if record.get('status') != 'passed':
            continue
        local_only = index in [8, 9, 10, 11]
        contract['steps'].append({'id': record['id'], 'source_route': 'https://you.ctrip.com/place/shanghai2.html?renderPlatform=' if record['action'] == 'back' else 'https://www.ctrip.com/', 'local_route': record['expected_route'] if record['action'] == 'back' else '/', 'action': record['action'], 'target': record['target'], 'value': record['value'], 'expected_state': record['expected_state'] or ('History absent after local clear' if local_only else record['expected_route']), 'source_observed': not local_only, 'grounding': 'deterministic_local_fixture_not_upstream_verified' if local_only else 'public_source_observed_search_history_control_or_browser_navigation', 'replay_evidence': PREFIX + 'search-history-replay.json'})
    contract['search_history_replay_status'] = history['status']
    contract['terminal_expected_state']['search_history'] = 'Local Shanghai fixture remembered after selection; final reset restores byte-identical search seed/runtime SQLite.'
    contract['latest_replay_evidence'].append(PREFIX + 'search-history-replay.json')
    contract['status'] = 'incomplete'
    write(REPORTS / 'task-contract.json', contract)
    result = checkpoint.read(REPORTS / 'build-result.json')
    result['checkpoint_status'] = 'source_grounded_global_search_history_repair'
    result['checks'].append({'name': 'search_history_15_step_replay', 'status': history['status'], 'evidence': PREFIX + 'search-history-replay.json', 'scope': history['scope']})
    result['checks'].append({'name': 'unmatched_global_search_workflow', 'status': 'incomplete', 'evidence': 'coverage-manifest.json'})
    result['local_routes'] = list(dict.fromkeys(result['local_routes'] + ['/api/global-search/history']))
    result['limitations'] += search['limitations']
    result['limitations'].append('Search-history popup regions are accepted only against the preserved representative hotel suggestions. New live recommendation ordering differs, as allowed for bounded deterministic inventory; no whole-homepage pass is claimed.')
    result['evidence_paths'] += evidence + [PREFIX + 'search-history-replay.json', PREFIX + 'empty-history-popup-side-by-side.png', PREFIX + 'shanghai-history-popup-side-by-side.png']
    previous_freeze = checkpoint.read(PREVIOUS / 'candidate-freeze.json')
    prior = {item['path']: item['sha256'] for item in previous_freeze['files']}
    result['changed_files'] = sorted(str(path.relative_to(BASE)) for path in BASE.rglob('*') if path.is_file() and '__pycache__' not in path.parts and path.suffix not in ['.pyc', '.pyo'] and hashlib.sha256(path.read_bytes()).hexdigest() != prior.get(str(path.relative_to(BASE))))
    result['status'] = 'incomplete'
    write(REPORTS / 'build-result.json', result)
    print('wrote incomplete history checkpoint reports', flush=True)


if __name__ == '__main__':
    run()
