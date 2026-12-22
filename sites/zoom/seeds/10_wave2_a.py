import json
from pathlib import Path


def apply_seed(conn):
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS developer_topics(
            id INTEGER PRIMARY KEY,title TEXT,description TEXT,category TEXT,url TEXT,badges TEXT);
        CREATE TABLE IF NOT EXISTS canvas_templates(
            id INTEGER PRIMARY KEY,product TEXT,title TEXT,body TEXT);
        CREATE TABLE IF NOT EXISTS canvas_files(
            id INTEGER PRIMARY KEY,product TEXT,title TEXT,body TEXT,starred INTEGER DEFAULT 0,
            trashed INTEGER DEFAULT 0,revision INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS workplace_choices(name TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS meeting_sessions(
            code TEXT PRIMARY KEY,mic INTEGER DEFAULT 0,camera INTEGER DEFAULT 0,
            sharing INTEGER DEFAULT 0,recording INTEGER DEFAULT 0,raised INTEGER DEFAULT 0,
            state TEXT DEFAULT 'open',summary TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS session_chat(
            id INTEGER PRIMARY KEY,code TEXT,author TEXT,message TEXT);
        CREATE TABLE IF NOT EXISTS scheduler_pages(
            id INTEGER PRIMARY KEY,title TEXT,duration INTEGER,day TEXT,start TEXT,guest TEXT);
        CREATE TABLE IF NOT EXISTS join_feedback(
            id INTEGER PRIMARY KEY,product TEXT,rating INTEGER,feedback TEXT);
    ''')
    source = Path(__file__).resolve().parents[1] / 'static' / 'wave2_a' / 'developer-topics.json'
    topics = json.loads(source.read_text(encoding='utf-8'))
    conn.executemany('INSERT OR IGNORE INTO developer_topics VALUES(?,?,?,?,?,?)',
                     [(*row[:-1], json.dumps(row[-1])) for row in topics])
    conn.executemany('INSERT OR IGNORE INTO workplace_choices VALUES(?,?)', [
        ('browser', '0'), ('docs', '1'), ('paper', '1'), ('sheets', '1'),
        ('trial', '1'), ('promotion', '1'), ('announcement', '1'), ('theme', ''), ('launch', 'English')])
    conn.executemany('INSERT OR IGNORE INTO canvas_templates VALUES(?,?,?,?)', [
        (1, 'paper', 'Offer Letter', 'Offer Letter\n\nDate:\nDear\n\nPosition:\nStart date:\n\nSincerely,'),
        (2, 'paper', 'Basic Photo', 'Canyon & dune\n\n'),
        (3, 'paper', 'Lesson Plan', 'NAME OF THE LESSON\n\nGoals\n\nMaterials\n\nActivities'),
        (4, 'paper', 'Business & Marketing Project Proposal', 'Project Name\n\nOverview\n\nTimeline\n\nBudget'),
        (5, 'paper', 'Job Letter', 'Date:\n\nDear\n\n\nSincerely,'),
        (6, 'paper', 'Contemporary Resume', 'Experience\n\nEducation\n\nSkills'),
        (7, 'sheets', 'Meeting Minutes', 'Date\tMeeting\tAttendees\tDecisions\tNext steps'),
        (8, 'sheets', 'Weekly Meeting', 'Week\tAgenda\tOwner\tStatus'),
        (9, 'sheets', 'Project Gantt Chart', 'Task\tStart\tEnd\tProgress'),
        (10, 'sheets', 'Project Timeline', 'Milestone\tOwner\tTarget date\tStatus'),
        (11, 'sheets', 'Work Plan List', 'Action\tOwner\tDue date'),
        (12, 'sheets', 'PRD Index', 'Feature\tPriority\tOwner\tLink')])
