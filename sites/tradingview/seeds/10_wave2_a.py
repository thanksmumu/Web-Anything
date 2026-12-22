import json
from pathlib import Path


def apply_seed(conn):
    catalog = Path(__file__).resolve().parents[1] / 'static' / 'wave2_a' / 'catalog.json'
    data = json.loads(catalog.read_text(encoding='utf8'))
    landing = json.loads(catalog.with_name('landing.json').read_text(encoding='utf8'))
    conn.execute('''CREATE TABLE IF NOT EXISTS wa_landing(
        family TEXT PRIMARY KEY, title TEXT, first_line TEXT, second_line TEXT,
        subtitle TEXT, image TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS wa_landing_items(
        family TEXT, position INTEGER, title TEXT, description TEXT, label TEXT,
        target TEXT, PRIMARY KEY(family,position))''')
    for family, section in landing.items():
        conn.execute('INSERT OR IGNORE INTO wa_landing VALUES(?,?,?,?,?,?)',
                     (family, section['title'], *section['lines'], section['subtitle'], section.get('image')))
        conn.executemany('INSERT OR IGNORE INTO wa_landing_items VALUES(?,?,?,?,?,?)',
                         [(family, position, *row) for position, row in enumerate(section['cards'])])
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS wa_authors(
            name TEXT PRIMARY KEY COLLATE NOCASE, avatar TEXT, badge TEXT, status TEXT,
            followers TEXT, following TEXT, ideas TEXT, scripts TEXT, bio TEXT, joined TEXT,
            networks TEXT, suite TEXT, summary TEXT, multilingual INTEGER);
        CREATE TABLE IF NOT EXISTS wa_publications(
            id INTEGER PRIMARY KEY, author TEXT, kind TEXT, title TEXT, description TEXT,
            href TEXT, image TEXT, symbol TEXT, direction TEXT, stamp TEXT, comments INTEGER,
            boosts INTEGER, pick TEXT, boosted INTEGER DEFAULT 0, saved INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS wa_responses(
            id INTEGER PRIMARY KEY, publication INTEGER, body TEXT);
        CREATE TABLE IF NOT EXISTS wa_directory(
            id INTEGER PRIMARY KEY, name TEXT, href TEXT, image TEXT, assets TEXT,
            rating TEXT, quality TEXT, reviews TEXT, accounts TEXT, promotion TEXT,
            account INTEGER, badges TEXT);
        CREATE TABLE IF NOT EXISTS wa_network(
            author TEXT, kind TEXT, username TEXT, PRIMARY KEY(author,kind,username));
    ''')
    conn.executemany('INSERT OR IGNORE INTO wa_authors VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)', data['profiles'])
    conn.executemany('INSERT OR IGNORE INTO wa_publications VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,0,0)', data['posts'])
    conn.executemany('INSERT OR IGNORE INTO wa_directory VALUES(?,?,?,?,?,?,?,?,?,?,?,?)', data['brokers'])
    conn.executemany('INSERT OR IGNORE INTO wa_network VALUES(?,?,?)', data['social'])
    surfaces = json.loads(catalog.with_name('surfaces.json').read_text(encoding='utf8'))
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS wa_media(href TEXT PRIMARY KEY, duration TEXT);
        CREATE TABLE IF NOT EXISTS wa_languages(publication INTEGER PRIMARY KEY, locale TEXT);
        CREATE TABLE IF NOT EXISTS wa_bookmarks(visitor TEXT, target TEXT, PRIMARY KEY(visitor,target));
        CREATE TABLE IF NOT EXISTS wa_stories(section TEXT, href TEXT, title TEXT, provider TEXT,
            age TEXT, stamp TEXT, logos TEXT, PRIMARY KEY(section,href));
        CREATE TABLE IF NOT EXISTS wa_menus(product TEXT PRIMARY KEY, choices TEXT);
    ''')
    conn.executemany('INSERT OR IGNORE INTO wa_media VALUES(?,?)', surfaces['durations'].items())
    conn.executemany('INSERT OR IGNORE INTO wa_publications VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,0,0)', surfaces['spanish'])
    conn.executemany('INSERT OR IGNORE INTO wa_languages VALUES(?,?)', [(row[0], 'es') for row in surfaces['spanish']])
    conn.executemany('INSERT OR IGNORE INTO wa_stories VALUES(?,?,?,?,?,?,?)', surfaces['stories'])
    conn.executemany('INSERT OR IGNORE INTO wa_menus VALUES(?,?)',
                     [(product, json.dumps(options)) for product, options in surfaces['menus'].items()])
    extra = json.loads(catalog.with_name('profile_additions.json').read_text(encoding='utf8'))
    conn.executemany('INSERT OR IGNORE INTO wa_authors VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)', extra['profiles'])
    conn.executemany('INSERT OR IGNORE INTO wa_publications VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,0,0)',
                     extra['posts'] + extra['tr'])
    conn.executemany('INSERT OR IGNORE INTO wa_languages VALUES(?,?)', [(row[0], 'tr') for row in extra['tr']])
    conn.execute('''CREATE TABLE IF NOT EXISTS wa_boosts(
                  publication INTEGER NOT NULL, username TEXT NOT NULL, PRIMARY KEY(publication,username))''')
    members = json.loads(catalog.with_name('public_profiles.json').read_text(encoding='utf8'))
    conn.executemany('INSERT OR IGNORE INTO wa_authors VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)', members['profiles'])
    conn.executemany('INSERT OR IGNORE INTO wa_publications VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,0,0)', members['posts'])
    conn.execute('''CREATE TABLE IF NOT EXISTS wa_follows(
        username TEXT NOT NULL, author TEXT NOT NULL COLLATE NOCASE, PRIMARY KEY(username,author))''')
    conn.execute('''CREATE TABLE IF NOT EXISTS wa_messages(
        id INTEGER PRIMARY KEY, username TEXT NOT NULL, author TEXT NOT NULL COLLATE NOCASE, body TEXT NOT NULL)''')
    snapshot = json.loads(catalog.with_name('macro_snapshot.json').read_text(encoding='utf8'))
    conn.execute('''CREATE TABLE IF NOT EXISTS wa_regions(
        code TEXT PRIMARY KEY, outline TEXT, inflation_color TEXT, transform TEXT)''')
    conn.executemany('INSERT OR IGNORE INTO wa_regions VALUES(?,?,?,?)', snapshot['areas'])
    conn.execute('''CREATE TABLE IF NOT EXISTS wa_inflation(
        country TEXT, symbol TEXT PRIMARY KEY, value TEXT, observed TEXT)''')
    conn.executemany('INSERT OR IGNORE INTO wa_inflation VALUES(?,?,?,?)', snapshot['inflation'])
    conn.executemany('INSERT OR IGNORE INTO wa_menus VALUES(?,?)',
                     [('macro_' + key, json.dumps(snapshot[key])) for key in ('dates', 'limits')])
    archive = json.loads(catalog.with_name('public_catalog_2.json').read_text(encoding='utf8'))
    supplement = json.loads(catalog.with_name('public_catalog_3.json').read_text(encoding='utf8'))
    archive['flags'].update(supplement['flags'])
    archive['scripts'].extend(supplement['scripts'])
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS wa_offers(seller TEXT PRIMARY KEY, title TEXT, avatar TEXT,
            badge TEXT, price TEXT, description TEXT, previews TEXT);
        CREATE TABLE IF NOT EXISTS wa_us_events(id INTEGER PRIMARY KEY, day INTEGER, time TEXT,
            event TEXT, actual TEXT, forecast TEXT, prior TEXT);
        CREATE TABLE IF NOT EXISTS wa_script_archive(feed TEXT, page INTEGER, position INTEGER,
            id TEXT, title TEXT, description TEXT, photo TEXT, author TEXT, stamp TEXT, kind TEXT,
            boosts INTEGER, comments INTEGER, picked INTEGER, PRIMARY KEY(feed,page,position));
        CREATE TABLE IF NOT EXISTS wa_flags(code TEXT PRIMARY KEY, image TEXT);
    ''')
    conn.executemany('INSERT OR IGNORE INTO wa_authors VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',archive['authors'])
    conn.executemany('INSERT OR IGNORE INTO wa_publications VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,0,0)',archive['posts'])
    conn.executemany('INSERT OR IGNORE INTO wa_offers VALUES(?,?,?,?,?,?,?)',archive['offers'])
    conn.executemany('INSERT OR IGNORE INTO wa_us_events VALUES(?,?,?,?,?,?,?)',archive['events'])
    conn.executemany("UPDATE wa_us_events SET time=? WHERE event=? AND time=''",
                     [(stamp, title) for title, stamp in supplement['times'].items()])
    for script in archive['scripts']:
        script[4] = script[4].replace('â\x80¢', '•')
    conn.executemany('INSERT OR IGNORE INTO wa_script_archive VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',archive['scripts'])
    conn.executemany('INSERT OR IGNORE INTO wa_flags VALUES(?,?)',archive['flags'].items())
    conn.execute('''CREATE TABLE IF NOT EXISTS wb_posts(
            id TEXT PRIMARY KEY, family TEXT, href TEXT UNIQUE, title TEXT, description TEXT,
            author TEXT, stamp TEXT, symbol TEXT, label TEXT, photo TEXT, logo TEXT, kind TEXT,
            boosts INTEGER DEFAULT 0, comments INTEGER DEFAULT 0, video INTEGER DEFAULT 0,
            views TEXT, cover TEXT, picked INTEGER DEFAULT 0, source_href TEXT,
            boosted INTEGER DEFAULT 0, saved INTEGER DEFAULT 0, following INTEGER DEFAULT 0)''')
    conn.execute('''INSERT OR IGNORE INTO wb_posts(id,family,href,title,description,author,stamp,symbol,label,
            photo,logo,kind,boosts,comments,views,cover,picked,source_href)
            SELECT id,'scripts','/scripts/view/'||id||'/',title,description,author,stamp,'','',photo,'',kind,
            boosts,comments,'','',picked,'/script/'||id||'/' FROM wa_script_archive''')
