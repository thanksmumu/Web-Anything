import json
import os
from pathlib import Path

from PIL import Image
from lxml import html

from compare_hotel_details import compare


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])


def run():
    checks = json.loads((REPORTS / 'hotel-review-checks.json').read_text())
    assert checks['status'] == 'passed'
    rows = []
    for state in checks['states']:
        source = Path(state['source_capture']['screenshot_path']).relative_to(ROOT)
        settled_source = None
        if state['sort'] == 0 and state['tag'] == 5:
            original = Path(state['source_capture']['snapshot_path'])
            settled = original.with_name(original.stem + '-assets.json')
            original_drawer = html.fromstring(json.loads(original.read_text())['html']).xpath('//*[contains(@class,"drawer_drawerMask__")]')[0]
            settled_drawer = html.fromstring(json.loads(settled.read_text())['html']).xpath('//*[contains(@class,"drawer_drawerMask__")]')[0]
            assert original_drawer.text_content() == settled_drawer.text_content()
            settled_source = str(source)
            source = source.with_name(source.name.replace('.source-visible.png', '-assets.source-visible.png'))
        row = compare(f'review-s{state["sort"]}-t{state["tag"]}', source, state['screenshot']['path'], (960, 0, 1920, 992))
        row['sort'] = state['sort']
        row['tag'] = state['tag']
        if settled_source:
            row['initial_loading_screenshot'] = settled_source
            row['source_selection_reason'] = 'Identical public drawer text and selected tag; later bounded asset capture shows settled official photos instead of initial loading tiles.'
        rows.append(row)
    responsive = json.loads((REPORTS / 'hotel-responsive-checks.json').read_text())
    for state in responsive['states']:
        if state['name'] == 'reviews':
            source = Path('evidence/browser-worker/authorized-browser-export/routes/sitewide-hotel-126754829-review-responsive-b2.source-visible.png')
            row = compare('review-responsive', source, state['screenshot']['path'], (406, 0, 1366, 768))
            row['sort'], row['tag'] = -1, -1
            rows.append(row)
    selected = sorted([row for row in rows if row['sort'] >= 0], key=lambda row: row['content_region_difference'], reverse=True)[:4]
    selected += [next(row for row in rows if row['sort'] == sort and row['tag'] == 0) for sort in range(4)]
    sheet = Image.new('RGB', (1920, 992 * 2), 'white')
    for index, row in enumerate(selected):
        source = Image.open(ROOT / row['source']).convert('RGB').crop((960, 0, 1920, 992))
        candidate = Image.open(ROOT / row['candidate']).convert('RGB').crop((960, 0, 1920, 992))
        pair = Image.new('RGB', (1920, 992), 'white')
        pair.paste(source)
        pair.paste(candidate, (960, 0))
        pair = pair.resize((960, 496))
        sheet.paste(pair, ((index % 2) * 960, (index // 2) * 496))
    sheet.save(REPORTS / 'review-visual-contact-sheet.png')
    report = {'schema_version': 1, 'status': 'awaiting_visual_inspection', 'comparisons': rows, 'contact_sheet': str((REPORTS / 'review-visual-contact-sheet.png').relative_to(ROOT)), 'contact_sheet_states': [{'sort': row['sort'], 'tag': row['tag'], 'difference': row['content_region_difference']} for row in selected]}
    (REPORTS / 'review-visual-comparison.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print('Compared', len(rows), 'review states; max drawer difference', max(row['content_region_difference'] for row in rows))


if __name__ == '__main__':
    run()
