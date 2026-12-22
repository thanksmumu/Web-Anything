def apply_seed(conn):
    conn.executescript('''
        CREATE TABLE team_channels(id INTEGER PRIMARY KEY,name TEXT UNIQUE);
        CREATE TABLE comments(
            id INTEGER PRIMARY KEY, entity_id TEXT NOT NULL, author TEXT NOT NULL,
            body TEXT NOT NULL CHECK(length(trim(body)) BETWEEN 1 AND 4000),
            parent INTEGER REFERENCES comments(id), stamp TEXT NOT NULL
        );
        CREATE INDEX conversation_history ON comments(entity_id,id);
        CREATE VIEW team_messages AS
            SELECT id,entity_id AS thread,author,body,parent,stamp FROM comments;
        CREATE TABLE showcase(id INTEGER PRIMARY KEY,title TEXT,image TEXT,destination TEXT);
        CREATE TABLE price_plans(id INTEGER PRIMARY KEY,title TEXT,annual TEXT,monthly TEXT,features TEXT);
        ALTER TABLE meeting_sessions ADD COLUMN contact INTEGER;
        ALTER TABLE meeting_sessions ADD COLUMN archive INTEGER;
        ALTER TABLE meeting_sessions ADD COLUMN meeting_id INTEGER;
        ALTER TABLE zoom_meetings ADD COLUMN preferences TEXT NOT NULL DEFAULT '{}';
    ''')
    conn.execute("INSERT INTO portal_preferences(name,value) VALUES('event_follow','0')")
    conn.executemany('INSERT INTO team_channels(name) VALUES(?)',[
        ('Product Design',),('Team Updates',),('Design Systems',),('User Research',),('Launch Planning',)])
    conn.executemany('INSERT INTO comments(entity_id,author,body,stamp) VALUES (?,?,?,?)',[
        ('channel1','Maya Chen','The onboarding prototype is ready for review.','08:35'),
        ('channel2','Sam Rivera','Please add your updates to the weekly agenda.','08:40'),
        ('dm1','Maya Chen','Can we review the welcome screen today?','08:50'),
        ('channel3','Eli Morgan','The button library now includes keyboard focus states.','08:10'),
        ('channel4','Maya Chen','Three participants asked for a shorter setup checklist in yesterday’s interviews.','08:15'),
        ('channel5','Sam Rivera','The release notes are ready. Who can check the screenshots before noon?','08:25'),
        ('dm2','Sam Rivera','I moved the agenda review to Thursday afternoon.','08:45'),
        ('dm3','Eli Morgan','Do you still need the high-contrast icons for the prototype?','08:56')])
    conn.executemany('INSERT INTO showcase(title,image,destination) VALUES (?,?,?)',[
        ('Virtual Agent','virtual.jpg','/service/Virtual Agent'),('Contact Center','contact-center.jpg','/service/Contact Center'),
        ('Workvivo','workvivo_hp_card.webp','/service/Workvivo'),('Meetings','meetings.jpg','/meeting'),
        ('My Notes','my-notes-hp-card.webp','/notes'),('ZoomMate','ZoomMate.webp','/ai'),
        ('AI Productivity Suite','AI-suite.webp','/billing'),('Phone','phone.jpg','/service/Zoom Phone'),
        ('Webinars','web.jpg','/service/Webinars'),('Bonsai','bonsai_hp_card-new.webp','/service/Bonsai'),
        ('Rooms','zoom-rooms.jpg','/service/Zoom Rooms'),('BrightHire','brighthire_hp_card.webp','/service/BrightHire')])
    conn.executemany('INSERT INTO price_plans(title,annual,monthly,features) VALUES(?,?,?,?)',[
        ('基础版','免费','免费','每次会议 40 分钟|每次会议 100 名参会者|AI Companion|会议摘要（每月适用于 3 场由您主持的会议）|AI 提问（每月 20 次）|My Notes|个人笔记（每月可使用 3 次）|Chat|即时消息|Phone|VoIP 通话'),
        ('专业版','$14.16','$16.99','每场会议 30 小时|每场会议 100 名参会者|My Notes|无限量 My Notes|AI 功能|超能型 AI 智能|自主式搜索|Zoom 内工作流程|无限量会议摘要|无限量会议内提问'),
        ('商业版','$18.33','$21.99','每场会议 300 名参会者|Scheduler|无限量预订页面|Whiteboard|无限量白板|管理和安全|SSO、托管域|多因素身份验证和单点登录|设备管理'),
        ('企业版','与我们联系','与我们联系','Phone|Webinars|Rooms|Workspace Reservation|Visitor Management')])
