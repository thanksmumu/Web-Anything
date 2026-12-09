import hashlib
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from lxml import html

BASE = Path(__file__).resolve().parents[1]
CAPTURE = BASE.parents[1] / 'evidence/browser-worker/authorized-browser-export'
NAMES = ['sitewide-hotel-entry', 'sitewide-hotel-results', 'sitewide-hotel-detail', 'sitewide-hotel-first-detail', 'sitewide-hotel-131955233', 'sitewide-hotel-126754829', 'sitewide-hotel-126754829-complete-assets', 'sitewide-hotel-126754829-room-complete', 'sitewide-hotel-room-dialog', 'sitewide-hotel-dates', 'sitewide-hotel-entry-assets']
NAMES += ['sitewide-hotel-126754829-policy-tab', 'sitewide-hotel-126754829-facilities-drawer', 'sitewide-hotel-126754829-location-drawer', 'sitewide-hotel-126754829-reviews-drawer']
NAMES += ['sitewide-hotel-126754829-reviews-settled']
ROOM_IDS = ['518117764', '518115874', '518115897', '518117804']
NAMES += ['sitewide-hotel-126754829-expanded-rooms'] + ['sitewide-hotel-126754829-room-' + identifier for identifier in ROOM_IDS]
OUTPUT = BASE / 'assets/hotels'
OUTPUT.mkdir(exist_ok=True)
mapping = json.loads((BASE / 'asset-provenance.json').read_text())['url_mapping']
records = []
for name in NAMES:
    bundle = json.loads((CAPTURE / f'routes/{name}.assets.json').read_text())
    for asset in bundle['assets']:
        source = Path(asset['path'])
        if not source.exists() or asset.get('kind') not in ('image', 'stylesheet', 'font'):
            continue
        target = OUTPUT / source.name
        shutil.copyfile(source, target)
        local = '/' + str(target.relative_to(BASE))
        mapping[asset['url']] = local
        records.append({**asset, 'local_path': str(target.relative_to(BASE)), 'capture': name})


def resource(value, parent):
    if value.startswith('data:'):
        return value
    absolute = urljoin(parent, value)
    return mapping.get(absolute, mapping.get(absolute.split('#')[0]))


missing = set()


def css(text, parent):
    def replace(match):
        value = match[1].strip(' \t\r\n\'"')
        local = resource(value, parent)
        if not local:
            missing.add(urljoin(parent, value))
        return 'url("' + local + '")' if local else 'none'
    return re.sub(r'url\(([^)]+)\)', replace, text)


for record in records:
    target = BASE / record['local_path']
    if record['kind'] == 'stylesheet':
        target.write_text(css(Path(record['path']).read_text(), record['url']))
    record['local_sha256'] = hashlib.sha256(target.read_bytes()).hexdigest()


def local_route(value, parent):
    absolute = urljoin(parent, value)
    parsed = urlsplit(absolute)
    if parsed.hostname == 'hotels.ctrip.com':
        if parsed.path.startswith('/hotels/list'):
            return '/hotels/results'
        if parsed.path in ('/hotels/6245432.html', '/hotels/15330994.html', '/hotels/131955233.html', '/hotels/126754829.html'):
            return '/hotels/' + parsed.path.split('/')[-1].split('.')[0]
        if parsed.path in ('/hotels/homepage', '/jiudian/'):
            return '/hotels'
    if parsed.hostname == 'www.ctrip.com' and parsed.path == '/':
        return '/'
    if parsed.hostname == 'trains.ctrip.com':
        return '/trains'
    if parsed.hostname == 'flights.ctrip.com':
        return '/flights'
    if parsed.hostname == 'passport.ctrip.com':
        return '/signin'
    if parsed.hostname == 'my.ctrip.com':
        return '/orders'
    if value.startswith('#'):
        return value
    return None


def clean(root, parent):
    for element in root.xpath('.//script|.//iframe|.//video|.//audio|.//noscript|.//meta[@http-equiv]'):
        element.drop_tree()
    for element in list(root.iter()):
        if not isinstance(element.tag, str):
            continue
        for key in list(element.attrib):
            if key.startswith('on') or key in ('srcset', 'ping', 'integrity', 'crossorigin', 'data-exposure') or key.startswith('data-webanything'):
                del element.attrib[key]
        if element.tag == 'style':
            element.text = css(element.text or '', parent)
        if element.get('style'):
            element.set('style', css(element.get('style'), parent))
        if element.tag == 'link':
            local = resource(element.get('href', ''), parent)
            if local and element.get('rel') in ('stylesheet', 'icon', 'shortcut icon'):
                element.set('href', local)
            else:
                element.drop_tree()
                continue
        if element.get('src'):
            local = resource(element.get('src'), parent)
            if local:
                element.set('src', local)
            else:
                missing.add(urljoin(parent, element.get('src')))
                element.drop_tree()
                continue
        if element.tag == 'input':
            element.attrib.pop('value', None)
        if element.tag == 'a':
            original = element.get('href', '')
            element.set('data-source-href', urljoin(parent, original))
            local = local_route(original, parent)
            if local:
                element.set('href', local)
            else:
                element.attrib.pop('href', None)
    return root


templates = {
    'sitewide-hotel-entry': 'hotel-entry',
    'sitewide-hotel-results': 'hotel-results',
    'sitewide-hotel-detail': 'hotel-6245432',
    'sitewide-hotel-first-detail': 'hotel-15330994',
    'sitewide-hotel-131955233': 'hotel-131955233',
    'sitewide-hotel-126754829': 'hotel-126754829',
}
for name, template in templates.items():
    data = json.loads((CAPTURE / f'routes/{name}.json').read_text())
    root = clean(html.fromstring(data['html']), data['source_url'])
    body = root.find('body')
    body.set('data-capture', template)
    if template == 'hotel-126754829':
        expanded = json.loads((CAPTURE / 'routes/sitewide-hotel-126754829-expanded-rooms.json').read_text())
        back_to_top = html.fromstring(expanded['html']).xpath('//*[@aria-label="back to top"]')[0]
        back_to_top = back_to_top.getparent()
        clean(back_to_top, expanded['source_url'])
        back_to_top[0].set('hidden', '')
        root.xpath('//*[contains(@class,"page_detailMain__")]')[0].append(back_to_top)
    root.find('head').append(html.Element('link', rel='stylesheet', href='/assets/mirror.css'))
    root.find('head').append(html.Element('link', rel='stylesheet', href='/assets/hotels.css'))
    body.append(html.fromstring('<div class="sim-label">WebAnything 本地环境</div>'))
    body.append(html.Element('script', src='/assets/mirror.js'))
    body.append(html.Element('script', src='/assets/hotels.js'))
    (BASE / f'templates/capture-{template}.html').write_text(html.tostring(root, encoding='unicode', doctype='<!doctype html>'))

for name, selector, output in [
    ('sitewide-hotel-room-dialog', '//*[@role="dialog"]', 'hotel-room-dialog'),
    ('sitewide-hotel-126754829-room-complete', '//*[@role="dialog"]', 'hotel-126754829-room'),
    ('sitewide-hotel-126754829-policy-tab', '//*[contains(@class,"drawer_drawerMask__")]', 'hotel-126754829-policy'),
    ('sitewide-hotel-126754829-facilities-drawer', '//*[contains(@class,"drawer_drawerMask__")]', 'hotel-126754829-facilities'),
    ('sitewide-hotel-126754829-location-drawer', '//*[contains(@class,"drawer_drawerMask__")]', 'hotel-126754829-location'),
    ('sitewide-hotel-126754829-reviews-settled', '//*[contains(@class,"drawer_drawerMask__")]', 'hotel-126754829-reviews'),
    ('sitewide-hotel-dates', '//*[contains(concat(" ", @class, " "), " calendar-box ")]', 'hotel-calendar'),
]:
    data = json.loads((CAPTURE / f'routes/{name}.json').read_text())
    fragment = html.fromstring(data['html']).xpath(selector)[0]
    clean(fragment, data['source_url'])
    (BASE / f'templates/{output}.html').write_text(html.tostring(fragment, encoding='unicode'))

for identifier in ROOM_IDS:
    data = json.loads((CAPTURE / f'routes/sitewide-hotel-126754829-room-{identifier}.json').read_text())
    fragment = html.fromstring(data['html']).xpath('//*[@role="dialog"]')[0]
    clean(fragment, data['source_url'])
    (BASE / f'templates/hotel-126754829-room-{identifier}.html').write_text(html.tostring(fragment, encoding='unicode'))

data = json.loads((CAPTURE / 'routes/sitewide-hotel-results.json').read_text())
root = html.fromstring(data['html'])
fixtures = []
for card in root.xpath('//*[@data-offline-hotelid]'):
    names = card.xpath('.//*[contains(concat(" ",@class," ")," hotelName ")]')
    if not names:
        continue
    fixtures.append({'id': card.get('data-offline-hotelid'), 'name': names[0].text_content(), 'source_capture': 'sitewide-hotel-results', 'detail_captured': card.get('data-offline-hotelid') in ('15330994', '131955233', '126754829')})
(BASE / 'hotel-fixtures.json').write_text(json.dumps(fixtures, ensure_ascii=False, indent=2))
(BASE / 'hotel-asset-provenance.json').write_text(json.dumps({'schema_version': 1, 'records': records, 'url_mapping': mapping, 'unresolved_resources': sorted(missing)}, ensure_ascii=False, indent=2))
print(json.dumps({'templates': list(templates.values()), 'assets': len(records), 'unresolved_resources': len(missing)}))
