from pathlib import Path
import json


def apply_seed(conn):
    root = Path(__file__).resolve().parent
    user = json.loads((root.parent / 'site_config.json').read_text())['default_auth']
    conn.executescript('''
    CREATE TABLE portal_user(id INTEGER PRIMARY KEY,first_name TEXT,last_name TEXT,display_name TEXT,email TEXT,
      pronouns TEXT,department TEXT,job TEXT,company TEXT,location TEXT,phone TEXT,language TEXT,timezone TEXT,
      date_format TEXT,time_format TEXT,pmi TEXT,host_key TEXT,plan TEXT,role TEXT,capacity INTEGER);
    CREATE TABLE portal_settings(id INTEGER PRIMARY KEY,tab TEXT,category TEXT,title TEXT,description TEXT,enabled INTEGER);
    CREATE TABLE portal_preferences(name TEXT PRIMARY KEY,value TEXT);
    ''')
    conn.execute('''INSERT INTO portal_user VALUES(1,:first_name,:last_name,:display_name,:email,
    '','','','','','','简体中文','(GMT+08:00) 北京，上海','yyyy/mm/dd','12 小时制','672 491 8350','348216','免费','所有者',100)''',user)
    prefs = dict(education=0,diagnostic=1,banner=1,calendar=1,auto_ask=0,ask=1,auto_summary=0,
                 notify=1,restrict_share=0,summary=0,phone_notice=0,phone_repeat=0,mail_format=0,
                 currency='美元 $',language='简体中文',cookies=0)
    conn.executemany('INSERT INTO portal_preferences VALUES (?,?)',prefs.items())
    tabs = {'Zoom AI': json.loads((root/'features.json').read_text())}
    tabs.update(json.loads((root/'options.json').read_text()))
    for tab, rows in tabs.items():
        conn.executemany('INSERT INTO portal_settings(tab,category,title,description,enabled) VALUES(?,?,?,?,?)',
                         [(tab,*row) for row in rows])
