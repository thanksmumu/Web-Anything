import hashlib
import json
import re
import shutil
import subprocess
from copy import deepcopy
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from lxml import html


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
NAMES = {
    'vacation-home-settled-b1': 'home',
    'vacation-shanghai-results-b3': 'results',
    'vacation-tour-detail-b3': 'detail',
    'vacation-availability-selected-b1': 'selected',
    'vacation-safe-review-b1': 'review',
}


def write_patch(path, content):
    relative = path.relative_to(ROOT)
    if path.exists():
        previous = path.read_text()
        if previous == content:
            return
        patch = '*** Begin Patch\n*** Update File: ' + str(relative) + '\n@@\n'
        patch += ''.join('-' + line + '\n' for line in previous.splitlines())
    else:
        patch = '*** Begin Patch\n*** Add File: ' + str(relative) + '\n'
    patch += ''.join('+' + line + '\n' for line in content.splitlines())
    subprocess.run(['apply_patch'], input=patch + '*** End Patch\n', text=True, cwd=ROOT, check=True, capture_output=True)


def run():
    target = BASE / 'assets/vacations'
    target.mkdir(exist_ok=True)
    mapping = {}
    for path in BASE.glob('*provenance.json'):
        if path.name != 'vacation-asset-provenance.json':
            mapping.update(json.loads(path.read_text()).get('url_mapping', {}))
    records = []
    supplemental = ['vacation-home-b3', 'vacation-detail-assets-b1', 'vacation-review-assets-b1', 'vacation-review-assets-final-b1', 'vacation-repair-detail-b2', 'vacation-repair-selected-b2', 'vacation-repair-reviews-b2']
    for name in [*NAMES, *supplemental]:
        bundle = json.loads((CAPTURES / (name + '.assets.json')).read_text())
        for asset in bundle['assets']:
            host = urlsplit(asset['url']).hostname or ''
            if not host.endswith(('.ctrip.com', '.c-ctrip.com', '.tripcdn.com', '.tripcdn.cn', '.bdimg.com', '.baidu.com')):
                continue
            if asset['kind'] not in ['image', 'stylesheet', 'font'] or asset['url'] in mapping:
                continue
            source = Path(asset['path'])
            if hashlib.sha256(source.read_bytes()).hexdigest() != asset['sha256']:
                raise ValueError('Asset hash mismatch: ' + str(source))
            local = target / source.name
            shutil.copyfile(source, local)
            mapping[asset['url']] = '/' + str(local.relative_to(BASE))
            records.append({**asset, 'local_path': str(local.relative_to(BASE))})
    unresolved = set()

    def css(text, parent):
        def replace(match):
            value = match[1].strip(' \t\r\n\'"')
            if value.startswith(('data:', '#', '/assets/')):
                return match[0]
            url, separator, fragment = urljoin(parent, value).partition('#')
            if url in mapping:
                return 'url("' + mapping[url] + (separator + fragment if separator else '') + '")'
            unresolved.add(url)
            return 'none'
        return re.sub(r'url\(([^)]+)\)', replace, text)

    for record in records:
        if record['kind'] == 'stylesheet':
            write_patch(BASE / record['local_path'], css(Path(record['path']).read_text(), record['url']))

    def destination(url):
        parsed = urlsplit(url)
        if parsed.hostname == 'www.ctrip.com' and parsed.path == '/':
            return '/'
        if parsed.hostname == 'vacations.ctrip.com':
            if parsed.path in ['', '/']:
                return '/vacations'
            if '3541461' in parsed.path:
                return '/vacations/detail/p3541461'
            if parsed.path == '/list/whole/sc2.html':
                return '/vacations/results?destination=%E4%B8%8A%E6%B5%B7'
        if parsed.hostname == 'trains.ctrip.com':
            return '/trains'
        if parsed.hostname == 'flights.ctrip.com':
            return '/flights'
        if parsed.hostname == 'hotels.ctrip.com':
            return '/hotels'
        return None

    for name, state in NAMES.items():
        data = json.loads((CAPTURES / (name + '.json')).read_text())
        root = html.fromstring(data['html'])
        parent = data['source_url']
        if state == 'home':
            anonymous = json.loads((CAPTURES / 'vacation-geometry-desktop-resume-20261114.json').read_text())
            account = root.get_element_by_id('hp_nfes_accountbar')
            anonymous_root = html.fromstring(anonymous['html'])
            account.getparent().replace(account, deepcopy(anonymous_root.get_element_by_id('hp_nfes_accountbar')))
        if state == 'selected':
            reviews = html.fromstring(json.loads((CAPTURES / 'vacation-repair-reviews-b2.json').read_text())['html'])
            selector = '//*[contains(concat(" ", @class, " "), " ct-review-list-res ")]'
            current = root.xpath(selector)[0]
            current.getparent().replace(current, deepcopy(reviews.xpath(selector)[0]))
        if state == 'detail':
            selected = html.fromstring(json.loads((CAPTURES / 'vacation-availability-selected-b1.json').read_text())['html'])
            for selector in ['//*[@data-testid="test_mainpricebox"]', '//*[@data-testid="test_imagebox"]']:
                current = root.xpath(selector)[0]
                current.getparent().replace(current, deepcopy(selected.xpath(selector)[0]))
            for coupon in root.xpath('//*[@data-testid="test_price_sale"]'):
                coupon.drop_tree()
        for node in root.xpath('.//script|.//iframe|.//video|.//audio|.//noscript|.//meta[@http-equiv]'):
            node.drop_tree()
        for node in list(root.iter()):
            if not isinstance(node.tag, str):
                continue
            for variant in node.get('srcset', '').split(','):
                variant_url = urljoin(parent, variant.strip().split(' ')[0])
                if urljoin(parent, node.get('src', '')) not in mapping and variant_url in mapping:
                    node.set('src', variant_url)
                    break
            for key in list(node.attrib):
                if key.startswith('on') or key.startswith('data-webanything') or key in ['data-action-id', 'srcset', 'ping', 'integrity', 'crossorigin']:
                    del node.attrib[key]
            if node.tag == 'style' and node.text:
                node.text = css(node.text, parent)
            if node.get('style'):
                node.set('style', css(node.get('style'), parent))
            if node.tag == 'link':
                resource = urljoin(parent, node.get('href', ''))
                if resource in mapping:
                    node.set('href', mapping[resource])
                else:
                    node.drop_tree()
                    continue
            if node.get('src'):
                resource = urljoin(parent, node.get('src'))
                if resource.startswith('data:'):
                    continue
                if resource in mapping:
                    node.set('src', mapping[resource])
                else:
                    unresolved.add(resource)
                    node.attrib.pop('src', None)
            if node.tag == 'a':
                source_url = urljoin(parent, node.get('href', ''))
                node.attrib.pop('href', None)
                node.attrib.pop('target', None)
                local = destination(source_url)
                if local:
                    node.set('href', local)
                node.set('data-source-href', source_url)
            if node.tag == 'form':
                node.attrib.pop('action', None)
            if node.tag == 'input' and node.get('type') == 'hidden':
                node.attrib.pop('value', None)
        body = root.find('body')
        if state == 'detail':
            values = {'请选择线路': 'A线：20成人小团赠游船+头等舱巴士', '请选择成人数': '2', '请选择儿童数': '0'}
            for element in root.xpath('//input[@aria-label]'):
                if element.get('aria-label') in values:
                    element.set('value', values[element.get('aria-label')])
        body.set('data-capture', 'vacation-' + state)
        root.set('lang', 'zh-CN')
        root.find('head').append(html.Element('link', rel='stylesheet', href='/assets/mirror.css'))
        body.append(html.fromstring('<div class="sim-label">本地环境 · 非携程官方网站</div>'))
        body.append(html.Element('script', src='/assets/mirror.js'))
        body.append(html.Element('script', src='/assets/vacations.js'))
        write_patch(BASE / 'templates' / ('capture-vacation-' + state + '.html'), html.tostring(root, encoding='unicode', doctype='<!doctype html>') + '\n')
    write_patch(BASE / 'vacation-asset-provenance.json', json.dumps({'schema_version': 1, 'source_captures': [*NAMES, *supplemental], 'module_refresh': {'selected_public_reviews': 'vacation-repair-reviews-b2', 'detail_promotion_and_images': 'vacation-availability-selected-b1'}, 'records': records, 'url_mapping': mapping, 'unresolved_resources': sorted(unresolved)}, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    run()
