import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urljoin

from lxml import etree, html


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
ASSETS = BASE / 'assets/guides'


def write_patch(path, content):
    relative = path.relative_to(ROOT)
    if path.exists():
        before = path.read_text()
        if before == content:
            return
        patch = '*** Begin Patch\n*** Update File: ' + str(relative) + '\n@@\n'
        patch += ''.join('-' + line + '\n' for line in before.splitlines())
    else:
        patch = '*** Begin Patch\n*** Add File: ' + str(relative) + '\n'
    patch += ''.join('+' + line + '\n' for line in content.splitlines())
    subprocess.run(['apply_patch'], input=patch + '*** End Patch\n', text=True, cwd=ROOT, check=True, capture_output=True)


def run():
    ASSETS.mkdir(exist_ok=True)
    mapping = {}
    for path in BASE.glob('*provenance.json'):
        if path.name == 'global-search-asset-provenance.json':
            continue
        mapping.update(json.loads(path.read_text()).get('url_mapping', {}))
    records = []
    names = ['global-search-shanghai-popup-b3', 'global-search-shanghai-guide-b3', 'global-search-shanghai-disney-b3', 'global-search-shanghai-disney-hero-b3']
    for name in names:
        bundle = json.loads((CAPTURES / (name + '.assets.json')).read_text())
        for asset in bundle['assets']:
            source = Path(asset['path'])
            if asset['url'] in mapping or asset['kind'] not in ['image', 'stylesheet', 'font']:
                continue
            target = ASSETS / source.name
            shutil.copyfile(source, target)
            mapping[asset['url']] = '/' + str(target.relative_to(BASE))
            records.append({**asset, 'local_path': str(target.relative_to(BASE))})

    for url, local_path in list(mapping.items()):
        if any(stem in url for stem in ['1wx4m12000nhf35gt302D', '1wx0q12000nhf1wd43E64']):
            mapping[url.replace('_W_1920_1080', '_W_2048_1536')] = local_path

    unresolved = set()

    def css(text, parent):
        def replace(match):
            value = match[1].strip(' \t\r\n\'"')
            if value.startswith(('data:', '#')):
                return match[0]
            url = urljoin(parent, value)
            base_url, separator, fragment = url.partition('#')
            if base_url in mapping:
                return 'url("' + mapping[base_url] + (separator + fragment if separator else '') + '")'
            unresolved.add(url)
            return 'none'
        return re.sub(r'url\(([^)]+)\)', replace, text)

    for record in records:
        if record['kind'] == 'stylesheet':
            write_patch(BASE / record['local_path'], css(Path(record['path']).read_text(), record['url']))

    def clean(root, parent):
        for node in root.xpath('.//script|.//iframe|.//video|.//audio|.//noscript|.//meta[@http-equiv]'):
            node.drop_tree()
        for node in list(root.iter()):
            if not isinstance(node.tag, str):
                continue
            source_variants = node.get('srcset', '').split(',')
            for variant in source_variants:
                variant_url = urljoin(parent, variant.strip().split(' ')[0])
                original_url = urljoin(parent, node.get('src', ''))
                if original_url not in mapping and variant_url in mapping:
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
                url = urljoin(parent, node.get('href', ''))
                if url in mapping:
                    node.set('href', mapping[url])
                else:
                    node.drop_tree()
                    continue
            if node.get('src'):
                url = urljoin(parent, node.get('src'))
                if url in mapping:
                    node.set('src', mapping[url])
                else:
                    unresolved.add(url)
                    node.attrib.pop('src', None)
            if node.tag == 'a':
                original = urljoin(parent, node.get('href', ''))
                node.attrib.pop('target', None)
                node.attrib.pop('href', None)
                node.set('data-source-href', original)
                if original.rstrip('/') == 'https://www.ctrip.com':
                    node.set('href', '/')
                elif 'trains.ctrip.com' in original:
                    node.set('href', '/trains')
                elif 'flights.ctrip.com' in original:
                    node.set('href', '/flights')
                elif 'hotels.ctrip.com' in original:
                    node.set('href', '/hotels')
                elif 'passport.ctrip.com' in original or '/members/' in original:
                    node.set('href', '/signin')
                elif 'my.ctrip.com' in original:
                    node.set('href', '/orders')
                elif 'you.ctrip.com/place/shanghai2' in original or original.rstrip('/') == 'https://you.ctrip.com/place':
                    node.set('href', '/guides/shanghai')
                elif 'you.ctrip.com/sight/shanghai2/1412255.html' in original:
                    node.set('href', '/guides/shanghai/disneyland')
        return root

    popup_data = json.loads((CAPTURES / (names[0] + '.json')).read_text())
    popup = html.fromstring(popup_data['html']).get_element_by_id('_allSearchResult')
    clean(popup, popup_data['source_url'])
    popup.set('style', 'display:none')
    history = popup.xpath('.//*[@id="_search_history_upper"]')
    for node in history:
        node.addprevious(etree.Comment('GLOBAL_HISTORY_START'))
        node.addnext(etree.Comment('GLOBAL_HISTORY_END'))
    content = html.tostring(popup, encoding='unicode').replace('<!--GLOBAL_HISTORY_START-->', '{% if global_search_has_history %}').replace('<!--GLOBAL_HISTORY_END-->', '{% endif %}')
    write_patch(BASE / 'templates/global-search-shanghai.html', content + '\n')
    history_data = json.loads((CAPTURES / 'global-search-empty-history-b2.json').read_text())
    history_popup = html.fromstring(history_data['html']).get_element_by_id('_allSearchResult')
    clean(history_popup, history_data['source_url'])
    history_popup.set('style', 'display:none')
    write_patch(BASE / 'templates/global-search-history.html', html.tostring(history_popup, encoding='unicode') + '\n')
    for capture, template, state in [
        (names[1], 'capture-shanghai-guide.html', 'shanghai-guide'),
        (names[2], 'capture-shanghai-disneyland.html', 'shanghai-disneyland'),
    ]:
        guide_data = json.loads((CAPTURES / (capture + '.json')).read_text())
        guide = clean(html.fromstring(guide_data['html']), guide_data['source_url'])
        body = guide.find('body')
        body.set('data-capture', state)
        guide.find('head').append(html.Element('link', rel='stylesheet', href='/assets/mirror.css'))
        body.append(html.fromstring('<div class="sim-label">WebAnything 本地模拟 · 非携程官方 · 虚构票价与订单</div>'))
        body.append(html.Element('script', src='/assets/mirror.js'))
        write_patch(BASE / 'templates' / template, html.tostring(guide, encoding='unicode', doctype='<!doctype html>') + '\n')
    write_patch(BASE / 'global-search-asset-provenance.json', json.dumps({'schema_version': 1, 'records': records, 'url_mapping': mapping, 'source_captures': names + ['global-search-empty-history-b2'], 'unresolved_resources': sorted(unresolved)}, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    run()
