from contextlib import closing

from flask import abort, jsonify, render_template, request, redirect, session

from db import load_site_config


def install(app, get_conn):
    regions = '全球 美国 阿根廷 澳大利亚 保加利亚 加拿大 智利 哥伦比亚 克罗地亚 捷克共和国 芬兰 法国 德国 希腊 匈牙利 冰岛 印度 爱尔兰 意大利 日本 马来西亚 墨西哥 新西兰 菲律宾 波兰 葡萄牙 波多黎各 罗马尼亚 塞尔维亚 新加坡 西班牙 瑞典 中国台湾 泰国 土耳其 英国'.split()
    config = load_site_config()
    sorts = {'best': '最佳', 'hot': '热门', 'new': '最新', 'top': '最高赞'}
    ordering = {'best': 'p.feed_rank=0,p.feed_rank,p.rowid DESC', 'hot': 'p.comment_count DESC',
                'new': 'p.created DESC', 'top': 'p.score+p.vote DESC'}

    @app.get('/r/popular/', endpoint='popular', defaults={'feed': 'popular'})
    @app.get('/')
    def home(feed=None):
        query = request.args.get('q', '').strip()[:350]
        feed = feed or request.args.get('feed', 'home')
        sort = request.args.get('sort', 'best')
        if feed == 'popular':
            sorts_for_page = dict(sorts, rising='热度增加')
        else:
            sorts_for_page = sorts
        if sort not in sorts_for_page:
            sort = 'best'
        labels = {'following': '当前关注', 'popular': '热门', 'explore': '探索',
                  'saved': '已保存', 'hidden': '已隐藏', 'upvoted': '已赞同'}
        condition = {'following': 'c.joined=1', 'popular': 'NOT p.promoted',
                     'explore': 'NOT p.promoted', 'saved': 'p.saved=1', 'hidden': 'p.hidden=1',
                     'upvoted': 'p.vote=1'}.get(feed, 'p.feed_rank<>0')
        params = []
        with closing(get_conn()) as conn:
            if feed == 'popular':
                condition += ' AND c.name IS NOT NULL'
                region = request.args.get('region','全球')
                if region in regions[1:]:
                    condition += " AND instr(lower(p.title||' '||p.body||' '||p.community),lower(?))>0"
                    params.append('United States Argentina Australia Bulgaria Canada Chile Colombia Croatia Czechia Finland France Germany Greece Hungary Iceland India Ireland Italy Japan Malaysia Mexico Zealand Philippines Poland Portugal Rico Romania Serbia Singapore Spain Sweden Taiwan Thailand Turkey Britain'.replace('United States','USA').split()[regions.index(region)-1])
            if feed.isdecimal():
                custom = conn.execute('SELECT * FROM custom_feeds WHERE id=? AND owner=viewer_id()', (feed,)).fetchone()
                if not custom:
                    return redirect('/login/' if session.get('signed_out') else '/')
            if query:
                condition = "instr(lower(p.title || ' ' || p.body || ' r/' || p.community || ' u/' || p.author),lower(?))>0"
                params = [query]
                if request.args.get('community'):
                    condition += ' AND p.community=? COLLATE NOCASE'
                    params.append(request.args['community'])
            elif feed.isdecimal():
                labels[feed] = custom['name']
                params = custom['communities'].split(',')
                condition = 'p.community IN (' + ','.join('?' for name in params) + ')'
            sql = '''SELECT p.*,coalesce(c.icon,u.icon) AS icon,coalesce(c.joined,0) AS joined FROM viewer_posts p
                     LEFT JOIN u_entries u ON u.post_id=p.id
                     LEFT JOIN viewer_communities c ON c.name=p.community WHERE '''
            if feed != 'hidden':
                sql += 'p.hidden=0 AND '
            priority = ''
            if feed=='popular' and sort=='best' and region=='全球':
                priority = 'coalesce((SELECT position FROM popular_order WHERE post_id=p.id),999),'
                condition = '(' + condition + ' OR p.id IN (SELECT post_id FROM popular_order))'
            posts = conn.execute(sql + condition + ' ORDER BY ' + priority + ordering.get(sort,'p.comment_count*1.0/(abs(p.score)+1) DESC'), params).fetchall()
            if priority:
                images = dict(conn.execute("SELECT post_id,image FROM popular_order WHERE image<>''"))
                posts = [dict(post,image=images[post['id']]) if post['id'] in images else post for post in posts]
                if request.args.get('edition')!='archive':
                    posts.sort(key=lambda post:{'35gir1b7ly7i1':0,'meta-spark':1}.get(post['id'],2))
            recent = conn.execute('''SELECT p.*,c.icon FROM viewer_recent r JOIN viewer_posts p ON p.id=r.post_id
                JOIN communities c ON c.name=p.community WHERE p.hidden=0 ORDER BY r.position DESC LIMIT 5''').fetchall()
            if feed=='popular' and recent:
                recent += conn.execute('''SELECT p.*,c.icon FROM viewer_posts p JOIN communities c ON c.name=p.community
                    WHERE p.hidden=0 AND p.promoted=0 AND p.id NOT IN (SELECT post_id FROM viewer_recent)
                    AND p.id NOT IN (SELECT post_id FROM popular_order) AND p.comment_count>0
                    ORDER BY (p.image<>'') DESC, p.rowid LIMIT 7''').fetchall()
        return render_template('index.html', posts=posts, recent=recent, feed=feed, query=query,
                               heading=labels.get(feed), sorts=sorts_for_page, sort=sort, regions=regions)

    @app.get('/notifications')
    def inbox():
        with closing(get_conn()) as conn:
            notices = conn.execute('''SELECT n.*,c.icon FROM notifications n LEFT JOIN communities c
                ON n.community=c.name WHERE n.owner IS NULL OR n.owner=viewer_id() ORDER BY n.id DESC''').fetchall()
        return render_template('notifications.html', notices=notices)

    @app.post('/api/notifications/read')
    def read_notifications():
        item = request.get_json().get('id')
        with closing(get_conn()) as conn, conn:
            conn.execute('UPDATE notifications SET read=1 WHERE (? IS NULL OR id=?) AND (owner IS NULL OR owner=viewer_id())', (item, item))
        return jsonify(ok=True)

    @app.post('/api/preferences')
    def preferences():
        data = request.get_json()
        allowed = {'view': ['card', 'classic'], 'theme': ['light', 'dark'], 'sidebar': ['expanded', 'collapsed']}
        name, value = data.get('name'), data.get('value')
        if value not in allowed.get(name, []):
            abort(400)
        with closing(get_conn()) as conn, conn:
            conn.execute('INSERT OR REPLACE INTO viewer_preferences VALUES(viewer_id(),?,?)', (name,value))
        return jsonify(ok=True)

    @app.post('/api/custom-feeds')
    def custom_feeds():
        data = request.get_json()
        name = data.get('name', '').strip()[:50]
        with closing(get_conn()) as conn, conn:
            names = [row[0] for row in conn.execute('SELECT name FROM communities')
                     if row[0] in data.get('communities', [])]
            if not name or not names:
                abort(400)
            conn.execute('''INSERT INTO custom_feeds(owner,name,communities) VALUES (viewer_id(),?,?)
                         ON CONFLICT(owner,name) DO UPDATE SET communities=excluded.communities''',
                         (name, ','.join(names)))
            feed_id = conn.execute('SELECT id FROM custom_feeds WHERE name=? AND owner=viewer_id()', (name,)).fetchone()[0]
        return jsonify(id=feed_id)

    @app.post('/api/feed')
    def feed_action():
        data = request.get_json()
        action, post_id = data.get('action'), data.get('id')
        with closing(get_conn()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            if action == 'clear':
                conn.execute('DELETE FROM recent_posts WHERE owner=viewer_id()')
                conn.execute("INSERT OR REPLACE INTO viewer_preferences VALUES(viewer_id(),'history_cleared','1')")
                return jsonify(ok=True)
            post = conn.execute('SELECT * FROM viewer_posts WHERE id=?', (post_id,)).fetchone()
            if not post:
                abort(404)
            if action == 'join':
                community = post['community']
                membership = conn.execute('SELECT 1-joined FROM viewer_communities WHERE name=?', (community,)).fetchone()
                if not membership:
                    abort(400)
                conn.execute('INSERT OR REPLACE INTO explore_memberships VALUES(viewer_id(),?,?)',(community,membership[0]))
                if membership[0]:
                    conn.execute('''INSERT INTO notifications(title,body,url,community,owner) VALUES (?,?,?,?,viewer_id())''',
                                 (f'欢迎加入 r/{community}！', '查看社区帖子和规则', f'/r/{community}/', community))
                return jsonify(joined=membership[0])
            conn.execute('INSERT OR IGNORE INTO post_choices(owner,post_id) VALUES(viewer_id(),?)',(post_id,))
            if action in ('upvote', 'downvote'):
                delta = 1 if action == 'upvote' else -1
                conn.execute('UPDATE post_choices SET vote=? WHERE owner=viewer_id() AND post_id=?', (0 if post['vote'] == delta else delta, post_id))
            elif action in ('hidden', 'followed', 'awarded'):
                conn.execute(f'UPDATE post_choices SET {action}=1-{action} WHERE owner=viewer_id() AND post_id=?', (post_id,))
            elif action == 'report' and data.get('reason'):
                conn.execute('UPDATE post_choices SET reported=?,hidden=1 WHERE owner=viewer_id() AND post_id=?', (data['reason'][:100], post_id))
            elif action == 'recent':
                conn.execute('''INSERT OR REPLACE INTO recent_posts VALUES
                    (viewer_id(),?,(SELECT coalesce(max(position),0)+1 FROM viewer_recent))''', (post_id,))
            else:
                abort(400)
            state = conn.execute('SELECT id,vote,score,saved,hidden,followed,awarded FROM viewer_posts WHERE id=?', (post_id,)).fetchone()
            return jsonify(dict(state))

    @app.get('/out/<destination>')
    def external_boundary(destination):
        if destination == 'advertising':
            return render_template('access_denied.html', protected=False)
        labels = {**config['legal'], 'advertising': 'Reddit 广告', 'premium': 'Reddit Premium', 'oauth': 'Reddit 授权'}
        if destination not in labels:
            abort(404)
        return render_template('external.html', label=labels[destination])
