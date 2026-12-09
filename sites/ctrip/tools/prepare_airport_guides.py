import difflib
import hashlib
import json
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from lxml import html

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
EVIDENCE = ROOT / 'evidence/reconstruction-1123/airport-guides'
ASSETS = BASE / 'assets/airport-guides'
CODES = ['sha', 'pvg', 'pek', 'pkx', 'can', 'szx', 'ctu', 'hgh', 'wuh', 'xiy', 'ckg', 'tao', 'csx', 'nkg', 'xmn', 'kmg', 'dlc', 'tsn', 'cgo', 'syx']
NAMES = ['airport-guides-1123-list'] + ['airport-guide-' + code + '-1123-home' for code in CODES] + ['airport-guide-sha-1123-introduction-confirmed'] + ['airport-guide-' + code + '-1123-' + suffix for code in ['sha', 'pvg'] for suffix in ['jichangjiaotong', 'jichangdianhua']] + ['airport-guide-pvg-1123-jichangjianjie']


def patch(path, text):
    from prepare_gifts import write_patch
    write_patch(path, text)


def normalize(value, parent):
    return urljoin(parent, value.strip(' \t\r\n\'"'))


def run():
    ASSETS.mkdir(exist_ok=True)
    EVIDENCE.mkdir(exist_ok=True)
    mapping = {}
    for path in BASE.glob('*provenance*.json'):
        data = json.loads(path.read_text())
        for url, local in data.get('url_mapping', {}).items():
            if (BASE / local.lstrip('/')).exists():
                mapping[url] = local
    previous = BASE / "airport-guide-provenance.json"
    records = json.loads(previous.read_text()).get("records", []) if previous.exists() else []
    texts = []
    captures = {}
    for name in NAMES:
        data = json.loads((CAPTURES / (name + '.json')).read_text())
        captures[name] = data
        texts.append((data['html'], data['source_url']))
        for asset in json.loads((CAPTURES / (name + '.assets.json')).read_text())['assets']:
            if asset['kind'] not in ['image', 'stylesheet', 'font']:
                continue
            source = Path(asset['path'])
            if hashlib.sha256(source.read_bytes()).hexdigest() != asset['sha256']:
                raise ValueError('Source asset hash mismatch')
            if asset['url'] not in mapping:
                local = ASSETS / source.name
                shutil.copyfile(source, local)
                mapping[asset['url']] = '/' + str(local.relative_to(BASE))
                records.append({**asset, 'local_path': str(local.relative_to(BASE))})
            if asset['kind'] == 'stylesheet':
                texts.append((source.read_text(), asset['url']))
    needed = set()
    for text, parent in texts:
        for value in re.findall(r'url\(([^)]+)\)', text) + re.findall(r'(?:src|href)=["\']([^"\']+)["\']', text):
            if value.strip(' \t\'"').startswith(('data:', '#')):
                continue
            url = normalize(value, parent)
            parsed = urlsplit(url)
            if parsed.hostname and parsed.hostname.endswith(('ctrip.com', 'c-ctrip.com', 'tripcdn.com')) and re.search(r'\.(png|jpe?g|gif|svg|webp|ico|woff2?|ttf|eot)(\?|$)', url, re.I) and url not in mapping:
                needed.add(url)
    for url in sorted(needed):
        request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                payload = response.read(1500001)
                content_type = response.headers.get_content_type()
            if len(payload) > 1500000 or not (content_type.startswith(('image/', 'font/')) or content_type in ['application/octet-stream', 'application/font-woff', 'application/vnd.ms-fontobject']):
                raise ValueError('Non-image/font or oversized resource')
            filename = hashlib.sha256(url.encode()).hexdigest()[:24] + Path(urlsplit(url).path).suffix
            source = EVIDENCE / filename
            source.write_bytes(payload)
            local = ASSETS / filename
            shutil.copyfile(source, local)
            mapping[url] = '/' + str(local.relative_to(BASE))
            records.append({'url': url, 'kind': 'font' if filename.endswith(('woff', 'ttf', 'eot', 'woff2')) else 'image', 'bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest(), 'path': str(source.relative_to(ROOT)), 'local_path': str(local.relative_to(BASE))})
        except Exception as error:
            records.append({'url': url, 'status': 'unavailable', 'error': str(error)})
    unresolved = set()

    def css(text, parent):
        def replace(match):
            value = match[1].strip(' \t\r\n\'"')
            if value.startswith(('data:', '#')):
                return match[0]
            url = normalize(value, parent)
            if url in mapping:
                return 'url("' + mapping[url] + '")'
            unresolved.add(url)
            return 'none'
        return re.sub(r'url\(([^)]+)\)', replace, text)

    for asset in records:
        if asset.get('kind') == 'stylesheet':
            patch(BASE / asset['local_path'], css(Path(asset['path']).read_text(), asset['url']))
    route_mapping = {'https://flights.ctrip.com/booking/airport-guides.html': '/flights/airports'}
    for name, data in captures.items():
        source_url = data['source_url']
        if name != 'airport-guides-1123-list':
            route_mapping[source_url] = '/flights/airports/' + source_url.split('/airport-', 1)[1]
    aliases = {'pudong': 'pvg', 'hongqiao': 'sha', 'shoudu': 'pek', 'daxing': 'pkx', 'baiyun': 'can', 'baoan': 'szx', 'xiaoshan': 'hgh', 'tianhe': 'wuh', 'jiangbei': 'ckg', 'xianyang': 'xiy', 'shuangliu': 'ctu', 'jiaodong': 'tao', 'huanghua': 'csx', 'lukou': 'nkg', 'gaoqi': 'xmn', 'zhoushuizi': 'dlc', 'binhai': 'tsn', 'xinzheng': 'cgo', 'fenghuang': 'syx'}
    for alias, code in aliases.items():
        route_mapping["http://flights.ctrip.com/booking/airport-" + alias + "/"] = "/flights/airports/" + code
    common = {'https://www.ctrip.com/': '/', 'https://www.ctrip.com': '/', 'https://flights.ctrip.com/': '/flights', 'https://flights.ctrip.com/online/channel/domestic': '/flights', 'https://trains.ctrip.com/': '/trains'}
    gaps = []
    pages = []
    for name, data in captures.items():
        source_url = data['source_url']
        document = html.fromstring(data['html'])
        for node in document.xpath('//script|//iframe|//video|//audio|//noscript|//meta[@http-equiv]'):
            node.drop_tree()
        for node in document.iter():
            if not isinstance(node.tag, str):
                continue
            for key in list(node.attrib):
                if key.startswith(('on', 'data-webanything')) or key in ['integrity', 'crossorigin', 'srcset', 'ping']:
                    del node.attrib[key]
            if node.tag == 'style' and node.text:
                node.text = css(node.text, source_url)
            if node.get('style'):
                node.set('style', css(node.get('style'), source_url))
            if node.tag == 'link':
                url = normalize(node.get('href', ''), source_url)
                if url in mapping:
                    node.set('href', mapping[url])
                else:
                    node.drop_tree()
                    continue
            if node.get('src'):
                url = normalize(node.get('src'), source_url)
                if url in mapping:
                    node.set('src', mapping[url])
                elif not url.startswith('data:'):
                    unresolved.add(url)
                    node.attrib.pop('src', None)
            if node.tag == 'a':
                value = node.get('href')
                if value:
                    url = normalize(value, source_url)
                    local = route_mapping.get(url) or common.get(url)
                    if local:
                        node.set('href', local)
                    elif value.startswith('#'):
                        pass
                    else:
                        node.set('data-source-href', url)
                        node.attrib.pop('href', None)
                        gaps.append({'page': name, 'label': node.text_content().strip(), 'source_url': url})
                    node.attrib.pop('target', None)
        document.set('lang', 'zh-CN')
        body = document.find('body')
        body.set('data-capture', 'airport-guides' if name == 'airport-guides-1123-list' else 'airport-guide-detail')
        head = document.find('head')
        head.append(html.Element('link', rel='stylesheet', href='/assets/mirror.css'))
        badge = html.Element('div', attrib={'class': 'sim-label'})
        badge.text = '本地环境 · 非携程官方网站'
        body.append(badge)
        body.append(html.Element('script', src='/assets/mirror.js'))
        body.append(html.Element('script', src='/assets/airport-guides.js'))
        template = 'capture-' + name + '.html'
        patch(BASE / 'templates' / template, html.tostring(document, encoding='unicode', doctype='<!doctype html>') + '\n')
        pages.append({'source_route': source_url, 'local_route': route_mapping[source_url], 'template': template, 'source_capture': str((CAPTURES / (name + '.json')).relative_to(ROOT))})
    provenance = {'schema_version': 1, 'source_captures': NAMES, 'pages': pages, 'records': records, 'url_mapping': {record['url']: mapping[record['url']] for record in records if 'local_path' in record}, 'unresolved_resources': sorted(unresolved), 'unplayable_links': gaps}
    patch(BASE / 'airport-guide-provenance.json', json.dumps(provenance, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'pages': len(pages), 'new_assets': len(records), 'unresolved': sorted(unresolved), 'unplayable_links': len(gaps)}))


if __name__ == '__main__':
    run()
