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
    desktop = json.loads((REPORTS / 'hotel-date-checks.json').read_text())
    responsive = json.loads((REPORTS / 'hotel-date-responsive-checks.json').read_text())
    assert desktop['status'] == responsive['status'] == 'passed'
    rows = []
    sheets = []
    for state in desktop['states'] + responsive['states']:
        source_file = CAPTURES / (state['source_capture'] + '.json')
        document = json.loads(source_file.read_text())
        root = html.fromstring(document['html'])
        boxes = root.xpath('//*[contains(@class,"calendar-box") and contains(@class,"hs_calendar-box_")]')
        box = boxes[0] if boxes else root.xpath('//*[contains(@class,"hs_calendar-container_")]')[0]
        node_id = box.get('data-webanything-node-id')
        rect = next(row['rect'] for row in document['computed_styles'] if row['node_id'] == node_id)
        region = (round(rect['x']), round(rect['y']), round(rect['x'] + rect['width']), round(rect['y'] + rect['height']))
        source = Image.open(source_file.with_suffix('.source-visible.png')).convert('RGB')
        candidate = Image.open(state['screenshot']['path']).convert('RGB')
        assert source.size == candidate.size
        source_crop, candidate_crop = source.crop(region), candidate.crop(region)
        difference = sum(ImageStat.Stat(ImageChops.difference(source_crop, candidate_crop)).mean) / 3
        pair = Image.new('RGB', (source.width * 2, source.height), 'white')
        pair.paste(source)
        pair.paste(candidate, (source.width, 0))
        path = REPORTS / ('date-visual-' + state['name'] + '-side-by-side.png')
        pair.save(path)
        crop_pair = Image.new('RGB', (source_crop.width * 2, source_crop.height), 'white')
        crop_pair.paste(source_crop)
        crop_pair.paste(candidate_crop, (source_crop.width, 0))
        crop_pair.thumbnail((1200, 460))
        sheets.append(crop_pair)
        rows.append({'name': state['name'], 'source': str(source_file.with_suffix('.source-visible.png').relative_to(ROOT)), 'candidate': str(Path(state['screenshot']['path']).relative_to(ROOT)), 'side_by_side': str(path.relative_to(ROOT)), 'region': region, 'mean_absolute_channel_difference': difference, 'status': 'awaiting_visual_inspection'})
        print(state['name'], round(difference, 4))
    sheet = Image.new('RGB', (max(image.width for image in sheets), sum(image.height + 8 for image in sheets)), 'white')
    top = 0
    for image in sheets:
        sheet.paste(image, (0, top))
        top += image.height + 8
    sheet.save(REPORTS / 'date-visual-contact-sheet.png')
    (REPORTS / 'date-visual-comparison.json').write_text(json.dumps({'schema_version': 1, 'status': 'awaiting_visual_inspection', 'comparisons': rows, 'contact_sheet': str((REPORTS / 'date-visual-contact-sheet.png').relative_to(ROOT))}, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    run()
