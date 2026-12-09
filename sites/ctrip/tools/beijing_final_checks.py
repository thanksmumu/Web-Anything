import hashlib
import json
from pathlib import Path

import airport_final_checks as checks

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORT = ROOT / 'sdk-output-auto-b1-1795461567'
checks.REPORT = REPORT


def safety_negatives():
    before = {name: checks.digest(BASE / name) for name in ['instance.db', 'search-instance.db']}
    rows = []
    for route, expected in [('/orders/CT260001/refund-start', 409), ('/orders/CT260001/refund-complete', 409), ('/orders/NOT_A_LOCAL_ORDER/cancel', 400)]:
        status = checks.request(route, b'', 'POST')[0]
        assert status == expected, (route, status)
        rows.append({'method': 'POST', 'route': route, 'status': status, 'empty_payload': True})
    assert before == {name: checks.digest(BASE / name) for name in before}
    return {'local_only_negative_requests': rows, 'database_bytes_unchanged': True, 'scope': 'Existing deterministic fictional fixtures, invalid transitions or missing confirmation only. No authenticated session or successful order mutation tested.'}


def browser_audits():
    replay = json.loads((REPORT / 'beijing-task-replay.json').read_text())
    assert replay['status'] == 'passed'
    contract = json.loads((REPORT / 'task-contract.json').read_text())
    for width in [1920, 900, 1280]:
        rows = [row for row in replay['steps'] if row.get('kind') == 'candidate' and row.get('width') == width and row.get('action') == 'click']
        assert len(rows) == len(contract['steps']) == 17
        assert [(row['id'], row['target']) for row in rows] == [(step['id'], step['target']) for step in contract['steps']]
    logs = []
    for width in [1920, 900, 1280]:
        log = json.loads((REPORT / ('beijing-browser-logs-' + str(width) + '.json')).read_text())
        bad = [row for row in log['requests'] if not row['url'].startswith(checks.URL + '/') or row.get('status', 200) >= 400]
        assert not bad and not log['console_errors'] and not log['blocked_requests']
        logs.append({'width': width, 'recorded_requests': len(log['requests']), 'bad_requests': bad, 'console_errors': log['console_errors'], 'blocked_requests': log['blocked_requests']})
    audits = json.loads(checks.request('/api/runtime-audit')[1])
    assert audits and not any(row.get('broken_images') for row in audits)
    (REPORT / 'beijing-runtime-geometry.json').write_text(json.dumps({'schema_version': 1, 'audits': audits}, ensure_ascii=False, indent=2) + '\n')
    return {'replay_records': len(replay['steps']), 'exact_contract_clicks_per_width': 17, 'candidate_widths': [1920, 900, 1280], 'source_widths': [1920, 900], 'logs': logs, 'broken_images': 0, 'server_outbound_disabled': json.loads((REPORT / 'server-identity.json').read_text())['outbound_blocked']}


def overflow():
    audits = json.loads((REPORT / 'beijing-runtime-geometry.json').read_text())['audits']
    failures = sorted({(row['width'], row['route'], row['scroll_width']) for row in audits if row['scroll_width'] > row['width']})
    assert not failures, {'overflow_cases': failures, 'reason': 'Source fixed-width geometry is not a responsive waiver; no clamp or hidden overflow was added.'}
    return {'overflow_cases': []}


def visuals():
    data = json.loads((REPORT / 'beijing-visual-comparison.json').read_text())
    assert data['desktop_visual_status'] == 'passed_scoped_four_new_pages'
    rows = [row for row in data['comparisons'] if row['viewport'] == [1920, 992]]
    assert len(rows) == 4
    for row in rows:
        for field in ['source', 'candidate']:
            assert hashlib.sha256((ROOT / row[field + '_screenshot']).read_bytes()).hexdigest() == row[field + '_sha256']
        assert not row['broken_images']
        assert all(item['max_absolute_coordinate_delta'] == 0 for item in row['geometry'].values())
    return {'desktop_matched_pages': 4, 'geometry': 'Exact heading/content/container bounds', 'visual_inspection': data['inspection'], 'responsive_status': data['responsive_acceptance'], 'scope': 'Four added public informational pages only, not whole-site fidelity.'}


def coverage():
    root = json.loads((ROOT / 'coverage-manifest.json').read_text())
    candidate = json.loads((BASE / 'coverage-manifest.json').read_text())
    required = {row['id']: row['status'] for row in root['families']}
    actual = {row['id']: row['status'] for row in candidate['families']}
    assert len(required) == 13 and all(actual[key] == status for key, status in required.items())
    assert actual['corporate-information'] == 'pending'
    assert list(required.values()).count('implemented') == 12 and list(required.values()).count('verified') == 0
    return {'required_families': 13, 'implemented_not_verified': 12, 'verified': 0, 'account_family': required['account-orders-notifications-service'], 'additional_corporate_family': actual['corporate-information'], 'airport_outstanding_subpages': 50}


if __name__ == '__main__':
    for name, function in [('syntax', checks.syntax), ('http_routes', checks.http_routes), ('public_content_fidelity', checks.content_fidelity), ('local_auth_mutation_denials', checks.local_auth_denials), ('additional_local_mutation_negatives', safety_negatives), ('sqlite_search_mutation_persistence', checks.persistence), ('resources_integrity_external_refs', checks.resources), ('browser_route_click_network_console', browser_audits), ('overflow', overflow), ('desktop_visual_four_added_pages', visuals), ('coverage_denominator_preserved', coverage), ('final_double_reset', checks.reset)]:
        checks.check(name, function)
    print(json.dumps({'passed': sum(row['status'] == 'passed' for row in checks.CHECKS), 'failed': sum(row['status'] == 'failed' for row in checks.CHECKS)}))
