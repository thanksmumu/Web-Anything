import argparse
import json
import subprocess
import time
from pathlib import Path

from lxml import html


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
CLIENT = ROOT / 'scripts/browser_worker_client.py'
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'
SORTS = ['最相关', '最近入住', '高分优先', '低分优先']


def worker(*arguments):
    result = subprocess.run(['python3', '-B', str(CLIENT), *arguments], text=True, capture_output=True, check=True)
    return json.loads(result.stdout)


def run(session_id, start_sort, current_sort, assets_only=False):
    report_path = ROOT / ('evidence/hotel-b2-review-asset-captures.json' if assets_only else 'evidence/hotel-b2-review-state-captures.json')
    records = json.loads(report_path.read_text())['records'] if start_sort else []
    for sort_index, sort_label in enumerate(SORTS):
        if sort_index < start_sort:
            continue
        for tag_index in range(16):
            if any(record['sort'] == sort_index and record['tag'] == tag_index for record in records):
                continue
            selector = '[class*="drawer_drawerMask__"] button.Y6jbaTqhIt3qdU3xFKfj >> nth=' + str(tag_index)
            worker('click', session_id, '[class*="drawer_drawerMask__"] button.Y6jbaTqhIt3qdU3xFKfj >> nth=0')
            time.sleep(0.5)
            worker('click', session_id, '[class*="drawer_drawerMask__"] .gEdAY0hpenkKEuXxkokx >> nth=3')
            worker('click', session_id, '[class*="drawer_drawerMask__"] .JeWGif0NyltTSGyrmAuB >> nth=3 >> li >> nth=' + str(sort_index))
            time.sleep(2)
            if tag_index:
                worker('click', session_id, selector)
            time.sleep(2)
            route_id = f'sitewide-hotel-126754829-review-s{sort_index}-t{tag_index}-b2' + ('-assets' if assets_only else '')
            capture = worker('capture', session_id, '--route-id', route_id, '--max-assets', '2000' if assets_only else '130')
            document = json.loads(Path(capture['snapshot_path']).read_text())
            drawer = html.fromstring(document['html']).xpath('//*[contains(@class,"drawer_drawerMask__")]')[0]
            sort_value = drawer.xpath('.//div[contains(@class,"I78VcJaV3ND8GgqW_geb")]')[-1].text_content()
            assert sort_value == sort_label, (route_id, sort_value)
            tags = drawer.xpath('.//button[contains(@class,"Y6jbaTqhIt3qdU3xFKfj")]')
            if tag_index:
                assert 'HteG2KwV0zK560YQAbkY' in tags[tag_index].get('class', ''), route_id
            record = {'sort': sort_index, 'tag': tag_index, 'sort_label': sort_label, 'tag_label': tags[tag_index].text_content(), 'action': 'click', 'target': selector, 'capture': capture}
            records.append(record)
            report_path.write_text(json.dumps({'schema_version': 1, 'status': 'running', 'session_id': session_id, 'records': records}, ensure_ascii=False, indent=2) + '\n')
            print(route_id, tags[tag_index].text_content(), flush=True)
    worker('click', session_id, '[class*="drawer_drawerMask__"] button.Y6jbaTqhIt3qdU3xFKfj >> nth=0')
    report_path.write_text(json.dumps({'schema_version': 1, 'status': 'passed', 'session_id': session_id, 'records': records, 'upstream_mutations': 0}, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('session_id')
    parser.add_argument('--start-sort', type=int, default=0)
    parser.add_argument('--current-sort', default='高分优先')
    parser.add_argument('--assets-only', action='store_true')
    arguments = parser.parse_args()
    run(arguments.session_id, arguments.start_sort, arguments.current_sort, arguments.assets_only)
