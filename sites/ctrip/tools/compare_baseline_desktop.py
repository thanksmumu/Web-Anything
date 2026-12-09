import json
import os
from pathlib import Path

from PIL import Image
from color_managed_comparison import compare_screenshots


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
CAPTURES = ROOT / 'evidence/browser-worker/authorized-browser-export/routes'


def run():
    acceptance = json.loads((REPORTS / 'acceptance-checks.json').read_text())
    assert acceptance['status'] == 'passed'
    screenshots = json.loads((REPORTS / 'desktop-screenshots.json').read_text())
    captures = {'/': 'home-gap-b2-1793863690', '/trains': 'train-home', '/trains/results': 'train-results', '/signin': 'train-auth-boundary', '/flights': 'flight-home-b2'}
    rows = []
    panels = []
    for state in screenshots:
        route = state['route'].split('?')[0]
        if route not in captures:
            continue
        source_path = CAPTURES / (captures[route] + '.source-visible.png')
        candidate_path = Path(state['screenshot']['path'])
        output = REPORTS / ('baseline-visual-' + captures[route] + '.png')
        color_management = compare_screenshots(source_path, candidate_path, output)
        assert color_management['source']['dimensions'] == [1920, 992]
        pair = Image.open(output).convert('RGB')
        pair.thumbnail((1920, 496))
        panels.append(pair)
        rows.append({'route': state['route'], 'source': str(source_path.relative_to(ROOT)), 'candidate': str(candidate_path.relative_to(ROOT)), 'side_by_side': str(output.relative_to(ROOT)), 'viewport': [1920, 992], 'mean_absolute_channel_difference': color_management['mean_absolute_channel_difference'], 'color_management': color_management, 'status': 'awaiting_visual_inspection'})
    sheet = Image.new('RGB', (1920, 496 * len(panels)), 'white')
    for index, panel in enumerate(panels):
        sheet.paste(panel, (0, index * 496))
    sheet_path = REPORTS / 'baseline-visual-contact-sheet.png'
    sheet.save(sheet_path)
    report = {'schema_version': 1, 'status': 'awaiting_visual_inspection', 'comparisons': rows, 'contact_sheet': str(sheet_path.relative_to(ROOT)), 'exclusions': ['No source private order contents are captured or compared. Local orders use deterministic fictional fixtures; replay does not establish source account/order fidelity.']}
    (REPORTS / 'baseline-visual-comparison.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    run()
