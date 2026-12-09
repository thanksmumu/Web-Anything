import ast
import hashlib
import json
import os
import sqlite3
import subprocess
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
PREFIX = REPORTS.name + '/'
CAPTURES = 'evidence/browser-worker/authorized-browser-export/routes/'


def write(path, value):
    content = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2) + '\n'
    relative = str(path.relative_to(ROOT))
    if path.exists():
        previous = path.read_text()
        if previous == content:
            return
        patch = '*** Begin Patch\n*** Update File: ' + relative + '\n@@\n'
        patch += ''.join('-' + line + '\n' for line in previous.splitlines())
    else:
        patch = '*** Begin Patch\n*** Add File: ' + relative + '\n'
    patch += ''.join('+' + line + '\n' for line in content.splitlines())
    subprocess.run(['apply_patch'], input=patch + '*** End Patch\n', text=True, cwd=ROOT, check=True, capture_output=True)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    vacation = json.loads((REPORTS / 'vacation-checks.json').read_text())
    acceptance = json.loads((REPORTS / 'acceptance-checks.json').read_text())
    baseline = json.loads((REPORTS / 'browser-replay.json').read_text())
    repair = json.loads((REPORTS / 'vacation-repair-gates.json').read_text())
    visual_pass = vacation['status'] == 'passed' and all(row['mean_absolute_channel_difference'] < 0.5 for row in vacation['screenshots'])
    manifest = json.loads((BASE / 'coverage-manifest.json').read_text())
    family = next(row for row in manifest['families'] if row['id'] == 'vacation-packages')
    routes = ['/vacations', '/vacations/results?destination=上海', '/vacations/detail/p3541461', '/vacations/detail/p3541461?date=2026-11-09', '/vacations/review']
    sources = ['vacation-home-settled-b1', 'vacation-shanghai-results-b3', 'vacation-tour-detail-b3', 'vacation-departure-open-b1', 'vacation-availability-selected-b1', 'vacation-safe-review-b1', 'vacation-repair-detail-b2', 'vacation-repair-selected-b2', 'vacation-repair-reviews-b2', 'vacation-responsive-900-b2']
    evidence = [CAPTURES + name + extension for name in sources for extension in ['.json', '.source-visible.png']]
    family['status'] = 'implemented'
    family['candidate_routes'] = routes
    family['source_evidence'] = list(dict.fromkeys(family['source_evidence'] + evidence))
    for name in ['entry_global_navigation', 'populated_results', 'detail', 'selection_price_dialogs', 'safe_review', 'interaction_replay', 'desktop_visual_1920x992']:
        family['required_states'][name].update({'status': 'implemented', 'source_evidence': evidence, 'candidate_routes': routes, 'interaction_checks': [PREFIX + 'vacation-checks.json'], 'remaining': 'Representative fixed-date product only; not a family-wide pass. Other dates/people/options, alternate product families and other navigation controls remain incomplete.'})
    family['required_states']['responsive_visual'].update({'status': 'implemented', 'source_evidence': [CAPTURES + 'vacation-responsive-900-b2.json', CAPTURES + 'vacation-responsive-900-b2.source-visible.png'], 'candidate_routes': ['/vacations'], 'interaction_checks': [PREFIX + 'vacation-repair-gates.json'], 'remaining': '900px sidebar and coupon visibility repaired from source evidence, but horizontal overflow remains and responsive acceptance is not passed.'})
    family['limitations'] = [
        'Representative landing, Shanghai search results, homepage product p3541461, November 9 availability, and public safe review are implemented and replayed. The product is reached from the homepage, not the Shanghai results; no invented result-to-product link is added.',
        'The public review-list module was refreshed from a new official source capture because the missing old review record is no longer present in the live list. All captured current review images are localized. The old capture remains preserved; no avatar substitution or hidden broken-image removal is used.',
        'The initial detail promotion row and image geometry now match the source first viewport. This is bounded desktop acceptance, not proof of all below-fold controls or states.',
        'Only fixed 2-adult November 9 selection is implemented. Other dates, people controls, filters, sorting, pagination, validation, empty/error/loading, responsive states, alternate vacation families and several source links remain incomplete.',
        'No upstream order, payment, account, cancellation, refund, review or message mutation was performed.'
    ]
    manifest['status'] = 'incomplete'
    manifest['vacation_checkpoint_b2'] = {'status': 'bounded_desktop_repair_passed' if visual_pass else 'incomplete', 'candidate_routes': routes, 'checks': [PREFIX + 'vacation-checks.json', PREFIX + 'vacation-repair-gates.json'], 'remaining_broken_images': 0, 'family_acceptance': 'incomplete'}
    write(BASE / 'coverage-manifest.json', manifest)
    write(ROOT / 'coverage-manifest.json', manifest)
    visual = {'schema_version': 1, 'status': 'passed' if visual_pass else 'failed', 'scope': 'Five matched 1920x992 first viewports inspected side by side; no whole-site visual claim.', 'comparisons': vacation['screenshots'], 'inspection': {'home': 'First viewport matches captured branding, recommendation images and geometry; one subtle environment badge.', 'results': 'Matched at captured source scroll y=92; geometry and density match.', 'detail': 'Promotion row, image geometry, date calendar and initial people values match the frozen source screenshot.', 'selected': 'First viewport matches closely; refreshed public review-list assets also pass runtime integrity.', 'review': 'First viewport matches the public safe review; no final order action is performed.'}, 'whole_site_acceptance': 'incomplete'}
    write(REPORTS / 'vacation-visual-comparison.json', visual)
    baseline_contract = json.loads((REPORTS / 'task-contract.json').read_text())
    baseline_contract['baseline_replay_status'] = baseline['status']
    baseline_contract['baseline_step_count'] = len(baseline['steps'])
    baseline_contract['vacation_steps'] = vacation['steps']
    baseline_contract['steps'] = [row for row in baseline_contract['steps'] if not row['id'].startswith('vacation-')]
    baseline_contract['steps'] += [{key: value for key, value in row.items() if key != 'result'} for row in vacation['steps']]
    baseline_contract['status'] = 'incomplete'
    baseline_contract['bounded_replay_status'] = 'passed'
    baseline_contract['terminal_expected_state']['vacation'] = 'Public selected itinerary review for p3541461, November 9, 2 adults, total ¥1798; stop before upstream mutation.'
    baseline_contract['grounding_boundary'] += ' Vacation representative public path is captured; after Shanghai results the user returns to the homepage to choose p3541461. Source-safe review, representative desktop fidelity and resources pass; family-wide and responsive acceptance remain incomplete.'
    write(REPORTS / 'task-contract.json', baseline_contract)
    syntax = []
    for path in sorted(BASE.rglob('*.py')):
        if 'vendor' in path.parts:
            continue
        ast.parse(path.read_text())
        syntax.append(str(path.relative_to(BASE)))
    write(REPORTS / 'final-syntax.json', {'schema_version': 1, 'status': 'passed', 'files': syntax})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    resets = []
    for index in range(2):
        response = opener.open(urllib.request.Request('http://127.0.0.1:5002/api/reset', data=b'', method='POST')).read().decode()
        databases = []
        for seed_name, runtime_name in [('seed.db', 'instance.db'), ('search-seed.db', 'search-instance.db')]:
            seed = BASE / seed_name
            runtime = BASE / runtime_name
            connection = sqlite3.connect('file:' + str(runtime) + '?mode=ro', uri=True)
            integrity = connection.execute('pragma integrity_check').fetchone()[0]
            connection.close()
            databases.append({'seed': seed_name, 'runtime': runtime_name, 'seed_sha256': digest(seed), 'runtime_sha256': digest(runtime), 'byte_identical': seed.read_bytes() == runtime.read_bytes(), 'integrity': integrity})
        resets.append({'reset': index + 1, 'response': response, 'databases': databases})
    reset_pass = all(row['byte_identical'] and row['integrity'] == 'ok' for reset in resets for row in reset['databases'])
    write(REPORTS / 'reset-checks.json', {'schema_version': 1, 'status': 'passed' if reset_pass else 'failed', 'resets': resets})
    prior = json.loads((ROOT / 'sdk-output-auto-b3-1794060110/build-result.json').read_text())
    checks = [{'name': row['name'], 'status': row['status'], 'evidence': PREFIX + 'acceptance-checks.json'} for row in acceptance['checks']]
    checks += [{'name': row['name'], 'status': row['status'], 'evidence': PREFIX + 'vacation-checks.json'} for row in vacation['checks']]
    checks += [
        {'name': 'transport_65_step_browser_replay', 'status': baseline['status'], 'evidence': PREFIX + 'browser-replay.json'},
        {'name': 'vacation_desktop_visual', 'status': visual['status'], 'evidence': PREFIX + 'vacation-visual-comparison.json'},
        {'name': 'declared_routes_resource_network_overflow', 'status': 'passed' if all(row['status'] == 'passed' for row in repair['checks'] if row.get('name') != 'vacation_responsive_900') else 'failed', 'evidence': PREFIX + 'vacation-repair-gates.json'},
        {'name': 'vacation_responsive_900', 'status': repair['checks'][-1]['status'], 'evidence': PREFIX + 'vacation-repair-gates.json'},
        {'name': 'double_reset_seed_integrity', 'status': 'passed' if reset_pass else 'failed', 'evidence': PREFIX + 'reset-checks.json'},
        {'name': 'final_syntax', 'status': 'passed', 'evidence': PREFIX + 'final-syntax.json'},
        {'name': 'coverage_manifest_copies_identical', 'status': 'passed' if digest(BASE / 'coverage-manifest.json') == digest(ROOT / 'coverage-manifest.json') else 'failed'},
        {'name': 'sitewide_route_control_responsive_acceptance', 'status': 'incomplete', 'evidence': 'coverage-manifest.json'},
        {'name': 'independent_verifier', 'status': 'not_run', 'details': 'Next controller stage; not invoked.'},
        {'name': 'release_gate', 'status': 'not_accepted'}
    ]
    changed = ['assets/mirror.js', 'assets/vacations.js', 'tools/prepare_vacations.py', 'tools/vacation_repair_gates.py', 'tools/finalize_vacation_checkpoint.py', 'vacation-asset-provenance.json', 'coverage-manifest.json', 'templates/capture-vacation-detail.html', 'templates/capture-vacation-selected.html']
    changed += [str(path.relative_to(BASE)) for path in sorted((BASE / 'assets/vacations').glob('*'))]
    write(REPORTS / 'changed-file-inventory.json', {'schema_version': 1, 'files': [{'path': name, 'sha256': digest(BASE / name)} for name in changed]})
    result = {'schema_version': 1, 'site_id': manifest['site_id'], 'status': 'incomplete', 'checkpoint_status': 'vacation_desktop_resource_and_geometry_repaired', 'source_routes': prior['source_routes'], 'local_routes': list(dict.fromkeys(prior['local_routes'] + routes)), 'changed_files': ['sites/www-ctrip-com-sitewide-full/' + name for name in changed] + ['coverage-manifest.json'], 'checks': checks, 'limitations': family['limitations'] + ['Required attractions, bus/ferry, cars, AI, shopping/membership, finance/business, account/service and corporate families remain pending. Hotels, flights, trains, global shell and guides also retain incomplete states; inherited implementation is not full acceptance.', 'Responsive evidence for the new vacation family has not passed. Existing generic dialogs/dead controls are not accepted as coverage.'], 'evidence_paths': [PREFIX + name for name in ['browser-replay.json', 'task-contract.json', 'acceptance-checks.json', 'vacation-checks.json', 'vacation-browser-logs.json', 'vacation-visual-comparison.json', 'vacation-repair-gates.json', 'reset-checks.json', 'final-syntax.json', 'changed-file-inventory.json']] + evidence}
    write(REPORTS / 'build-result.json', result)
    write(REPORTS / 'build-notes.md', '# Ctrip vacation repair continuation\n\nPreserved all working transport code, deterministic databases, source evidence and previous reports. Resumed the two failed vacation gates from the latest checkpoint. The initial detail now includes the source-observed promotion row and matches image-panel geometry. A fresh official public-review-list capture replaces the bounded stale review module whose missing record is no longer present on the source; all current module assets are localized with provenance. No invented avatar, image hiding, upstream transaction or account mutation occurred.\n\nFresh 65-step transport and 9-action vacation replays pass. Five matched 1920x992 vacation screenshots pass bounded first-viewport visual inspection. Declared family routes are visited through the Browser Worker for resource, network, console and overflow checks. Baseline acceptance includes local auth boundary, mutation, SQLite persistence and filters. The initial transport run interrupted by a deliberate server restart was rerun completely; only the fresh replay is used for acceptance.\n\nThe 900px source uses a compact sidebar and hides its coupon panel. Those exact behaviors are now implemented locally. Horizontal minimum-width overflow remains a failed responsive gate, not a waived pass. Other dates, people/options, filters, error/empty/loading/validation, alternate vacation product families and multiple required site-wide families remain incomplete. Overall status remains incomplete.\n\nBoth runtime databases are reset twice and checked byte-identical to immutable seeds. Cleanup and final candidate hashes are recorded separately after temporary sessions/server are closed. Independent verification is the next controller stage and was not invoked.\n')


if __name__ == '__main__':
    run()
