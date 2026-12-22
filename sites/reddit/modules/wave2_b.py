import json
import re
import secrets
from contextlib import closing
from datetime import datetime, timedelta
from urllib.parse import quote

from flask import abort, before_render_template, jsonify, redirect, render_template, request, session
from markupsafe import Markup, escape

from db import load_site_config


POSTS = '''SELECT p.*,e.kind,e.gallery,e.links,e.position,e.pinned,c.joined,f.blocks,
           coalesce(e.icon,c.icon,'') AS icon FROM viewer_posts p
           LEFT JOIN u_entries e ON p.id=e.post_id
           LEFT JOIN u_formats f ON p.id=f.post_id
           LEFT JOIN viewer_communities c ON p.community=c.name '''


def profile(conn, name):
    row = conn.execute('SELECT * FROM viewer_profiles WHERE name=?', (name,)).fetchone()
    if row:
        return {**dict(row), **json.loads(row['metadata'])}
    if not re.fullmatch(r'[\w-]{1,40}', name):
        abort(404)
    return dict(name=name, display=name, wave=conn.execute('SELECT wave FROM viewer_profiles LIMIT 1').fetchone()[0])


def out_link(label, destination):
    return Markup('<a class="u-link" data-out="{}" href="/user/out/link?url={}">{}</a>').format(
        destination, quote(destination, safe=''), label)


def link_text(text):
    parts = re.split(r'(https?://[^\s<>"\[\]]+)', text)
    for index in range(1,len(parts),2):
        target = parts[index].rstrip('.,;:!?)')
        parts[index] = out_link(target, target) + escape(parts[index][len(target):])
    return Markup('').join(parts)


def post_data(row, destinations):
    item = dict(row)
    item['gallery'] = json.loads(item['gallery']) if item['gallery'] else []
    links = json.loads(item['links'] or '[]')
    paragraphs = []
    formats = json.loads(item['blocks'] or '{}')
    item['sections'] = []
    for index,paragraph in enumerate(item['body'].splitlines()):
        line = escape(paragraph)
        block = formats.get(str(index),{})
        for bold in block.get('bold',[]):
            line = line.replace(escape(bold),Markup('<strong>{}</strong>').format(bold),1)
        for link in links:
            if link and link in paragraph:
                destination = destinations.get(item['id']+':'+link)
                if destination:
                    line = line.replace(escape(link), out_link(link, destination))
        paragraphs.append(line)
        listing = block.get('list')
        if not listing or not item['sections'] or item['sections'][-1]['list']!=listing:
            item['sections'].append(dict(list=listing,lines=[]))
        item['sections'][-1]['lines'].append(line)
    item['paragraphs'] = paragraphs
    return item


def has_community_threads(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE name='comments'").fetchone()


def viewer_replies(conn):
    for table in ('u_replies','comments'):
        columns = [row['name'] for row in conn.execute(f'PRAGMA table_info({table})')]
        if not columns:
            continue
        fields = ','.join('reply.'+name for name in columns if name not in ('score','vote'))
        conn.execute(f'''CREATE TEMP VIEW IF NOT EXISTS profile_{table} AS
            SELECT reply.rowid AS rowid,{fields},coalesce(choice.vote,0) AS vote,
                reply.score + (SELECT coalesce(sum(state.vote),0) FROM r_comment_state state
                    WHERE state.comment_id=reply.id) - coalesce(choice.vote,0) AS score
            FROM {table} reply LEFT JOIN r_comment_state choice
            ON choice.comment_id=reply.id AND choice.owner=viewer_id()''')


def reply_data(row):
    item = dict(row)
    if item['responding'].startswith('http'):
        item['responding'] = ''
    if item['local']:
        item['url'] = item['url'].split('#')[0]+'#comment-'+item['id']
    return item


def install(app, get_conn):
    config = load_site_config()
    me = config['default_auth']['username']
    app.jinja_env.filters['user_links'] = link_text

    @app.get('/out/advertising')
    def out_advertising():
        return render_template('out_advertising.html',protected=False)

    @app.before_request
    def private_bookmarks():
        if request.endpoint=='home' and request.args.get('feed')=='saved':
            return redirect('/user/me/saved/')
        if request.endpoint not in ('feed_action','r_comment_action','user_action') or request.method!='POST':
            return
        data = request.get_json(silent=True)
        if not isinstance(data,dict) or data.get('action')!='saved':
            return
        if session.get('signed_out'):
            abort(403)
        owner = session.setdefault('r_owner',secrets.token_urlsafe(24))
        kind = 'posts' if request.endpoint=='feed_action' else 'comments'
        if request.endpoint=='user_action' and not data.get('shared'):
            kind = 'u_replies'
        key = data.get('id')
        with closing(get_conn()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute(f'SELECT * FROM {kind} WHERE id=?',(key,)).fetchone()
            if not row:
                abort(404)
            identity = (owner,kind,key)
            removed = conn.execute('DELETE FROM u_saves WHERE owner=? AND kind=? AND item_id=?',identity).rowcount
            if not removed:
                conn.execute('INSERT INTO u_saves VALUES(?,?,?)',identity)
            value = int(not removed)
            if request.endpoint=='user_action':
                return jsonify(value=value)
            result = dict(row)
            if kind=='posts':
                result = {field:row[field] for field in ('id','vote','score','hidden','followed','awarded')}
            result.pop('owner',None)
            return jsonify({**result,'saved':value})

    def bookmark_labels(sender,template,context,**extra):
        owner = session.get('r_owner')
        if not owner or session.get('signed_out') or template.name not in ('index.html','r_detail.html','r_community.html','old_buildapc.html','user_profile.html','user_detail.html'):
            return
        with closing(get_conn()) as conn:
            saved = set(map(tuple,conn.execute('SELECT kind,item_id FROM u_saves WHERE owner=?',(owner,))))
        def decorate(row,kind):
            item = dict(row)
            item['saved'] = int((kind,item['id']) in saved)
            if item.get('children'):
                item['children'] = [decorate(child,'comments') for child in item['children']]
            return item
        for field in ('posts','rows','comments'):
            if field in context:
                context[field] = [decorate(row,'comments' if field=='comments' else 'posts') for row in context[field]]
        if 'items' in context:
            context['items'] = [decorate(row,'comments' if row.get('shared') else
                                         'u_replies' if 'parent' in row else 'posts') for row in context['items']]
        if context.get('post'):
            context['post'] = decorate(context['post'],'posts')
        if context.get('children'):
            context['children'] = {parent:[decorate(row,'u_replies') for row in rows]
                                   for parent,rows in context['children'].items()}
    before_render_template.connect(bookmark_labels,app,weak=False)

    def search_results():
        query = request.args.get('q','').strip()[:350]
        scope = request.args.get('community','')[:80]
        filters = dict(ask='询问',all='全部',posts='帖子',communities='社区',media='媒体',comments='评论',users='个人资料')
        tab = request.args.get('type','all')
        if tab not in filters:
            tab = 'all'
        if not query:
            return render_template('search_results.html',query=query)
        with closing(get_conn()) as conn:
            communities = []
            for row in conn.execute('''SELECT c.*,s.metadata,related.weekly,related.position FROM viewer_communities c
                    JOIN r_subs s USING(name) LEFT JOIN u_search_related related ON related.name=c.name AND related.term=?
                    ORDER BY related.position IS NULL,related.position,c.joined DESC,c.rowid''',(query,)):
                info = json.loads(row['metadata'])
                if row['position'] is not None or query.casefold() in ('r/'+row['name']+' '+info['description']).casefold():
                    communities.append(dict(row,description=info['description'],weekly=row['weekly'] or (info['stats'][0][0] if info['stats'] else '')))
            posts = conn.execute('''SELECT p.*,coalesce(c.icon,u.icon) icon FROM viewer_posts p
                LEFT JOIN communities c ON c.name=p.community LEFT JOIN u_entries u ON u.post_id=p.id
                LEFT JOIN discovery_posts d ON d.post_id=p.id WHERE NOT hidden AND (?='' OR p.community=? COLLATE NOCASE)
                AND (instr(lower(title||' '||body||' r/'||community||' u/'||author),lower(?))>0 OR
                (d.kind='search' AND EXISTS (SELECT 1 FROM u_search_related WHERE term=?)))
                AND (?!='media' OR image!='') ORDER BY CASE WHEN d.kind='search' THEN d.position ELSE 9999 END,score DESC''',
                (scope,scope,query,query,tab)).fetchall()
            users = [dict(row,**json.loads(row['metadata'])) for row in conn.execute(
                "SELECT * FROM viewer_profiles WHERE instr(lower('u/'||name||' '||display||' '||bio),lower(?))>0",(query,))]
            comments = conn.execute('''SELECT r.*,p.title,p.community FROM comments r JOIN viewer_posts p ON p.id=r.post_id
                WHERE NOT r.removed AND (?='' OR p.community=? COLLATE NOCASE) AND instr(lower(r.body||' '||r.author),lower(?))>0
                ORDER BY r.score DESC''',(scope,scope,query)).fetchall()
        return render_template('search_results.html',query=query,scope=scope,filters=filters,tab=tab,
                               posts=posts,communities=communities,users=users,comments=comments)

    if 'search_results' in app.view_functions:
        app.view_functions['search_results'] = search_results
    else:
        app.add_url_rule('/search/',view_func=search_results)

    @app.get('/user/out/link')
    def user_out_link():
        destination = request.args.get('url','')
        if destination and not re.fullmatch(r'https?://[^\s<>]+', destination):
            abort(400)
        return render_template('user_exit.html', destination=destination)

    def classic_viewer(conn):
        preference = conn.execute("""SELECT value FROM viewer_preferences
            WHERE owner=viewer_id() AND name='old_buildapc_flair'""").fetchone()
        return dict(username=me, signed_in=not session.get('signed_out'),
                    show_flair=int(preference[0]) if preference else 0)

    @app.get('/old/r/buildapc')
    def old_buildapc():
        sort = request.args.get('sort','hot')
        order = {'new':'p.created DESC','rising':'p.comment_count DESC,p.created DESC',
                 'controversial':'abs(o.score),o.responses DESC','top':'o.score+p.vote DESC'}
        query = request.args.get('q','').strip()[:250]
        with closing(get_conn()) as conn:
            rows = conn.execute('''SELECT p.id,p.author,p.title,p.url,p.vote,p.saved,p.body,o.*
                FROM old_listing o JOIN viewer_posts p ON o.post_id=p.id WHERE p.hidden=0
                AND instr(lower(p.title||' '||o.flair),lower(?)) ORDER BY ''' + order.get(sort,'o.position'),(query,)).fetchall()
            account = classic_viewer(conn)
            joined = conn.execute("SELECT joined FROM viewer_communities WHERE name='buildapc'").fetchone()[0]
            metadata = conn.execute("SELECT metadata FROM r_subs WHERE name='buildapc'").fetchone()
            rules = [rule[0] for rule in json.loads(metadata[0])['rules']] if metadata else []
            flairs = [row[0] for row in conn.execute("SELECT DISTINCT flair FROM old_listing WHERE flair<>'' ORDER BY flair")]
            return render_template('old_buildapc.html', rows=rows, account=account, joined=joined,
                                   sort=sort, query=query, rules=rules, flairs=flairs)

    @app.post('/api/old/account')
    def old_account():
        action = request.get_json().get('action')
        if action not in ('logout','flair','login'):
            abort(400)
        if action == 'flair' and session.get('signed_out'):
            abort(403)
        if action in ('login','logout'):
            session.clear()
            session['signed_out'] = action == 'logout'
        with closing(get_conn()) as conn, conn:
            if action=='flair':
                conn.execute("""INSERT INTO viewer_preferences(owner,name,value)
                    VALUES(viewer_id(),'old_buildapc_flair','1')
                    ON CONFLICT(owner,name) DO UPDATE SET value=1-value""")
            else:
                conn.execute('UPDATE old_account SET signed_in=? WHERE username=?',(action=='login',me))
            return jsonify(classic_viewer(conn))

    @app.get('/user/<name>')
    @app.get('/user/<name>/<tab>')
    def user_overview(name, tab='overview'):
        tabs = {'overview':'概述', 'submitted':'帖子', 'comments':'评论'}
        is_owner = name.lower()=='me' and not session.get('signed_out')
        if is_owner:
            name = me
            tabs.update(saved='已保存', hidden='已隐藏', upvoted='已赞同', downvoted='已反对')
        elif tab in ('saved','hidden','upvoted','downvoted'):
            return render_template('access_denied.html',protected=True)
        elif name.lower()==me.lower():
            name = 'cedar_sketchbook'
        if tab not in tabs:
            abort(404)
        sort = request.args.get('sort', 'new')
        if sort not in ('hot','new','top'):
            sort = 'new'
        period = request.args.get('t','all')
        term = request.args.get('q', '').strip()[:300]
        with closing(get_conn()) as conn:
            user = profile(conn, name)
            name = user['name']
            if user.get('banned'):
                return render_template('user_profile.html', user=user)
            filters = {'saved':"p.id IN (SELECT item_id FROM u_saves WHERE owner=? AND kind='posts')",'hidden':'hidden=1','upvoted':'vote=1','downvoted':'vote=-1'}
            condition = filters.get(tab, 'p.author=? COLLATE NOCASE AND p.promoted=0')
            args = () if tab in filters else (name,)
            if tab=='saved':
                args = (session.get('r_owner'),)
            rows = conn.execute(POSTS + 'WHERE '+condition + (' AND hidden=0' if tab!='hidden' else ''), args)
            destinations = dict(conn.execute('SELECT label,url FROM u_destinations'))
            posts = [post_data(row,destinations) for row in rows]
            if user.get('verified'):
                membership = conn.execute("SELECT joined FROM viewer_communities WHERE name='MetaGlassesforDevs'").fetchone()
                if membership:
                    user['member'] = membership[0]
            where = filters.get(tab, 'author=?')
            if tab=='saved':
                where = "id IN (SELECT item_id FROM u_saves WHERE owner=? AND kind='u_replies')"
            replies = []
            if tab not in ('submitted','hidden'):
                viewer_replies(conn)
                replies = [reply_data(row) for row in conn.execute('''SELECT u.*,
                    (SELECT url FROM viewer_posts WHERE id=u.post_id) AS post_url FROM profile_u_replies u
                    WHERE '''+where+' ORDER BY rowid DESC',args)]
                if has_community_threads(conn):
                    shared = {row['id']:row for row in conn.execute('''SELECT id,vote,saved,score FROM profile_comments
                        WHERE id IN (SELECT id FROM u_replies)''')}
                    for item in replies:
                        if item['id'] in shared:
                            item.update(shared[item['id']],shared=1)
                if name == me and has_community_threads(conn):
                    if tab=='saved':
                        where = "id IN (SELECT item_id FROM u_saves WHERE owner=? AND kind='comments')"
                    listed = {item['id'] for item in replies}
                    replies.extend(dict(row) for row in conn.execute('''SELECT r.*,r.parent_id AS parent,p.title,p.community,
                        c.icon,p.url AS post_url,p.url||'#comment-'||r.id AS url, '' AS responding, 1 AS shared
                        FROM profile_comments r JOIN viewer_posts p ON p.id=r.post_id
                        LEFT JOIN communities c ON c.name=p.community WHERE NOT r.removed AND r.'''+where,args)
                        if row['id'] not in listed)
            if name == me:
                user['count'] = conn.execute('SELECT count(*) FROM viewer_posts WHERE author=?',(me,)).fetchone()[0]
            items = (posts if tab!='comments' else []) + replies
            if tab=='overview' and any(item.get('position')==0 for item in items):
                items = [item for item in items if item.get('position')!=99]
            if term:
                items = [item for item in items if term.casefold() in (item['body']+' '+item['title']+' '+item['community']).casefold()]
            if sort=='top':
                hours = {'hour':1,'day':24,'week':168,'month':720,'year':8760}.get(period)
                if hours:
                    cutoff = (datetime.fromisoformat(config['baseline_clock'])-timedelta(hours=hours)).isoformat()
                    items = [item for item in items if item['created'] >= cutoff]
                items.sort(key=lambda item:item['score']+item['vote'], reverse=True)
            elif sort=='hot':
                items.sort(key=lambda item:item.get('comment_count',0)+item['score']+item['vote'],reverse=True)
            elif 'sort' in request.args or tab!='overview' or name==me:
                items.sort(key=lambda item:item['created'] or '9999',reverse=True)
            else:
                items.sort(key=lambda item:item.get('position') or 0)
            if tab in ('overview','submitted') and sort=='new':
                items.sort(key=lambda item:not item.get('pinned'))
            if user.get('blocked'):
                items = []
            return render_template('user_profile.html', user=user, items=items, tabs=tabs,
                                   tab=tab, own=is_owner, sort=sort, period=period,
                                   destinations=destinations, search_term=term)

    @app.get('/user/<name>/comments/<pid>/<slug>')
    @app.get('/user/<name>/comments/<pid>/comment/<cid>')
    @app.get('/user/<name>/activity/<cid>')
    def user_discussion(name, pid=None, slug=None, cid=None):
        with closing(get_conn()) as conn:
            viewer_replies(conn)
            user = profile(conn,name)
            root = None
            if not pid:
                root = conn.execute('SELECT * FROM profile_u_replies WHERE id=?',(cid,)).fetchone()
                if not root:
                    abort(404)
                pid = root['post_id']
            row = conn.execute(POSTS+'WHERE p.id=?',(pid,)).fetchone()
            if not row and not root:
                abort(404)
            destinations = dict(conn.execute('SELECT label,url FROM u_destinations'))
            post = post_data(row,destinations) if row else None
            original = conn.execute('''SELECT p.* FROM u_crossposts x JOIN viewer_posts p ON p.id=x.original
                WHERE x.post_id=?''',(pid,)).fetchone()
            if post and post['kind']:
                user = profile(conn,post['author'])
            children = {}
            sort = request.args.get('sort','live')
            search = request.args.get('comment_search','').strip()[:200]
            order = {'new':'created DESC','old':'created ASC','top':'score+vote DESC',
                     'controversial':'abs(score+vote),created DESC','live':'local DESC,CASE WHEN local THEN -rowid ELSE rowid END'}.get(sort,'local DESC,score+vote DESC,rowid')
            for row in conn.execute('SELECT * FROM profile_u_replies WHERE post_id=? ORDER BY '+order,(pid,)):
                if search and search.casefold() not in (row['author']+' '+row['body']).casefold():
                    continue
                children.setdefault('' if search else row['parent'],[]).append(reply_data(row))
            return render_template('user_detail.html',user=user,post=post,children=children,
                                   original=original, sort=sort, search=search,
                                   root=reply_data(root) if root else None, pid=pid)

    @app.post('/api/user/action')
    def user_action():
        data = request.get_json()
        action, key = data.get('action'), data.get('id')
        with closing(get_conn()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            if action=='report':
                reason = str(data.get('reason','')).strip()[:100]
                if not reason or not conn.execute('SELECT 1 FROM viewer_profiles WHERE name=?',(key,)).fetchone():
                    abort(400)
                conn.execute('INSERT OR REPLACE INTO u_reports VALUES(?,?)',(key,reason))
                return jsonify(ok=True)
            if action=='member' and key=='MetaforDevelopers':
                membership = conn.execute("SELECT name,1-joined FROM viewer_communities WHERE name='MetaGlassesforDevs'").fetchone()
                if not membership:
                    abort(404)
                conn.execute('INSERT OR REPLACE INTO explore_memberships VALUES(viewer_id(),?,?)',tuple(membership))
                return jsonify(value=membership[1])
            if action in ('following','blocked','member'):
                conn.execute('''INSERT OR IGNORE INTO profile_choices(owner,name)
                    SELECT viewer_id(),name FROM viewer_profiles WHERE name=?''',(key,))
                if not conn.execute(f'UPDATE profile_choices SET {action}=1-{action} WHERE owner=viewer_id() AND name=?',(key,)).rowcount:
                    abort(404)
                return jsonify(value=conn.execute(f'SELECT {action} FROM viewer_profiles WHERE name=?',(key,)).fetchone()[0])
            table = 'comments' if data.get('shared') and has_community_threads(conn) else 'u_replies'
            if action in ('upvote','downvote'):
                viewer_replies(conn)
                row = conn.execute(f'SELECT score,vote FROM profile_{table} WHERE id=?',(key,)).fetchone()
                if not row:
                    abort(404)
                delta = 1 if action=='upvote' else -1
                vote = 0 if delta==row['vote'] else delta
                conn.execute('''INSERT INTO r_comment_state(owner,comment_id,vote) VALUES(viewer_id(),?,?)
                    ON CONFLICT(owner,comment_id) DO UPDATE SET vote=excluded.vote''',(key,vote))
                return jsonify(vote=vote, score=row['score']+vote)
            if action!='reply':
                abort(400)
            text = str(data.get('body','')).strip()[:10000]
            parent = data.get('parent','')
            source = conn.execute('SELECT * FROM viewer_posts WHERE id=?',(key,)).fetchone()
            if parent:
                source = conn.execute(f'SELECT * FROM {table} WHERE id=? AND post_id=?',(parent,key)).fetchone()
            if not text or not source:
                abort(400)
            stamp = config['baseline_clock']
            ident = ('community' if table=='comments' else 'profile')+str(conn.execute(f'SELECT max(rowid) FROM {table}').fetchone()[0] or 0)
            if table=='comments':
                conn.execute('''INSERT INTO comments(id,post_id,parent_id,author,body,created)
                    VALUES(?,?,?,?,?,?)''',(ident,key,parent,me,text,stamp))
                conn.execute('INSERT INTO r_comment_owners VALUES(?,viewer_id())',(ident,))
            else:
                conn.execute('''INSERT INTO u_replies(id,author,post_id,parent,title,community,body,
                    score,age,created,url,icon,responding,position,vote,local)
                    VALUES(?,?,?,?,?,?,?,0,'刚刚',?,?,'',?,-1,0,1)''', (ident,me,key,parent,
                    source['title'],source['community'],text,stamp,source['url'],source['author'] if parent else ''))
            conn.execute('INSERT INTO r_comment_state(owner,comment_id,vote) VALUES(viewer_id(),?,1)',(ident,))
            conn.execute('UPDATE posts SET comment_count=comment_count+1 WHERE id=?',(key,))
            return jsonify(id=ident)
