import json
from pathlib import Path

from lxml import html

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
EVIDENCE = 'evidence/browser-worker/authorized-browser-export/routes/'
manifest = json.loads((BASE / 'coverage-manifest.json').read_text())
capture = json.loads((ROOT / EVIDENCE / 'sitewide-hotel-entry.json').read_text())
tree = html.fromstring(capture['html'])
graph = []
family_labels = {
    'global-shell-home': ['酒店'],
    'hotels': ['酒店'],
    'flights': ['机票'],
    'trains': ['火车票'],
    'vacation-packages': ['旅游'],
    'attractions-tickets-activities': ['门票·活动'],
    'bus-ferry-other-transport': ['汽车·船票'],
    'car-services-rental': ['用车'],
    'guides-destinations-map': ['攻略·景点', '旅游地图'],
    'ai-itinerary-assistant': ['AI行程助手'],
    'shopping-gift-membership': ['全球购', '礼品卡', '老友会'],
    'finance-business-travel': ['携程金融', '企业商旅'],
    'account-orders-notifications-service': [],
    'corporate-information': ['关于携程'],
}
for button in tree.xpath('//button[contains(@aria-label,"打开菜单")]'):
    label = button.get('aria-label').split(' 按')[0]
    links = [{'label': anchor.text_content().strip(), 'source_url': 'https:' + anchor.get('href').strip() if anchor.get('href', '').strip().startswith('//') else anchor.get('href')} for anchor in button.getparent().xpath('.//a')]
    graph.append({'label': label, 'source_route': 'https://www.ctrip.com/', 'target': 'button[aria-label="' + button.get('aria-label') + '"]', 'children': links, 'source_evidence': EVIDENCE + 'sitewide-hotel-entry.json'})
manifest['route_control_graph'] = graph
if not any(family['id'] == 'corporate-information' for family in manifest['families']):
    manifest['families'].append({'id': 'corporate-information', 'required': True, 'status': 'pending'})
manifest['discovered_additional_families'] = ['corporate-information']
states = ['entry_global_navigation', 'search_validation', 'loading', 'empty', 'error', 'populated_results', 'authorization_boundary', 'filters_sort_pagination', 'detail', 'selection_price_dialogs', 'safe_review', 'desktop_visual_1920x992', 'responsive_visual', 'interaction_replay']
for family in manifest['families']:
    family['status'] = 'pending'
    family['global_navigation_controls'] = [item for item in graph if item['label'] in family_labels[family['id']]]
    family['entry_routes'] = [child['source_url'] for item in family['global_navigation_controls'] for child in item['children']]
    family['required_states'] = {state: {'status': 'pending', 'source_evidence': [], 'candidate_routes': [], 'interaction_checks': []} for state in states}
    family['candidate_routes'] = []
    family['limitations'] = ['Family-wide acceptance has not passed. Navigation inventory alone is not implementation.']
    family['exclusion_rule'] = 'Inventory records, dates, advertisements, and personalized recommendations are unbounded; representative reusable templates remain required. No required state is waived.'
    if family['id'] in ('global-shell-home', 'flights', 'trains'):
        family['inherited'] = True
        family['limitations'].append('Imported transport baseline retained; previous source-fidelity claims are not accepted without fresh checks.')
    if family['id'] == 'global-shell-home':
        family['entry_routes'] = ['https://www.ctrip.com/']
        family['candidate_routes'] = ['/']
        family['status'] = 'implemented'
    if family['id'] == 'trains':
        family['candidate_routes'] = ['/trains', '/trains/results', '/select', '/passenger', '/review', '/orders']
        family['status'] = 'implemented'
        family['limitations'].append('Passenger/review, local orders and refund state machine are fictional inherited workflows, not evidence of observed private upstream presentation.')
    if family['id'] == 'flights':
        family['candidate_routes'] = ['/flights', '/flights/results']
        family['status'] = 'implemented'
        family['limitations'].append('Imported result/fare/review presentation remains incompletely source-grounded.')
    if family['id'] == 'vacation-packages':
        family['source_evidence'] = [EVIDENCE + 'sitewide-vacation-entry.json', EVIDENCE + 'sitewide-vacation-entry.source-visible.png']
        family['required_states']['entry_global_navigation']['status'] = 'captured'
        family['required_states']['entry_global_navigation']['source_evidence'] = family['source_evidence']
        family['limitations'].append('Landing captured after navigation inventory; no local vacation landing or workflow is claimed.')
    if family['id'] == 'hotels':
        family['status'] = 'implemented'
        family['entry_routes'] = ['https://www.ctrip.com/', 'https://hotels.ctrip.com/hotels/list', 'https://hotels.ctrip.com/hotels/15330994.html', 'https://hotels.ctrip.com/hotels/6245432.html']
        family['candidate_routes'] = ['/hotels', '/hotels/results', '/hotels/15330994', '/hotels/6245432']
        family['source_evidence'] = [EVIDENCE + name + '.json' for name in ['sitewide-hotel-entry', 'sitewide-hotel-results', 'sitewide-hotel-detail', 'sitewide-hotel-first-detail', 'sitewide-hotel-room-dialog', 'sitewide-hotel-sort', 'sitewide-hotel-dates', 'sitewide-hotel-guests']]
        for state, names, routes in [
            ('entry_global_navigation', ['sitewide-hotel-entry'], ['/hotels']),
            ('populated_results', ['sitewide-hotel-results'], ['/hotels/results']),
            ('detail', ['sitewide-hotel-detail', 'sitewide-hotel-first-detail'], ['/hotels/15330994', '/hotels/6245432']),
            ('selection_price_dialogs', ['sitewide-hotel-room-dialog', 'sitewide-hotel-guests', 'sitewide-hotel-dates'], ['/hotels', '/hotels/15330994']),
            ('filters_sort_pagination', ['sitewide-hotel-sort'], ['/hotels/results']),
        ]:
            family['required_states'][state] = {'status': 'implemented', 'source_evidence': [EVIDENCE + name + '.json' for name in names], 'candidate_routes': routes, 'interaction_checks': []}
        family['limitations'] = ['Hotel family is not verified: full filter/map/booking/review/empty/error/control closure and responsive acceptance remain incomplete.', 'Only two exact captured property details are implemented; other inventory cards are not accepted as completed click-through.', 'No hotel checkout or private guest/contact content was captured, and no invented hotel pre-booking review is presented.', 'Asset and visual acceptance must inspect the captured public surfaces; unresolved CSS references are retained in hotel-asset-provenance.json.']
    if family['id'] == 'account-orders-notifications-service':
        family['candidate_routes'] = ['/signin', '/orders', '/orders/<id>', '/orders/<id>/refund']
        family['privacy_rule'] = 'Only public login/structural presentation and deterministic fictional local state; never capture private account, passenger, order, notification or payment contents.'
manifest['status'] = 'incomplete'
manifest['continuation_audit'] = {'prior_result_found': False, 'repair_package_found': False, 'first_incomplete_gate': 'required product coverage beyond imported transport baseline', 'source_viewport': {'width': 1920, 'height': 992}, 'independent_verifier': 'next_controller_stage_not_invoked'}
payload = json.dumps(manifest, ensure_ascii=False, indent=2) + '\n'
(BASE / 'coverage-manifest.json').write_text(payload)
(ROOT / 'coverage-manifest.json').write_text(payload)
print('Wrote matching manifests with', len(manifest['families']), 'families and', len(graph), 'first-class navigation controls')
