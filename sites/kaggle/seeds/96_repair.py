import json
from pathlib import Path


def apply_seed(conn):
    records = json.loads(Path(__file__).with_name('repair_records.json').read_text())
    for path, fields in records['books'].items():
        meta = json.loads(conn.execute('SELECT meta FROM code_books WHERE path=?', (path,)).fetchone()[0])
        version = fields.pop('version')
        if not fields['logo']:
            fields['logo'] = conn.execute("SELECT json_extract(details,'$.icon') FROM wb_catalog WHERE href=?", (meta['sources'][0][1],)).fetchone()[0]
        meta.update(fields)
        if not conn.execute('SELECT 1 FROM wb_catalog WHERE href=?',(fields['sources'][0][1],)).fetchone():
            conn.execute('INSERT INTO wb_catalog(href,kind,title,section,details) VALUES(?,?,?,?,?)',
                         (fields['sources'][0][1],'competitions',fields['competition'],'Community',json.dumps(dict(icon=fields['logo'],category='Competition'))))
        conn.execute('UPDATE code_books SET meta=?,version=? WHERE path=?', (json.dumps(meta),version,path))
        if not conn.execute('SELECT 1 FROM code_versions WHERE path=? AND version=?', (path,version)).fetchone():
            conn.execute('UPDATE code_versions SET version=? WHERE path=? AND version=1', (version,path))
    conn.execute('CREATE TABLE discussion_listing(href TEXT PRIMARY KEY,position INTEGER,pinned INTEGER,comments TEXT)')
    conn.execute('CREATE TABLE discussion_watch(href TEXT PRIMARY KEY)')
    for position, topic in enumerate(records['topics']):
        conn.execute('INSERT OR IGNORE INTO wb_topics(href,parent,title,author,age,body,icon,votes) VALUES(:href,:parent,:title,:author,:age,"",:icon,:votes)',topic)
        conn.execute('INSERT INTO discussion_listing VALUES(?,?,?,?)',(topic['href'],position,topic['pinned'],topic['comments']))
    for href, fields in records['datasets'].items():
        details = json.loads(conn.execute('SELECT details FROM wb_catalog WHERE href=?',(href,)).fetchone()[0])
        auto=fields['synthetic']
        fields.update(frequency='Never',filename='automobile_dataset.csv' if auto else 'imagenet_100',tags=['Classification','Tabular','Synthetic'] if auto else ['Image','Computer Vision','Intermediate','Artificial Intelligence','Image Classification'])
        details.update(fields)
        title=records['directory'][href]['labels'][1]
        conn.execute('UPDATE wb_catalog SET details=?,votes=?,title=? WHERE href=?',(json.dumps(details),45 if auto else 14,title,href))
    conn.execute('CREATE TABLE org_listing(href TEXT PRIMARY KEY,thumb TEXT,title TEXT,description TEXT)')
    for href,entry in records['directory'].items():
        labels=entry['labels'];split=5 if href.startswith('/datasets/') else 3
        description=' '.join(labels[2:split])+'\n'+' '.join(labels[split:])
        conn.execute('INSERT INTO org_listing VALUES(?,?,?,?)',(href,entry['thumb'],labels[1],description))
        conn.execute('UPDATE wc_cards SET votes=(SELECT votes FROM wb_catalog WHERE href=?) WHERE href=?',(href,href))
    key='/competitions/titanic/leaderboard'
    board=json.loads(conn.execute('SELECT payload FROM competition_resources WHERE path=?',(key,)).fetchone()[0])
    for row,portrait in zip(board,records['members'][1:]):
        row['portrait']=portrait
    conn.execute('UPDATE competition_resources SET payload=? WHERE path=?',(json.dumps(board),key))
