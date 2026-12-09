import hashlib
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urljoin

from lxml import html
from prepare_gifts import write_patch

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
NAMES = ['finance-entry-b3-1794255287', 'finance-slide1-b3-1794255287', 'finance-credit-b3-1794255287', 'finance-card-b3-1794255287']


def run():
    target = BASE / 'assets/finance'
    target.mkdir(exist_ok=True)
    mapping = {}
    records = []
    for name in NAMES:
        for record in json.loads((CAPTURES / (name + '.assets.json')).read_text())['assets']:
            if record['kind'] not in ['image', 'font', 'stylesheet'] or record['url'] in mapping:
                continue
            source = Path(record['path'])
            if hashlib.sha256(source.read_bytes()).hexdigest() != record['sha256']:
                raise ValueError('Source hash mismatch')
            local = target / source.name
            shutil.copyfile(source, local)
            mapping[record['url']] = '/' + str(local.relative_to(BASE))
            records.append({**record, 'local_path': str(local.relative_to(BASE))})
    unresolved = set()

    def css(text, parent):
        def replace(match):
            value = match[1].strip().strip(chr(34)).strip(chr(39))
            if value.startswith(('data:', '#')):
                return match[0]
            url = urljoin(parent, value)
            if url in mapping:
                return 'url(' + mapping[url] + ')'
            unresolved.add(url)
            return 'none'
        return re.sub('url[(]([^)]+)[)]', replace, text)

    for record in records:
        if record['kind'] == 'stylesheet':
            write_patch(BASE / record['local_path'], css(Path(record['path']).read_text(), record['url']))
    data = json.loads((CAPTURES / (NAMES[0] + '.json')).read_text())
    root = html.fromstring(data['html'])
    for node in root.xpath('.//script|.//iframe|.//video|.//audio|.//noscript|.//meta[@http-equiv]'):
        node.drop_tree()
    for node in list(root.iter()):
        if not isinstance(node.tag, str):
            continue
        for key in list(node.attrib):
            if key.startswith(('on', 'data-webanything')) or key in ['data-action-id', 'integrity', 'crossorigin', 'srcset', 'ping']:
                del node.attrib[key]
        if node.tag == 'style' and node.text:
            node.text = css(node.text, data['source_url'])
        if node.get('style'):
            node.set('style', css(node.get('style'), data['source_url']))
        if node.tag == 'link':
            url = urljoin(data['source_url'], node.get('href', ''))
            if url in mapping:
                node.set('href', mapping[url])
            else:
                node.drop_tree()
                continue
        if node.get('src'):
            url = urljoin(data['source_url'], node.get('src'))
            if url in mapping:
                node.set('src', mapping[url])
            elif not url.startswith('data:'):
                unresolved.add(url)
                node.attrib.pop('src', None)
        if node.tag == 'a':
            node.attrib.pop('href', None)
            node.attrib.pop('target', None)
    body = root.find('body')
    body.set('data-capture', 'finance-home')
    root.find('head').append(html.Element('link', rel='stylesheet', href='/assets/mirror.css'))
    badge = html.Element('div', attrib={'class': 'sim-label'})
    badge.text = '本地环境 · 非携程官方网站'
    body.append(badge)
    body.append(html.Element('script', src='/assets/mirror.js'))
    body.append(html.Element('script', src='/assets/finance.js'))
    write_patch(BASE / 'templates/capture-finance-home.html', html.tostring(root, encoding='unicode', doctype='<!doctype html>') + chr(10))
    write_patch(BASE / 'finance-asset-provenance.json', json.dumps({'schema_version': 1, 'source_captures': NAMES, 'records': records, 'url_mapping': mapping, 'unresolved_resources': sorted(unresolved), 'media_policy': 'Video elements removed; only source-observed official posters/images retained. No video or audio downloaded.'}, ensure_ascii=False, indent=2) + chr(10))
    print(json.dumps({'assets': len(records), 'unresolved': sorted(unresolved)}))


if __name__ == '__main__':
    run()
