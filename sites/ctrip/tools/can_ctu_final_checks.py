import hashlib
import json
from pathlib import Path

import airport_final_checks as checks
from beijing_final_checks import safety_negatives

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORT = ROOT / 'sdk-output-auto-b1-1795465649'
checks.REPORT = REPORT


def browser_audits():
    replay = json.loads((REPORT / 'airport-task-replay.json').read_text())
    contract = json.loads((REPORT / 'task-contract.json').read_text())
    assert replay['status'] == 'passed'
    assert len(contract['steps']) == 18
    for kind in ['source', 'candidate']:
        for width in [1920, 900, 1280]:
            rows = [row for row in replay['steps'] if row.get('kind') == kind and row.get('width') == width and row.get('action') == 'click']
            field = 'source_target' if kind == 'source' else 'target'
            assert [(row['id'], row['target']) for row in rows] == [(step['id'], step[field]) for step in contract['steps']]
    logs = []
    for width in [1920, 900, 1280]:
        log = json.loads((REPORT / ('airport-browser-logs-' + str(width) + '.json')).read_text())
        bad = [row for row in log['requests'] if not row['url'].startswith(checks.URL + '/') or row.get('status', 200) >= 400]
        assert not bad and not log['console_errors'] and not log['blocked_requests']
        logs.append({'width': width, 'recorded_requests': len(log['requests']), 'bad_requests': bad, 'console_errors': log['console_errors'], 'blocked_requests': log['blocked_requests']})
    audits = json.loads(checks.request('/api/runtime-audit')[1])
    assert audits and not any(row.get('broken_images') for row in audits)
    (REPORT / 'airport-runtime-geometry.json').write_text(json.dumps({'schema_version': 1, 'audits': audits}, ensure_ascii=False, indent=2) + '\n')
    return {'replay_records': len(replay['steps']), 'contract_clicks_per_width_and_kind': 18, 'candidate_widths': [1920, 900, 1280], 'source_widths': [1920, 900, 1280], 'logs': logs, 'broken_images': 0, 'server_outbound_disabled': json.loads((REPORT / 'server-identity.json').read_text())['outbound_blocked']}


def overflow():
    audits = json.loads((REPORT / 'airport-runtime-geometry.json').read_text())['audits']
    failures = sorted({(row['width'], row['route'], row['scroll_width']) for row in audits if row['scroll_width'] > row['width']})
    assert not failures, {'overflow_cases': failures, 'reason': 'Known 900px fixed-width clipping remains failed; no source waiver, hiding, clamping or invented reflow.'}
    return {'overflow_cases': []}


def visuals():
    data = json.loads((REPORT / 'airport-visual-comparison.json').read_text())
    assert data['desktop_visual_status'] == 'passed_scoped_four_new_pages'
    assert len(data['comparisons']) == 12
    for row in data['comparisons']:
        for field in ['source', 'candidate']:
            assert hashlib.sha256((ROOT / row[field + '_screenshot']).read_bytes()).hexdigest() == row[field + '_sha256']
        assert all(item['max_absolute_coordinate_delta'] == 0 for item in row['tab_geometry'].values())
    return {'desktop_matched_pages': 4, 'matched_viewports': [1920, 900, 1280], 'geometry': 'Exact source/candidate airport tab bounds', 'visual_inspection': data['inspection'], 'responsive_status': data['responsive_acceptance'], 'scope': 'Four new public pages only; not whole-site fidelity.'}


def coverage():
    root = json.loads((ROOT / 'coverage-manifest.json').read_text())
    candidate = json.loads((BASE / 'coverage-manifest.json').read_text())
    required = {row['id']: row['status'] for row in root['families']}
    actual = {row['id']: row['status'] for row in candidate['families']}
    assert len(required) == 13 and all(actual[key] == status for key, status in required.items())
    assert actual['corporate-information'] == 'pending'
    assert list(required.values()).count('implemented') == 12 and list(required.values()).count('verified') == 0
    provenance = json.loads((BASE / 'airport-guide-provenance.json').read_text())
    assert len(provenance['pages']) == 35
    assert provenance['can_ctu_extension_1124']['outstanding_airport_subpages'] == 46
    assert len(provenance['beijing_extension_1123']['pages']) == 4
    return {'required_families': 13, 'implemented_not_verified': 12, 'verified': 0, 'account_family': required['account-orders-notifications-service'], 'extra_corporate_family': actual['corporate-information'], 'airport_outstanding_subpages': 46, 'existing_beijing_sections_preserved': True}


if __name__ == '__main__':
    for name, function in [('syntax', checks.syntax), ('http_routes', checks.http_routes), ('public_content_fidelity', checks.content_fidelity), ('local_auth_mutation_denials', checks.local_auth_denials), ('additional_local_mutation_negatives', safety_negatives), ('sqlite_search_mutation_persistence', checks.persistence), ('resources_integrity_external_refs', checks.resources), ('browser_route_click_network_console', browser_audits), ('overflow', overflow), ('desktop_visual_four_added_pages', visuals), ('coverage_denominator_preserved', coverage), ('final_double_reset', checks.reset)]:
        checks.check(name, function)
    print(json.dumps({'passed': sum(row['status'] == 'passed' for row in checks.CHECKS), 'failed': sum(row['status'] == 'failed' for row in checks.CHECKS)}))
