import json
import subprocess
from pathlib import Path


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = ROOT / 'sdk-output-auto-b3-1794030648'
CAPTURES = 'evidence/browser-worker/authorized-browser-export/routes/'
PREFIX = REPORTS.name + '/'


def write(path, value):
    content = json.dumps(value, ensure_ascii=False, indent=2) + '\n'
    if path.exists():
        before = path.read_text()
        if before == content:
            return
        patch = '*** Begin Patch\n*** Update File: ' + str(path.relative_to(ROOT)) + '\n@@\n'
        patch += ''.join('-' + line + '\n' for line in before.splitlines())
    else:
        patch = '*** Begin Patch\n*** Add File: ' + str(path.relative_to(ROOT)) + '\n'
    patch += ''.join('+' + line + '\n' for line in content.splitlines())
    subprocess.run(['apply_patch'], input=patch + '*** End Patch\n', cwd=ROOT, text=True, check=True, capture_output=True)


def run():
    manifest = json.loads((BASE / 'coverage-manifest.json').read_text())
    families = {item['id']: item for item in manifest['families']}
    global_shell = families['global-shell-home']
    global_shell['required_states']['search_validation'] = {
        'status': 'implemented',
        'source_evidence': [CAPTURES + 'global-search-shanghai-popup-b3.json'],
        'candidate_routes': ['/', '/api/global-search/suggestions?keyword=上海'],
        'interaction_checks': [PREFIX + 'global-search-replay.json'],
        'remaining': 'Only the representative exact Shanghai query, Escape dismissal and Tab retention were replayed. Empty/invalid/unmatched and other queries remain pending; this is not a family-wide validation pass.',
    }
    global_shell['required_states']['safe_review'] = {
        'status': 'pending', 'source_evidence': [], 'candidate_routes': [], 'interaction_checks': [],
        'remaining': 'Removed an unrelated hotel boundary incorrectly assigned to the global shell; no global-shell review exclusion is established.',
    }
    global_shell['global_search_checkpoint'] = {
        'status': 'implemented',
        'source_route': 'https://www.ctrip.com/',
        'controls': ['#_allSearchKeyword', '#search_button_global', '#_allSearchResult [type="district"]'],
        'observed_destination': 'https://you.ctrip.com/place/shanghai2.html?renderPlatform=',
        'candidate_destination': '/guides/shanghai',
        'evidence': [CAPTURES + 'global-search-shanghai-popup-b3.json', PREFIX + 'source-search-escape.json', PREFIX + 'source-search-tab.json'],
        'checks': [PREFIX + 'global-search-replay.json'],
        'limitations': ['Other suggestion families are not fully wired.', 'District-row new-tab behavior is not established; submit/Enter route is observed.', 'Captured source history row is omitted from the initial local popup.'],
    }
    guides = families['guides-destinations-map']
    guides['status'] = 'implemented'
    guides['entry_routes'] = ['https://you.ctrip.com/place/shanghai2.html?renderPlatform=', 'https://you.ctrip.com/sight/shanghai2/1412255.html?poiType=3']
    guides['candidate_routes'] = ['/guides/shanghai', '/guides/shanghai/disneyland']
    guides['source_evidence'] = [CAPTURES + name + '.json' for name in ['global-search-shanghai-guide-b3', 'global-search-shanghai-disney-b3', 'global-search-shanghai-disney-hero-b3', 'shanghai-guide-responsive-b3']]
    for state in ['populated_results', 'detail', 'desktop_visual_1920x992', 'responsive_visual', 'interaction_replay']:
        guides['required_states'][state].update({
            'status': 'implemented', 'source_evidence': guides['source_evidence'],
            'candidate_routes': guides['candidate_routes'],
            'interaction_checks': [PREFIX + 'global-search-replay.json', PREFIX + 'visual-comparisons.json'],
            'remaining': 'Representative Shanghai destination and Disneyland first-viewport/QR boundary only. Other destinations, maps, collections, categories and lower-page controls remain incomplete.',
        })
    guides['limitations'] = [
        'Family-wide acceptance has not passed. The bounded global-search route is functional, not a claim of complete guide or map coverage.',
        'Many captured category, collection, search, gallery, review, navigation and footer controls still require source-grounded interaction implementation.',
        'Disneyland booking exposes an official mini-program QR boundary, not a desktop ticket/date/visitor review workflow. This does not waive the separate attractions/ticket family.',
        'Source and local guide retain minimum desktop width at 900px; responsive overflow acceptance remains incomplete rather than silently waived.',
    ]
    manifest['status'] = 'incomplete'
    manifest['global_search_repair_b3'] = {'status': 'bounded_path_replayed', 'checks': [PREFIX + 'global-search-replay.json', PREFIX + 'acceptance-checks.json'], 'no_family_wide_pass': True}
    write(ROOT / 'coverage-manifest.json', manifest)
    write(BASE / 'coverage-manifest.json', manifest)
    contract = json.loads((REPORTS / 'task-contract.json').read_text())
    replay = json.loads((REPORTS / 'global-search-replay.json').read_text())
    contract['status'] = 'incomplete'
    contract['baseline_replay_status'] = json.loads((REPORTS / 'browser-replay.json').read_text())['status']
    contract['global_search_replay_status'] = replay['status']
    contract['sitewide_completion'] = 'Not achieved; representative replay success does not establish all manifest families.'
    contract['additional_observed_path'] = []
    for record in replay['steps']:
        if record.get('action') == 'back':
            break
        if record.get('action') not in ['fill', 'click', 'press']:
            continue
        destination = record['expected_route']
        source = 'https://www.ctrip.com/'
        if record['target'] == 'a[href="/guides/shanghai/disneyland"]':
            source = 'https://you.ctrip.com/place/shanghai2.html?renderPlatform='
        step = {key: record.get(key) for key in ['id', 'action', 'target', 'value', 'expected_state']}
        step.update({'source_route': source, 'local_route': '/guides/shanghai' if 'disneyland' in destination else '/', 'expected_local_route': destination, 'replay_evidence': PREFIX + 'global-search-replay.json'})
        contract['additional_observed_path'].append(step)
    contract['steps'] = [step for step in contract['steps'] if not step['id'].startswith('global-search-')] + contract['additional_observed_path']
    contract['replay_segmentation'] = 'Inherited transport and the additional observed global-search path were replayed in separate real candidate-browser sessions; no combined site-wide completion is asserted.'
    contract['terminal_expected_state']['global_search'] = 'Shanghai destination guide and Disneyland public mini-program boundary, with browser history return; no upstream order.'
    write(REPORTS / 'task-contract.json', contract)
    acceptance = json.loads((REPORTS / 'acceptance-checks.json').read_text())
    checks = [{'name': item['name'], 'status': item['status'], 'evidence': PREFIX + 'acceptance-checks.json'} for item in acceptance['checks']]
    checks += [
        {'name': 'baseline_65_step_replay', 'status': contract['baseline_replay_status'], 'evidence': PREFIX + 'browser-replay.json'},
        {'name': 'global_search_12_step_replay', 'status': replay['status'], 'evidence': PREFIX + 'global-search-replay.json'},
        {'name': 'new_desktop_first_viewports', 'status': 'passed', 'scope': 'Shanghai destination and Disneyland official DOM/assets first viewport only', 'evidence': PREFIX + 'visual-comparisons.json'},
        {'name': 'all_visible_controls_and_families', 'status': 'failed', 'evidence': 'coverage-manifest.json'},
        {'name': 'sitewide_visual_and_responsive_acceptance', 'status': 'incomplete', 'evidence': PREFIX + 'visual-comparisons.json'},
        {'name': 'new_route_resources_and_overflow', 'status': 'partial', 'evidence': PREFIX + 'bounded-route-resource-checks.json'},
        {'name': 'final_python_syntax', 'status': 'passed', 'evidence': PREFIX + 'final-syntax.json'},
    ]
    for name in ['reset-checks.json', 'cleanup-checks.json']:
        path = REPORTS / name
        if path.exists():
            checks.append({'name': name.removesuffix('.json'), 'status': json.loads(path.read_text())['status'], 'evidence': PREFIX + name})
    before = json.loads((ROOT / 'sdk-output-auto-b1-1794009442/build-result.json').read_text())
    source_routes = list(dict.fromkeys(before['source_routes'] + guides['entry_routes']))
    local_routes = list(dict.fromkeys(before['local_routes'] + guides['candidate_routes'] + ['/api/global-search/suggestions']))
    limitation = guides['limitations'] + [
        'Full run remains incomplete: hotels/flights/trains have inherited partial coverage, while vacation, attractions, bus/ferry, cars, AI, shopping/membership, finance/business, account/service and corporate families remain unfinished.',
        'Inherited generic dialogs and dead/incomplete controls are not accepted as product-family coverage.',
        'No final upstream booking, payment, cancellation, refund or account mutation was performed. Source sessions were used only for public structural evidence.',
        'Independent verification and release acceptance are subsequent controller stages, not claimed here.',
    ]
    result = {'schema_version': 1, 'site_id': manifest['site_id'], 'status': 'incomplete', 'checkpoint_status': 'bounded_global_search_destination_and_public_sight_repair', 'source_routes': source_routes, 'local_routes': local_routes, 'changed_files': ['app.py', 'assets/mirror.js', 'coverage-manifest.json', 'tools/prepare_global_search.py', 'tools/global_search_replay.py', 'tools/checkpoint_report.py', 'templates/global-search-shanghai.html', 'templates/capture-shanghai-guide.html', 'templates/capture-shanghai-disneyland.html', 'global-search-asset-provenance.json', 'assets/guides/'], 'checks': checks, 'limitations': limitation, 'evidence_paths': [PREFIX + 'browser-replay.json', PREFIX + 'global-search-replay.json', PREFIX + 'acceptance-checks.json', PREFIX + 'visual-comparisons.json', PREFIX + 'guide-side-by-side.png', PREFIX + 'sight-side-by-side.png', PREFIX + 'responsive-guide-side-by-side.png', *guides['source_evidence']], 'independent_verifier': 'next_controller_stage_not_invoked', 'release_gate': 'not_accepted'}
    write(REPORTS / 'build-result.json', result)


if __name__ == '__main__':
    run()
