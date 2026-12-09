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
NAMES = [
    'airport-guide-pek-1123-introduction-confirmed',
    'airport-guide-pek-1123-ground-transport-confirmed',
    'airport-guide-pkx-1123-introduction-confirmed',
    'airport-guide-pkx-1123-ground-transport-confirmed',
]


def run(codes=('pek', 'pkx'), names=None, extension_key='beijing_extension_1123', remaining=50, scope=None):
    names = names or NAMES
    scope = scope or 'Four public introduction/ground-transport pages only; phone pages and other airport subpages remain outstanding.'
    path = BASE / 'airport-guide-provenance.json'
    provenance = json.loads(path.read_text())
    mapping = {}
    for asset_path in BASE.glob('*provenance*.json'):
        for source, local in json.loads(asset_path.read_text()).get('url_mapping', {}).items():
            if (BASE / local.lstrip('/')).is_file():
                mapping[source] = local
    captures = {name: json.loads((CAPTURES / (name + '.json')).read_text()) for name in names}
    routes = {page['source_route']: page['local_route'] for page in provenance['pages']}
    routes.update({'https://www.ctrip.com/': '/', 'https://www.ctrip.com': '/', 'https://flights.ctrip.com/': '/flights', 'https://flights.ctrip.com/online/channel/domestic': '/flights', 'https://trains.ctrip.com/': '/trains'})
    for capture in captures.values():
        source = capture['source_url']
        assert re.fullmatch(r'https://flights\.ctrip\.com/booking/airport-(' + '|'.join(codes) + r')/jichang(jianjie|jiaotong)\.html', source)
        routes[source] = '/flights/airports/' + source.split('/airport-', 1)[1]
    aliases = {'pudong': 'pvg', 'hongqiao': 'sha', 'shoudu': 'pek', 'daxing': 'pkx', 'baiyun': 'can', 'baoan': 'szx', 'xiaoshan': 'hgh', 'tianhe': 'wuh', 'jiangbei': 'ckg', 'xianyang': 'xiy', 'shuangliu': 'ctu', 'jiaodong': 'tao', 'huanghua': 'csx', 'lukou': 'nkg', 'gaoqi': 'xmn', 'zhoushuizi': 'dlc', 'binhai': 'tsn', 'xinzheng': 'cgo', 'fenghuang': 'syx'}
    for alias, code in aliases.items():
        routes['http://flights.ctrip.com/booking/airport-' + alias + '/'] = '/flights/airports/' + code
    gaps = [gap for gap in provenance['unplayable_links'] if gap['source_url'] not in routes and gap['page'] not in names]
    updated = []
    for page in provenance['pages']:
        template_path = BASE / 'templates' / page['template']
        original = template_path.read_text()

        def activate(match):
            source = match[1]
            return 'href="' + routes[source] + '"' if source in routes else match[0]

        text = re.sub(r'data-source-href="([^"]+)"', activate, original)
        if text != original:
            write_patch(template_path, text)
            updated.append(page['local_route'])
    reused = set()

    def resource(value, parent):
        source = urljoin(parent, value.strip(' \r\n\t\'"'))
        if value.startswith(('data:', '#')):
            return value
        if source not in mapping:
            raise ValueError('Uncaptured resource: ' + source)
        reused.add(source)
        return mapping[source]

    def css(text, parent):
        return re.sub(r'url\(([^)]+)\)', lambda match: 'url("' + resource(match[1], parent) + '")', text)

    evidence = []
    for name, capture in captures.items():
        source = capture['source_url']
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
                node.text = css(node.text, source)
            if node.get('style'):
                node.set('style', css(node.get('style'), source))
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
                    gaps.append({'page': name, 'label': node.text_content().strip(), 'source_url': destination})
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
        write_patch(BASE / 'templates' / template, html.tostring(document, encoding='unicode', doctype='<!doctype html>') + '\n')
        page = {'source_route': source, 'local_route': routes[source], 'template': template, 'source_capture': str((CAPTURES / (name + '.json')).relative_to(ROOT))}
        provenance['pages'] = [item for item in provenance['pages'] if item['local_route'] != page['local_route']] + [page]
        evidence.append({**page, 'source_sha256': hashlib.sha256((CAPTURES / (name + '.json')).read_bytes()).hexdigest()})
    provenance['source_captures'] = list(dict.fromkeys(provenance['source_captures'] + names))
    provenance['unplayable_links'] = gaps
    provenance[extension_key] = {
        'status': 'implemented_not_verified', 'pages': evidence,
        'existing_templates_with_new_links': updated,
        'reused_official_resources': sorted(reused),
        'outstanding_airport_subpages': remaining,
        'scope': scope,
        'source_alias_limitation': 'Published airport-daxing/ footer link returned a public error page; retained airport-pkx landing was used instead. No error page is treated as airport content.',
    }
    write_patch(path, json.dumps(provenance, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'new_pages': len(evidence), 'total_pages': len(provenance['pages']), 'updated_templates': len(updated), 'unresolved_resources': provenance['unresolved_resources'], 'outstanding_subpages': remaining}))


if __name__ == '__main__':
    run()
