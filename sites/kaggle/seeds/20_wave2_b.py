import json
from pathlib import Path


def seed_public_runs(conn, folder):
    bundle = json.loads((folder/'runs.json').read_text())
    linked = json.loads((folder/'linked.json').read_text())
    for path, book in {**linked, **bundle['entries']}.items():
        version = book.get('version', 1)
        conn.execute('''INSERT OR IGNORE INTO code_books(path,title,author,category,meta,votes,version,cells)
                        VALUES(?,?,?,'Notebooks',?,?,?,'[]')''',
                     (path,book['title'],book['author'],json.dumps(book),book['votes'],version))
        conn.execute('INSERT OR IGNORE INTO code_versions VALUES(?,?,?,?,?)',
                     (path,version,book['title'],'[]',''))
    for path, run in bundle['runs'].items():
        row = conn.execute('SELECT title,version,meta,cells FROM code_books WHERE path=?',(path,)).fetchone()
        if not row:
            continue
        title, version, meta, cells = row
        details = json.loads(meta)
        details['run_record'] = run
        if path == '/code/pablodiegoo/petfinder-ai-fur-good-pawpledge' and version == 2:
            study = json.loads((folder/'pawpledge.json').read_text())
            details['reconstructed_version'] = 2
            payload = json.dumps(study['cells'])
            conn.execute('UPDATE code_books SET cells=?,meta=? WHERE path=?',(payload,json.dumps(details),path))
            conn.execute('UPDATE code_versions SET cells=? WHERE path=? AND version=?',(payload,path,version))
            continue
        conn.execute('UPDATE code_books SET meta=? WHERE path=?', (json.dumps(details),path))
        existing = json.loads(cells)
        if existing and (len(existing) != 2 or not existing[-1]['text'].startswith('import pandas as pd')):
            continue
        facts = [details.get('language','Python'), details.get('runtime') or run.get('runtime')]
        if run.get('totalLines'):
            facts.append(f"{run['totalLines']:,} lines")
        sections = [('Notebook summary',title),('Run details',' · '.join(filter(None,facts)))]
        if run.get('inputs'):
            sections.append(('Input','\n'.join(run['inputs'])))
        if run.get('files'):
            sections.append(('Output','\n'.join(f'{name} · {size:,} B' for name,size in run['files'].items())))
        if run.get('versions'):
            sections.append(('Version History','\n'.join(f'Version {number} · {lines:,} lines' for number,lines in run['versions'].items())))
        scores = run.get('scores') or details.get('scores')
        if scores:
            sections.append(('Scores','\n'.join(f'{label}: {value}' for label,value in scores)))
        summary = json.dumps([dict(kind='markdown',text=f'## {heading}\n\n{body}') for heading,body in sections])
        conn.execute('UPDATE code_books SET cells=? WHERE path=?',(summary,path))
        conn.execute('UPDATE code_versions SET cells=? WHERE path=? AND version=?',(summary,path,version))


def apply_seed(conn):
    reading=Path(__file__).resolve().parents[1]/'static/wave2_b/reading'
    history = json.loads((reading.parent/'notebook/rolling.json').read_text())
    conn.execute('''CREATE TABLE IF NOT EXISTS wb_rolling_comments(
        id INTEGER PRIMARY KEY, author TEXT, age TEXT, votes INTEGER, body TEXT,
        portrait TEXT, position INTEGER, voted INTEGER NOT NULL DEFAULT 0)''')
    conn.executemany('''INSERT OR IGNORE INTO wb_rolling_comments
        (id,author,age,votes,body,portrait,position) VALUES (?,?,?,?,?,?,?)''',
        [(*row,position) for position,row in enumerate(history)])
    assets=reading.parent/'b7'
    notebook=json.loads((reading/'notebook.json').read_text())
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS wb_reading_material(name TEXT PRIMARY KEY, body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS wb_pinned_work(slug TEXT PRIMARY KEY,title TEXT,category TEXT,age TEXT,score TEXT,art TEXT);
    ''')
    conn.executemany('INSERT OR IGNORE INTO wb_reading_material VALUES(?,?)',[
        ('keyajeni',(assets/'member.json').read_text()),
        ('guide',(reading/'sections.json').read_text()),('python',json.dumps(notebook['python'])),
        ('pandas',json.dumps(["You can't work with data if you can't read it. Get started here.",
            'Pro data scientists do this dozens of times a day. You can, too!',
            'Extract insights from your data.', 'Scale up your level of insight. The more complex the dataset, the more this matters.',
            'Deal with the most common data problems.', 'Data comes in from many sources. Help it all make sense together.']))])
    conn.executemany('INSERT OR IGNORE INTO wb_pinned_work VALUES(?,?,?,?,?,?)',[
        ('gpf-matched-news-7056-responses-from-12-models','GPF Matched-News: 7056 Responses from 12 Models','Dataset','3 months ago','9 upvotes','news'),
        ('playground-series-s6e11','Predicting Credit Card Fraud','Competition','17 days ago','186th / 3,768','fraud')])
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='code_versions'").fetchone():
        conn.execute('INSERT OR IGNORE INTO code_versions VALUES(?,?,?,?,?)',('/code/benhamner/python-data-visualizations',14,'Python Data Visualizations',json.dumps(notebook['previous']),'Save & Run All'))
    records=json.loads(Path(__file__).resolve().parents[1].joinpath('static/wave2_b/public_read/records.json').read_text())
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS wb_public_replies(id INTEGER PRIMARY KEY,author TEXT,age TEXT,votes INTEGER,body TEXT,photo TEXT);
        CREATE TABLE IF NOT EXISTS wb_read_actions(scope TEXT,action TEXT,target INTEGER,PRIMARY KEY(scope,action,target));
        CREATE TABLE IF NOT EXISTS wb_thread_messages(id INTEGER PRIMARY KEY,scope TEXT,parent INTEGER,body TEXT);
    ''')
    conn.executemany('INSERT OR IGNORE INTO wb_public_replies VALUES(?,?,?,?,?,?)',records['replies'])
    public = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_b/public.json').read_text())
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS wb_tasks(href TEXT PRIMARY KEY,title TEXT,description TEXT,author TEXT,votes INTEGER,voted INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS wb_public_data(name TEXT PRIMARY KEY,content TEXT);
        CREATE TABLE IF NOT EXISTS wb_model_files(href TEXT PRIMARY KEY,filename TEXT,payload BLOB);
        CREATE TABLE IF NOT EXISTS wb_notebook_access(handle TEXT PRIMARY KEY,signed_in INTEGER NOT NULL);
        INSERT OR IGNORE INTO wb_notebook_access VALUES('demo_kaggler',1);
    ''')
    conn.executemany('INSERT OR IGNORE INTO wb_tasks(href,title,description,author,votes) VALUES(?,?,?,?,?)',public.pop('tasks'))
    iris_cells=public.pop('cells')
    for index in range(3,16):
        iris_cells[index]['plot']=f'iris-{index}.png'
    cells=json.dumps(iris_cells)
    extra=json.loads(Path(__file__).resolve().parents[1].joinpath('static/wave2_b/notebook_content.json').read_text())
    public['titanic_history']=extra['history']
    public['paw_comments']=extra['comments']
    for key in ('thread','staff','udon'):
        public[key]=records[key]
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='code_books'").fetchone():
        seed_public_runs(conn, reading.parent/'notebook')
        for name,owner in [('kishor','kishor1123'),('bigbag','bigbag1983'),('dennis','dennis6886')]:
            entry=conn.execute('SELECT path,meta,version FROM code_books WHERE path LIKE ?',('/code/'+owner+'/%',)).fetchone()
            if not entry:continue
            path,meta,version=entry
            fields=json.loads(meta)
            fields.update(records[name]['meta'])
            if name=='bigbag':
                source=conn.execute("SELECT meta FROM code_books WHERE path LIKE '/code/kishor1123/%'").fetchone()
                if source:
                    fields['related']=json.loads(source[0]).get('related',{})
                    fields['related']['Notebooks']=[['ntl-glm-prefix-ab','']]
            conn.execute('UPDATE code_books SET meta=? WHERE path=?',(json.dumps(fields),path))
            if records[name].get('cells'):
                content=json.dumps(records[name]['cells'])
                conn.execute('UPDATE code_books SET cells=? WHERE path=?',(content,path))
                conn.execute('UPDATE code_versions SET cells=? WHERE path=? AND version=?',(content,path,version))
        fork=json.loads((assets/'fork.json').read_text())
        fork_path='/code/bigbag1983/ntl-0743-fork'
        existing=conn.execute('SELECT meta FROM code_books WHERE path=?',(fork_path,)).fetchone()
        if existing:
            metadata=json.loads(existing[0])
            metadata.update(fork['meta'])
            metadata['scores']=[['Public Score','0.743'],['Best Score','0.743 V1']]
            content=json.dumps(fork['cells'])
            conn.execute('UPDATE code_books SET meta=?,cells=? WHERE path=?',(json.dumps(metadata),content,fork_path))
            conn.execute('UPDATE code_versions SET cells=? WHERE path=? AND version=1',(content,fork_path))
        history_file=Path(__file__).resolve().parents[1]/'static/wave2_b/public_read/history.json'
        for number,items in (json.loads(history_file.read_text()) if history_file.exists() else {}).items():
            conn.execute('INSERT OR IGNORE INTO code_versions VALUES(?,?,?,?,?)',('/code/benhamner/python-data-visualizations',int(number),'Python Data Visualizations',json.dumps(items),''))
        for book in extra['books']:
            content=json.dumps(book['cells'])
            conn.execute('INSERT OR IGNORE INTO code_books(path,title,author,category,meta,votes,version,cells) VALUES(?,?,?,?,?,?,?,?)',
                         (book['path'],book['title'],book['author'],'Notebooks',json.dumps(book['meta']),book['votes'],book['version'],content))
            conn.execute('INSERT OR IGNORE INTO code_versions VALUES(?,?,?,?,?)',(book['path'],book['version'],book['title'],content,''))
        tutorial='/code/alexisbcook/titanic-tutorial'
        content=json.dumps(extra['titanic'])
        conn.execute('UPDATE code_books SET cells=? WHERE path=? AND version=22',(content,tutorial))
        conn.execute('UPDATE code_versions SET cells=? WHERE path=? AND version=22',(content,tutorial))
        path='/code/benhamner/python-data-visualizations'
        conn.execute('UPDATE code_books SET cells=? WHERE path=?',(cells,path))
        conn.execute('UPDATE code_versions SET cells=? WHERE path=? AND version=15',(cells,path))
    conn.executemany('INSERT OR IGNORE INTO wb_public_data VALUES(?,?)',[(key,json.dumps(value)) for key,value in public.items()])
    bundle = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_b/catalog.json').read_text())
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS wb_catalog(href TEXT PRIMARY KEY, kind TEXT, title TEXT, section TEXT, details TEXT, votes INTEGER DEFAULT 0, voted INTEGER DEFAULT 0, joined INTEGER DEFAULT 0, created INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS wb_topics(href TEXT PRIMARY KEY, parent TEXT, title TEXT, author TEXT, age TEXT, body TEXT, icon TEXT, votes INTEGER, voted INTEGER DEFAULT 0, reacted INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS wb_comments(id INTEGER PRIMARY KEY, parent TEXT, author TEXT, body TEXT, UNIQUE(parent,author,body));
        CREATE TABLE IF NOT EXISTS wb_submissions(id INTEGER PRIMARY KEY, parent TEXT, filename TEXT, description TEXT, score REAL, entries INTEGER);
        CREATE TABLE IF NOT EXISTS wb_art(kind TEXT PRIMARY KEY, image TEXT);
    ''')
    conn.executemany('INSERT OR IGNORE INTO wb_art VALUES(?,?)', bundle['heroes'].items())
    for row in bundle['records']:
        if row['kind'] == 'models':
            row['framework'] = 'Keras' if '/keras/' in row['href'] else 'TensorFlow' if '/google/' in row['href'] else 'PyTorch' if row['section'] != 'Trending Models' else 'API'
        conn.execute('INSERT OR IGNORE INTO wb_catalog VALUES(?,?,?,?,?,?,0,?,0)',
                     (row['href'],row['kind'],row['title'],row['section'],json.dumps(row),row['votes'],row.get('action')=='Submit Prediction'))
    for topic in bundle['topics']:
        conn.execute('INSERT OR IGNORE INTO wb_topics VALUES(:href,:parent,:title,:author,:age,:body,:icon,:votes,0,0)',topic)
        conn.executemany('INSERT OR IGNORE INTO wb_comments(parent,author,body) VALUES(?,?,?)',[(topic['href'],*reply) for reply in topic['replies']])
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='home_catalog'").fetchone():
        conn.execute('INSERT OR IGNORE INTO home_catalog SELECT href,title FROM wb_catalog')
        conn.execute('INSERT OR IGNORE INTO home_catalog SELECT href,title FROM wb_topics')
