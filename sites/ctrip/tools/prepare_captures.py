import concurrent.futures
import hashlib
import json
import re
import shutil
import urllib.parse
import urllib.request
from pathlib import Path

from lxml import html

BASE = Path(__file__).resolve().parents[1]
EVIDENCE = BASE.parents[1] / 'evidence'
CAPTURE = EVIDENCE / 'browser-worker/authorized-browser-export'
OFFICIAL = EVIDENCE / 'official-assets'
OFFICIAL.mkdir(exist_ok=True)
ASSETS = BASE / 'assets/official'
ASSETS.mkdir(exist_ok=True)
mapping = {}
records = []
texts = []
roots = {}


def normalize(url, parent='https://www.ctrip.com/'):
    return urllib.parse.urljoin(parent, url.strip(' \t\r\n\'"'))


def allowed(url):
    parsed = urllib.parse.urlparse(url)
    return parsed.scheme == 'https' and any(parsed.hostname.endswith(suffix) for suffix in ('.ctrip.com', '.c-ctrip.com', '.tripcdn.com')) and not any(term in url for term in ('/bee/', '/collect', '/hm.gif', 'placeholder', 'video', '.mp4', '.m3u8', '.mp3'))


for name in ['home', 'train-home', 'train-results', 'train-auth-boundary']:
    data = json.loads((CAPTURE / f'routes/{name}.json').read_text())
    roots[name] = html.fromstring(data['html'])
    texts.append((data['html'], data['source_url']))
    bundle = json.loads((CAPTURE / f'routes/{name}.assets.json').read_text())
    for asset in bundle['assets']:
        url = normalize(asset['url'])
        if not allowed(url):
            continue
        source = Path(asset['path'])
        if not source.exists():
            continue
        local = ASSETS / source.name
        shutil.copyfile(source, local)
        mapping[url] = '/assets/official/' + source.name
        records.append({**asset, 'local_path': str(local.relative_to(BASE))})
        if asset['kind'] == 'stylesheet':
            texts.append((source.read_text(), url))

pending = set()
for text, parent in texts:
    urls = re.findall(r'url\(([^)]+)\)', text)
    urls += re.findall(r'(?:src|href)=["\']([^"\']+)["\']', text)
    for value in urls:
        if value.lstrip(' "\'').startswith('data:'):
            continue
        url = normalize(value, parent).split('#')[0]
        if allowed(url) and url not in mapping and re.search(r'\.(?:png|jpg|jpeg|webp|svg|woff2?|ttf|eot|ico)(?:\?|$)', url, re.I):
            pending.add(url)


def fetch(url):
    try:
        request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(request, timeout=15) as response:
            content_type = response.headers.get_content_type()
            if not (content_type.startswith('image/') or content_type.startswith('font/') or content_type in ('application/octet-stream', 'application/font-woff', 'application/vnd.ms-fontobject')):
                return {'url': url, 'status': 'excluded_content_type', 'content_type': content_type}
            payload = response.read(4_000_001)
        if len(payload) > 4_000_000:
            return {'url': url, 'status': 'size_limit'}
        suffix = Path(urllib.parse.urlparse(url).path).suffix
        name = hashlib.sha256(url.encode()).hexdigest()[:24] + suffix
        evidence = OFFICIAL / name
        evidence.write_bytes(payload)
        shutil.copyfile(evidence, ASSETS / name)
        return {'url': url, 'status': 'fetched', 'bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest(), 'path': str(evidence), 'local_path': 'assets/official/' + name}
    except Exception as error:
        return {'url': url, 'status': 'failed', 'error': str(error)}


with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    for record in pool.map(fetch, sorted(pending)[:160]):
        records.append(record)
        if record['status'] == 'fetched':
            mapping[record['url']] = '/' + record['local_path']


def localize(text, parent):
    def replace(match):
        value = match.group(1).strip(' \t\r\n\'"')
        if value.startswith('data:'):
            return match.group(0)
        if value.startswith('/assets/'):
            return match.group(0)
        url = normalize(value, parent)
        fragment = '#' + url.split('#', 1)[1] if '#' in url else ''
        path = mapping.get(url.split('#')[0])
        return 'url("' + path + fragment + '")' if path else 'none'
    return re.sub(r'url\(([^)]+)\)', replace, text)


for record in records:
    if record.get('kind') == 'stylesheet':
        path = BASE / record['local_path']
        path.write_text(localize(Path(record['path']).read_text(), record['url']))

for name, root in roots.items():
    source_url = json.loads((CAPTURE / f'routes/{name}.json').read_text())['source_url']
    for element in root.xpath('//script|//iframe|//video|//audio|//noscript|//meta[@http-equiv]'):
        element.drop_tree()
    for element in root.xpath('//link'):
        url = normalize(element.get('href', ''), source_url)
        if element.get('rel') not in ('stylesheet', 'icon', 'shortcut icon') or url not in mapping:
            element.drop_tree()
        else:
            element.set('href', mapping[url])
    for element in root.iter():
        for key in list(element.attrib):
            if key.startswith('on') or key in ('srcset', 'ping', 'integrity', 'crossorigin', 'data-webanything-worker-id', 'data-webanything-node-id'):
                del element.attrib[key]
        if element.tag == 'style':
            element.text = localize(element.text or '', source_url)
        if element.get('style'):
            element.set('style', localize(element.get('style'), source_url))
        if element.get('src') and not element.get('src').startswith('data:'):
            url = normalize(element.get('src'), source_url)
            if url in mapping:
                element.set('src', mapping[url])
            else:
                element.drop_tree()
                continue
        if element.tag == 'input':
            element.attrib.pop('value', None)
        if element.tag == 'a':
            element.attrib.pop('target', None)
            original = normalize(element.get('href', ''), source_url)
            element.set('data-source-href', original)
            if 'trainbooking' in original:
                label = element.text_content()
                match = re.search(r'(.+)到(.+)火车票', label)
                query = urllib.parse.urlencode({'origin': match[1] if match else '上海', 'destination': match[2] if match else '北京', 'date': '2026-11-08'})
                element.set('href', '/trains/results?' + query)
            elif 'trains.ctrip.com' in original or 'train.ctrip.com' in original:
                element.set('href', '/trains')
            elif 'flights.ctrip.com' in original:
                element.set('href', '/flights')
            elif 'passport.ctrip.com' in original:
                element.set('href', '/signin')
            elif 'my.ctrip.com' in original:
                element.set('href', '/orders')
            elif element.get('id') == 'logo-mfe-top-nfes' or original.rstrip('/') == 'https://www.ctrip.com':
                element.set('href', '/')
            else:
                element.attrib.pop('href', None)
                element.set('data-out-of-scope', 'true')
    body = root.find('body')
    body.set('data-capture', name)
    banner = html.fromstring('<div class="sim-label">WebAnything 本地模拟 · 非携程官方 · 虚构票价与订单</div>')
    body.append(banner)
    link = html.Element('link', rel='stylesheet', href='/assets/mirror.css')
    root.find('head').append(link)
    script = html.Element('script', src='/assets/mirror.js')
    body.append(script)
    (BASE / f'templates/capture-{name}.html').write_text(html.tostring(root, encoding='unicode', doctype='<!doctype html>'))
    if name == 'train-home':
        layout = html.fromstring(html.tostring(root))
        main = layout.get_element_by_id('main')
        main.clear()
        main.set('id', 'main')
        main.set('class', 'workflow-main')
        main.text = '{{ content|safe }}'
        layout.find('body').set('data-capture', 'workflow')
        (BASE / 'templates/layout.html').write_text(html.tostring(layout, encoding='unicode', doctype='<!doctype html>'))

(BASE / 'asset-provenance.json').write_text(json.dumps({'schema_version': 1, 'records': records, 'url_mapping': mapping}, ensure_ascii=False, indent=2))
print(json.dumps({'localized': len(mapping), 'failed': [record for record in records if record.get('status') == 'failed']}, ensure_ascii=False))
