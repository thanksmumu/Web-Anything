import json
import os
from pathlib import Path

from lxml import html
from PIL import Image, ImageChops, ImageStat


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'


def run():
    checks = json.loads((REPORTS / 'hotel-level-checks.json').read_text())
    assert checks['status'] == 'passed'
    rows = []
    panels = []
    for state in checks['states']:
        path = CAPTURES / (state['source_capture'] + '.json')
        document = json.loads(path.read_text())
        root = html.fromstring(document['html'])
        if state['name'].startswith('result'):
            nodes = root.xpath('//*[contains(concat(" ",@class," ")," filter-labels-wrap ")]')
        else:
            nodes = root.xpath('//*[contains(@class,"hotel-search-box-star-choice")]')
            if 'none' in nodes[0].get('style', ''):
                nodes = root.xpath('//*[contains(@class,"hs_star-rate-normal_")]')
        node = nodes[0]
        rect = next(row['rect'] for row in document['computed_styles'] if row['node_id'] == node.get('data-webanything-node-id'))
        region = tuple(round(value) for value in [rect['x'], rect['y'], rect['x'] + rect['width'], rect['y'] + rect['height']])
        source = Image.open(path.with_suffix('.source-visible.png')).convert('RGB')
        candidate = Image.open(state['screenshot']['path']).convert('RGB')
        assert source.size == candidate.size
        pair = Image.new('RGB', (source.width * 2, source.height), 'white')
        pair.paste(source)
        pair.paste(candidate, (source.width, 0))
        output = REPORTS / ('level-visual-' + state['name'] + '.png')
        pair.save(output)
        left, right = source.crop(region), candidate.crop(region)
        difference = sum(ImageStat.Stat(ImageChops.difference(left, right)).mean) / 3
        cropped = Image.new('RGB', (left.width * 2, left.height), 'white')
        cropped.paste(left)
        cropped.paste(right, (left.width, 0))
        cropped.thumbnail((1200, 460))
        panels.append(cropped)
        rows.append({'name': state['name'], 'source': str(path.with_suffix('.source-visible.png').relative_to(ROOT)), 'candidate': str(Path(state['screenshot']['path']).relative_to(ROOT)), 'side_by_side': str(output.relative_to(ROOT)), 'region': region, 'mean_absolute_channel_difference': difference, 'status': 'awaiting_visual_inspection'})
        print(state['name'], round(difference, 4))
    sheet = Image.new('RGB', (max(panel.width for panel in panels), sum(panel.height + 8 for panel in panels)), 'white')
    top = 0
    for panel in panels:
        sheet.paste(panel, (0, top))
        top += panel.height + 8
    sheet.save(REPORTS / 'level-visual-contact-sheet.png')
    (REPORTS / 'level-visual-comparison.json').write_text(json.dumps({'schema_version': 1, 'status': 'awaiting_visual_inspection', 'comparisons': rows, 'contact_sheet': str((REPORTS / 'level-visual-contact-sheet.png').relative_to(ROOT))}, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    run()
