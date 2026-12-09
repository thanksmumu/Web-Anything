import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
REPORTS = Path(os.environ['WEBHARBOR_REPORT_DIR'])
PAIRS = [('seed.db', 'instance.db'), ('search-seed.db', 'search-instance.db')]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    original = {name: digest(BASE / name) for pair in PAIRS for name in pair}
    result = {'schema_version': 1, 'scope': 'isolated direct synthetic database fixture contract; not order UI replay', 'status': 'failed'}
    with tempfile.TemporaryDirectory(prefix='ctrip-fixture-', dir='/dev/shm') as temporary:
        isolated = Path(temporary) / BASE.name
        isolated.mkdir()
        for pattern in ('*.py', '*.json'):
            for source in BASE.glob(pattern):
                shutil.copyfile(source, isolated / source.name)
        shutil.copytree(BASE / 'tools', isolated / 'tools', ignore=shutil.ignore_patterns('__pycache__'))
        (isolated / 'vendor').symlink_to(BASE / 'vendor', target_is_directory=True)
        for seed, runtime in PAIRS:
            shutil.copyfile(BASE / seed, isolated / seed)
            shutil.copyfile(BASE / seed, isolated / runtime)
        shutil.copyfile(BASE / 'rail-seed.db', isolated / 'rail-seed.db')
        environment = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', WEBHARBOR_REPORT_DIR=temporary, WEBHARBOR_BROWSER_CLIENT=os.environ.get('WEBHARBOR_BROWSER_CLIENT', str(BASE.parents[1] / 'scripts/browser_worker_client.py')))

        def process(code):
            completed = subprocess.run([sys.executable, '-B', '-c', code], cwd=isolated, env=environment, capture_output=True, text=True, timeout=30)
            if completed.returncode:
                raise RuntimeError(completed.stderr.strip())
            return json.loads(completed.stdout)

        result['precondition'] = process('''
import contextlib, io, json, sys
sys.path.insert(0, 'tools')
import acceptance_checks as checks
with contextlib.redirect_stdout(io.StringIO()):
 checks.check('sqlite_persistence', checks.persistence)
assert checks.records[-1]['status'] == 'not_run'
assert checks.acceptance_status() == 'incomplete'
print(json.dumps({'status': 'passed', 'missing_fixture_workflow': 'not_run', 'browser_opened': bool(checks.session_id)}))
''')
        result['writer'] = process('''
import json, os, sqlite3
from pathlib import Path
from app import app, DB
with sqlite3.connect(DB) as connection:
 assert connection.execute("select count(*) from orders where id like 'SIM%'").fetchone()[0] == 0
 connection.execute('create table booking_details (order_id text primary key, service text, seat text, phone text, document text, trip text, return_date text)')
 for ident, kind, total, status, service, seat, trip, returning in [('SIM000003','train',553,'已退款','G532','二等座','oneway',''),('SIM000004','flight',1360,'待出行','MU5101','经济舱','round','2026-11-14')]:
  connection.execute('insert into orders values (?,?,?,?,?,?,?,?,?)', (ident,kind,'上海','北京','2026-11-08','测试夹具',total,status,'2026-11-04 09:00 创建订单'))
  connection.execute('insert into booking_details values (?,?,?,?,?,?,?)', (ident,service,seat,'','',trip,returning))
print(json.dumps({'status':'passed','pid':os.getpid(),'generated_ids':['SIM000003','SIM000004'],'http_actions':0,'browser_actions':0}))
''')
        result['reader'] = process('''
import json, os, sys
from pathlib import Path
sys.path.insert(0, 'tools')
from acceptance_checks import persisted_fixture_rows
details = persisted_fixture_rows(Path('instance.db'))
print(json.dumps({'status':'passed','pid':os.getpid(),'details':details}))
''')
        assert result['writer']['pid'] != result['reader']['pid']
        result['negative_control'] = process('''
import json, sqlite3, sys
from pathlib import Path
sys.path.insert(0, 'tools')
from acceptance_checks import persisted_fixture_rows
with sqlite3.connect('instance.db') as connection:
 connection.execute("update orders set total=0 where id='SIM000003'")
try:
 persisted_fixture_rows(Path('instance.db'))
except AssertionError:
 print(json.dumps({'status':'passed','corrupt_fixture_rejected':True}))
else:
 raise AssertionError('Corrupt fixture accepted')
''')
        result['reset'] = process('''
import hashlib, json
from pathlib import Path
from app import app
rounds = []
with app.test_client() as client:
 for number in (1, 2):
  response = client.post('/api/reset')
  assert response.status_code == 200
  databases = []
  for seed, runtime in [('seed.db','instance.db'),('search-seed.db','search-instance.db')]:
   assert Path(seed).read_bytes() == Path(runtime).read_bytes()
   databases.append({'seed':seed,'runtime':runtime,'sha256':hashlib.sha256(Path(seed).read_bytes()).hexdigest(),'byte_identical':True})
  rounds.append({'round':number,'databases':databases})
print(json.dumps({'status':'passed','rounds':rounds}))
''')
        result['source_candidate_databases_unchanged'] = all(digest(BASE / name) == expected for name, expected in original.items())
        assert result['source_candidate_databases_unchanged']
        result['status'] = 'passed'
    result['disposable_copy_removed'] = True
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / 'fixture-contract-checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'report': str(REPORTS / 'fixture-contract-checks.json')}))
    return 0


if __name__ == '__main__':
    raise SystemExit(run())
