import json
from pathlib import Path


def apply_seed(conn):
    activity=json.loads(Path(__file__).with_name('topic_activity.json').read_text())
    conn.execute('CREATE TABLE topic_activity(href TEXT PRIMARY KEY, competition TEXT, replies INTEGER, latest TEXT)')
    conn.executemany('INSERT INTO topic_activity VALUES (?,?,?,?)',[
        (href,record.get('parentName'),record.get('commentCount'),record.get('lastCommenterName'))
        for href,record in activity.items()])
    logo = conn.execute("SELECT json_extract(info,'$.logo') FROM wc_orgs WHERE slug='ieee-cs-nirma'").fetchone()[0]
    conn.execute("UPDATE wb_catalog SET details=json_set(details,'$.icon',?) WHERE href LIKE '/datasets/ieee-cs-nirma/%'",(logo,))
    for href,title,meta,icon,votes in conn.execute("""SELECT href,title,meta,image,votes FROM directory_entries
            WHERE href LIKE '/models/%/%' AND instr(substr(href,9),'/')>0 ORDER BY position"""):
        fields=json.loads(meta)
        data=dict(description=fields[0] if fields else '',owner=href.split('/')[2],meta=' · '.join(fields[1:]),
                  framework='Transformers' if 'qwen-lm' in href else 'Kaggle',icon=icon)
        conn.execute("INSERT OR IGNORE INTO wb_catalog(href,kind,title,section,details,votes) VALUES(?,'models',?,'Results',?,?)",(href,title,json.dumps(data),votes or 0))
    for path,title,contents in conn.execute('SELECT path,title,contents FROM wc_variants'):
        base='/'.join(path.split('/')[:4])
        data=dict(description=title,owner=path.split('/')[2],framework=path.split('/')[4],meta=path.split('/')[5])
        conn.execute("INSERT OR IGNORE INTO wb_catalog(href,kind,title,section,details) VALUES(?,'models',?,'Results',?)",(base,title,json.dumps(data)))
    data=dict(owner='rohitsuresh15',description='Road Anomaly Detection',meta='RAD',tags=['Image','Computer Vision'],time='',usability='')
    conn.execute("INSERT OR IGNORE INTO wb_catalog(href,kind,title,section,details) VALUES('/datasets/rohitsuresh15/radroad-anomaly-detection','datasets','RAD(Road Anomaly Detection)','Results',?)",(json.dumps(data),))
