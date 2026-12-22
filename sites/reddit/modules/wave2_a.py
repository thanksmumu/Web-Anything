import json
import base64
import re
import secrets
from html import escape
from urllib.parse import quote, urlsplit
from contextlib import closing

from flask import Response, abort, jsonify, redirect, render_template, request, session

from db import load_site_config


CARDS = '''SELECT p.*, c.icon, c.joined, r.position, coalesce(json_extract(v.content,'$.color'),r.color) AS color, r.avatar, r.kind,
    coalesce(r.flair,'') AS flair, coalesce(r.gallery,'[]') AS gallery,
    coalesce(nullif(r.image,''),p.image) AS media, coalesce(nullif(json_extract(v.content,'$.body'),''),nullif(r.content,''),p.body) AS content
    FROM viewer_posts p JOIN viewer_communities c ON c.name=p.community LEFT JOIN r_cards r ON r.post_id=p.id
    LEFT JOIN r_documents v ON v.key='preview/'||p.id
    WHERE c.name=?'''
SORTS = {'best': '最佳', 'hot': '热门', 'new': '最新', 'top': '最高赞', 'rising': '热度增加'}
ORDER = {'best': 'p.feed_rank<0 DESC,CASE WHEN p.feed_rank<0 THEN p.rowid END DESC,coalesce(r.position,99),p.rowid',
         'rising': 'p.created DESC,p.comment_count DESC',
         'hot': 'p.comment_count DESC', 'new': 'p.created DESC,p.rowid DESC', 'top': 'p.score+p.vote DESC'}


def document(conn, key):
    row = conn.execute('SELECT content FROM r_documents WHERE key=?', (key,)).fetchone()
    return json.loads(row[0]) if row else None


def formatted(text):
    literals = []

    def protect(match):
        raw = match[0]
        if raw.startswith('```'):
            markup = '<pre>' + escape(raw[3:-3]) + '</pre>'
        elif raw.startswith('`'):
            markup = '<code>' + escape(raw[1:-1]) + '</code>'
        else:
            markup = '<a href="/r/LocalLLaMA/reference?url=' + quote(raw, safe='') + '">' + escape(raw) + '</a>'
        literals.append(markup)
        return '\x00' + str(len(literals)-1) + '\x00'

    value = escape(re.sub(r'```[\s\S]+?```|`[^`\n]+`|https?://[^\s<>\]]+',protect,text.replace('\x00','')))
    for token, tag in [('**','strong'),('~~','del'),('*','em'),('^','sup')]:
        value = re.sub(re.escape(token) + r'(.+?)' + re.escape(token), rf'<{tag}>\1</{tag}>', value)
    value = re.sub(r'&gt;!(.+?)!&lt;',r'<mark>\1</mark>',value)
    def table(match):
        lines = match[0].splitlines()
        rows = []
        for index, line in enumerate(lines):
            if index == 1:
                continue
            tag = 'th' if index == 0 else 'td'
            rows.append('<tr>' + ''.join(f'<{tag}>{cell.strip()}</{tag}>' for cell in line.strip().strip('|').split('|')) + '</tr>')
        return '<table>' + ''.join(rows) + '</table>'
    value = re.sub(r'^\|[^\n]+\n\|[ |:-]+(?:\n\|[^\n]+)+',table,value,flags=re.M)
    value = re.sub(r'^## (.+)$',r'<h2>\1</h2>',value,flags=re.M)
    value = re.sub(r'^&gt; (.+)$',r'<blockquote>\1</blockquote>',value,flags=re.M)
    value = re.sub(r'^- (.+)$',r'<ul><li>\1</li></ul>',value,flags=re.M)
    value = re.sub(r'^\d+\. (.+)$',r'<ol><li>\1</li></ol>',value,flags=re.M)
    return re.sub(r'\x00(\d+)\x00',lambda match:literals[int(match[1])],value.replace('\n', '<br>'))


def principal():
    if session.get('signed_out'):
        return None
    return session.setdefault('r_owner', secrets.token_urlsafe(24))


def community(conn, name):
    row = conn.execute('''SELECT c.*,r.metadata,r.application,EXISTS(SELECT 1 FROM r_muted_communities m
                          WHERE m.community=c.name AND m.owner=viewer_id()) AS muted FROM viewer_communities c
                          JOIN r_subs r ON r.name=c.name WHERE c.name=?''', (name,)).fetchone()
    if not row:
        abort(404)
    sub = json.loads(row['metadata'])
    sub['shield'] = document(conn, 'shield')
    sub['bookmarks'] = {
        '维基': f'/r/{name}/wiki/index/', 'Buildapc Discord': '/r/buildapc/wiki/livechat/',
        'Old Reddit': '/old/r/buildapc',
    }
    sub['bookmarks'].update(sub.get('resources',{}))
    for label, identifier in zip(sub['links'][1:4], ['1vkmhyl','1vx7ei1','1xxpxvi']):
        if name == 'LocalLLaMA':
            sub['bookmarks'][label] = conn.execute('SELECT url FROM viewer_posts WHERE id=?', (identifier,)).fetchone()[0]
    applied = conn.execute('SELECT 1 FROM r_applications WHERE owner=? AND community=?',
                           (principal(),sub['name'])).fetchone()
    sub.update(joined=row['joined'], applied=bool(applied), muted=row['muted'])
    sub['flairs'] = [item[0] for item in conn.execute('''SELECT DISTINCT r.flair FROM r_cards r
        JOIN viewer_posts p ON r.post_id=p.id WHERE p.community=? AND r.flair<>'' ORDER BY r.position''', (sub['name'],))]
    return sub


def comment_state(conn, owner, post_id):
    rows = conn.execute('''SELECT comments.*,comments.rowid AS rowid,f.markup,f.avatar AS portrait,
        coalesce(o.owner=?,0) AS owned, coalesce(s.saved,0) AS personal_save,
        coalesce(s.vote,0) AS personal_vote, coalesce(s.awarded,0) AS personal_award,
        (SELECT coalesce(sum(v.vote),0) FROM r_comment_state v WHERE v.comment_id=comments.id) AS votes
        FROM comments LEFT JOIN r_formats f ON f.id=comments.id
        LEFT JOIN r_comment_owners o ON o.comment_id=comments.id
        LEFT JOIN r_comment_state s ON s.comment_id=comments.id AND s.owner=?
        WHERE comments.post_id=? ORDER BY comments.rowid''', (owner,owner,post_id))
    for row in rows:
        yield dict(row, children=[], saved=row['personal_save'],awarded=row['personal_award'],
                   vote=row['personal_vote'],score=row['score']+row['votes']-row['personal_vote'])


def thread(conn, post_id, focus, sort, search):
    rows = list(comment_state(conn,principal(),post_id))
    layout = document(conn,'thread/'+focus) if focus else None
    layout = layout or document(conn,'thread/'+post_id)
    captured_new = post_id=='1qw60vu' and sort=='new' and layout and not search and not request.args.get('more')
    if layout and not search and (sort=='best' or captured_new) and not request.args.get('more'):
        order = {identifier:index for index,identifier in enumerate(layout['ids'])}
        rows = [row for row in rows if row['id'] in order or row['id'].startswith('reply') or row['id']==focus]
        rows.sort(key=lambda row:order.get(row['id'],-1))
        for row in rows:
            row['continuation'] = row['id'] in layout['more'] and not (focus=='19u5fzedlutqa' and row['id']=='19tyf6zmv3z0h')
    if sort in ('old','new') and not captured_new:
        rows.sort(key=lambda row:(row['created'] or '',row['rowid']),reverse=sort=='new')
    elif sort=='top':
        rows.sort(key=lambda row:row['score']+row['vote'],reverse=True)
    else:
        rows.sort(key=lambda row:not row['owned'])
    nodes = {row['id']:row for row in rows}
    roots = []
    for node in nodes.values():
        parent = nodes.get(node['parent_id'])
        if parent:
            parent['children'].append(node)
        else:
            roots.append(node)
    if focus in nodes:
        selected = nodes[focus]
        while selected['parent_id'] in nodes:
            selected = nodes[selected['parent_id']]
        roots = [selected] + [node for node in roots if node is not selected]
    if search:
        roots = [dict(node, children=[]) for node in nodes.values() if search.casefold() in
                 (node['author'] + ' ' + node['body']).casefold()]
    return roots


def install(app, get_conn):
    clock = load_site_config()['baseline_clock']
    app.jinja_env.filters['r_format'] = formatted

    @app.get('/r/<name>/reference')
    def r_reference(name):
        with closing(get_conn()) as conn:
            target = request.args.get('url','')[:4096]
            domain = urlsplit(target).hostname if target.startswith(('http://','https://')) else None
            if domain in ('www.reddit.com','reddit.com'):
                parts = urlsplit(target)
                path = parts.path.rstrip('/')
                if path in ('/r/buildapc/wiki','/r/buildapc/wiki/index','/r/buildapc/wiki/livechat','/r/buildapc/wiki/flair'):
                    return redirect(path + ('/index' if path.endswith('/wiki') else ''))
                if path=='/message/compose':
                    return redirect(path+'?'+parts.query)
            return render_template('r_resource.html', sub=community(conn,name), label=target,domain=domain)

    @app.get('/api/r/media/<identifier>')
    def r_upload(identifier):
        with closing(get_conn()) as conn:
            media = conn.execute('SELECT * FROM r_uploads WHERE id=?', (identifier,)).fetchone()
            if not media:
                abort(404)
            return Response(media['data'], mimetype=media['mime'])

    @app.get('/r/<name>')
    @app.get('/r/<name>/rising', defaults={'page': 'rising'})
    @app.get('/r/<name>/wiki/livechat', defaults={'page': 'livechat'})
    @app.get('/r/<name>/wiki/flair', defaults={'page': 'flair'})
    @app.get('/r/<name>/wiki/revisions/<revision>', defaults={'page':'history'})
    @app.get('/r/<name>/wiki/index', defaults={'page': 'wiki'})
    @app.get('/r/<name>/application', defaults={'page': 'application'})
    @app.get('/r/<name>/submit', defaults={'page': 'submit'})
    def r_listing(name, page='feed', revision=''):
        sort = request.args.get('sort', 'rising' if page=='rising' else 'best')
        wiki_key = page if page in ('livechat','flair') else 'index'
        page = {'rising':'feed','livechat':'wiki','flair':'wiki'}.get(page,page)
        if sort not in ORDER:
            sort = 'best'
        flair = request.args.get('f', '').partition('flair_name:')[2].strip('"')
        with closing(get_conn()) as conn:
            if name == 'stylome_ai_detect_dev':
                requested = conn.execute('SELECT 1 FROM r_applications WHERE owner=? AND community=?',
                                         (principal(),name)).fetchone()
                return render_template('r_private.html',sub={'name':name,'title':'r/'+name},
                                       requested=requested,background=document(conn,'private/background'))
            sub = community(conn, name)
            name = sub['name']
            if page=='history' and name=='buildapc' and revision in ('index','flair','livechat'):
                return render_template('r_history.html',sub=sub,revision=revision,portrait=document(conn,'history/avatar'))
            if page == 'wiki':
                wiki = document(conn, name + '/' + wiki_key)
                if not wiki:
                    abort(404)
                sub['article'],sub['outline'] = wiki
                if name=='buildapc':
                    sub['article'] = sub['article'].replace('</br>','').replace('</hr>','')
                    sub['tree'] = document(conn,'wiki/tree')
                    sub['current'] = wiki_key
            if name == 'GenerationX':
                sub['pins'] = ['1xxfhyt']
                sub['goal'] = document(conn,'goal')
            posts = conn.execute(CARDS + ' AND p.hidden=0 ORDER BY ' + ORDER[sort], (name,)).fetchall()
            pins = [post for post in posts if post['id'] in sub['pins']]
            posts = [post for post in posts if post['id'] not in sub['pins'] and
                     (not flair or post['flair'] == flair)]
            listing = None
            if name == 'buildapc' and sort == 'best':
                listing = {'':'r_buildapc','Build Upgrade':'r_buildapc_2','Build Help':'r_buildapc_3'}.get(flair)
            if name == 'LocalLLaMA':
                listing = {'New Model':'r_localllama_2','Discussion':'r_localllama_3'}.get(flair)
                if not flair:
                    listing = {'best':'r_localllama','rising':'RA-SORT'}.get(sort)
            if listing:
                identifiers = document(conn,listing)
                identifiers = identifiers or [post['id'] for post in posts]
                posts = [post for post in posts if post['id'] in identifiers or post['feed_rank'] < 0]
                if sort in ('best','rising'):
                    posts.sort(key=lambda post: identifiers.index(post['id']) if post['id'] in identifiers else -1)
            ad_key = 'r_' + name.lower()
            ad = document(conn,'promotion/'+ad_key) or conn.execute('SELECT * FROM r_ads WHERE route=?', (ad_key,)).fetchone()
            draft = conn.execute('SELECT data FROM r_drafts WHERE owner=? AND community=?',
                                 (session.get('r_owner'),name)).fetchone()
            return render_template('r_community.html', sub=sub, posts=posts, pins=pins, ad=ad,
                                   benchmark_cover=document(conn,'benchmark_cover'),
                                   page=page, sort=sort, sorts=SORTS, flair=flair,
                                   draft=json.loads(draft[0]) if draft else {})

    @app.get('/r/<name>/resources/<int:index>')
    def r_resources(name, index):
        with closing(get_conn()) as conn:
            sub = community(conn, name)
            if not 1 <= index <= len(sub['links']):
                abort(404)
            label = sub['links'][index-1]
            if label in sub['bookmarks']:
                return redirect(sub['bookmarks'][label])
            return render_template('r_resource.html', sub=sub, label=label)

    @app.get('/r/<name>/comments/<post_id>')
    @app.get('/r/<name>/comments/<post_id>/<slug>')
    @app.get('/r/<name>/comments/<post_id>/comment/<focus>')
    def r_detail(name, post_id, slug='', focus=''):
        with closing(get_conn()) as conn:
            sub = community(conn, name)
            post = conn.execute(CARDS + ' AND p.id=?', (name, post_id)).fetchone()
            if not post:
                abort(404)
            sort = request.args.get('sort', 'new' if post_id=='1qw60vu' else 'best')
            search = request.args.get('comment_search', '').strip()[:100]
            comments = thread(conn, post_id, focus, sort, search)
            ad = document(conn,'advert/'+focus) or conn.execute('SELECT * FROM r_ads WHERE route=?', (focus or post_id,)).fetchone()
            markup = conn.execute('SELECT markup FROM r_formats WHERE id=?',(post_id,)).fetchone()
            return render_template('r_detail.html', sub=sub, post=post, comments=comments, focus=focus,
                                   markup=markup[0] if markup else '', snoo=document(conn,'snoo'),
                                   benchmark_cover=document(conn,'benchmark_cover'),
                                   tiles=document(conn,'tiles' if post_id=='1ylrgrq' else 'tiles/'+post_id),
                                   gallery=json.loads(post['gallery']), sort=sort, ad=ad, search=search,
                                   sorts={'best':'最佳','new':'最新','top':'最高赞','old':'最早'})

    @app.post('/api/r/community')
    def r_community_action():
        owner = principal()
        if not owner:
            abort(403)
        data = request.get_json()
        action = data.get('action')
        with closing(get_conn()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            if action=='request' and data['name']=='stylome_ai_detect_dev':
                if not data.get('body','').strip():
                    abort(400)
                conn.execute('INSERT OR REPLACE INTO r_applications VALUES (?,?,?)',
                             (owner,data['name'],json.dumps([data['body'][:500]])))
                return jsonify(ok=True)
            sub = community(conn, data['name'])
            name = sub['name']
            if action == 'join':
                conn.execute('INSERT OR REPLACE INTO explore_memberships VALUES(?,?,?)',(owner,name,not sub['joined']))
                if not sub['joined']:
                    conn.execute('INSERT INTO notifications(title,body,url,community,owner) VALUES (?,?,?,?,viewer_id())',
                                 (f'欢迎加入 r/{name}！', '查看社区帖子和规则', f'/r/{name}/', name))
                return jsonify(joined=not sub['joined'])
            if action == 'mute':
                if sub['muted']:
                    conn.execute('DELETE FROM r_muted_communities WHERE owner=? AND community=?',(owner,name))
                else:
                    conn.execute('INSERT INTO r_muted_communities VALUES (?,?)',(owner,name))
                return jsonify(muted=not sub['muted'])
            if action == 'apply':
                answers = data.get('answers', [])
                if not answers or len(answers) != len(sub.get('questions', [])) or not all(
                        isinstance(answer,str) and answer.strip() and len(answer)<=2000 for answer in answers):
                    abort(400)
                conn.execute('INSERT OR REPLACE INTO r_applications VALUES (?,?,?)',(owner,name,json.dumps(answers)))
                return jsonify(ok=True)
            if action not in ('draft', 'publish'):
                abort(400)
            title = data.get('title', '').strip()[:300]
            body = data.get('body', '').strip()[:40000]
            link = data.get('link', '').strip()[:2000]
            flair = data.get('flair', '')[:80]
            image = data.get('image', '')
            video = image.startswith(('data:video/mp4;base64,','data:video/webm;base64,'))
            if image and (len(image) > 16000000 or not video and not image.startswith(('data:image/jpeg;base64,',
                    'data:image/png;base64,', 'data:image/webp;base64,', 'data:image/gif;base64,'))):
                abort(400)
            if not title or link and not re.match(r'^https?://[^/\s]+',link):
                abort(400)
            if action=='publish' and name in ('LocalLLaMA','buildapc') and (not body or flair not in sub['flairs']):
                abort(400)
            if action=='publish' and name=='GamesOnReddit' and flair not in sub['flairs']:
                abort(400)
            if action == 'draft':
                draft = dict(title=title, body=body, link=link, flair=flair, image=image)
                conn.execute('INSERT OR REPLACE INTO r_drafts VALUES (?,?,?)', (owner,name,json.dumps(draft)))
                return jsonify(ok=True)
            number = conn.execute('SELECT coalesce(max(rowid),0)+1 FROM viewer_posts').fetchone()[0]
            post_id = 'community' + str(number)
            if video:
                conn.execute('INSERT INTO r_uploads VALUES (?,?,?)',(post_id,image[5:image.index(';')],base64.b64decode(image.split(',')[1])))
                image = ''
            url = f'/r/{name}/comments/{post_id}/post/'
            content = '\n\n'.join(filter(None, [link, body]))
            conn.execute('''INSERT INTO posts(id,community,author,title,body,url,created,image,feed_rank,vote)
                VALUES (?,?,'demo_redditor',?,?,?,?,?, ?,0)''',
                (post_id, name, title, content, url, clock, image, -number))
            conn.execute('INSERT INTO post_choices(owner,post_id,vote) VALUES(viewer_id(),?,1)',(post_id,))
            conn.execute('INSERT INTO r_cards VALUES (?, -1, ?, ?, ?, ?, ?, ?, ?)',
                         (post_id, flair, '', '', 'upload' if video else 'image' if image else 'text', image, '[]', content))
            conn.execute('DELETE FROM r_drafts WHERE owner=? AND community=?', (owner,name))
            return jsonify(url=url)

    @app.post('/api/r/comment')
    def r_comment_action():
        owner = principal()
        if not owner:
            abort(403)
        data = request.get_json()
        action = data.get('action')
        comment_id = data.get('id', '')
        with closing(get_conn()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT * FROM comments WHERE id=?', (comment_id,)).fetchone()
            if comment_id and not row:
                abort(404)
            body = data.get('body', '').strip()[:10000]
            if action == 'reply':
                post_id = data['post']
                if not body or (row and row['post_id'] != post_id):
                    abort(400)
                if not conn.execute('UPDATE posts SET comment_count=comment_count+1 WHERE id=?', (post_id,)).rowcount:
                    abort(404)
                new_id = 'reply' + str(conn.execute('SELECT coalesce(max(rowid),0)+1 FROM comments').fetchone()[0])
                conn.execute('''INSERT INTO comments(id,post_id,parent_id,author,body,created)
                    VALUES (?,?,?,'demo_redditor',?,?)''', (new_id, post_id, comment_id, body, clock))
                conn.execute('INSERT INTO r_comment_owners VALUES (?,?)',(new_id,owner))
                conn.execute('INSERT INTO r_comment_state(owner,comment_id,vote) VALUES (?,?,1)',(owner,new_id))
                return jsonify(id=new_id)
            if not row:
                abort(404)
            if action in ('edit','delete') and (row['removed'] or not conn.execute(
                    'SELECT 1 FROM r_comment_owners WHERE comment_id=? AND owner=?',(comment_id,owner)).fetchone()):
                abort(403)
            conn.execute('INSERT OR IGNORE INTO r_comment_state(owner,comment_id) VALUES (?,?)',(owner,comment_id))
            if action in ('upvote', 'downvote'):
                vote = 1 if action == 'upvote' else -1
                conn.execute('UPDATE r_comment_state SET vote=CASE WHEN vote=? THEN 0 ELSE ? END WHERE owner=? AND comment_id=?',
                             (vote,vote,owner,comment_id))
            elif action in ('saved', 'awarded'):
                conn.execute(f'UPDATE r_comment_state SET {action}=1-{action} WHERE owner=? AND comment_id=?',(owner,comment_id))
            elif row['author'] == 'demo_redditor' and action == 'edit' and body:
                conn.execute('UPDATE comments SET body=? WHERE id=?', (body, comment_id))
            elif row['author'] == 'demo_redditor' and action == 'delete' and not row['removed']:
                conn.execute("UPDATE comments SET body='[已删除]',removed=1 WHERE id=?", (comment_id,))
                conn.execute('UPDATE posts SET comment_count=max(0,comment_count-1) WHERE id=?', (row['post_id'],))
            else:
                abort(400)
            current = next(item for item in comment_state(conn,owner,row['post_id']) if item['id']==comment_id)
            return jsonify({key:current[key] for key in row.keys()})
