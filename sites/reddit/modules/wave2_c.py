import base64
import secrets
import json
import re
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from flask import Response, abort, jsonify, redirect, render_template, request, session, url_for


def has_table(conn, table):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()


def parse_media(media):
    if not media:
        return '', None
    header, _, payload = media.partition(',')
    mime = header[5:].split(';')[0]
    if mime not in ('image/png', 'image/jpeg', 'image/webp', 'image/gif', 'video/mp4', 'video/webm'):
        abort(400)
    if header != f'data:{mime};base64' or len(payload) > 28000000:
        abort(400)
    try:
        return mime, base64.b64decode(payload, validate=True)
    except ValueError:
        abort(400)


def install(app, get_conn):
    config = json.loads((Path(app.root_path) / 'site_config.json').read_text('utf8'))
    clock = config['baseline_clock']
    me = config['default_auth']['username']

    @app.get('/mod/Business_in_China/moderators')
    @app.get('/mod/CrosswordChef/moderators')
    @app.get('/mod/DailyGrid/moderators')
    @app.get('/mod/LocalLLaMA/moderators')
    def moderator_directory():
        community = request.path.split('/')[2]
        with closing(get_conn()) as conn:
            rows = conn.execute('SELECT * FROM mod_members WHERE community=? ORDER BY joined',
                                (community,)).fetchall()
            moderators = [dict(row, date=datetime.fromisoformat(row['joined'])) for row in rows]
        return render_template('mod_directory.html', moderators=moderators, community=community)

    def owner():
        return session.setdefault('r_owner', secrets.token_urlsafe(24))

    @app.errorhandler(403)
    def chat_access_denied(error):
        if session.get('signed_out') and request.method == 'GET' and request.path.startswith('/chat'):
            return redirect(url_for('chat_login_required'))
        return error.get_response()

    @app.get('/login/')
    def chat_login_required():
        return render_template('chat_boundary.html')

    @app.get('/explore/<path:topic_path>/',endpoint='explore_topic')
    def explore(topic_path=None):
        category = request.args.get('topic', '')
        viewer = '' if session.get('signed_out') else owner()
        with closing(get_conn()) as conn:
            topics = dict(conn.execute('SELECT category,path FROM topic_directory ORDER BY rowid'))
            if topic_path:
                category = next((key for key,path in topics.items() if path=='/explore/'+topic_path+'/'),None)
                if not category:
                    abort(404)
            directory = conn.execute('''SELECT d.*,c.icon,COALESCE(m.joined,c.joined) AS joined
                FROM topic_cards d JOIN communities c USING(name)
                LEFT JOIN explore_memberships m ON m.name=d.name AND m.owner=?
                WHERE d.category=? OR (?='' AND d.heading=d.category) ORDER BY d.rowid''',(viewer,category,category)).fetchall()
            rows = conn.execute('''SELECT d.*,c.icon,COALESCE(m.joined,c.joined) AS joined
                FROM discovery d JOIN communities c USING(name)
                LEFT JOIN explore_memberships m ON m.name=d.name AND m.owner=? ORDER BY d.rowid''',(viewer,)).fetchall()
            curated = conn.execute('''SELECT d.*,COALESCE(m.joined,c.joined) AS joined
                FROM explore_topics d JOIN communities c USING(name)
                LEFT JOIN explore_memberships m ON m.name=d.name AND m.owner=? ORDER BY d.rowid''',(viewer,)).fetchall()
        def cards(topic):
            return [row for row in curated if row['category']==topic] or [row for row in rows if row['category']==topic]
        if category in topics:
            groups = {}
            for row in directory:
                groups.setdefault(row['heading'],[]).append(row)
        else:
            groups = {'为你推荐':rows}
            for topic in ['问答与故事','游戏','互联网文化','交通工具','科学','阅读与写作','艺术','食品与饮料','体育','科技','商业与金融','音乐']:
                groups[topic] = [row for row in directory if row['category']==topic] or cards(topic)
        return render_template('explore_directory.html',groups=groups,category=category,
                               categories=topics,explore=True,section='explore',
                               staged=category in ('流行文化','科技','问答与故事','游戏','胜地与旅行','影视','互联网文化'))

    if 'explore' in app.view_functions:
        app.view_functions['explore'] = explore
    else:
        app.add_url_rule('/explore/',view_func=explore)

    @app.post('/api/explore/membership')
    def explore_membership():
        if session.get('signed_out'):
            abort(403)
        name = request.get_json().get('name')
        viewer = owner()
        with closing(get_conn()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('''SELECT COALESCE(m.joined,c.joined) FROM communities c
                LEFT JOIN explore_memberships m ON m.name=c.name AND m.owner=? WHERE c.name=?''',
                (viewer,name)).fetchone()
            if not row:
                abort(404)
            joined = not row[0]
            conn.execute('INSERT OR REPLACE INTO explore_memberships VALUES(?,?,?)',(viewer,name,joined))
        return jsonify(joined=joined)

    previous_document = app.view_functions.get('app_document')

    @app.route('/developers/new/terms',methods=['GET','POST'])
    def developer_terms():
        track = request.args.get('track')
        destination = request.args.get('destination')
        if destination in ('Developer Terms','Reddit Developer Funds'):
            return render_template('external.html',label=destination)
        with closing(get_conn()) as conn, conn:
            if request.method=='POST':
                if session.get('signed_out') or not request.form.get('agreement'):
                    abort(403)
                conn.execute('INSERT OR REPLACE INTO developer_enrollment VALUES(?,?)',
                             (owner(),int('newsletter' in request.form)))
                return redirect('/developers/docs#'+track if track in ('games','moderation') else '/developers/docs',303)
            enrolled = conn.execute('SELECT 1 FROM developer_enrollment WHERE owner=?',(session.get('r_owner',''),)).fetchone()
            illustration = json.loads(conn.execute("SELECT body FROM developer_content WHERE name='terms'").fetchone()[0])
        return render_template('developer_terms.html',illustration=illustration,enrolled=enrolled)

    @app.get('/developers')
    @app.get('/developers/apps')
    @app.get('/developers/docs')
    @app.get('/developers/docs/blog')
    @app.get('/developers/docs/<path:document_path>')
    def developer_portal(document_path=None):
        page = 'docs' if document_path else request.path.rstrip('/').split('/')[-1]
        if request.args.get('destination'):
            return render_template('external.html',label=request.args['destination'][:100])
        with closing(get_conn()) as conn, conn:
            content = {name:json.loads(body) for name,body in conn.execute('SELECT * FROM developer_content')}
            if page == 'blog':
                content['blog'] = content['blog'][:5]
            section_id = request.args.get('section',0,type=int)
            guide = None
            guide_links = {label:'/developers/docs/'+path for path,label in conn.execute('SELECT path,label FROM wc_guides')}
            gallery = {}
            if document_path:
                if has_table(conn,'wc_guides'):
                    entry = conn.execute('SELECT content FROM wc_guides WHERE path=?',(document_path.rstrip('/'),)).fetchone()
                    if entry:
                        guide = json.loads(entry[0])
                        if document_path.rstrip('/') == 'examples/app-showcase':
                            for card in conn.execute('SELECT * FROM wc_showcase ORDER BY rowid'):
                                gallery.setdefault(card['category'],[]).append(card)
                section_row = conn.execute('SELECT section FROM doc_paths WHERE path=?',(document_path.rstrip('/'),)).fetchone()
                if not section_row:
                    abort(404)
                section_id = section_row[0]
            apps = conn.execute('SELECT * FROM developer_catalog ORDER BY rowid').fetchall()
        return render_template('developers_portal.html',page=page,portal=content,apps=apps,section_id=section_id,
                               guide=guide,guide_links=guide_links,gallery=gallery,
                               selected=request.args.get('post',0,type=int),query=request.args.get('q','')[:100])

    def app_document(slug):
        with closing(get_conn()) as conn:
            if previous_document and not has_table(conn, 'developer_readmes'):
                return previous_document(slug)
            rows = conn.execute('''SELECT a.title, d.*, r.creator, r.version, r.updated, r.avatar
                                   FROM directory_apps a JOIN developer_readmes d ON a.slug=d.slug
                                   JOIN developer_releases r ON r.slug=d.slug ORDER BY a.title''').fetchall()
        apps = [dict(row, tags=json.loads(row['tags'])) for row in rows]
        record = next((item for item in apps if item['slug'] == slug), None)
        if not record:
            with closing(get_conn()) as conn:
                preview = conn.execute('SELECT * FROM developer_catalog WHERE slug=?',(slug,)).fetchone()
            if not preview:
                abort(404)
            return render_template('developers_portal.html',page='preview',preview=preview,apps=apps)
        sections = json.loads(record['sections'])
        if slug == 'floodassistant':
            labels = re.compile(r'(View the full documentation on the wiki\.|GitHub|0\.12\.24|Devvit 0\.11)')
            for tag, parts in sections:
                linked = []
                for part in parts:
                    if part[0] != 'text':
                        linked.append(part)
                        continue
                    linked.extend(['a' if labels.fullmatch(piece) else 'text', piece]
                                  for piece in labels.split(part[1]) if piece)
                parts[:] = linked
        references = {part[1] for tag, parts in sections for part in parts if part[0] == 'a'}
        boundary = request.args.get('destination')
        footer = {'Company': ['Reddit, Inc.', 'Reddit for Business', 'Careers', 'Press Contact', 'Blog'],
                  'Community': ['Reddit.com', 'Reddit for Community', 'Content Policy', 'Help Center', 'Moderator Code of Conduct'],
                  'Privacy & Safety': ['Privacy Policy', 'User agreement', 'Transparency Report', 'r/redditsecurity', 'Other Terms and Policies']}
        social = ['facebook', 'instagram', 'x-social', 'youtube', 'linkedin']
        references.update(label for group in footer.values() for label in group)
        references.update(social)
        if boundary in references or boundary in ('Docs', 'Terms and conditions', 'Get started', 'r/GamesOnReddit'):
            return render_template('external.html', label=boundary)
        return render_template('developers_app.html', record=record, apps=apps,
                               sections=sections, footer=footer, social=social)

    @app.get('/room/create')
    def room_unavailable():
        return render_template('access_denied.html',protected=False)

    @app.route('/ads/register',methods=['GET','POST'])
    def ads_registration():
        if request.method=='POST':
            if session.get('signed_out'):
                abort(403)
            with closing(get_conn()) as conn, conn:
                conn.execute('INSERT OR REPLACE INTO wc_ads_logout(owner) VALUES(?)', (owner(),))
            session.clear()
            session['signed_out'] = True
            return redirect('/ads/register',303)
        destination = request.args.get('destination')
        if destination in ('Google', 'Reddit Ads', 'Terms', 'User Agreement', 'Privacy Policy',
                           'Book a call with an expert', 'Explore your Reddit audience', 'Help'):
            return render_template('external.html', label=destination)
        return render_template('ads_boundary.html')

    @app.post('/api/chat/session/logout')
    def sign_out_private_session():
        session.clear()
        session['signed_out'] = True
        return jsonify(ok=True)

    def compose_mail():
        principal = owner()
        recipient = request.args.get('to', '')[:80]
        sent = None
        with closing(get_conn()) as conn, conn:
            if request.method == 'POST':
                recipient = request.form.get('to', '').strip()
                subject = request.form.get('subject', '').strip()
                body = request.form.get('body', '').strip()
                if not re.fullmatch(r'/?(?:[ru]/)?[\w-]{1,40}', recipient) or not (0 < len(subject) <= 100 and 0 < len(body) <= 10000):
                    abort(400)
                message = conn.execute('INSERT INTO mod_mail(owner,recipient,title,body) VALUES(?,?,?,?)',
                                       (principal, recipient, subject, body))
                return redirect(url_for('compose_mail', sent=message.lastrowid), code=303)
            if 'sent' in request.args:
                sent = conn.execute('SELECT recipient,title,body FROM mod_mail WHERE owner=? AND id=?',
                                    (principal, request.args.get('sent', type=int))).fetchone()
                if not sent:
                    abort(404)
                recipient = sent['recipient']
        return render_template('message_compose.html', recipient=recipient, sent=sent)

    for route, view, methods in [('/developers/apps/<slug>', app_document, ['GET']),
                                 ('/message/compose', compose_mail, ['GET', 'POST'])]:
        if view.__name__ in app.view_functions:
            app.view_functions[view.__name__] = view
        else:
            app.add_url_rule(route, view_func=view, methods=methods)

    @app.get('/chat')
    @app.get('/chat/room/create')
    @app.get('/chat/user/<handle>')
    def chat_screen(handle=None):
        creating = request.path.rstrip('/') == '/chat/room/create'
        with closing(get_conn()) as conn:
            rooms = conn.execute('''SELECT c.*, count(CASE WHEN m.is_read=0 THEN 1 END) AS unread,
                                    max(m.id) AS last FROM chat_contacts c JOIN chat_messages m
                                    ON m.contact=c.handle WHERE m.owner=? GROUP BY c.handle ORDER BY last DESC''',(owner(),)).fetchall()
            inbox = handle is None
            handle = handle or (rooms[0]['handle'] if rooms else 't2_1injic1ptj')
            if not re.fullmatch(r'[a-zA-Z0-9_-]{1,40}', handle):
                abort(404)
            contact = conn.execute('SELECT * FROM chat_contacts WHERE handle=?', (handle,)).fetchone()
            contact = contact or dict(handle=handle, name=handle, avatar='')
            messages = conn.execute('''SELECT msg.*, parent.body AS quoted FROM chat_messages msg
                                      LEFT JOIN chat_messages parent ON msg.reply_to=parent.id
                                      AND parent.owner=msg.owner AND parent.contact=msg.contact
                                      WHERE msg.contact=? AND msg.owner=? ORDER BY msg.id''', (handle,owner())).fetchall()
            contacts = [dict(row) for row in conn.execute('''SELECT * FROM chat_contacts c
                         WHERE c.avatar<>'' OR EXISTS (SELECT 1 FROM chat_messages m
                         WHERE m.contact=c.handle AND m.owner IN ('',?))''', (owner(),))]
            if has_table(conn, 'u_profiles'):
                known = {item['name'].lower() for item in contacts}
                for row in conn.execute('SELECT name FROM viewer_profiles WHERE name<>? ORDER BY name', (me,)):
                    if row[0].lower() not in known:
                        contacts.append(dict(handle=row[0], name=row[0], avatar=''))
        return render_template('chat_room.html', contact=contact, rooms=rooms, creating=creating,
                               messages=messages, contacts=contacts, inbox=inbox)

    @app.post('/api/chat/<handle>')
    def chat_mutation(handle):
        data = request.get_json()
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,40}', handle):
            abort(400)
        with closing(get_conn()) as conn, conn:
            if data.get('action') == 'read':
                updated = conn.execute('UPDATE chat_messages SET is_read=1 WHERE is_read=0 AND owner=? AND (contact=? OR ?)',
                             (owner(), handle, int(data.get('all') is True)))
                return jsonify(ok=True, marked=updated.rowcount)
            body = data.get('body', '').strip()
            if not 0 < len(body) <= 10000:
                abort(400)
            parent = data.get('reply_to') or None
            if parent and not conn.execute('SELECT 1 FROM chat_messages WHERE contact=? AND id=? AND owner=?',
                                           (handle, parent,owner())).fetchone():
                abort(400)
            conn.execute('INSERT OR IGNORE INTO chat_contacts(handle,name) VALUES(?,?)', (handle, handle))
            conn.execute('UPDATE chat_messages SET is_read=1 WHERE contact=? AND owner=?', (handle,owner()))
            sent = conn.execute('''INSERT INTO chat_messages(contact,outgoing,body,sent,is_read,reply_to,owner)
                                   VALUES(?,1,?,?,1,?,?)''', (handle, body, clock, parent,owner()))
            return jsonify(id=sent.lastrowid)

    @app.get('/submit')
    def post_composer():
        with closing(get_conn()) as conn:
            saved = conn.execute('SELECT data FROM submit_drafts WHERE username=?', (owner(),)).fetchone()
            draft = json.loads(saved[0]) if saved else {}
            if 'title' in request.args or 'url' in request.args:
                draft = dict(title=request.args.get('title', '')[:300], link=request.args.get('url', '')[:2000],
                             mode='link' if request.args.get('url') else 'text')
            source_id = request.args.get('source_id',draft.get('source_id','')).removeprefix('t3_')
            source = conn.execute('SELECT * FROM viewer_posts WHERE id=?',(source_id,)).fetchone()
            if source and request.args.get('source_id'):
                draft = dict(title=source['title'],mode='text')
            flairs = {}
            if has_table(conn, 'r_cards'):
                for row in conn.execute('''SELECT DISTINCT p.community, r.flair FROM r_cards r
                    JOIN viewer_posts p ON p.id=r.post_id WHERE r.flair<>'' ORDER BY r.position'''):
                    flairs.setdefault(row[0], []).append(row[1])
        return render_template('submit_editor.html', draft=draft, flairs=flairs, source=source)

    @app.post('/api/submit')
    def submit_post():
        data = request.get_json()
        if data.get('action') == 'discard':
            with closing(get_conn()) as conn, conn:
                conn.execute('DELETE FROM submit_drafts WHERE username=?', (owner(),))
            return jsonify(ok=True)
        draft = {key: data.get(key, '').strip()[:limit] for key, limit in (
            ('title', 300), ('body', 40000), ('link', 2000), ('flair', 80),
            ('community', 60), ('source_id',50), ('mode', 10), ('media', 28000100))}
        options = [value.strip()[:100] for value in data.get('options', [])[:6] if value.strip()]
        draft['options'] = options
        mime, raw = parse_media(draft['media'])
        if not draft['title'] or draft['mode'] not in ('text', 'media', 'link', 'poll'):
            abort(400)
        with closing(get_conn()) as conn, conn:
            if data.get('action') == 'draft':
                conn.execute('INSERT OR REPLACE INTO submit_drafts VALUES(?,?)', (owner(), json.dumps(draft)))
                return jsonify(ok=True)
            row = conn.execute('SELECT name FROM communities WHERE name=?', (draft['community'],)).fetchone()
            if not row or data.get('action') != 'publish':
                abort(400)
            name = row[0]
            mode = draft['mode']
            link = draft['link'] if mode == 'link' else ''
            if mode == 'link' and not (link.startswith('/') or (urlsplit(link).scheme in ('http','https') and urlsplit(link).netloc)):
                abort(400)
            if mode == 'poll' and len(set(options)) < 2 or mode == 'media' and not raw:
                abort(400)
            conn.execute('BEGIN IMMEDIATE')
            number = conn.execute('SELECT coalesce(max(rowid),0)+1 FROM viewer_posts').fetchone()[0]
            post_id = f'submit{number}'
            url = f'/r/{name}/comments/{post_id}/post/'
            source = conn.execute('SELECT url FROM viewer_posts WHERE id=?',(draft['source_id'],)).fetchone()
            if source:
                link = source[0]
            body = draft['body']
            image = draft['media'] if mime.startswith('image/') and mode == 'media' else ''
            video = raw if mime.startswith('video/') and mode == 'media' else None
            conn.execute('''INSERT INTO posts(id,community,author,title,body,url,created,image,feed_rank,vote)
                            VALUES(?,?,?,?,?,?,?,?,?,0)''',
                         (post_id, name, me, draft['title'], body, url, clock, image, -number))
            conn.execute('INSERT INTO post_choices(owner,post_id,vote) VALUES(viewer_id(),?,1)',(post_id,))
            if has_table(conn, 'r_cards'):
                conn.execute('''INSERT INTO r_cards(post_id,position,flair,color,avatar,kind,image,gallery,content)
                                VALUES(?,-1,?,'','',?,?,'[]',?)''',
                             (post_id, draft['flair'], 'image' if image else 'text', image, body))
            conn.execute('''INSERT INTO submit_extras(post_id,mode,link,options,video,mime)
                            VALUES(?,?,?,?,?,?)''', (post_id, mode, link, json.dumps(options), video, mime))
            conn.execute('DELETE FROM submit_drafts WHERE username=?', (owner(),))
            return jsonify(url=url)

    @app.get('/api/submit/<post_id>/video')
    def submitted_media(post_id):
        with closing(get_conn()) as conn:
            row = conn.execute('SELECT video,mime FROM submit_extras WHERE post_id=?', (post_id,)).fetchone()
        if not row or not row[0]:
            abort(404)
        return Response(row[0], mimetype=row[1])

    @app.post('/api/submit/<post_id>/vote')
    def submit_poll_vote(post_id):
        index = request.get_json().get('choice')
        with closing(get_conn()) as conn, conn:
            row = conn.execute("SELECT options FROM submit_extras WHERE post_id=? AND mode='poll'", (post_id,)).fetchone()
            if not row or type(index) is not int or not 0 <= index < len(json.loads(row[0])):
                abort(400)
            added = conn.execute('INSERT OR IGNORE INTO poll_ballots VALUES(?,?,?)', (post_id,owner(),index))
            if not added.rowcount:
                return jsonify(ok=False),409
            return jsonify(ok=True)

    @app.after_request
    def attach_submitted_controls(response):
        match = re.fullmatch(r'/r/[^/]+/comments/(submit\d+)/[^/]+/?', request.path)
        if match and response.status_code == 200 and response.mimetype == 'text/html':
            with closing(get_conn()) as conn:
                extra = conn.execute('''SELECT s.post_id,s.mode,s.link,s.options,b.choice,s.video IS NOT NULL AS video
                    FROM submit_extras s LEFT JOIN poll_ballots b ON b.post_id=s.post_id AND b.owner=viewer_id()
                    WHERE s.post_id=?''', (match[1],)).fetchone()
                totals = dict(conn.execute('SELECT choice,count(*) FROM poll_ballots WHERE post_id=? GROUP BY choice',(match[1],)))
            if extra and (extra['link'] or extra['video'] or extra['mode'] == 'poll'):
                target = urlsplit(extra['link'])
                destination = target.path if target.hostname in (None,'www.reddit.com','reddit.com') and target.path.startswith(('/r/','/user/','/search/')) else '/out/about'
                controls = render_template('submit_controls.html', extra=extra, destination=destination, options=json.loads(extra['options']), totals=totals)
                response.set_data(response.get_data(as_text=True).replace('</article>', controls + '</article>', 1))
        return response
