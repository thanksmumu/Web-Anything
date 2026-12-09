import json
import os
from pathlib import Path

from PIL import Image, ImageChops, ImageStat


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
CAPTURES = Path('evidence/browser-worker/authorized-browser-export/routes')


def compare(name, source, candidate, region):
    source_image = Image.open(ROOT / source).convert('RGB')
    candidate_image = Image.open(candidate).convert('RGB')
    assert source_image.size == candidate_image.size
    difference = sum(ImageStat.Stat(ImageChops.difference(source_image, candidate_image)).mean) / 3
    content_difference = sum(ImageStat.Stat(ImageChops.difference(source_image.crop(region), candidate_image.crop(region))).mean) / 3
    side = Image.new('RGB', (source_image.width * 2, source_image.height))
    side.paste(source_image)
    side.paste(candidate_image, (source_image.width, 0))
    output = REPORTS / ('compare-' + name + '.png')
    side.save(output)
    return {'name': name, 'source': str(source), 'candidate': str(Path(candidate).relative_to(ROOT)), 'side_by_side': str(output.relative_to(ROOT)), 'viewport': list(source_image.size), 'mean_absolute_channel_difference': difference, 'content_region': list(region), 'content_region_difference': content_difference, 'status': 'awaiting_visual_inspection'}


def run():
    checks = json.loads((REPORTS / 'hotel-detail-checks.json').read_text())
    assert checks['status'] == 'passed'
    sources = {'room-dialog': 'room-open', 'policy': 'policy-tab', 'facilities': 'facilities-drawer', 'location': 'location-drawer', 'reviews': 'reviews-matching', 'expanded-rooms': 'expanded-rooms'}
    for identifier in ['518117764', '518115874', '518115897', '518117804']:
        sources['room-' + identifier] = 'room-' + identifier
    sources['overview-return'] = 'complete-assets'
    rows = []
    for name, capture in sources.items():
        region = (960, 0, 1920, 992) if name in ['policy', 'facilities', 'location', 'reviews'] else (192, 99, 1728, 893) if name.startswith('room') else (0, 0, 1920, 992)
        rows.append(compare(name, CAPTURES / ('sitewide-hotel-126754829-' + capture + '.source-visible.png'), checks['screenshots'][name]['path'], region))
    responsive = json.loads((REPORTS / 'hotel-responsive-checks.json').read_text())
    assert responsive['status'] == 'passed'
    for state in responsive['states']:
        name = state['name']
        if name == 'reviews':
            continue
        capture = 'responsive' if name == 'overview' else 'policy-responsive-matching'
        region = (0, 0, 1366, 768) if name == 'overview' else (406, 0, 1366, 768)
        rows.append(compare('responsive-' + name, CAPTURES / ('sitewide-hotel-126754829-' + capture + '.source-visible.png'), state['screenshot']['path'], region))
    (REPORTS / 'visual-comparison.json').write_text(json.dumps({'schema_version': 1, 'status': 'awaiting_visual_inspection', 'comparisons': rows}, ensure_ascii=False, indent=2) + '\n')
    for item in rows:
        print(item['name'], round(item['mean_absolute_channel_difference'], 3), round(item['content_region_difference'], 3))


if __name__ == '__main__':
    run()
