def apply_seed(conn):
    conn.executescript('''
        CREATE TABLE post_choices (
            owner TEXT NOT NULL, post_id TEXT NOT NULL REFERENCES posts(id),
            vote INTEGER NOT NULL DEFAULT 0 CHECK(vote BETWEEN -1 AND 1),
            hidden INTEGER NOT NULL DEFAULT 0, followed INTEGER NOT NULL DEFAULT 0,
            awarded INTEGER NOT NULL DEFAULT 0, reported TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(owner,post_id));
        CREATE INDEX post_choices_score ON post_choices(post_id,vote);
        CREATE TABLE profile_choices (
            owner TEXT NOT NULL, name TEXT NOT NULL COLLATE NOCASE REFERENCES u_profiles(name),
            following INTEGER NOT NULL DEFAULT 0, blocked INTEGER NOT NULL DEFAULT 0,
            member INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(owner,name));
    ''')
