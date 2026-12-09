import hashlib
import json
import subprocess
from pathlib import Path

from lxml import html


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'


def run():
    mapping = json.loads((BASE / 'hotel-asset-provenance.json').read_text())['url_mapping']
    records = []
    for state, selector, output in [
        ('open', 'hs_hot-city-picker_', 'destination-cities'),
        ('shanghai', 'hs_drop-result-list_', 'destination-shanghai'),
        ('empty-confirmed', 'hs_drop-result-list_', 'destination-empty'),
        ('blank-search', 'hs_msg-error-no-input_', 'destination-error'),
    ]:
        path = CAPTURES / ('sitewide-hotel-destination-' + state + '-b3.json')
        document = json.loads(path.read_text())
        node = html.fromstring(document['html']).xpath('//*[contains(@class,"' + selector + '")]')[0]
        for element in node.iter():
            for key in list(element.attrib):
                if key.startswith('data-webanything') or key.startswith('on') or key == 'data-action-id':
                    del element.attrib[key]
            if element.get('src'):
                element.set('src', mapping[element.get('src')])
        content = html.tostring(node, encoding='unicode') + '\n'
        target = BASE / 'templates' / ('hotel-' + output + '.html')
        patch = '*** Begin Patch\n*** Add File: ' + str(target.relative_to(ROOT)) + '\n'
        patch += ''.join('+' + line + '\n' for line in content.splitlines()) + '*** End Patch\n'
        subprocess.run(['apply_patch', patch], cwd=ROOT, check=True)
        records.append({'source_evidence': str(path.relative_to(ROOT)), 'source_sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'local_path': str(target.relative_to(BASE)), 'local_sha256': hashlib.sha256(target.read_bytes()).hexdigest()})
    target = BASE / 'hotel-destination-provenance.json'
    content = json.dumps({'schema_version': 1, 'records': records, 'reused_official_css': 'assets/hotels/9ab2cd3133bf714ae834ddc1.css', 'history_fixture': 'Three previously observed fictional public search inputs; no private account objects.', 'unresolved_resources': []}, ensure_ascii=False, indent=2) + '\n'
    subprocess.run(['apply_patch', '*** Begin Patch\n*** Add File: ' + str(target.relative_to(ROOT)) + '\n' + ''.join('+' + line + '\n' for line in content.splitlines()) + '*** End Patch\n'], cwd=ROOT, check=True)


if __name__ == '__main__':
    run()
