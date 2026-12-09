import hashlib
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urljoin

from lxml import html


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
PROVENANCE = BASE / 'hotel-review-asset-provenance.json'


def run():
    previous = json.loads(PROVENANCE.read_text()) if PROVENANCE.exists() else {'records': []}
    mapping = json.loads((BASE / 'hotel-asset-provenance.json').read_text())['url_mapping']
    records = []
    captures = json.loads((ROOT / 'evidence/hotel-b2-review-state-captures.json').read_text())
    assert captures['status'] == 'passed'
    missing = set()
    needed = set()
    for state in captures['records']:
        data = json.loads(Path(state['capture']['snapshot_path']).read_text())
        drawer = html.fromstring(data['html']).xpath('//*[contains(@class,"drawer_drawerMask__")]')[0]
        needed.update(urljoin(data['source_url'], value) for value in drawer.xpath('.//img/@src'))
        for style in drawer.xpath('.//*[@style]/@style'):
            needed.update(urljoin(data['source_url'], value.strip(' \t\r\n\'"')) for value in re.findall(r'url\(([^)]+)\)', style))
    asset_captures = ROOT / 'evidence/hotel-b2-review-asset-captures.json'
    additional = json.loads(asset_captures.read_text()) if asset_captures.exists() else {'records': []}
    assert additional.get('status') == 'passed', 'Finish the bounded missing-image capture first'
    seen = set()
    for state in captures['records'] + additional['records']:
        name = state['capture']['route_id']
        bundle = json.loads((CAPTURES / (name + '.assets.json')).read_text())
        for asset in bundle['assets']:
            if asset.get('kind') not in ('image', 'font', 'stylesheet') or asset['url'] not in needed or asset['url'] in seen:
                continue
            source = Path(asset['path'])
            if not source.is_file():
                continue
            target = BASE / 'assets/hotels' / source.name
            if not target.exists():
                shutil.copyfile(source, target)
            mapping[asset['url']] = '/' + str(target.relative_to(BASE))
            seen.add(asset['url'])
            records.append({**asset, 'local_path': str(target.relative_to(BASE)), 'local_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'capture': name})
    for state in captures['records']:
        name = state['capture']['route_id']
        data = json.loads((CAPTURES / (name + '.json')).read_text())
        drawer = html.fromstring(data['html']).xpath('//*[contains(@class,"drawer_drawerMask__")]')[0]
        for element in drawer.xpath('.//script|.//iframe|.//video|.//audio|.//noscript'):
            element.drop_tree()
        for element in list(drawer.iter()):
            if not isinstance(element.tag, str):
                continue
            for key in list(element.attrib):
                if key.startswith('on') or key.startswith('data-webanything') or key in ('srcset', 'ping', 'crossorigin', 'integrity'):
                    del element.attrib[key]
            if element.tag == 'a':
                element.attrib.pop('href', None)
            if element.get('src'):
                address = urljoin(data['source_url'], element.get('src'))
                if address.startswith('data:'):
                    continue
                if address in mapping:
                    element.set('src', mapping[address])
                else:
                    missing.add(address)
                    element.drop_tree()
                    continue
            if element.get('style'):
                def localize(match):
                    address = urljoin(data['source_url'], match[1].strip(' \t\r\n\'"'))
                    if address.startswith('data:'):
                        return match[0]
                    if address not in mapping:
                        missing.add(address)
                    return 'url("' + mapping[address] + '")' if address in mapping else 'none'
                element.set('style', re.sub(r'url\(([^)]+)\)', localize, element.get('style')))
        output = BASE / f'templates/hotel-126754829-reviews-s{state["sort"]}-t{state["tag"]}.html'
        output.write_text(html.tostring(drawer, encoding='unicode'))
    baseline = json.loads((ROOT / 'sdk-output-auto-b1-1793896796/candidate-freeze.json').read_text())
    protected = {entry['path'] for entry in baseline['files']}
    selected = {entry['local_path'] for entry in records}
    discarded = set()
    for asset in previous['records']:
        relative = asset['local_path']
        if relative not in protected and relative not in selected and relative.startswith('assets/hotels/'):
            path = BASE / relative
            if path.is_file():
                path.unlink()
                discarded.add(relative)
    PROVENANCE.write_text(json.dumps({'schema_version': 1, 'records': records, 'unresolved_resources': sorted(missing), 'source_state_evidence': 'evidence/hotel-b2-review-state-captures.json', 'source_asset_evidence': 'evidence/hotel-b2-review-asset-captures.json', 'discarded_unselected_new_capture_assets': sorted(discarded)}, ensure_ascii=False, indent=2) + '\n')
    print('Prepared', len(captures['records']), 'review states;', len(missing), 'unresolved references')


if __name__ == '__main__':
    run()
