import os
import difflib
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from lxml import html

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
NAMES = {
    'gift-entry-b2-1794245129': 'home',
    'gift-electronic-detail-b2-1794245129': 'detail',
    'gift-purchase-error-boundary-b2-1794245129': 'error',
}


def write_patch(path, content):
    previous = path.read_text() if path.exists() else ''
    relative = str(path.relative_to(ROOT))
    lines = difflib.unified_diff(previous.splitlines(True), content.splitlines(True), fromfile=relative if path.exists() else '/dev/null', tofile=relative)
    patch = ''.join(line if line.endswith(chr(10)) else line + chr(10) + chr(92) + ' No newline at end of file' + chr(10) for line in lines)
    if patch:
        subprocess.run([os.environ.get('APPLY_PATCH_BIN', 'apply_patch')], input=patch, text=True, cwd=ROOT, check=True, capture_output=True)


def run():
    target = BASE / 'assets/gifts'
    target.mkdir(exist_ok=True)
    mapping = {}
    for path in BASE.glob('*provenance*.json'):
        if path.name != 'gift-asset-provenance.json':
            mapping.update(json.loads(path.read_text()).get('url_mapping', {}))
    records = []
    for name in [*NAMES, 'gift-electronic-selected-b2-1794245129', 'gift-home-refresh-b3-1794255287']:
        for record in json.loads((CAPTURES / (name + '.assets.json')).read_text())['assets']:
            host = urlsplit(record['url']).hostname or ''
            if not host.endswith(('.ctrip.com', '.c-ctrip.com', '.tripcdn.com', '.tripcdn.cn')):
                continue
            if record['kind'] not in ['image', 'stylesheet', 'font'] or record['url'] in mapping:
                continue
            source = Path(record['path'])
            if hashlib.sha256(source.read_bytes()).hexdigest() != record['sha256']:
                raise ValueError('Asset hash mismatch: ' + str(source))
            local = target / source.name
            shutil.copyfile(source, local)
            mapping[record['url']] = '/' + str(local.relative_to(BASE))
            records.append({**record, 'local_path': str(local.relative_to(BASE))})
    unresolved = set()
    unresolved_links = set()

    def css(text, parent):
        def replace(match):
            value = match[1].strip().strip(chr(34)).strip(chr(39))
            if value == '###':
                return 'none'
            if value.startswith(('data:', '#', '/assets/')):
                return match[0]
            url, separator, fragment = urljoin(parent, value).partition('#')
            if url in mapping:
                return 'url(' + mapping[url] + (separator + fragment if separator else '') + ')'
            unresolved.add(url)
            return 'none'
        return re.sub('url[(]([^)]+)[)]', replace, text)

    for record in records:
        if record['kind'] == 'stylesheet':
            write_patch(BASE / record['local_path'], css(Path(record['path']).read_text(), record['url']))

    def destination(url):
        parsed = urlsplit(url)
        if parsed.hostname == 'www.ctrip.com' and parsed.path in ['', '/']:
            return '/'
        if parsed.hostname == 'lipin.ctrip.com':
            if parsed.path in ['', '/', '/lipinonline/']:
                return '/gifts'
            if parsed.path == '/virtual/471':
                return '/gifts/virtual/471'
        for host, route in [('trains.ctrip.com', '/trains'), ('flights.ctrip.com', '/flights'), ('hotels.ctrip.com', '/hotels'), ('vacations.ctrip.com', '/vacations')]:
            if parsed.hostname == host:
                return route
        return None

    for name, state in NAMES.items():
        data = json.loads((CAPTURES / (name + '.json')).read_text())
        root = html.fromstring(data['html'])
        parent = data['source_url']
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
                if key.startswith(('on', 'data-webanything')) or key in ['data-action-id', 'srcset', 'ping', 'integrity', 'crossorigin']:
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
                original = node.get('href', '')
                source_url = urljoin(parent, original)
                node.attrib.pop('href', None)
                node.attrib.pop('target', None)
                local = destination(source_url) if original else None
                if local:
                    node.set('href', local)
                elif original.startswith('#'):
                    node.set('href', original)
                elif original and not original.startswith('javascript:'):
                    unresolved_links.add(source_url)
                node.set('data-source-href', source_url if original else '')
            if node.tag == 'form':
                node.attrib.pop('action', None)
            if node.tag == 'input':
                node.attrib.pop('value', None)
        body = root.find('body')
        body.set('data-capture', 'gift-' + state)
        root.set('lang', 'zh-CN')
        root.find('head').append(html.Element('link', rel='stylesheet', href='/assets/mirror.css'))
        if state == 'error':
            modal = root.get_element_by_id('messageBox')
            modal.set('role', 'dialog')
            modal.set('aria-modal', 'true')
            modal.set('aria-label', '温馨提示')
        badge = html.Element('div', attrib={'class': 'sim-label'})
        badge.text = '本地环境 · 非携程官方网站'
        body.append(badge)
        body.append(html.Element('script', src='/assets/mirror.js'))
        body.append(html.Element('script', src='/assets/gifts.js'))
        write_patch(BASE / 'templates' / ('capture-gift-' + state + '.html'), html.tostring(root, encoding='unicode', doctype='<!doctype html>') + chr(10))
    write_patch(BASE / 'gift-asset-provenance.json', json.dumps({'schema_version': 1, 'source_captures': list(NAMES), 'records': records, 'url_mapping': mapping, 'unresolved_resources': sorted(unresolved), 'unimplemented_source_links': sorted(unresolved_links)}, ensure_ascii=False, indent=2) + chr(10))
    print(json.dumps({'selected_assets': len(records), 'unresolved_resources': len(unresolved), 'unimplemented_links': len(unresolved_links)}))


if __name__ == '__main__':
    run()
