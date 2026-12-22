def apply_seed(conn):
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS workplace_products(
            id INTEGER PRIMARY KEY, category TEXT, tagline TEXT, name TEXT, description TEXT,
            price TEXT, info TEXT);
        CREATE TABLE IF NOT EXISTS workplace_prompts(
            id INTEGER PRIMARY KEY, title TEXT, image TEXT, prompt TEXT);
        CREATE TABLE IF NOT EXISTS workplace_contacts(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT, company TEXT, phone TEXT,
            work TEXT, mobile TEXT, home TEXT, fax TEXT, starred INTEGER DEFAULT 0, team INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS workplace_recordings(
            id INTEGER PRIMARY KEY, title TEXT, recorded TEXT, host TEXT, transcript TEXT,
            summary TEXT, actions TEXT, shared INTEGER DEFAULT 0, trash INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS workplace_items(
            id INTEGER PRIMARY KEY, kind TEXT, title TEXT, content TEXT DEFAULT '',
            starred INTEGER DEFAULT 0, trash INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS workplace_options(name TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS workplace_summary_state(id TEXT PRIMARY KEY, trash INTEGER DEFAULT 0, removed INTEGER DEFAULT 0);
    ''')
    conn.executemany('INSERT OR IGNORE INTO workplace_products VALUES (?,?,?,?,?,?,?)', [
        (6,'通信','选择适合您的套餐','Zoom Workplace','统一通信和协作平台','16.99','使用智能协作工具提高项目效率，轻松召开会议等。直观的管理员门户可实现无缝管理，安全的数据处理方案可提高通信可靠性。'),
        (7,'通信','扩大您的覆盖范围','大型会议','将会议容量增加至 5,000 名参会者','50','为大型活动、培训和全员会议增加参会者容量。'),
        (8,'通信','存储、传输和共享','云存储','添加更多容量，从 30GB 到 5TB','10','为云录制文件添加更多存储空间。'),
        (9,'通信','与世界互联互通','Zoom Phone','适用于各种规模企业的云电话系统','12','在桌面和移动设备上拨打、接听和管理电话。'),
        (10,'通信','轻松共享会议时段','Zoom Scheduler','与 Zoom Mail 和 Zoom Calendar、Google 和 Microsoft 365 整合','5.99','通过预约页面分享空闲时间，方便他人预约。'),
        (11, '通信', '集成音频使您的会议变得轻松', '音频会议', '在世界各地使用电话号码拨入会议', '100', '扩展您的呼叫选项，为付费国家/地区增加了呼出、全球免费电话以及本地拨入功能。参会者可以使用任何设备免费呼入。轻松选择一个或多个免费呼入国家或地区'),
        (12, '网络研讨会和活动', '适合大型公开活动', 'Zoom Webinars', '在为建立全球联系提供技术支持的平台上举办无忧网络研讨会。', '89', '举办长达 30 小时的网络研讨会。会议内互动功能包括问答、聊天、问卷和测验。性能和观众互动报告'),
        (13, '网络研讨会和活动', '交互式单场会议活动', 'Zoom Webinars Plus', '凭借品牌化工具和洞察分析功能，将网络研讨会提升至电视级制作水准。', '99', '自定义活动登录页面实现有效的品牌化设置。使用品牌化电子邮件推广活动。使用交互式仪表板衡量绩效'),
        (14, '网络研讨会和活动', '一体化活动平台', 'Zoom Events', '提供与亲临现场相媲美的沉浸式活动体验。', '149', '通过多场会议活动提高观众参与度。通过定制的票务和移动应用轻松举办活动。通过“展会大厅”和“赞助商”区增加活动收入'),
        (15, '空间', '适用于混合团队', 'Zoom Rooms', '可轻松运行或加入视频会议的会议室', '49', '台式机、移动设备和会议室系统中的高清视频和音频。只需轻触一下即可轻松共享笔记本电脑或移动设备中的内容'),
        (16, '空间', '提供商和设备之间的无缝集成', '会议室连接器', '使用 Microsoft、Google 或基于标准的 SIP/H.323 视频会议端点邀请任何人加入您的会议', '49', '支持双屏显示内容和视频流。一键开始会议或呈现内容。包括使用台式机、移动设备或其他会议室系统参会的远程参会者')])
    conn.executemany('INSERT OR IGNORE INTO workplace_prompts VALUES(?,?,?,?)', [
        (1,'What ZoomMate can do','see','Show me how to use ZoomMate with my meetings.'),
        (2,'What needs my attention','needs','What needs my attention today?'),
        (3,'Visualize my meeting','visualize','Create a visual summary of my last meeting.'),
        (4,'Prep for my next meeting','prep','Help me prepare for my next meeting.'),
        (5,'Turn data into insights','data','Analyze my spreadsheet and identify trends.'),
        (6,'Find trusted answers','find','Find answers in my documents.'),
        (7,'Daily report','draft','Write a daily report for my team.'),
        (8,'What’s on my to-do list today?',None,''),(9,'Write my weekly update',None,''),
        (10,'Send me a morning brief on a topic every day',None,'')])
    conn.executemany('INSERT OR IGNORE INTO workplace_contacts(id,name,email,company,team) VALUES(?,?,?,?,1)',[
        (1,'Maya Chen','maya.chen@acme-demo.org','Acme Design'),(2,'Sam Rivera','sam.rivera@acme-demo.org','Acme Engineering'),
        (3,'Eli Morgan','eli.morgan@acme-demo.org','Acme Research')])
    conn.executemany('INSERT OR IGNORE INTO workplace_recordings(id,title,recorded,host,transcript,summary,actions) VALUES(?,?,?,?,?,?,?)',[
        (4100306512,'Product design review','2026-12-16','Jordan Taylor','Jordan Taylor: Let’s review onboarding.\nMaya Chen: The new welcome screen is ready for usability testing.\nSam Rivera: I will publish the prototype on Friday.','The team approved the welcome screen for testing.','Sam Rivera — Publish the prototype on Friday.\nMaya Chen — Schedule usability testing.'),
        (4100306523,'Weekly team sync','2026-12-14','Maya Chen','Maya Chen: The roadmap is ready.\nJordan Taylor: I will share our launch checklist.\nEli Morgan: Customer interviews start next week.','The launch plan is ready for review. Interviews begin next week.','Jordan Taylor — Share the launch checklist.\nEli Morgan — Confirm interview times.')])
