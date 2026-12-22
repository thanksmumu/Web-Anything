import json
from pathlib import Path


def apply_seed(conn):
    folder=Path(__file__).resolve().parents[1]/'static/wave2_c'
    conn.execute('''CREATE TABLE IF NOT EXISTS wc_gguf(
        slug TEXT, variation TEXT, source_path TEXT NOT NULL, PRIMARY KEY(slug,variation))''')
    for slug, variations in {
        'qwen-3': ('4b', '8b', '14b'),
        'qwen-3-embedding': ('0.6b', '4b', '8b'),
        'qwen2.5': ('0.5b-instruct', '1.5b-instruct', '3b-instruct', '7b-instruct',
                    '14b-instruct', '32b-instruct', '72b-instruct'),
    }.items():
        conn.executemany('INSERT OR IGNORE INTO wc_gguf VALUES(?,?,?)', [
            (slug, variation, f'/models/qwen-lm/{slug}/Gguf/{variation}/1') for variation in variations
        ])
    conn.execute('''CREATE TABLE IF NOT EXISTS wc_benchmark_guide(
        position INTEGER PRIMARY KEY, anchor TEXT UNIQUE, heading TEXT NOT NULL,
        body TEXT NOT NULL, link TEXT NOT NULL, label TEXT NOT NULL)''')
    conn.executemany('INSERT OR IGNORE INTO wc_benchmark_guide VALUES(?,?,?,?,?,?)', [
        (1, 'overview', 'Discover benchmarks',
         'A benchmark measures how models perform on a defined set of tasks. On the Benchmarks page you can browse leaderboards from AI labs, researchers and the Kaggle community. Search by name or choose Organization, Kaggler or Game Arena to narrow the list.',
         '/benchmarks', 'Browse Benchmarks'),
        (2, 'tasks', 'Explore tasks',
         'A task describes what a model is asked to do and how its output is evaluated. Open the Tasks tab and use the Models filter to find tasks for the models you want to compare. Open a task to review its description and author.',
         '/benchmarks/tasks', 'View Tasks'),
        (3, 'leaderboards', 'Read a leaderboard',
         'Open a benchmark to see its description, publisher and model rankings. Compare scores within the same benchmark version. Different tasks can use different scoring methods, so a score on one leaderboard is not necessarily comparable to a score on another.',
         '/benchmarks', 'Explore leaderboards'),
        (4, 'creation', 'Create a benchmark',
         'Choose New Benchmark on the Benchmarks page. Give your benchmark a descriptive title and explain what it measures. Include the intended use, the evaluation criteria and any limitations that readers should consider when interpreting the scores.',
         '/work/benchmarks', 'Your Benchmarks')
    ])
    conn.execute('CREATE TABLE IF NOT EXISTS wc_competition_models(path TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL)')
    variations = json.loads((folder/'titanic-variations.json').read_text())
    conn.executemany('INSERT OR IGNORE INTO wc_competition_models VALUES(?,?,?)',
                     [(path, *details) for path, details in variations.items()])
    conn.execute('CREATE TABLE IF NOT EXISTS wc_prizes(href TEXT PRIMARY KEY, amount TEXT NOT NULL)')
    conn.execute("INSERT OR IGNORE INTO wc_prizes VALUES('/competitions/hack-ieee-ml-challenge','$350')")
    details=json.loads((folder/'variant-details.json').read_text())
    details['/models/qwen-lm/qwen2.5/Transformers/14b/1']['tabs'] = [636, 0, 23]
    art=json.loads((folder/'b2-art.json').read_text())
    conn.execute('CREATE TABLE IF NOT EXISTS wc_model_details(path TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    conn.executemany('INSERT OR IGNORE INTO wc_model_details VALUES(?,?)',[(path,json.dumps(info)) for path,info in details.items()])
    conn.execute('CREATE TABLE IF NOT EXISTS wc_public_profiles(handle TEXT PRIMARY KEY,name TEXT,cover TEXT,avatar TEXT,joined TEXT,tabs TEXT,following INTEGER DEFAULT 0)')
    public=json.loads((folder/'b3-public.json').read_text())
    sections=json.loads((folder/'model-sections.json').read_text())
    conn.execute('CREATE TABLE IF NOT EXISTS wc_model_sections(path TEXT PRIMARY KEY,content TEXT NOT NULL)')
    conn.executemany('INSERT OR IGNORE INTO wc_model_sections VALUES(?,?)',[(path,json.dumps(content)) for path,content in sections.items()])
    faces=json.loads((folder/'forum-faces.json').read_text())
    conn.execute('CREATE TABLE IF NOT EXISTS wc_forum_faces(slug TEXT PRIMARY KEY,images TEXT NOT NULL)')
    conn.executemany('INSERT OR IGNORE INTO wc_forum_faces VALUES(?,?)',[(slug,json.dumps(images)) for slug,images in faces.items()])
    conn.execute('CREATE TABLE IF NOT EXISTS wc_guide_links(position INTEGER PRIMARY KEY,label TEXT,host TEXT,path TEXT)')
    conn.executemany('INSERT OR IGNORE INTO wc_guide_links VALUES(?,?,?,?)',[(number,*record) for number,record in enumerate(public['guide'],1)])
    for handle,name,cover,photo,joined,tabs in [
        ('frankypatel','Franky Patel','01','default-avatar.png','Joined 2 months ago · last seen a month ago',{'About':0,'Competitions':1}),
        ('ridham0512','Ridham0512','06','default-avatar.png','Joined a year ago · last seen a month ago',{'About':0,'Competitions':1,'Followers':1}),
        ('alexchilton','alex chilton','03','21308324-kg.jpg','Joined 2 years ago · last seen in the past day',{'About':0,'Competitions':20,'Datasets':20,'Models':5,'Code':47,'Discussion':33,'Followers':36,'Following':16})]:
        conn.execute('INSERT OR IGNORE INTO wc_public_profiles(handle,name,cover,avatar,joined,tabs) VALUES(?,?,?,?,?,?)',(handle,name,public[handle]['Background_'+cover+'_Light.svg'],public[handle][photo],joined,json.dumps(tabs)))
    for handle,name,cover,photo,joined,tabs in [
        ('sarveshchhetri','Sarvesh Chhetri','08','20582919-kg.png','Joined 2 years ago · last seen in the past day',{'About':0,'Competitions':15,'Datasets':18,'Code':77,'Discussion':20,'Writeups':2,'Followers':25}),
        ('katsudonchan','udon','06','38712693-kg.jpeg','Joined 2 days ago · last seen in the past day',{'About':0,'Competitions':5,'Code':6,'Followers':5,'Following':1}),
        ('neha447','Neha','10','default-thumb.png','Joined 8 months ago · last seen a month ago',{'About':0})]:
        conn.execute('INSERT OR IGNORE INTO wc_public_profiles(handle,name,cover,avatar,joined,tabs) VALUES(?,?,?,?,?,?)',(handle,name,art[handle]['Background_'+cover+'_Light.svg'],art[handle][photo],joined,json.dumps(tabs)))
    conn.execute('CREATE TABLE IF NOT EXISTS wc_drafts(id INTEGER PRIMARY KEY,title TEXT NOT NULL,body TEXT NOT NULL)')
    conn.executemany('INSERT OR IGNORE INTO wc_drafts VALUES(?,?,?)',[
        (1,'Hourly ridership patterns',"import pandas as pd\nrides = pd.DataFrame({'hour': [7, 8, 9], 'rides': [22, 45, 38]})\nrides.describe()"),
        (2,'Rainfall trends by season',"import pandas as pd\nrainfall = pd.Series([42, 61, 23, 29], index=['Winter', 'Spring', 'Summer', 'Autumn'])\nrainfall.plot.bar()")])
    conn.execute('CREATE TABLE IF NOT EXISTS wc_variants(path TEXT PRIMARY KEY, title TEXT, contents TEXT, voted INTEGER DEFAULT 0)')
    conn.executemany('INSERT OR IGNORE INTO wc_variants(path,title,contents) VALUES(?,?,?)',[(path,info['title'],json.dumps(info)) for path,info in details.items() if '/PyTorch/' in path])
    variants=json.loads((Path(__file__).resolve().parents[1]/'static/wave2_c/versions.json').read_text())
    conn.executemany('INSERT OR IGNORE INTO wc_variants(path,title,contents) VALUES(?,?,?)',[(path,info['title'],json.dumps(info)) for path,info in variants.items()])
    inventory = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_c/inventory.json').read_text())
    data = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_c/public.json').read_text())
    linked = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_c/linked-resources.json').read_text())
    directories = json.loads((Path(__file__).resolve().parents[1] / 'static/wave2_c/directories.json').read_text())
    data['orgs'].update(linked['orgs'])
    ieee=art['organizations_ieee_cs_nirma']
    people=[('deeplumiere','DeepLumiere'),('vishwaghori','Vishwa Ghori'),('keyajeni','Keya Jeni'),('frankypatel','Franky Patel'),('paripancholi07','Pari Pancholi'),('neha447','Neha'),('ridham0512','Ridham0512'),('mahiacharya8','Mahi Acharya'),('vedanshibhatt117','Vedanshi Bhatt')]
    members=[(handle,ieee['24280729-kg.png' if index==0 else 'default-thumb.png']) for index,(handle,name) in enumerate(people)]
    data['orgs']['ieee-cs-nirma']=dict(title='IEEE Computer Society Nirma',description='Turning Curiosity into Code',website='https://ieee-computer-nirma.github.io/',logo=ieee['thumbnail.png'],tabs=['Overview','Models','Datasets (2)','Competitions (1)','Benchmarks','Members (9)'],members=members[:7],extra='+2',empty=art['organizations_ieee_cs_nirma_models']['no-data-light.svg'])
    data['art']['goose']=art['datasets_demo_kaggler_wv2_datasets_sample_']['lost-goose-light.svg']
    data['art'].update({key:art['sarveshchhetri'][key] for key in ('expert_new.svg','bronzel@2x.png','silverl@2x.png')})
    for section,href,title,picture in [('Datasets','/datasets/ieee-cs-nirma/automobile-market-analytics-dataset','Automobile Market Analytics Dataset','dataset-thumbnail.png'),('Datasets','/datasets/ieee-cs-nirma/superimagenet','SuperImageNet',None),('Competitions','/competitions/hack-ieee-ml-challenge','Hack IEEE ML Challenge','molnar-4-header-bright-05.png')]:
        data['cards'].append(dict(source='ieee-cs-nirma',section=section,href=href,title=title,info=[section,'IEEE Computer Society Nirma'],pics=[ieee[picture]] if picture else [],footer=[],icon=ieee['thumbnail.png']))
    data['cards'].extend(linked['cards'])
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS wc_art(name TEXT PRIMARY KEY, path TEXT);
        CREATE TABLE IF NOT EXISTS wc_orgs(slug TEXT PRIMARY KEY, title TEXT, info TEXT);
        CREATE TABLE IF NOT EXISTS wc_games(slug TEXT PRIMARY KEY, title TEXT, description TEXT, image TEXT, scores TEXT);
        CREATE TABLE IF NOT EXISTS wc_badges(title TEXT PRIMARY KEY, icon TEXT);
        CREATE TABLE IF NOT EXISTS wc_cards(id INTEGER PRIMARY KEY, source TEXT, section TEXT, href TEXT, title TEXT, info TEXT, votes INTEGER, voted INTEGER DEFAULT 0, UNIQUE(source,section,href));
        CREATE TABLE IF NOT EXISTS wc_forums(slug TEXT PRIMARY KEY, title TEXT, description TEXT, recent TEXT, people TEXT, images TEXT, following INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS wc_topics(id INTEGER PRIMARY KEY, forum TEXT, title TEXT, author TEXT, meta TEXT, votes INTEGER DEFAULT 0, comments INTEGER DEFAULT 0, body TEXT, voted INTEGER DEFAULT 0, saved INTEGER DEFAULT 0, mine INTEGER DEFAULT 0, position INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS wc_replies(id INTEGER PRIMARY KEY, topic INTEGER, author TEXT, body TEXT, votes INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS wc_collections(id INTEGER PRIMARY KEY, title TEXT, contents TEXT);
        CREATE TABLE IF NOT EXISTS wc_directory(section TEXT, href TEXT PRIMARY KEY, title TEXT, description TEXT, votes INTEGER, voted INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS wc_members(org TEXT, handle TEXT, image TEXT, PRIMARY KEY(org,handle));
        CREATE TABLE IF NOT EXISTS wc_links(topic INTEGER PRIMARY KEY, href TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS wc_pins(topic INTEGER PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS wc_reactions(topic INTEGER PRIMARY KEY, reaction TEXT);
        CREATE TABLE IF NOT EXISTS wc_access(handle TEXT PRIMARY KEY, signed_in INTEGER);
        CREATE TABLE IF NOT EXISTS wc_owner(handle TEXT PRIMARY KEY, browser TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS wc_writeups(id INTEGER PRIMARY KEY, title TEXT, body TEXT);
        CREATE TABLE IF NOT EXISTS wc_guide(position INTEGER PRIMARY KEY, tag TEXT, body TEXT);
        CREATE TABLE IF NOT EXISTS wc_articles(topic INTEGER PRIMARY KEY, blocks TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS wc_portraits(topic INTEGER PRIMARY KEY, image TEXT);
        CREATE TABLE IF NOT EXISTS wc_directory_people(org TEXT,handle TEXT,name TEXT,image TEXT,position INTEGER,PRIMARY KEY(org,handle));
        CREATE TABLE IF NOT EXISTS wc_member_preview(org TEXT,handle TEXT,position INTEGER,PRIMARY KEY(org,handle));
        CREATE TABLE IF NOT EXISTS wc_docs(slug TEXT PRIMARY KEY,title TEXT,description TEXT);
        CREATE TABLE IF NOT EXISTS wc_titanic_thread(id INTEGER PRIMARY KEY,title TEXT,author TEXT,body TEXT,image TEXT,votes INTEGER,voted INTEGER DEFAULT 0);
        INSERT OR IGNORE INTO wc_access VALUES('demo_kaggler',1);
    ''')
    conn.executemany('INSERT OR IGNORE INTO wc_directory_people VALUES(?,?,?,?,?)',linked['members'])
    conn.executemany('INSERT OR IGNORE INTO wc_members VALUES(?,?,?)',[('ieee-cs-nirma',handle,image) for handle,image in members])
    conn.executemany('INSERT OR IGNORE INTO wc_directory_people VALUES(?,?,?,?,?)',[('ieee-cs-nirma',handle,name,members[index][1],index) for index,(handle,name) in enumerate(people)])
    conn.executemany('INSERT OR IGNORE INTO wc_directory_people VALUES(?,?,?,?,?)',directories['people'])
    conn.executemany('INSERT OR IGNORE INTO wc_members VALUES(?,?,?)',
                     [(org,handle,image) for org,handle,name,image,position in directories['people']])
    conn.executemany('INSERT OR IGNORE INTO wc_member_preview VALUES(?,?,?)',
                     [(org,handle,index) for org,handles in directories['previews'].items() for index,handle in enumerate(handles)])
    announcement = (Path(__file__).resolve().parents[1] / 'static/wave2_c/announcement.json').read_text()
    conn.execute('INSERT OR IGNORE INTO wc_articles VALUES(697874,?)', (announcement,))
    conn.execute('INSERT OR IGNORE INTO wc_titanic_thread(id,title,author,body,image,votes) VALUES(6240,?,?,?,?,?)',linked['thread'])
    conn.executemany('INSERT OR IGNORE INTO wc_docs VALUES(?,?,?)',[
        ('competitions','Competitions','Find challenges for every interest level'),
        ('datasets','Datasets','Explore, analyze, and share quality data'),
        ('efficient-gpu-usage','Efficient GPU Usage Tips',''),
        ('tpu','Tensor Processing Units (TPUs)',''),
        ('models','Models','Use and share pre-trained models'),
        ('competitions-setup','Competitions Setup','Create a new competition or competition metric'),
        ('organizations','Organizations','How to create, use, and manage organization profiles'),
        ('groups','Groups','How to create and use groups on Kaggle'),
        ('packages','Kaggle Packages','Create re-usable code packages'),
        ('notebooks','Notebooks','Explore and run machine learning code with Kaggle Notebooks, a cloud computational environment that enables reproducible and collaborative analysis'),
        ('mcp','MCP Server',"Power up your Agents and streamline development workflows using Kaggle’s resources."),
        ('benchmarks','Benchmarks','How to use Kaggle Benchmarks as your home for trustworthy AI benchmarking'),
        ('api','Public API','Interacting programmatically with Kaggle')])
    portraits=json.loads((Path(__file__).resolve().parents[1]/'static/wave2_c/portraits.json').read_text())
    conn.executemany('INSERT OR IGNORE INTO wc_portraits VALUES(?,?)',portraits.items())
    conn.executemany('INSERT OR IGNORE INTO wc_directory(section,href,title,description,votes) VALUES(?,?,?,?,?)',inventory['lists'])
    guide=json.loads((Path(__file__).resolve().parents[1]/'static/wave2_c/competitions-guide.json').read_text())
    conn.executemany('INSERT OR IGNORE INTO wc_guide VALUES(?,?,?)',[(index,*block) for index,block in enumerate(guide)])
    conn.executemany('INSERT OR IGNORE INTO wc_links VALUES(?,?)',inventory['links'].items())
    conn.executemany('INSERT OR IGNORE INTO wc_pins VALUES(?)',[(topic,) for topic in inventory['pinned']])
    for slug,org in data['orgs'].items():
        conn.executemany('INSERT OR IGNORE INTO wc_members VALUES(?,?,?)',[(slug,*member) for member in org['members']])
    conn.executemany("INSERT OR IGNORE INTO wc_members VALUES('google',?,NULL)",[(name,) for name in inventory['members']])
    conn.executemany('INSERT OR IGNORE INTO wc_art VALUES(?,?)',data['art'].items())
    conn.executemany('INSERT OR IGNORE INTO wc_orgs VALUES(?,?,?)',[(slug,org['title'],json.dumps(org)) for slug,org in data['orgs'].items()])
    conn.executemany('INSERT OR IGNORE INTO wc_games VALUES(?,?,?,?,?)', [(*game[:4],json.dumps(game[4])) for game in data['games']])
    conn.executemany('INSERT OR IGNORE INTO wc_badges VALUES(?,?)',data['badges'])
    for card in data['cards']:
        count = card['footer'][-1].replace(',','') if card['footer'] else ''
        conn.execute('INSERT OR IGNORE INTO wc_cards(source,section,href,title,info,votes) VALUES(?,?,?,?,?,?)',
                     (card['source'],card['section'],card['href'],card['title'],json.dumps(card),int(count) if count.isdigit() else 0))
    for forum in data['forums']:
        conn.execute('INSERT OR IGNORE INTO wc_forums(slug,title,description,recent,people,images) VALUES(?,?,?,?,?,?)',(*forum[:5],json.dumps(forum[5])))
    for pos, topic in enumerate(data['posts']):
        conn.execute('INSERT OR IGNORE INTO wc_topics(id,forum,title,author,meta,votes,comments,body,position) VALUES(?,?,?,?,?,?,?,?,?)',(*topic,pos))
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='home_catalog'").fetchone():
        conn.execute("INSERT OR IGNORE INTO home_catalog SELECT '/discussions/'||forum||'/'||id,title FROM wc_topics")
        conn.execute("INSERT OR IGNORE INTO home_catalog SELECT href,title FROM wc_cards WHERE href LIKE '/benchmarks/%'")
        conn.execute("INSERT OR IGNORE INTO home_catalog SELECT '/organizations/'||slug,title FROM wc_orgs")
