import hashlib
import json
import re
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

from lxml import html

BASE = Path(__file__).resolve().parents[1]
WORKSPACE = BASE.parents[1]
ROUTE = 'home-gap-b2-1793863690'
CAPTURE = WORKSPACE / 'evidence/browser-worker/authorized-browser-export/routes' / (ROUTE + '.json')
EVIDENCE = WORKSPACE / 'evidence/official-assets' / ROUTE
EVIDENCE.mkdir(parents=True, exist_ok=True)
source = html.fromstring(json.loads(CAPTURE.read_text())['html'])
template = BASE / 'templates/capture-home.html'
before = template.read_text()
local = html.fromstring(before)
records = []


def patch(path, before_text, after_text):
    if before_text == after_text:
        return
    lines = ['*** Begin Patch', '*** Update File: ' + str(path), '@@']
    lines.extend('-' + line for line in before_text.splitlines())
    lines.extend('+' + line for line in after_text.splitlines())
    lines.append('*** End Patch')
    subprocess.run(['apply_patch', '\n'.join(lines) + '\n'], check=True, capture_output=True)


def image(url):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname not in ('dimg04.c-ctrip.com', 'webresource.c-ctrip.com'):
        raise ValueError('Unobserved or nonofficial asset host')
    name = hashlib.sha256(url.encode()).hexdigest()[:24] + Path(parsed.path).suffix
    evidence = EVIDENCE / name
    if not evidence.exists():
        request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(request, timeout=30) as response:
            if not response.headers.get_content_type().startswith('image/'):
                raise ValueError('Not an image')
            payload = response.read(4_000_001)
        if len(payload) > 4_000_000:
            raise ValueError('Asset exceeds size limit')
        evidence.write_bytes(payload)
    payload = evidence.read_bytes()
    destination = BASE / 'assets/official' / name
    destination.write_bytes(payload)
    records.append({'url': url, 'path': str(evidence), 'local_path': str(destination.relative_to(BASE)),
                    'sha256': hashlib.sha256(payload).hexdigest(), 'bytes': len(payload),
                    'source_capture': str(CAPTURE.relative_to(WORKSPACE)), 'kind': 'image'})
    return '/assets/official/' + name


cards = source.xpath('//*[contains(@class,"pas_hotel-container_D5uyO")]')[0]
for element in cards.iter():
    for key in list(element.attrib):
        if key.startswith(('on', 'data-webanything')) or key == 'data-action-id':
            del element.attrib[key]
    if element.tag == 'img':
        element.set('src', image(element.get('src')))
    if element.tag == 'a':
        element.set('data-official-hotel-url', element.get('href'))
        element.attrib.pop('href', None)
        element.set('role', 'button')
        element.set('tabindex', '0')

old_cards = html.tostring(local.xpath('//*[contains(@class,"pas_hotel-container_D5uyO")]')[0], encoding='unicode', with_tail=False)
after = before.replace(old_cards, html.tostring(cards, encoding='unicode', with_tail=False), 1)
advert = source.xpath('//*[@id="marketAdvert_ad"]')[0]
for duplicate in advert.xpath('.//*[contains(concat(" ",@class," ")," adsdk-slide-duplicate ")]'):
    duplicate.getparent().remove(duplicate)
for element in advert.iter():
    for key in list(element.attrib):
        if key.startswith(('on', 'data-webanything', 'data-adsdk')) or key in ('data-action-id', 'linkurl'):
            del element.attrib[key]
    classes = element.get('class', '').split()
    if 'adsdk-wrapper' in classes:
        element.attrib.pop('style', None)
    if 'adsdk-slide' in classes:
        if 'adsdk-slide-active' not in classes:
            element.set('hidden', 'hidden')
        element.set('role', 'button')
        element.set('tabindex', '0')
    if element.tag == 'img':
        element.set('src', image(element.get('src')))
old_advert = html.tostring(local.xpath('//*[@id="marketAdvert_ad"]')[0], encoding='unicode', with_tail=False)
after = after.replace(old_advert, html.tostring(advert, encoding='unicode', with_tail=False), 1)
player = source.xpath('//*[@id="marketPlayer"]')[0]
wrapper = player.xpath('.//*[contains(concat(" ",@class," ")," adsdk-wrapper ")]')[0]
wrapper.attrib.pop('style', None)
for slide in list(wrapper):
    if 'adsdk-slide-duplicate' in slide.get('class', '').split():
        wrapper.remove(slide)
        continue
    slide.set('hidden', 'hidden')
    if 'adsdk-slide-active' in slide.get('class', '').split():
        del slide.attrib['hidden']
    background = re.search(r'url\("([^"]+)"\)', slide.get('style', ''))[1]
    slide.set('style', slide.get('style').replace(background, image(background)).replace('width: 428px', 'width: 100%'))
for element in player.iter():
    for key in list(element.attrib):
        if key.startswith(('on', 'data-webanything')) or key == 'data-action-id':
            del element.attrib[key]
    if element.tag == 'img':
        element.set('src', image(element.get('src')))
old_player = html.tostring(local.xpath('//*[@id="marketPlayer"]')[0], encoding='unicode', with_tail=False)
after = after.replace(old_player, html.tostring(player, encoding='unicode', with_tail=False), 1)
if after == before:
    raise ValueError('No component replacement')
patch(template, before, after)
provenance = BASE / 'asset-provenance.json'
old_provenance = provenance.read_text()
data = json.loads(old_provenance)
existing = {record.get('url') for record in data['records']}
for record in records:
    if record['url'] not in existing:
        data['records'].append(record)
        existing.add(record['url'])
patch(provenance, old_provenance, json.dumps(data, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'source_capture': str(CAPTURE), 'assets': records, 'components': ['marketAdvert_ad', 'pas_hotel-container_D5uyO']}, ensure_ascii=False, indent=2))
