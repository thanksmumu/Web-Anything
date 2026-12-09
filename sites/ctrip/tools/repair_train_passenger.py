import copy
import hashlib
import json
import re
import shutil
import urllib.request
from pathlib import Path
from urllib.parse import urljoin

from lxml import html

BASE = Path(__file__).resolve().parents[1]
CAPTURE = BASE.parents[1] / 'evidence/browser-worker/authorized-browser-export/routes/train-passenger-authorized-b1-1793848084.json'
data = json.loads(CAPTURE.read_text())
bundle = json.loads(CAPTURE.with_suffix('.assets.json').read_text())
provenance = json.loads((BASE / 'asset-provenance.json').read_text())
mapping = {urljoin(data['source_url'], record['url']): '/' + record['local_path'] for record in provenance['records'] if record.get('local_path')}
selected = []
for record in bundle['assets']:
    if record['kind'] != 'stylesheet' and not any(name in record['url'] for name in ('img-banner-pc3-empty.png', 'er_ctrip_app.jpg')):
        continue
    source = Path(record['path'])
    assert hashlib.sha256(source.read_bytes()).hexdigest() == record['sha256']
    destination = BASE / 'assets/official' / source.name
    url = urljoin(data['source_url'], record['url'])
    if url not in mapping:
        shutil.copyfile(source, destination)
        mapping[url] = '/' + str(destination.relative_to(BASE))
        provenance['records'].append({**record, 'local_path': str(destination.relative_to(BASE)), 'selected_for': 'captured_train_passenger_shell'})
        selected.append(record)


def localize(text, parent, unused=False):
    def replacement(match):
        value = match.group(1).strip(' \t\r\n\'"')
        if value.startswith('data:'):
            return match.group(0)
        address = urljoin(parent, value)
        asset, separator, fragment = address.partition('#')
        local = mapping.get(asset)
        if not local:
            if unused:
                return 'none'
            raise ValueError('Missing official passenger resource: ' + asset)
        return 'url("' + local + (separator + fragment if separator else '') + '")'
    return re.sub(r'url\(([^)]+)\)', replacement, text)


for record in selected:
    if record['kind'] == 'stylesheet':
        destination = BASE / mapping[urljoin(data['source_url'], record['url'])].lstrip('/')
        destination.write_text(localize(Path(record['path']).read_text(), record['url']))

source_root = html.fromstring(data['html'])
observed_backgrounds = set()
for computed in data['computed_styles']:
    observed_backgrounds.update(re.findall(r'url\("?([^"\)]+)', computed['style']['backgroundImage']))
for address in sorted(observed_backgrounds):
    if address.startswith('data:') or address in mapping:
        continue
    if not address.startswith(('https://images3.c-ctrip.com/', 'https://pic.c-ctrip.com/')):
        raise ValueError('Unexpected source background origin: ' + address)
    name = hashlib.sha256(address.encode()).hexdigest()[:24] + Path(address.split('?')[0]).suffix
    evidence = BASE.parents[1] / 'evidence/official-assets' / name
    if not evidence.exists():
        with urllib.request.urlopen(address, timeout=20) as response:
            if not response.headers.get_content_type().startswith('image/'):
                raise ValueError('Unexpected passenger asset type')
            payload = response.read(4000001)
        if len(payload) > 4000000:
            raise ValueError('Passenger asset size limit')
        evidence.write_bytes(payload)
    destination = BASE / 'assets/official' / name
    shutil.copyfile(evidence, destination)
    record = {'url': address, 'path': str(evidence), 'sha256': hashlib.sha256(evidence.read_bytes()).hexdigest(), 'local_path': str(destination.relative_to(BASE)), 'bytes': evidence.stat().st_size, 'status': 'fetched', 'selected_for': 'observed_train_passenger_background'}
    mapping[address] = '/' + record['local_path']
    provenance['records'].append(record)

inline_styles = [element.text_content() for element in source_root.xpath('//style') if '.login-12306' in element.text_content() or '.fl_footer_wrap_' in element.text_content()]
assert len(inline_styles) == 2
inline_destination = BASE / 'assets/official/train-passenger-captured.css'
inline_destination.write_text(localize('\n'.join(inline_styles), data['source_url'], unused=True))
if not any(record.get('local_path') == str(inline_destination.relative_to(BASE)) for record in provenance['records']):
    provenance['records'].append({'url': data['source_url'], 'path': str(CAPTURE), 'sha256': hashlib.sha256(CAPTURE.read_bytes()).hexdigest(), 'local_path': str(inline_destination.relative_to(BASE)), 'kind': 'inline_stylesheet', 'selected_for': 'captured_train_passenger_shell', 'extraction': 'head style containing .login-12306; unreferenced external background dependencies removed'})
root = html.fromstring('<html lang="zh-CN" class="pc"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>填写乘客信息 - 携程旅行</title></head><body class="search-body NEW-HEADER" data-capture="train-passenger"></body></html>')
head = root.find('head')
for record in bundle['assets']:
    if record['kind'] == 'stylesheet':
        head.append(html.Element('link', rel='stylesheet', href=mapping[urljoin(data['source_url'], record['url'])]))
for resource in ('/assets/official/train-passenger-captured.css', '/assets/mirror.css', '/assets/train-passenger.css'):
    head.append(html.Element('link', rel='stylesheet', href=resource))
body = root.find('body')
body.append(copy.deepcopy(source_root.xpath('//div[@class="train-header"]')[0]))
content = copy.deepcopy(source_root.xpath('//div[@class="train-wrapper train-flex pb120"]')[0])
body.append(content)
body.append(copy.deepcopy(source_root.get_element_by_id('footerLayer')))
for element in list(root.xpath('//script|//iframe|//video|//audio|//noscript|//style|//*[contains(concat(" ",@class," ")," assist-block-dom ")]')):
    element.drop_tree()
for element in root.iter():
    for attribute in list(element.attrib):
        if attribute.startswith(('data-webanything', 'data-ubt', 'on')) or attribute in ('srcset', 'target'):
            del element.attrib[attribute]
    if element.get('style'):
        element.set('style', localize(element.get('style'), data['source_url']))
    if element.tag == 'img':
        source = urljoin(data['source_url'], element.get('src', ''))
        if source not in mapping:
            raise ValueError('Unmapped passenger image: ' + source)
        element.set('src', mapping[source])
    if element.tag == 'a':
        label = element.text_content().strip()
        if label == '携程旅行网':
            element.set('href', '/')
            element.set('id', 'brand-home')
        else:
            element.set('role', 'button')
            element.set('tabindex', '0')
            element.set('data-passenger-info', label)
            element.attrib.pop('href', None)

card = content.xpath('.//div[contains(@class,"addpasg-online") ]')[0]
card.set('aria-label', '填写乘客信息')
form = html.Element('form', id='passenger-form', action='/review', method='post')
card.getparent().replace(card, form)
form.append(card)
fields = html.fragment_fromstring('{% for key, value in fields.items() %}<input type="hidden" name="{{ key }}" value="{{ value }}">{% endfor %}', create_parent='div')
form.insert(0, fields)
blank = card.xpath('.//div[@class="addpasg-online-blank"]')[0]
button = blank.find('button')
button.set('id', 'add-passenger')
button.set('type', 'button')
button.set('aria-expanded', 'false')
button.set('aria-controls', 'passenger-fields')
blank.addnext(html.fragment_fromstring('''<div id="passenger-fields" hidden><label>乘客姓名<input id="passenger-name" name="passenger" required minlength="2" maxlength="30" value="{{ draft.get('passenger', '') }}" placeholder="例如：测试旅客" autocomplete="off"></label><label>证件号码<input id="passenger-document" name="document" pattern="SIM[0-9]{6}" required value="{{ draft.get('document', '') }}" placeholder="SIM000001" autocomplete="off"></label></div>'''))
phone = card.xpath('.//input')[2]
phone.set('id', 'contact-phone')
phone.set('name', 'phone')
phone.set('required', '')
phone.set('pattern', '1[0-9]{10}')
phone.set('value', "{{ draft.get('phone', '') }}")
phone.set('aria-label', '联系手机')
card.xpath('.//label[@for="label-contactMobile"]')[0].set('for', 'contact-phone')
form.append(html.fragment_fromstring('''<div class="passenger-confirm"><label><input id="passenger-consent" name="consent" type="checkbox" value="yes" required>我已阅读并同意预订规则</label><p id="passenger-validation" role="alert"></p><button class="btn-blue" id="review-price">价格明细</button></div>'''))
login = content.xpath('.//button[contains(@class,"btn-login")]')[0]
login.set('id', 'rail-auth-boundary')
login.set('type', 'button')
login.set('data-passenger-info', '登录12306账号完成实名认证')
ticket = content.xpath('.//div[contains(@class,"card-ticket-dancheng")]')[0]
for side, station, time in [('from', "{{ values['o'] }}", "{{ item['departure'] }}"), ('to', "{{ values['d'] }}", "{{ item['arrival'] }}")]:
    section = ticket.xpath('.//div[@class="' + side + '"]')[0]
    section.find('div[@class="date"]').text = "{{ values['date'] }}"
    section.find('div[@class="time"]').text = time
    section.find('div[@class="station"]').text = station
ticket.xpath('.//p[@class="checi"]')[0].text = "{{ item['service'] }}"
ticket.xpath('.//div[@class="ticket-info"]/span')[0].text = "{{ item['seat'] }} · ¥{{ '%g'|format(item['total']) }}"
ticket.xpath('.//div[@class="jingting"]')[0].tag = 'button'
ticket.xpath('.//button[@class="jingting"]')[0].set('type', 'button')
ticket.xpath('.//button[@class="jingting"]')[0].set('data-passenger-info', '经停信息')
body.append(html.fragment_fromstring('<div class="sim-label">WebAnything 本地模拟 · 非携程官方 · 虚构票价与订单</div>'))
body.append(html.Element('script', src='/assets/mirror.js'))
body.append(html.Element('script', src='/assets/train-passenger.js'))
(BASE / 'templates/capture-train-passenger.html').write_text('<!doctype html>\n' + html.tostring(root, encoding='unicode').replace('&#39;', "'"))
(BASE / 'asset-provenance.json').write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'capture': str(CAPTURE), 'new_selected_assets': len(selected), 'template': 'templates/capture-train-passenger.html'}))
