import hashlib
import json
import re
import shutil
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from lxml import html
from prepare_gifts import write_patch

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
NAMES = {
    'account-service-home-b8': 'service-home',
    'service-help-home-b2-1794361451': 'help-home',
    'service-help-empty-search-b2-1794361451': 'help-search',
    'service-help-guide-boundary-b3-1794375851': 'help-guide',
}


def run():
    target = BASE / 'assets/support'
    target.mkdir(exist_ok=True)
    mapping = {}
    for path in BASE.glob('*provenance*.json'):
        if path.name != 'support-asset-provenance.json':
            data = json.loads(path.read_text())
            mapping.update(data.get('url_mapping', {}))
            for record in data.get('records', []):
                if record.get('local_path') and record.get('url'):
                    mapping.setdefault(record['url'], '/' + record['local_path'])
    records = []
    for name in NAMES:
        for record in json.loads((CAPTURES / (name + '.assets.json')).read_text())['assets']:
            if record['kind'] not in ['image', 'font', 'stylesheet'] or urlsplit(record['url']).path.endswith('/bf.gif'):
                continue
            if record['url'] in mapping:
                continue
            source = Path(record['path'])
            if hashlib.sha256(source.read_bytes()).hexdigest() != record['sha256']:
                raise ValueError('Source hash mismatch: ' + source.name)
            local = target / source.name
            shutil.copyfile(source, local)
            mapping[record['url']] = '/' + str(local.relative_to(BASE))
            records.append({**record, 'local_path': str(local.relative_to(BASE))})
    unresolved = set()
    limitations = set()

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
        return re.sub(r'url[(]([^)]+)[)]', replace, text)

    for record in records:
        if record['kind'] == 'stylesheet':
            write_patch(BASE / record['local_path'], css(Path(record['path']).read_text(), record['url']))

    def local_link(node, url):
        parsed = urlsplit(url)
        if parsed.hostname == 'help.ctrip.com':
            if parsed.path in ['', '/']:
                if parsed.query:
                    limitations.add(url)
                    node.set('aria-disabled', 'true')
                else:
                    node.set('href', '/help')
            elif parsed.path == '/searchResult':
                keyword = parse_qs(parsed.query).get('key', [''])[0]
                node.set('href', '/help/search?' + urlencode({'keyword': keyword}))
            else:
                limitations.add(url)
                node.set('aria-disabled', 'true')
        elif parsed.hostname == 'kefu.ctrip.com':
            node.set('href', '/customer-service')
        elif parsed.hostname == 'www.ctrip.com' and parsed.path in ['', '/']:
            node.set('href', '/')
        else:
            limitations.add(url)
            node.set('aria-disabled', 'true')

    def clean(root, source_url):
        for node in root.xpath('.//script|.//iframe|.//video|.//audio|.//noscript|.//meta[@http-equiv]'):
            node.drop_tree()
        for node in list(root.iter()):
            if not isinstance(node.tag, str):
                continue
            for key in list(node.attrib):
                if key.startswith(('on', 'data-webanything', 'avalon-', 'ms-')) or key in ['data-action-id', 'integrity', 'crossorigin', 'srcset', 'ping', 'data-ubt-key']:
                    del node.attrib[key]
            if node.tag == 'style' and node.text:
                node.text = css(node.text, source_url)
            if node.get('style'):
                node.set('style', css(node.get('style'), source_url))
            if node.tag == 'link':
                url = urljoin(source_url, node.get('href', ''))
                if url in mapping:
                    node.set('href', mapping[url])
                else:
                    node.drop_tree()
                    continue
            if node.get('src'):
                url = urljoin(source_url, node.get('src'))
                if url in mapping:
                    node.set('src', mapping[url])
                elif not url.startswith('data:'):
                    unresolved.add(url)
                    node.attrib.pop('src', None)
            if node.tag == 'a':
                href = node.attrib.pop('href', '')
                node.attrib.pop('target', None)
                if href and not href.startswith(('#', 'javascript:')):
                    local_link(node, urljoin(source_url, href))
        return root

    for name, state in NAMES.items():
        data = json.loads((CAPTURES / (name + '.json')).read_text())
        root = clean(html.fromstring(data['html']), data['source_url'])
        body = root.find('body')
        body.set('data-capture', state)
        field = root.xpath('//*[@id="m_keyword"]')[0]
        field.set('aria-label', field.get('placeholder'))
        if state == 'help-search':
            root.xpath('//*[contains(@class,"search_count")]//em')[1].text = '{{ keyword }}'
            field.set('value', '{{ keyword }}')
        head = root.find('head')
        head.append(html.Element('link', rel='stylesheet', href='/assets/mirror.css'))
        badge = html.Element('div', attrib={'class': 'sim-label'})
        badge.text = '本地环境 · 非携程官方网站'
        body.append(badge)
        body.append(html.Element('script', src='/assets/mirror.js'))
        body.append(html.Element('script', src='/assets/support.js'))
        write_patch(BASE / ('templates/capture-' + state + '.html'), html.tostring(root, encoding='unicode', doctype='<!doctype html>') + chr(10))
    data = json.loads((CAPTURES / 'account-customer-service-menu-b10.json').read_text())
    root = html.fromstring(data['html'])
    button = root.xpath('//button[contains(@aria-label,"客服")]')[0]
    menu = clean(button.getparent().xpath('./div')[0], data['source_url'])
    menu.set('id', 'customer-service-menu')
    menu.set('hidden', '')
    write_patch(BASE / 'templates/customer-service-menu.html', html.tostring(menu, encoding='unicode') + chr(10))
    write_patch(BASE / 'support-asset-provenance.json', json.dumps({
        'schema_version': 1, 'source_captures': list(NAMES),
        'menu_capture': 'account-customer-service-menu-b10',
        'records': records, 'url_mapping': mapping,
        'unresolved_resources': sorted(unresolved),
        'unimplemented_source_links': sorted(limitations),
        'limitations': ['Private chat not entered. New-user, notice, self-service and footer destinations not reconstructed in this bounded checkpoint.', 'Help article query requests are blocked by the source worker; captured blank category state is retained, never fictional answers.', 'Only the observed keyword zero-results template is implemented; populated FAQ results remain uncaptured.'],
        'excluded_resources': ['Analytics trackers and all scripts; audio/video and stream resources.'],
    }, ensure_ascii=False, indent=2) + chr(10))
    print(json.dumps({'new_assets': len(records), 'unresolved': sorted(unresolved), 'unimplemented_links': len(limitations)}))


if __name__ == '__main__':
    run()
