import ast
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import urllib.request
from pathlib import Path

from browser_replay import worker

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
URL = os.environ.get('WEBHARBOR_BASE_URL', 'http://127.0.0.1:5002')
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
PAIRS = [('seed.db', 'instance.db'), ('search-seed.db', 'search-instance.db')]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    original_seeds = {seed: digest(BASE / seed) for seed, runtime in PAIRS}
    runs = []
    scripts = ['car_boundary_checks', 'browser_replay', 'acceptance_checks', 'hotel_repair_checks', 'global_search_replay', 'transport_boundary_checks', 'vacation_checks', 'vacation_results_state_checks', 'vacation_error_checks', 'ai_calendar_checks', 'ai_planner_checks', 'vacation_repair_gates', 'compare_baseline_desktop']
    for name in scripts:
        with (REPORTS / (name + '-run.log')).open('w') as log:
            try:
                result = subprocess.run([sys.executable, '-B', str(BASE / 'tools' / (name + '.py'))], stdout=log, stderr=subprocess.STDOUT, timeout=650)
                runs.append({'script': name, 'returncode': result.returncode, 'execution': 'completed', 'acceptance': 'read_generated_report_not_exit_code'})
            except subprocess.TimeoutExpired:
                runs.append({'script': name, 'execution': 'timed_out', 'status': 'failed'})
        for session_file in ['replay-session.txt', 'acceptance-session.txt', 'global-search-session.txt']:
            path = REPORTS / session_file
            if path.exists():
                try:
                    worker('close', path.read_text().strip())
                except Exception:
                    pass
        (REPORTS / 'suite-execution.json').write_text(json.dumps({'schema_version': 1, 'runs': runs}, indent=2) + '\n')
        print(name, runs[-1], flush=True)
    syntax = []
    for path in sorted(BASE.rglob('*.py')):
        if 'vendor' not in path.parts:
            ast.parse(path.read_text())
            syntax.append(str(path.relative_to(BASE)))
    (REPORTS / 'syntax-check.json').write_text(json.dumps({'schema_version': 1, 'status': 'passed', 'files': syntax}, indent=2) + '\n')
    rounds = []
    for number in [1, 2]:
        request = urllib.request.Request(URL + '/api/reset', data=b'', method='POST')
        response = OPENER.open(request)
        row = {'round': number, 'http_status': response.status, 'response': json.load(response), 'databases': []}
        for seed, runtime in PAIRS:
            with sqlite3.connect(BASE / runtime) as connection:
                integrity = connection.execute('pragma integrity_check').fetchone()[0]
            row['databases'].append({'seed': seed, 'runtime': runtime, 'seed_sha256': digest(BASE / seed), 'runtime_sha256': digest(BASE / runtime), 'seed_immutable': digest(BASE / seed) == original_seeds[seed], 'byte_identical': (BASE / seed).read_bytes() == (BASE / runtime).read_bytes(), 'sqlite_integrity': integrity})
        rounds.append(row)
    passed = all(row['http_status'] == 200 and all(db['seed_immutable'] and db['byte_identical'] and db['sqlite_integrity'] == 'ok' for db in row['databases']) for row in rounds)
    (REPORTS / 'reset-checks.json').write_text(json.dumps({'schema_version': 1, 'status': 'passed' if passed else 'failed', 'endpoint': 'POST /api/reset', 'rounds': rounds}, indent=2) + '\n')
    print('reset', passed, flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(run())
