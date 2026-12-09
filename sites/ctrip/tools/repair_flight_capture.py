import concurrent.futures
import hashlib
import json
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

from lxml import html

BASE = Path(__file__).resolve().parents[1]
WORKSPACE = BASE.parents[1]
CAPTURE = WORKSPACE / 'evidence/browser-worker/authorized-browser-export'
OFFICIAL = WORKSPACE / 'evidence/official-assets'
data = json.loads((CAPTURE / 'routes/flight-home-b2.json').read_text())
provenance = json.loads((BASE / 'asset-provenance.json').read_text())
mapping = provenance['url_mapping']
records = provenance['records']
root = html.fromstring(data['html'])
texts = [(data['html'], data['source_url'])]
new_styles = []


def normalize(value, parent):
    return urllib.parse.urljoin(parent, value.strip(' \t\r\n\'"')).split('#')[0]


def allowed(url):
    host = urllib.parse.urlparse(url).hostname or ''
    return url.startswith('https://') and any(host.endswith(end) for end in ('.ctrip.com', '.c-ctrip.com', '.tripcdn.com')) and not any(part in url for part in ('/bee/', '/collect', 'placeholder', '.mp4', '.mp3', '.m3u8'))


def patch(path, content):
    if path.exists():
        text = '*** Begin Patch\n*** Update File: ' + str(path) + '\n@@\n' + ''.join('-' + line + '\n' for line in path.read_text().splitlines())
    else:
        text = '*** Begin Patch\n*** Add File: ' + str(path) + '\n'
    text += ''.join('+' + line + '\n' for line in content.splitlines()) + '*** End Patch\n'
    subprocess.run(['apply_patch', text], check=True, stdout=subprocess.DEVNULL)


for asset in json.loads((CAPTURE / 'routes/flight-home-b2.assets.json').read_text())['assets']:
    url = normalize(asset['url'], data['source_url'])
    if not allowed(url) or url in mapping:
        continue
    source = Path(asset['path'])
    local = BASE / 'assets/official' / source.name
    if asset.get('kind') == 'stylesheet':
        texts.append((source.read_text(), url))
        new_styles.append((local, source.read_text(), url))
    else:
        shutil.copyfile(source, local)
    mapping[url] = '/' + str(local.relative_to(BASE))
    records.append({**asset, 'local_path': str(local.relative_to(BASE))})

pending = set()
for text, parent in texts:
    for value in re.findall(r'url\(([^)]+)\)', text) + re.findall(r'(?:src|href)=["\']([^"\']+)["\']', text):
        if value.strip(' \"\'').startswith('data:'):
            continue
        url = normalize(value, parent)
        if allowed(url) and url not in mapping and re.search(r'\.(png|jpg|jpeg|webp|svg|woff2?|ttf|eot|ico)(\?|$)', url, re.I):
            pending.add(url)


def fetch(url):
    try:
        request = urllib.request.Request(urllib.parse.quote(url, safe=':/?=&%+@*'), headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(request, timeout=15) as response:
            kind = response.headers.get_content_type()
            if not (kind.startswith(('image/', 'font/')) or kind in ('application/octet-stream', 'application/vnd.ms-fontobject', 'application/font-woff')):
                raise ValueError('Unexpected asset type: ' + kind)
            payload = response.read(4000001)
        if len(payload) > 4000000:
            raise ValueError('Asset exceeds bound')
        name = hashlib.sha256(url.encode()).hexdigest()[:24] + Path(urllib.parse.urlparse(url).path).suffix
        evidence = OFFICIAL / name
        evidence.write_bytes(payload)
        local = BASE / 'assets/official' / name
        shutil.copyfile(evidence, local)
        return {'url': url, 'status': 'fetched', 'bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest(), 'path': str(evidence), 'local_path': str(local.relative_to(BASE))}
    except Exception as error:
        return {'url': url, 'status': 'failed', 'error': str(error)}


with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    for record in pool.map(fetch, sorted(pending)):
        records.append(record)
        if record['status'] == 'fetched':
            mapping[record['url']] = '/' + record['local_path']


def localize(text, parent):
    def replace(match):
        value = match[1].strip(' \t\r\n\'"')
        if value.startswith(('data:', '/assets/')):
            return match[0]
        url = normalize(value, parent)
        return 'url("' + mapping[url] + ('#' + value.split('#', 1)[1] if '#' in value else '') + '")' if url in mapping else 'none'
    return re.sub(r'url\(([^)]+)\)', replace, text)


for local, text, url in new_styles:
    patch(local, localize(text, url))
for element in root.xpath('//script|//iframe|//video|//audio|//noscript|//meta[@http-equiv]'):
    element.drop_tree()
for element in root.xpath('//link'):
    url = normalize(element.get('href', ''), data['source_url'])
    if element.get('rel') == 'stylesheet' and url in mapping:
        element.set('href', mapping[url])
    else:
        element.drop_tree()
for element in list(root.iter()):
    for key in list(element.attrib):
        if key.startswith('on') or key in ('srcset', 'ping', 'integrity', 'crossorigin', 'data-webanything-worker-id', 'data-webanything-node-id'):
            del element.attrib[key]
    if element.tag == 'style':
        element.text = localize(element.text or '', data['source_url'])
    if element.get('style'):
        element.set('style', localize(element.get('style'), data['source_url']))
    if element.get('src') and not element.get('src').startswith('data:'):
        url = normalize(element.get('src'), data['source_url'])
        if url not in mapping:
            element.drop_tree()
            continue
        element.set('src', mapping[url])
    if element.tag == 'input':
        element.attrib.pop('value', None)
    if element.tag == 'a':
        element.attrib.pop('target', None)
        original = normalize(element.get('href', ''), data['source_url'])
        title = element.text_content().strip()
        if 'logo' in element.get('id', ''):
            element.set('href', '/')
        elif title == '国内火车票':
            element.set('href', '/trains')
        elif title == '国内/国际/中国港澳台':
            element.set('href', '/flights')
        elif title == '退票改签':
            element.set('href', '/orders')
        else:
            element.attrib.pop('href', None)
            element.set('data-out-of-scope', 'true')
    if element.tag == 'form':
        element.set('action', '/flights/results')
        element.set('method', 'get')
form = root.xpath('//button[contains(@class,"search-btn")]')[0].getparent().getparent()
form.set('id', 'flight-search')
for selector, ident, name in [('.//input[@name="owDCity"]', 'flight-origin', 'origin'), ('.//input[@name="owACity"]', 'flight-destination', 'destination')]:
    element = form.xpath(selector)[0]
    element.set('id', ident)
    element.set('name', name)
    element.set('required', '')
for index, element in enumerate(form.xpath('.//input[@aria-label="请选择日期"]')):
    element.set('id', 'flight-return' if index else 'flight-date')
    element.set('name', 'return_date' if index else 'date')
    element.set('type', 'date')
    element.set('min', '2026-11-04')
    element.attrib.pop('readonly', None)
form.xpath('.//button[contains(@class,"search-btn")]')[0].set('id', 'flight-submit')
form.append(html.fromstring('<p id="search-validation" role="alert"></p>'))
body = root.find('body')
body.set('data-capture', 'flight-home')
body.append(html.fromstring('<div class="sim-label">WebAnything 本地模拟 · 非携程官方 · 虚构票价与订单</div>'))
root.find('head').append(html.Element('link', rel='stylesheet', href='/assets/mirror.css'))
body.append(html.Element('script', src='/assets/mirror.js'))
patch(BASE / 'templates/capture-flight-home.html', html.tostring(root, encoding='unicode', doctype='<!doctype html>'))
patch(BASE / 'asset-provenance.json', json.dumps(provenance, ensure_ascii=False, indent=2))
print(json.dumps({'capture': 'flight-home-b2', 'new_dependencies': len(pending), 'failed': [record for record in records if record.get('status') == 'failed']}, ensure_ascii=False))
