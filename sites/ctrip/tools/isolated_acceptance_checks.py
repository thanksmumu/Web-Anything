import hashlib
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR']).resolve()
PAIRS = [('seed.db', 'instance.db'), ('search-seed.db', 'search-instance.db')]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    REPORTS.mkdir(parents=True, exist_ok=True)
    seeds = {seed: digest(BASE / seed) for seed, runtime in PAIRS}
    result = {'schema_version': 1, 'status': 'failed', 'synthetic_seed_only': True}
    server = None
    with tempfile.TemporaryDirectory(prefix='synthetic-check-', dir=REPORTS) as temporary:
        isolated = Path(temporary) / 'sites' / BASE.name
        isolated.mkdir(parents=True)
        for pattern in ('*.py', '*.json', '*.txt'):
            for source in BASE.glob(pattern):
                shutil.copyfile(source, isolated / source.name)
        shutil.copytree(BASE / 'tools', isolated / 'tools', ignore=shutil.ignore_patterns('__pycache__'))
        for name in ('assets', 'templates', 'vendor'):
            (isolated / name).symlink_to(BASE / name, target_is_directory=True)
        for seed, runtime in PAIRS:
            shutil.copyfile(BASE / seed, isolated / seed)
            shutil.copyfile(isolated / seed, isolated / runtime)
        shutil.copyfile(BASE / 'rail-seed.db', isolated / 'rail-seed.db')
        with sqlite3.connect(isolated / 'instance.db') as connection:
            assert connection.execute('select count(*) from orders where id in (?, ?)', ('SIM000003', 'SIM000004')).fetchone()[0] == 0
        result['generated_ids_absent_before_replay'] = True
        (isolated / '.isolated-check.json').write_text(json.dumps({'synthetic_seed_sha256': seeds}))
        stop = Path(temporary) / 'stop'
        identity_path = Path(temporary) / 'identity.json'
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            port = reservation.getsockname()[1]
        url = 'http://127.0.0.1:' + str(port)
        environment = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', WEBHARBOR_BASE_URL=url, WEBHARBOR_BROWSER_CLIENT=str(ROOT / 'scripts/browser_worker_client.py'), WEBHARBOR_GENERATE_TEST_FIXTURES='1')
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with (REPORTS / 'isolated-server.log').open('w') as server_log:
                server = subprocess.Popen([sys.executable, '-B', str(isolated / 'tools/run_check_server.py'), '--port', str(port), '--stop-file', str(stop), '--identity-file', str(identity_path), '--block-outbound'], stdout=server_log, stderr=subprocess.STDOUT, env=environment)
                for attempt in range(80):
                    if server.poll() is not None:
                        raise RuntimeError('Isolated server exited before health check')
                    try:
                        with opener.open(url + '/_health', timeout=1) as response:
                            assert json.load(response)['site_id'] == BASE.name
                        break
                    except OSError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError('Isolated server health timeout')
                identity = json.loads(identity_path.read_text())
                assert identity['app_base'] == str(isolated)
                assert identity['outbound_blocked']
                assert len(identity['databases']) == len(PAIRS)
                for row, (seed, runtime) in zip(identity['databases'], PAIRS):
                    path = isolated / runtime
                    assert row['runtime'] == str(path) and row['sqlite_path_matches']
                    assert (row['device'], row['inode']) == (path.stat().st_dev, path.stat().st_ino)
                    assert path.read_bytes() == (isolated / seed).read_bytes()
                    assert not path.samefile(BASE / runtime)
                result['database_identity'] = {'status': 'passed', 'server_and_test_base_match': True, 'sqlite_resolved_paths_and_inodes_match': True, 'original_runtime_not_opened': True, 'initial_runtime_seed_identical': True, 'server_outbound_network_blocked': True, 'bind': '127.0.0.1', 'port': port, 'owned_pid': server.pid}
                with (REPORTS / 'isolated-acceptance.log').open('w') as log:
                    checked = subprocess.run([sys.executable, '-B', str(isolated / 'tools/acceptance_checks.py')], env=environment, stdout=log, stderr=subprocess.STDOUT, timeout=850)
                result['acceptance_returncode'] = checked.returncode
                acceptance = json.loads((REPORTS / 'acceptance-checks.json').read_text())
                result['acceptance_status'] = acceptance['status']
                result['acceptance_checks'] = [{'name': item['name'], 'status': item['status'], 'error': item.get('error')} for item in acceptance['checks']]
        except Exception as error:
            result['error'] = type(error).__name__ + ': ' + str(error)
        finally:
            for name in ('replay-session.txt', 'acceptance-session.txt'):
                session_file = REPORTS / name
                if session_file.exists():
                    subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/browser_worker_client.py'), 'close', session_file.read_text().strip()], capture_output=True, timeout=30)
            rounds = []
            if server and server.poll() is None:
                try:
                    for number in (1, 2):
                        with opener.open(urllib.request.Request(url + '/api/reset', data=b'', method='POST'), timeout=5) as response:
                            assert response.status == 200
                        databases = []
                        for seed, runtime in PAIRS:
                            with sqlite3.connect(isolated / runtime) as connection:
                                integrity = connection.execute('pragma integrity_check').fetchone()[0]
                            databases.append({'seed': seed, 'runtime': runtime, 'seed_sha256': digest(isolated / seed), 'runtime_sha256': digest(isolated / runtime), 'seed_immutable': digest(isolated / seed) == seeds[seed] == digest(BASE / seed), 'byte_identical': (isolated / seed).read_bytes() == (isolated / runtime).read_bytes(), 'sqlite_integrity': integrity})
                        rounds.append({'round': number, 'databases': databases})
                    result['reset'] = {'status': 'passed' if all(row['seed_immutable'] and row['byte_identical'] and row['sqlite_integrity'] == 'ok' for item in rounds for row in item['databases']) else 'failed', 'rounds': rounds}
                except Exception as error:
                    result['reset'] = {'status': 'failed', 'error': str(error)}
                stop.touch()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.terminate()
                    server.wait(timeout=5)
            result['server_stopped'] = server is not None and server.poll() is not None
            result['status'] = 'passed' if result.get('acceptance_status') == 'passed' and result.get('reset', {}).get('status') == 'passed' and result['server_stopped'] else 'failed'
    result['disposable_copy_removed'] = True
    (REPORTS / 'isolated-acceptance.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2), flush=True)
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(run())
