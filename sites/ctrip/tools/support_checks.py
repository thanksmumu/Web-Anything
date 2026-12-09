import json
import os
import time
import urllib.request
from pathlib import Path

from browser_replay import worker
from color_managed_comparison import compare_screenshots

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
SOURCE = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def run():
    session = worker('open', '--kind', 'candidate', '--url', URL + '/', '--width', '1920', '--height', '992')['session_id']
    steps = []
    comparisons = []
    checks = []
    completed = False

    def audit():
        time.sleep(0.65)
        current = worker('snapshot', session)['url'].replace(URL, '')
        rows = json.load(OPENER.open(URL + '/api/runtime-audit'))
        return [row for row in rows if row['route'] == current and row['width'] == 1920][-1]

    def step(action, target, expected, value=None, source='https://help.ctrip.com/'):
        before = worker('snapshot', session)
        arguments = [session, target]
        if value is not None:
            arguments.append(value)
        worker(action, *arguments)
        time.sleep(0.3)
        after = worker('snapshot', session)
        passed = expected in after.get('body_text', '') or expected in after['url']
        item = {'id': 'support-%02d' % (len(steps) + 1), 'source_route': source, 'local_route': before['url'].replace(URL, ''), 'action': action, 'target': target, 'expected_state': expected, 'status': 'passed' if passed else 'failed'}
        if value is not None:
            item['value'] = value
        steps.append(item)
        if not passed:
            worker('ask', session, 'What prevents this public support workflow step from reaching its expected state?')
            raise AssertionError(item)

    def capture(name, source_name):
        shot = worker('screenshot', session, '--name', 'support-final-' + name + '-b3')
        output = REPORTS / ('support-' + name + '-comparison.png')
        color = compare_screenshots(SOURCE / (source_name + '.source-visible.png'), shot['path'], output)
        row = audit()
        comparisons.append({'name': name, 'source': str((SOURCE / (source_name + '.source-visible.png')).relative_to(ROOT)), 'candidate': shot, 'side_by_side': str(output.relative_to(ROOT)), 'color_management': color, 'status': 'awaiting_visual_inspection', 'audit': row})
        checks.append({'name': name + '_desktop_runtime', 'status': 'passed' if not row['overflow'] and not row['broken_images'] and row['disclosure_count'] == 1 else 'failed', 'audit': row})

    try:
        step('hover', '#header-customer-service', '访问客服中心', source='https://www.ctrip.com/')
        step('click', '#customer-service-menu a', '在线咨询', source='https://www.ctrip.com/')
        capture('service-home', 'account-service-home-b8')
        step('fill', '#m_keyword', '在线咨询', '忘记密码', source='https://kefu.ctrip.com/index')
        step('click', '[id="kefu.Service_searchBtn"]', '个与忘记密码有关的帮助内容', source='https://kefu.ctrip.com/index')
        step('click', 'header.header a[href="/help"]', '快速引导', source='https://help.ctrip.com/searchResult')
        capture('help-home', 'service-help-home-b2-1794361451')
        step('click', '#li_2 a', '快速引导')
        checks.append({'name': 'hotel_faq_tab_selected', 'status': 'passed' if audit().get('support_selected_tab') == 'li_2' else 'failed'})
        step('click', '.fast_guidance_list:first-child a:nth-of-type(2)', '常见问题')
        capture('guide-boundary', 'service-help-guide-boundary-b3-1794375851')
        step('click', 'header.header a[href="/help"]', '快速引导')
        step('click', '#main_nav section:first-child > a', '密码查询')
        checks.append({'name': 'category_expanded', 'status': 'passed' if '会员服务' in audit().get('support_expanded_categories', []) else 'failed'})
        step('click', '#main_nav section:first-child > a', '快速引导')
        checks.append({'name': 'category_collapsed', 'status': 'passed' if not audit().get('support_expanded_categories') else 'failed'})
        step('click', '.hot_search a:nth-of-type(2)', '个与忘记密码有关的帮助内容')
        step('fill', '#m_keyword', '个与忘记密码有关的帮助内容', '')
        step('click', '.m_search .submit', '有关的帮助内容。')
        capture('empty-search', 'service-help-empty-search-b2-1794361451')
        step('click', 'header.header a[href="/help"]', '快速引导')
        step('press', 'body', '有关的帮助内容。', 'Alt+ArrowLeft')
        step('press', 'body', '快速引导', 'Alt+ArrowRight')
        step('fill', '#m_keyword', '快速引导', '忘记密码')
        step('press', '#m_keyword', '个与忘记密码有关的帮助内容', 'Enter')
        step('click', 'header.header a[href="/help"]', '快速引导')
        logs = worker('logs', session)
        failures = [row for row in logs['requests'] if row.get('status', 0) >= 400]
        external = [row for row in logs['requests'] if not row['url'].startswith(URL)]
        checks.append({'name': 'support_resources_console_network', 'status': 'passed' if not failures and not external and not logs['console_errors'] and not logs['blocked_requests'] else 'failed', 'http_failures': failures, 'external_requests': external, 'console_errors': logs['console_errors'], 'blocked_requests': logs['blocked_requests']})
        (REPORTS / 'support-browser-logs.json').write_text(json.dumps(logs, ensure_ascii=False, indent=2) + chr(10))
        completed = True
    finally:
        worker('close', session)
        report = {'schema_version': 1, 'status': 'passed' if completed and steps and all(row['status'] == 'passed' for row in steps + checks) else 'failed', 'scope': 'Public service menu, keyword zero results, FAQ tab, representative blocked guide category, return/history and keyboard search only. Not full customer-service control acceptance.', 'steps': steps, 'checks': checks, 'comparisons': comparisons}
        (REPORTS / 'support-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10))
    print(json.dumps({'status': report['status'], 'steps': len(steps), 'checks': len(checks)}))


if __name__ == '__main__':
    run()
