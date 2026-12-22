import json
from pathlib import Path


def apply_seed(conn):
    data = json.loads(Path(__file__).with_name('home.json').read_text())
    conn.executescript('''
        CREATE TABLE home_focus(id INTEGER PRIMARY KEY,title TEXT,description TEXT,icon TEXT,href TEXT);
        CREATE TABLE home_stats(title TEXT,icon TEXT,verb TEXT,href TEXT,total INTEGER DEFAULT 0);
        CREATE TABLE home_steps(title TEXT,description TEXT,icon TEXT,href TEXT,done INTEGER DEFAULT 0);
        CREATE TABLE home_challenges(title TEXT,description TEXT,href TEXT PRIMARY KEY,icon TEXT,kind TEXT,teams TEXT,image TEXT,host TEXT);
        CREATE TABLE home_news(kind TEXT,title TEXT,description TEXT,href TEXT);
        CREATE TABLE home_pulse(title TEXT,kind TEXT,age TEXT,href TEXT);
        CREATE TABLE home_catalog(href TEXT PRIMARY KEY,title TEXT);
        CREATE TABLE home_bookmarks(href TEXT PRIMARY KEY,title TEXT,image TEXT);
        CREATE TABLE home_preferences(name TEXT PRIMARY KEY,value INTEGER NOT NULL);
        CREATE TABLE home_tags(title TEXT,count TEXT);
    ''')
    conn.executemany('INSERT INTO home_focus VALUES(?,?,?,?,?)', [
        (1,'Learn to compete on Kaggle','Improve and test your skills','emoji_events','/competitions'),
        (2,'Take a short course','Our courses are the fastest way to learn data science','school','/learn'),
        (3,'Browse inspiring data and code','Improve your data science projects','explore','/datasets')])
    conn.executemany('INSERT INTO home_stats(title,icon,verb,href) VALUES(?,?,?,?)', [
        ('Datasets','table_chart','created','/work/datasets'),('Notebooks','code','created','/work/code'),
        ('Competitions','emoji_events','joined','/work/competitions'),('Discussions','comment','posted','/work/discussions'),
        ('Courses','school','completed','/learn')])
    conn.executemany('INSERT INTO home_steps(title,description,icon,href) VALUES(?,?,?,?)',data['steps'])
    conn.executemany('INSERT INTO home_challenges VALUES(?,?,?,?,?,?,?,?)',data['challenges'])
    conn.executemany('INSERT INTO home_news VALUES(?,?,?,?)',data['news'])
    conn.executemany('INSERT INTO home_pulse VALUES(?,?,?,?)',data['pulse'])
    conn.executemany('INSERT INTO home_catalog VALUES(?,?)',data['catalog'].items())
    conn.executemany('INSERT INTO home_preferences VALUES(?,?)',[('stats',1),('focus',1),('cookies',1),('rail',0)])
    conn.executemany('INSERT INTO home_tags VALUES(?,?)', [
        ('supply chain',None),('education',None),('diabetes csv',None),('science and technology','360,254'),
        ('computer science','324,259'),('gpu','259,823'),('pandas','91,218'),('business','76,016'),('beginner','63,853'),
        ('matplotlib','63,124'),('numpy','58,871'),('data visualization','53,089'),('pre-trained model','49,997'),
        ('exploratory data analysis','47,040'),('earth and nature','43,637'),('health','38,253'),('seaborn','35,893'),
        ('programming','34,693'),('data analytics','34,443'),('arts and entertainment','33,738'),('tabular','31,604'),
        ('classification','29,271'),('finance','24,961')])
