import json
import os
import time
import urllib.request
from pathlib import Path

from lxml import html
from PIL import Image, ImageChops, ImageStat

from global_search_replay import worker


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5010')
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'


def geometry(capture):
    document = html.fromstring(capture['html'])
    selectors = {
        'sidebar': '//*[contains(concat(" ",normalize-space(@class)," ")," lsn_small_left_nav_container_KMgI- ")]',
        'content': '//*[@id="hp_container"]',
    }
    styles = {item['node_id']: item for item in capture['computed_styles']}
    result = {}
    for name, selector in selectors.items():
        element = document.xpath(selector)[0]
        node_id = element.get('data-webanything-node-id')
        style = styles[node_id]
        result[name] = {'class': element.get('class', ''), 'rect': style['rect'], 'padding_left': style['style']['paddingLeft']}
    return result


def run():
    records = []
    comparisons = []
    samples = [
        (900, 700, 'shanghai-guide-responsive-b3'),
        (1280, 992, 'guide-responsive-1280-b1'),
        (1281, 992, 'guide-responsive-1281-b1'),
        (1440, 992, 'guide-responsive-1440-b1'),
        (1920, 992, 'global-search-shanghai-guide-b3'),
    ]
    for width, height, source_id in samples:
        session_id = None
        record = {'width': width, 'height': height, 'source_capture': str((CAPTURES / (source_id + '.json')).relative_to(ROOT))}
        try:
            session_id = worker('open', '--kind', 'candidate', '--url', URL + '/guides/shanghai', '--width', str(width), '--height', str(height))['session_id']
            snapshot = worker('snapshot', session_id)
            captured = worker('screenshot', session_id, '--name', 'guide-responsive-' + str(width) + '-b1')
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            audit = None
            for attempt in range(30):
                with opener.open(URL + '/api/runtime-audit', timeout=10) as response:
                    audits = json.load(response)
                matching = [item for item in audits if item['route'] == '/guides/shanghai' and item['width'] == width and 'guide_navigation' in item]
                if matching:
                    audit = matching[-1]
                    break
                time.sleep(0.2)
            if audit is None:
                raise AssertionError('No guide geometry audit')
            source = json.loads((CAPTURES / (source_id + '.json')).read_text())
            expected = geometry(source)
            actual = audit['guide_navigation']
            record.update({'source_geometry': expected, 'candidate_geometry': actual, 'screenshot': captured, 'snapshot': snapshot, 'runtime_audit': audit})
            for name in expected:
                if actual[name]['class'] != expected[name]['class']:
                    raise AssertionError(name + ' responsive class mismatch')
                for dimension in ['x', 'y', 'width']:
                    if abs(actual[name]['rect'][dimension] - expected[name]['rect'][dimension]) > 1:
                        raise AssertionError(name + ' ' + dimension + ' differs')
                if actual[name]['padding_left'] != expected[name]['padding_left']:
                    raise AssertionError(name + ' padding differs')
            source_image = Image.open(CAPTURES / (source_id + '.source-visible.png')).convert('RGB')
            local_image = Image.open(captured['path']).convert('RGB')
            if source_image.size != local_image.size:
                raise AssertionError('Screenshot viewport differs')
            comparison = Image.new('RGB', (width * 2, height))
            comparison.paste(source_image, (0, 0))
            comparison.paste(local_image, (width, 0))
            comparison_path = REPORTS / ('guide-' + str(width) + '-side-by-side.png')
            comparison.save(comparison_path)
            difference = sum(ImageStat.Stat(ImageChops.difference(source_image, local_image)).mean) / 3
            comparisons.append({'page': 'guide', 'viewport': {'width': width, 'height': height}, 'source': record['source_capture'].replace('.json', '.source-visible.png'), 'candidate': captured['path'], 'side_by_side': str(comparison_path.relative_to(ROOT)), 'mean_absolute_rgb_difference': difference})
            logs = worker('logs', session_id)
            failures = [item for item in logs.get('requests', []) if item.get('status', 0) >= 400]
            if failures or logs.get('console_errors') or logs.get('blocked_requests'):
                raise AssertionError('Console or network failure')
            record.update({'status': 'passed', 'browser_logs': logs})
        except Exception as error:
            record.update({'status': 'failed', 'error': str(error)})
        finally:
            if session_id:
                worker('close', session_id)
        records.append(record)
        print(width, record['status'], record.get('error', ''), flush=True)
    report = {'schema_version': 1, 'status': 'passed' if all(item['status'] == 'passed' for item in records) else 'failed', 'scope': 'Shanghai guide responsive sidebar classes and horizontal geometry only; not sitewide responsive acceptance', 'checks': records, 'comparisons': comparisons}
    (REPORTS / 'guide-responsive-checks.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
