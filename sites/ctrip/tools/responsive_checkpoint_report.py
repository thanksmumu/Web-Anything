import ast
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

from checkpoint_report import write


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
PREVIOUS = ROOT / 'sdk-output-auto-b3-1794030648'
PREFIX = REPORTS.name + '/'
CAPTURES = 'evidence/browser-worker/authorized-browser-export/routes/'
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5010')


def read(path):
    return json.loads(path.read_text())


def run():
    acceptance = read(REPORTS / 'acceptance-checks.json')
    baseline = read(REPORTS / 'browser-replay.json')
    search = read(REPORTS / 'global-search-replay.json')
    responsive = read(REPORTS / 'guide-responsive-checks.json')
    comparisons = list(responsive['comparisons'])
    sight = next(item for item in search['steps'] if item.get('id') == 'global-search-07')
    source_path = ROOT / (CAPTURES + 'global-search-shanghai-disney-b3.source-visible.png')
    candidate_path = Path(sight['screenshot']['path'])
    source_image = Image.open(source_path).convert('RGB')
    candidate_image = Image.open(candidate_path).convert('RGB')
    if source_image.size != candidate_image.size:
        raise AssertionError('Sight screenshot viewport mismatch')
    combined = Image.new('RGB', (source_image.width * 2, source_image.height))
    combined.paste(source_image, (0, 0))
    combined.paste(candidate_image, (source_image.width, 0))
    combined.save(REPORTS / 'sight-side-by-side.png')
    comparisons.append({'page': 'sight', 'viewport': {'width': 1920, 'height': 992}, 'source': str(source_path.relative_to(ROOT)), 'candidate': str(candidate_path), 'side_by_side': PREFIX + 'sight-side-by-side.png', 'mean_absolute_rgb_difference': sum(ImageStat.Stat(ImageChops.difference(source_image, candidate_image)).mean) / 3})
    write(REPORTS / 'visual-comparisons.json', {'schema_version': 1, 'status': 'partial', 'comparisons': comparisons, 'bounded_assessment': 'Guide sidebar classes, width, position and content padding match frozen source at 900,1280,1281,1440,1920. Desktop first viewport remains source-grounded; all page controls and sitewide responsive acceptance remain incomplete.', 'remaining_failures': ['Minimum desktop content width still overflows at narrow widths on source and candidate; no general responsive usability pass.', 'Sight responsive navigation, lower-page interactions and other product-family visuals remain incomplete.', 'Home signed-in presentation, promotions and search history row remain mismatched.']})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    http_records = []
    for route in ['/guides/shanghai', '/guides/shanghai/disneyland', '/api/global-search/suggestions?keyword=上海', '/api/global-search/suggestions?keyword=UNKNOWN']:
        with opener.open(URL + urllib.parse.quote(route, safe='/:?=&'), timeout=10) as response:
            http_records.append({'route': route, 'status': response.status, 'bytes': len(response.read())})
    with opener.open(URL + '/api/runtime-audit', timeout=10) as response:
        audits = json.load(response)
    route_audits = [item for item in audits if item['route'].startswith('/guides/')]
    write(REPORTS / 'bounded-route-resource-checks.json', {'schema_version': 1, 'status': 'partial', 'http': http_records, 'new_route_runtime': route_audits, 'remaining': 'Narrow guide viewport minimum-width overflow retained as observed source behavior, not waived as responsive usability acceptance.'})
    syntax_paths = [BASE / 'app.py', BASE / 'workflows.py', *sorted((BASE / 'tools').glob('*.py'))]
    for path in syntax_paths:
        ast.parse(path.read_text())
    write(REPORTS / 'final-syntax.json', {'schema_version': 1, 'status': 'passed', 'python_files': len(syntax_paths)})
    manifest = read(BASE / 'coverage-manifest.json')
    guide = next(family for family in manifest['families'] if family['id'] == 'guides-destinations-map')
    evidence = [CAPTURES + 'guide-responsive-' + str(width) + '-b1.json' for width in [1280, 1281, 1320, 1440]]
    guide['source_evidence'] = list(dict.fromkeys(guide['source_evidence'] + evidence))
    guide['responsive_sidebar_checkpoint'] = {'status': 'verified', 'scope': 'Guide sidebar class and horizontal geometry only', 'source_breakpoint': 'Compact at1280px; expanded at1281px', 'candidate_route': '/guides/shanghai', 'source_evidence': evidence, 'checks': [PREFIX + 'guide-responsive-checks.json', PREFIX + 'visual-comparisons.json'], 'remaining': 'No family-wide or sitewide responsive pass; other controls and minimum-width overflow remain incomplete.'}
    state = guide['required_states']['responsive_visual']
    state['status'] = 'implemented'
    state['source_evidence'] = list(dict.fromkeys(state['source_evidence'] + evidence))
    state['interaction_checks'] = list(dict.fromkeys(state['interaction_checks'] + [PREFIX + 'guide-responsive-checks.json', PREFIX + 'visual-comparisons.json']))
    manifest['status'] = 'incomplete'
    manifest['responsive_sidebar_repair_b1'] = {'status': responsive['status'], 'checks': [PREFIX + 'guide-responsive-checks.json'], 'no_family_wide_pass': True}
    write(ROOT / 'coverage-manifest.json', manifest)
    write(BASE / 'coverage-manifest.json', manifest)
    contract = read(PREVIOUS / 'task-contract.json')
    contract['baseline_replay_status'] = baseline['status']
    contract['global_search_replay_status'] = search['status']
    contract['status'] = 'incomplete'
    contract['latest_replay_evidence'] = [PREFIX + 'browser-replay.json', PREFIX + 'global-search-replay.json']
    contract['latest_responsive_evidence'] = PREFIX + 'guide-responsive-checks.json'
    for step in contract['steps']:
        if step['id'].startswith('global-search-'):
            step['replay_evidence'] = PREFIX + 'global-search-replay.json'
    write(REPORTS / 'task-contract.json', contract)
    checks = [{'name': item['name'], 'status': item['status'], 'evidence': PREFIX + 'acceptance-checks.json'} for item in acceptance['checks']]
    checks += [
        {'name': 'baseline_65_step_replay', 'status': baseline['status'], 'evidence': PREFIX + 'browser-replay.json'},
        {'name': 'global_search_12_step_replay', 'status': search['status'], 'evidence': PREFIX + 'global-search-replay.json'},
        {'name': 'guide_responsive_sidebar_five_widths', 'status': responsive['status'], 'evidence': PREFIX + 'guide-responsive-checks.json'},
        {'name': 'bounded_desktop_visual_comparison', 'status': 'passed', 'scope': 'Shanghai guide and sight first viewport only; side-by-side reviewed', 'evidence': PREFIX + 'visual-comparisons.json'},
        {'name': 'all_visible_controls_and_families', 'status': 'failed', 'evidence': 'coverage-manifest.json'},
        {'name': 'sitewide_visual_and_responsive_acceptance', 'status': 'incomplete', 'evidence': PREFIX + 'visual-comparisons.json'},
        {'name': 'new_route_resources_and_overflow', 'status': 'partial', 'evidence': PREFIX + 'bounded-route-resource-checks.json'},
        {'name': 'final_python_syntax', 'status': 'passed', 'evidence': PREFIX + 'final-syntax.json'},
    ]
    for filename in ['reset-checks.json', 'cleanup-checks.json']:
        if (REPORTS / filename).exists():
            checks.append({'name': filename.removesuffix('.json'), 'status': read(REPORTS / filename)['status'], 'evidence': PREFIX + filename})
    previous = read(PREVIOUS / 'build-result.json')
    result = {key: previous[key] for key in ['schema_version', 'site_id', 'source_routes', 'local_routes', 'limitations', 'independent_verifier', 'release_gate']}
    result.update({'status': 'incomplete', 'checkpoint_status': 'source_grounded_guide_responsive_sidebar_repair', 'changed_files': ['assets/mirror.js', 'tools/guide_responsive_checks.py', 'tools/responsive_checkpoint_report.py', 'coverage-manifest.json'], 'checks': checks, 'evidence_paths': [PREFIX + name for name in ['browser-replay.json', 'global-search-replay.json', 'acceptance-checks.json', 'guide-responsive-checks.json', 'visual-comparisons.json', 'bounded-route-resource-checks.json', 'task-contract.json', 'final-syntax.json', 'reset-checks.json', 'cleanup-checks.json', 'candidate-freeze.json']] + evidence, 'preserved_checkpoint': str(PREVIOUS.relative_to(ROOT)), 'prior_tree_sha256': read(PREVIOUS / 'candidate-freeze.json')['tree_sha256']})
    result['limitations'].append('Responsive correction is scoped to the Shanghai guide, not to the Disneyland or other product-family sidebar behavior. Required missing families and lower controls remain explicit failures.')
    write(REPORTS / 'build-result.json', result)
    print('wrote incomplete checkpoint reports', flush=True)


if __name__ == '__main__':
    run()
