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
    checks = json.loads((REPORTS / 'hotel-guest-checks.json').read_text())
    responsive = json.loads((REPORTS / 'hotel-guest-responsive-checks.json').read_text())
    assert checks['status'] == responsive['status'] == 'passed'
    states = checks['states'] + [{'name': 'responsive', 'source_capture': 'sitewide-hotel-guests-responsive-b3', 'screenshot': responsive['screenshot']}]
    rows = []
    sheets = []
    for state in states:
        name = state['name']
        source_file = CAPTURES / (state['source_capture'] + '.json')
        document = json.loads(source_file.read_text())
        root = html.fromstring(document['html'])
        source = Image.open(source_file.with_suffix('.source-visible.png')).convert('RGB')
        candidate = Image.open(state['screenshot']['path']).convert('RGB')
        assert source.size == candidate.size
        if name == 'family-confirmed':
            region = (470, 236, 606, 308)
        else:
            node = root.xpath('//*[contains(@class,"hs_guest-box_")]')[0]
            node_id = node.get('data-webanything-node-id')
            rect = next(record['rect'] for record in document['computed_styles'] if record['node_id'] == node_id)
            region = (int(rect['x']), int(rect['y']), int(rect['x'] + rect['width']), int(rect['y'] + rect['height']))
        source_crop, candidate_crop = source.crop(region), candidate.crop(region)
        difference = sum(ImageStat.Stat(ImageChops.difference(source_crop, candidate_crop)).mean) / 3
        pair = Image.new('RGB', (source.width * 2, source.height), 'white')
        pair.paste(source)
        pair.paste(candidate, (source.width, 0))
        path = REPORTS / ('guest-visual-' + name + '-side-by-side.png')
        pair.save(path)
        crop_pair = Image.new('RGB', (source_crop.width * 2, source_crop.height), 'white')
        crop_pair.paste(source_crop)
        crop_pair.paste(candidate_crop, (source_crop.width, 0))
        sheets.append(crop_pair)
        rows.append({'name': name, 'source': str(source_file.with_suffix('.source-visible.png').relative_to(ROOT)), 'candidate': str(Path(state['screenshot']['path']).relative_to(ROOT)), 'side_by_side': str(path.relative_to(ROOT)), 'region': region, 'mean_absolute_channel_difference': difference, 'status': 'awaiting_visual_inspection'})
        print(name, round(difference, 4))
    sheet = Image.new('RGB', (max(image.width for image in sheets), sum(image.height + 10 for image in sheets)), 'white')
    top = 0
    for image in sheets:
        sheet.paste(image, (0, top))
        top += image.height + 10
    sheet.save(REPORTS / 'guest-visual-contact-sheet.png')
    (REPORTS / 'guest-visual-comparison.json').write_text(json.dumps({'schema_version': 1, 'status': 'awaiting_visual_inspection', 'comparisons': rows, 'contact_sheet': str((REPORTS / 'guest-visual-contact-sheet.png').relative_to(ROOT))}, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    run()
