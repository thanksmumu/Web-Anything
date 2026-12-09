import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urljoin

from lxml import html

from prepare_gifts import write_patch

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
NAMES = (
    'airport-hgh-introduction-1123',
    'airport-hgh-transport-1123',
    'airport-szx-introduction-1123',
    'airport-szx-transport-1123',
)
ROUTES = {
    'https://flights.ctrip.com/booking/airport-hgh/jichangjianjie.html': '/flights/airports/hgh/jichangjianjie.html',
    'https://flights.ctrip.com/booking/airport-hgh/jichangjiaotong.html': '/flights/airports/hgh/jichangjiaotong.html',
    'https://flights.ctrip.com/booking/airport-szx/jichangjianjie.html': '/flights/airports/szx/jichangjianjie.html',
    'https://flights.ctrip.com/booking/airport-szx/jichangjiaotong.html': '/flights/airports/szx/jichangjiaotong.html',
}


def run():
    provenance_path = BASE / 'airport-guide-provenance.json'
    provenance = json.loads(provenance_path.read_text())
    mapping = {}
    for provenance_file in BASE.glob('*provenance*.json'):
        source_data = json.loads(provenance_file.read_text())
        for source, local in source_data.get('url_mapping', {}).items():
            if (BASE / local.lstrip('/')).is_file():
                mapping[source] = local
    routes = {page['source_route']: page['local_route'] for page in provenance['pages']}
    routes.update(ROUTES)
    routes.update({'https://www.ctrip.com/': '/', 'https://www.ctrip.com': '/'})
    for page in provenance['pages']:
        template_path = BASE / 'templates' / page['template']
        original = template_path.read_text()
        updated = re.sub(
            r'data-source-href="([^"]+)"',
            lambda match: 'href="' + routes[match[1]] + '"' if match[1] in routes else match[0],
            original,
        )
        if updated != original:
            write_patch(template_path, updated)
    unresolved = list(provenance.get('unplayable_links', []))
    captures = {}
    for name in NAMES:
        capture_path = CAPTURES / (name + '.json')
        capture = json.loads(capture_path.read_text())
        captures[name] = capture
        assert capture['source_url'] in ROUTES

    reused = set()

    def resource(value, parent):
        source = urljoin(parent, value.strip(' \r\n\t\'"'))
        if value.startswith(('data:', '#')):
            return value
        if source not in mapping:
            raise ValueError('Uncaptured resource: ' + source)
        reused.add(source)
        return mapping[source]

    def localize_css(text, parent):
        return re.sub(r'url\(([^)]+)\)', lambda match: 'url("' + resource(match[1], parent) + '")', text)

    pages = []
    for name, capture in captures.items():
        source = capture['source_url']
        capture_path = CAPTURES / (name + '.json')
        document = html.fromstring(capture['html'])
        for node in document.xpath('//script|//iframe|//video|//audio|//noscript|//meta[@http-equiv]'):
            node.drop_tree()
        for node in document.iter():
            if not isinstance(node.tag, str):
                continue
            for attribute in list(node.attrib):
                if attribute.startswith(('on', 'data-webanything')) or attribute in ['integrity', 'crossorigin', 'srcset', 'ping']:
                    del node.attrib[attribute]
            if node.tag == 'style' and node.text:
                node.text = localize_css(node.text, source)
            if node.get('style'):
                node.set('style', localize_css(node.get('style'), source))
            if node.tag == 'link':
                asset = urljoin(source, node.get('href', ''))
                if asset in mapping:
                    node.set('href', resource(asset, source))
                else:
                    node.drop_tree()
                    continue
            if node.get('src'):
                node.set('src', resource(node.get('src'), source))
            if node.tag == 'a' and node.get('href'):
                value = node.get('href')
                destination = urljoin(source, value)
                if destination in routes:
                    node.set('href', routes[destination])
                elif not value.startswith('#'):
                    node.set('data-source-href', destination)
                    del node.attrib['href']
                    unresolved.append({'page': name, 'label': node.text_content().strip(), 'source_url': destination})
                node.attrib.pop('target', None)
        for control in document.xpath('//input[@id="btn_research"]'):
            control.set('value', '搜索')
        document.set('lang', 'zh-CN')
        document.find('body').set('data-capture', 'airport-guide-detail')
        document.find('head').append(html.Element('link', rel='stylesheet', href='/assets/mirror.css'))
        badge = html.Element('div', attrib={'class': 'sim-label'})
        badge.text = '本地环境 · 非携程官方网站'
        document.find('body').append(badge)
        for script in ['/assets/mirror.js', '/assets/airport-guides.js']:
            document.find('body').append(html.Element('script', src=script))
        template = 'capture-' + name + '.html'
        output_path = BASE / 'templates' / template
        write_patch(output_path, html.tostring(document, encoding='unicode', doctype='<!doctype html>') + '\n')
        page = {
            'source_route': source,
            'local_route': ROUTES[source],
            'template': template,
            'source_capture': str(capture_path.relative_to(ROOT)),
        }
        provenance['pages'] = [item for item in provenance['pages'] if item['local_route'] != page['local_route']] + [page]
        pages.append({**page, 'source_sha256': hashlib.sha256(capture_path.read_bytes()).hexdigest()})

    provenance['source_captures'] = list(dict.fromkeys(provenance['source_captures'] + list(NAMES)))
    provenance['unplayable_links'] = unresolved
    provenance['hgh_szx_extension_1123'] = {
        'status': 'implemented_not_verified',
        'pages': pages,
        'reused_official_resources': sorted(reused),
        'baseline_outstanding_airport_subpages': 46,
        'finished_ids': [page['local_route'] for page in pages],
        'scope': 'Four public HGH/SZX introduction and ground-transport pages. No phone directory, timetable, booking, account, or transaction actions.',
        'native_transport_tabs': {
            'hgh': ['公交/地铁/出租', '网约车', '机场大巴/长途汽车'],
            'szx': ['公交/地铁/出租', '机场大巴/长途汽车', '卫星厅捷运'],
        },
        'outstanding_scope': 'Preserve the prior 46-airport-subpage baseline; these four finished IDs are reported separately and do not waive the outstanding denominator.',
    }
    write_patch(provenance_path, json.dumps(provenance, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'new_pages': len(pages), 'finished_ids': [page['local_route'] for page in pages], 'reused_resources': len(reused), 'outstanding_baseline': 46}, ensure_ascii=False))


if __name__ == '__main__':
    run()
