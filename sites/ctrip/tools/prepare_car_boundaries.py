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
NAMES = {'car-domestic-resume-b1': 'car-domestic', 'car-transfer-resume-b1': 'car-transfer', 'car-charter-resume-b1': 'car-charter'}
CAR_ROUTES = {'/zuche/landing': '/cars/rental', '/airport-transfers/landing': '/cars/transfers', '/chartered-online/index': '/cars/charter'}


def write_patch(path, content):
    content = content.rstrip('\n') + '\n'
    previous = path.read_text() if path.exists() else ''
    if previous == content:
        return
    relative = str(path.relative_to(ROOT))
    patch = ''.join(difflib.unified_diff(previous.splitlines(True), content.splitlines(True),
                                       fromfile=relative if path.exists() else '/dev/null', tofile=relative))
    subprocess.run([os.environ.get('APPLY_PATCH_BIN', 'apply_patch')], input=patch, text=True, cwd=ROOT, check=True, capture_output=True)


def run():
    directory = BASE / 'assets/car-boundaries'
    directory.mkdir(exist_ok=True)
    mapping = {}
    for path in sorted(BASE.glob('*provenance.json')):
        if path.name != 'car-boundary-provenance.json':
            mapping.update(json.loads(path.read_text()).get('url_mapping', {}))
    records = []
    for name in NAMES:
        bundle = json.loads((CAPTURES / (name + '.assets.json')).read_text())
        for asset in bundle['assets']:
            host = urlsplit(asset['url']).hostname or ''
            if not host.endswith(('.ctrip.com', '.c-ctrip.com', '.tripcdn.com', '.tripcdn.cn')):
                continue
            if asset['kind'] not in ['image', 'stylesheet', 'font'] or asset['url'] in mapping:
                continue
            source = Path(asset['path'])
            if hashlib.sha256(source.read_bytes()).hexdigest() != asset['sha256']:
                raise ValueError('Asset hash mismatch: ' + str(source))
            local = directory / source.name
            if asset['kind'] != 'stylesheet':
                shutil.copyfile(source, local)
            mapping[asset['url']] = '/' + str(local.relative_to(BASE))
            records.append({**asset, 'local_path': str(local.relative_to(BASE))})
    unresolved = set()

    def css(text, parent):
        def replace(match):
            value = match[1].strip(' \t\r\n\'"')
            if value.startswith(('data:', '#', '/assets/')):
                return match[0]
            resource, separator, fragment = urljoin(parent, value).partition('#')
            if resource in mapping:
                return 'url("' + mapping[resource] + (separator + fragment if separator else '') + '")'
            unresolved.add(resource)
            return 'none'
        return re.sub(r'url\(([^)]+)\)', replace, text)

    for record in records:
        if record['kind'] == 'stylesheet':
            write_patch(BASE / record['local_path'], css(Path(record['path']).read_text(), record['url']))

    def destination(resource):
        parsed = urlsplit(resource)
        if parsed.hostname == 'car.ctrip.com':
            return CAR_ROUTES.get(parsed.path)
        if parsed.hostname == 'bus.ctrip.com' and parsed.path in ['', '/']:
            return '/buses'
        if parsed.hostname == 'ship.ctrip.com' and parsed.path == '/ship':
            return '/ferries'
        if parsed.hostname == 'www.ctrip.com' and parsed.path in ['', '/']:
            return '/'
        families = {'trains.ctrip.com': '/trains', 'flights.ctrip.com': '/flights', 'hotels.ctrip.com': '/hotels'}
        if parsed.hostname in families:
            return families[parsed.hostname]
        if parsed.hostname == 'vacations.ctrip.com' and parsed.path in ['', '/']:
            return '/vacations'
        return None

    captures = []
    for name, state in NAMES.items():
        path = CAPTURES / (name + '.json')
        data = json.loads(path.read_text())
        parent = data['source_url']
        expected_host = 'car.ctrip.com'
        if urlsplit(parent).hostname != expected_host:
            raise ValueError('Wrong captured origin: ' + parent)
        root = html.fromstring(data['html'])
        for node in list(root.iter()):
            if node.tag in ['script', 'iframe', 'noscript', 'next-route-announcer']:
                node.drop_tree()
                continue
            if node.get('id') in ['__next-build-watcher', 'webanything-worker-overlay']:
                node.drop_tree()
                continue
            if node.tag == 'link' and node.get('rel') != 'stylesheet':
                node.drop_tree()
                continue
            for attribute in list(node.attrib):
                if attribute.lower().startswith('on') or attribute in ['data-webanything-worker-id', 'nonce', 'integrity', 'crossorigin', 'srcset']:
                    del node.attrib[attribute]
            if node.tag == 'style' and node.text:
                node.text = css(node.text, parent)
            if node.get('style'):
                node.set('style', css(node.get('style'), parent))
            if node.tag == 'link':
                resource = urljoin(parent, node.get('href', ''))
                if resource in mapping:
                    node.set('href', mapping[resource])
                else:
                    unresolved.add(resource)
                    node.drop_tree()
                    continue
            if node.get('src') and not node.get('src').startswith('data:'):
                resource = urljoin(parent, node.get('src'))
                if resource in mapping:
                    node.set('src', mapping[resource])
                else:
                    unresolved.add(resource)
                    node.attrib.pop('src', None)
            if node.tag == 'a':
                resource = urljoin(parent, node.get('href', ''))
                node.attrib.pop('href', None)
                node.attrib.pop('target', None)
                node.set('data-source-href', resource)
                local = destination(resource)
                if local:
                    node.set('href', local)
                else:
                    node.set('data-out-of-scope', 'true')
            if node.tag == 'form':
                node.attrib.pop('action', None)
            if node.tag == 'input':
                node.attrib.pop('value', None)
        root.set('lang', 'zh-CN')
        body = root.find('body')
        body.set('data-capture', state + '-boundary')
        root.find('head').append(html.Element('link', rel='stylesheet', href='/assets/mirror.css'))
        body.append(html.fromstring('<div class="sim-label">本地环境 · 非携程官方网站</div>'))
        body.append(html.Element('script', src='/assets/mirror.js'))
        write_patch(BASE / 'templates' / ('capture-' + state + '-boundary.html'), html.tostring(root, encoding='unicode', doctype='<!doctype html>') + '\n')
        captures.append({'route_id': name, 'source_url': parent, 'snapshot_sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    report = {'schema_version': 1, 'source_captures': captures, 'records': records,
              'url_mapping': mapping, 'unresolved_resources': sorted(unresolved),
              'grounding': 'Official domestic rental, transfer and charter desktop pages expose QR/app boundaries, not editable search or booking controls. Overseas rental is blank behind blocked source queries and is not represented by an invented local page.',
              'excluded_asset_rule': 'Analytics and all script/audio/video resources are excluded; no source account state is retained.'}
    write_patch(BASE / 'car-boundary-provenance.json', json.dumps(report, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    run()
