from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
import json
import re

from flask import Response, abort, jsonify, redirect, render_template, request, url_for


def install(app, get_conn):
    def rows(sql, args=()):
        with closing(get_conn()) as conn:
            return [dict(row) for row in conn.execute(sql, args)]

    def save(sql, args=()):
        with closing(get_conn()) as conn, conn:
            return conn.execute(sql, args).lastrowid

    def choices():
        return {row['name']: row['value'] for row in rows('SELECT * FROM workplace_choices')}

    @app.post('/api/workplace/choice')
    def workplace_choice():
        key = request.form.get('name')
        value = request.form.get('value', '')
        if key=='client_start' and value in ('browser','app'):
            save('INSERT OR REPLACE INTO workplace_choices(name,value) VALUES(?,?)', (key,value))
            return jsonify(ok=True)
        if key in ('web_launch','launch','direct_launch') and value in launch_languages:
            save('INSERT OR REPLACE INTO workplace_choices(name,value) VALUES(?,?)', (key,value))
            return jsonify(ok=True)
        if key not in choices() or value not in ('0', '1', 'light', 'dark', 'English', '简体中文'):
            abort(400)
        save('UPDATE workplace_choices SET value=? WHERE name=?', (value, key))
        return jsonify(ok=True)

    launch_languages = json.loads((Path(app.root_path)/'site_config.json').read_text())['portal_languages']

    @app.get('/join')
    @app.get('/wc/join')
    @app.get('/zh-cn/join')
    @app.get('/test')
    @app.get('/zh-cn/test')
    def join_page():
        prefs = {row['name']: row['value'] for row in rows('SELECT * FROM portal_preferences')}
        testing=request.path.endswith('/test')
        return render_template('test_meeting.html' if testing else 'join_page.html', testing=testing,
                               prefs=prefs, english=prefs.get('language')=='English' and request.path in ('/test','/join'),
                               options=choices(), number=request.args.get('confno') or request.args.get('meetingId',''))

    @app.post('/api/join/feedback')
    def join_feedback():
        rating = request.form.get('rating', type=int)
        if rating not in range(1, 6):
            abort(400)
        save('INSERT INTO join_feedback(product,rating,feedback) VALUES(?,?,?)',
             (request.form.get('product', '')[:80], rating, request.form.get('feedback', '')[:20000]))
        return jsonify(ok=True)

    @app.get('/start/<kind>')
    def meeting_launch(kind):
        if kind not in ('videomeeting', 'webmeeting', 'sharemeeting'):
            abort(404)
        code = rows('SELECT pmi FROM portal_user WHERE id=1')[0]['pmi'].replace(' ', '')
        contact = request.args.get('contact',type=int)
        if contact and rows('SELECT id FROM workplace_contacts WHERE id=?',(contact,)):
            return redirect(url_for('live_session',code=code,host=1,preview=1,contact=contact))
        return redirect(url_for('start_session', code=code, share=1 if request.args.get('share') in ('1','true') or kind=='sharemeeting' else None,
                                video=request.args.get('video','off' if kind=='webmeeting' else 'on'),
                                mode='web' if kind=='webmeeting' else None))

    @app.get('/s/<code>')
    def start_session(code):
        preference='web_launch' if request.args.get('mode')=='web' or request.args.get('share') in ('1','true') else ('launch' if 'video' in request.args else 'direct_launch')
        language=choices().get(preference,'English' if preference=='direct_launch' else '简体中文')
        return render_template('s_launch.html', code=code, language=language, preference=preference, english=language=='English')

    @app.route('/wc/meeting/<code>', methods=['GET', 'POST'])
    def live_session(code):
        if not re.fullmatch(r'[a-zA-Z0-9._-]{1,64}', code):
            return redirect('/zh-cn/join')
        meeting = rows('SELECT * FROM zoom_meetings WHERE id=?', (code,))
        if not meeting and code==rows('SELECT pmi FROM portal_user')[0]['pmi'].replace(' ',''):
            meeting=rows("SELECT * FROM zoom_meetings WHERE personal=1 AND status='upcoming' ORDER BY id DESC LIMIT 1")
        settings=json.loads(meeting[0]['preferences']) if meeting else {}
        topic = meeting[0]['topic'] if meeting else 'Zoom Meeting'
        sessions = rows('SELECT * FROM meeting_sessions WHERE code=?', (code,))
        state = sessions[0] if sessions else {}
        error = ''
        if request.method == 'POST':
            expected = meeting[0]['passcode'] if meeting else ''
            if expected and 'host' not in request.args and request.form.get('passcode') != expected:
                error = '会议密码不正确，请重试。'
            else:
                save('''INSERT INTO meeting_sessions(code,mic,camera,sharing) VALUES(?,?,?,?)
                        ON CONFLICT(code) DO UPDATE SET mic=excluded.mic,camera=excluded.camera,
                        sharing=excluded.sharing,raised=0,recording=0,state='open' ''',
                     (code, int('mic' in request.form), int('camera' in request.form), int('share' in request.args)))
                save('UPDATE meeting_sessions SET contact=?,archive=NULL,meeting_id=? WHERE code=?',
                     (request.args.get('contact',type=int),meeting[0]['id'] if meeting else None,code))
                return redirect(url_for('live_session', code=code))
        people=rows('SELECT name FROM workplace_contacts WHERE id=?',(state.get('contact'),))
        messages = rows('SELECT * FROM session_chat WHERE code=? ORDER BY id', (code,))
        return render_template('join_room.html', code=code, topic=topic, room=state, error=error,
                               preview=bool(error or 'preview' in request.args or state.get('state')!='open'),
                               messages=messages,people=people,settings=settings)

    def summarize(code):
        messages=rows('SELECT message FROM session_chat WHERE code=? ORDER BY id DESC LIMIT 12',(code,))
        statements=list(dict.fromkeys(item['message'].strip() for item in reversed(messages)))
        actions=[text for text in statements if re.search(r'确认|请|安排|跟进|需要|完成|\b(confirm|send|review|prepare|please|follow up|will|todo|schedule)\b',text,re.I)]
        recap='会议讨论要点\n'+'\n'.join('• '+text[:280] for text in statements[-6:]) if statements else '暂无会议讨论内容。'
        tasks='\n'.join(actions[-5:])
        if tasks:
            recap+='\n\n行动项\n'+tasks
        with closing(get_conn()) as conn,conn:
            conn.execute('UPDATE meeting_sessions SET summary=? WHERE code=?',(recap,code))
            conn.execute('UPDATE workplace_recordings SET summary=?,actions=? WHERE id=(SELECT archive FROM meeting_sessions WHERE code=?)',(recap,tasks,code))

    @app.post('/api/join/session/<code>')
    def change_session(code):
        action = request.form.get('action')
        if not rows("SELECT code FROM meeting_sessions WHERE code=? AND state='open'", (code,)):
            abort(409)
        if action in ('mic', 'camera', 'sharing', 'raised', 'recording'):
            save(f'UPDATE meeting_sessions SET {action}=1-{action} WHERE code=?', (code,))
            if action=='recording':
                with closing(get_conn()) as conn,conn:
                    room=conn.execute('SELECT * FROM meeting_sessions WHERE code=?',(code,)).fetchone()
                    if room['recording'] and not room['archive']:
                        record=conn.execute('''INSERT INTO workplace_recordings(title,recorded,host,transcript,summary,actions)
                            SELECT coalesce((SELECT topic FROM zoom_meetings WHERE id=?),'Zoom Meeting'),?,display_name,'','','' FROM portal_user WHERE id=1''',
                            (room['meeting_id'],app.config['BASELINE_DATE'])).lastrowid
                        conn.execute('UPDATE meeting_sessions SET archive=? WHERE code=?',(record,code))
        elif action == 'send':
            message = request.form.get('message', '').strip()[:4000]
            if not message:
                abort(400)
            save('INSERT INTO session_chat(code,author,message) SELECT ?,display_name,? FROM portal_user WHERE id=1',
                 (code, message))
        elif action == 'summary':
            summarize(code)
        elif action in ('leave', 'end'):
            save('UPDATE meeting_sessions SET state=?,sharing=0,recording=0 WHERE code=?', (action, code))
            if action=='end':
                scheduled=rows('SELECT * FROM zoom_meetings WHERE id=(SELECT meeting_id FROM meeting_sessions WHERE code=?)',(code,))
                if scheduled:
                    settings=json.loads(scheduled[0]['preferences'])
                    if settings.get('auto_summary') or settings.get('workflow'):
                        summarize(code)
                    save("UPDATE zoom_meetings SET status='previous' WHERE id=? AND recurring=''",(scheduled[0]['id'],))
        else:
            abort(400)
        current=rows('SELECT * FROM meeting_sessions WHERE code=?', (code,))[0]
        if current['archive'] and action=='send' and current['recording']:
            save('UPDATE workplace_recordings SET transcript=transcript||?||char(10) WHERE id=?',(message,current['archive']))
        return jsonify(current)

    @app.get('/developers/blueprints')
    @app.get('/developers/blog')
    @app.get('/developers/changelog')
    def developer_catalog():
        catalog = library_context()
        if catalog["path"] == "blueprints":
            catalog["description"] = {
                'Agents': 'AI-powered agents that listen, analyze, and take action during Zoom meetings.',
                'Apps': 'Embedded video experiences and Zoom Apps for custom applications.',
                'Enterprise': 'Production-ready integrations for compliance, analytics, and data workflows.',
            }
            catalog['collections'] = sorted(catalog['categories'], key=lambda name: (name != 'Agents', name != 'Enterprise', name))
        if not catalog.get('listing'):
            return developer_article(catalog)
        return render_template('developers_catalog.html', **catalog)

    @app.get('/developers/blog/announcing-agent-skills')
    @app.get('/developers/docs/ai-services')
    @app.get('/developers/docs/rtms')
    @app.get('/developers/docs/mcp')
    @app.get('/developers/docs/meeting-sdk/auth/<method>')
    def developer_library(method=None):
        return developer_article(library_context())

    def developer_article(context):
        if request.args.get('format') == 'markdown':
            prefixes = {'h1':'# ', 'h2':'## ', 'h3':'### ', 'li':'- '}
            content = [prefixes.get(tag, '') + text for tag, text in context['blocks']]
            return Response('\n\n'.join(content), mimetype='text/plain')
        return render_template('developers_library.html', **context)

    def library_context():
        path = request.path.removeprefix('/developers/')
        product = request.args.get('product', request.args.get('filter',''))
        if path == 'changelog' and 'meeting-sdk' in product.lower().replace(' ', '-'):
            path += '?product=Meeting+SDK'
        pages = rows('SELECT * FROM developer_pages WHERE path=?', (path,))
        if not pages:
            abort(404)
        page = pages[0]
        entries = rows('SELECT * FROM developer_entries WHERE path=? ORDER BY position', (path,))
        categories = list(dict.fromkeys(item['category'] for item in entries if item['category']))
        topic = request.args.get('topic','')
        query = request.args.get('q','').strip().lower()
        selected = request.args.get('item',type=int)
        for item in entries:
            item['body'] = json.loads(item['content'])
            item['url'] = request.path + '?item=' + str(item['position'])
            if '?' in path:
                item['url'] += '&product=Meeting+SDK'
            if item['destination']=='/blog/announcing-agent-skills':
                item['url']='/developers/blog/announcing-agent-skills'
        if selected:
            page = next((item for item in entries if item['position']==selected), None)
            if not page:
                abort(404)
        blocks = json.loads(page['content'])
        options = choices()
        theme = request.args.get('theme') or options['theme']
        visible = [item for item in entries if (not topic or topic==item['category']) and query in (item['title']+' '+item['content']).lower()]
        return dict(section='library', options=options,
            theme=theme if theme in ('light','dark') else 'light', entry=page, blocks=blocks,
            listing=bool(entries and not selected), items=visible, categories=categories,
            product=product, topic=topic, path=path, groups={})

    @app.get('/developers/docs/api/meetings/events', strict_slashes=False)
    def meetings_webhooks():
        return developers_portal(entry_id=1, default_product='Webhooks')

    @app.get('/developers')
    @app.get('/developers/docs/api')
    @app.get('/developers/docs/api/rest/webhook-reference')
    @app.get('/developers/docs/meeting-sdk')
    @app.get('/developers/support')
    @app.get('/developers/reference/<int:entry_id>')
    def developers_portal(entry_id=None, default_product='API'):
        section = {'developers':'home','api':'api','meeting-sdk':'sdk','support':'support',
                   'webhook-reference':'missing'}.get(request.path.rsplit('/',1)[-1], 'reference')
        topics = rows('SELECT * FROM developer_topics ORDER BY id')
        articles = {item['id']:item for item in topics}
        groups = defaultdict(list)
        for item in topics:
            item['badges'] = json.loads(item['badges'])
            groups[item['category']].append(item)
        if entry_id and entry_id not in articles:
            abort(404)
        options = choices()
        theme=request.args.get('theme') or options['theme']
        article = {124:8,125:9,126:10,128:11}.get(entry_id)
        active_product = request.args.get('type', default_product)
        if entry_id == 1:
            article = {'API':12,'Master API':13,'Webhooks':14}.get(active_product)
        guide = json.loads((Path(__file__).parent / 'guides' / f'A-{article:02}.json').read_text()) if article else []
        operations = []
        if guide and entry_id == 1:
            sections = rows('SELECT * FROM developer_operations WHERE product=? ORDER BY position', ('api'+str(article),))
            if sections:
                guide = guide[:next(index for index, pair in enumerate(guide) if pair[0]=='h3')]
                for operation in sections:
                    guide.extend([('h3',operation['title']), ('li','Method: '+operation['method']),
                                  ('li','Path: '+operation['endpoint']), ('li','Tags: '+operation['category'])])
                    guide.extend(json.loads(operation['details']))
            for index, (tag, label) in enumerate(guide):
                if tag == 'h3' and index+3 < len(guide) and guide[index+1][1].startswith('Method:'):
                    method, path, category = [value.split(':',1)[-1].strip() for _,value in guide[index+1:index+4]]
                    operations.append(dict(title=label, method=method, path=path, category=category, section=index+1))
            if request.args.get('format')=='openapi':
                schema={'openapi':'3.1.1','info':{'title':guide[0][1],'version':'1.0.0'},'paths':{}}
                if article==14:
                    schema['webhooks']={}
                for operation in operations:
                    tree=schema['webhooks' if article==14 else 'paths']
                    tree.setdefault(operation['path'],{})[operation['method'].lower()]={
                        'summary':operation['title'],'tags':[operation['category']],
                        'responses':{'default':{'description':'Response'}}}
                return Response(json.dumps(schema,indent=2),mimetype='application/json',
                                headers={'Content-Disposition':'attachment; filename="meetings-openapi.json"'})
        if guide:
            if request.args.get('format')=='markdown':
                prefixes={'h1':'# ', 'h2':'## ', 'h3':'### ', 'li':'- '}
                content = guide[:next((index for index, pair in enumerate(guide) if pair[1]=='Resources'),len(guide))]
                return Response('\n\n'.join(prefixes.get(tag,'')+text for tag,text in content),mimetype='text/plain')
        return render_template('developers_'+section+'.html', section=section, articles=articles, groups=groups, guide=guide, operations=operations,
                               entry=articles.get(entry_id), options=options, active_product=active_product,
                               theme=theme if theme in ('light','dark') else ('light' if section in ('home','sdk','missing') or article else 'dark'))

    @app.get('/developers/search')
    def developers_search():
        query = request.args.get('q',request.args.get('term','')).strip()[:128]
        results=rows('''SELECT title,description,url FROM developer_topics
            WHERE instr(lower(title||' '||description||' '||category),lower(?))>0
            ORDER BY (lower(title)=lower(?)) DESC, length(description) DESC LIMIT 20''', (query,query)) if query or 'q' in request.args else rows('SELECT * FROM developer_topics ORDER BY id LIMIT 12')
        if 'q' in request.args:
            return jsonify(results)
        return render_template('developers_search.html',section='search',options=choices(),theme=choices()['theme'] or 'light',
                               topics=results,term=query,groups={})

    @app.get('/developers/docs/meeting-sdk.md', defaults={'section':'sdk'})
    @app.get('/developers/markdown/<section>')
    def developer_markdown(section):
        if section == 'sdk':
            document = Path(__file__).parent / 'guides' / 'meeting-sdk.md'
            return Response(document.read_text(encoding='utf-8'), mimetype='text/plain')
        items = rows('SELECT * FROM developer_topics WHERE badges != ? ORDER BY id', ('[]',))
        body = '# API Reference\n\n' + '\n'.join('## '+item['title']+'\n'+item['description']+'\n' for item in items)
        return Response(body, mimetype='text/plain')

    @app.get('/docs')
    @app.get('/docs/recent')
    @app.get('/docs/space/my-docs')
    @app.get('/docs/spaces')
    @app.get('/docs/starred')
    @app.get('/docs/trash')
    @app.get('/docs/meetings')
    @app.get('/paper')
    @app.get('/sheets')
    def canvas_home():
        product = request.path.split('/')[1]
        view = {'/docs/space/my-docs':'mine','/docs/spaces':'shared','/docs/starred':'starred',
                '/docs/trash':'trash','/docs/meetings':'meetings'}.get(request.path,'recent')
        if view=='meetings':
            files = rows("""SELECT DISTINCT file.* FROM canvas_files file JOIN zoom_meetings meeting
                            ON file.id=json_extract(meeting.preferences,'$.document') WHERE file.trashed=0""")
        else:
            files = rows('SELECT * FROM canvas_files ORDER BY revision DESC,id DESC')
        templates = rows("SELECT * FROM canvas_templates WHERE product=? OR ?='docs' ORDER BY id", (product,product))
        template = 'docs_meeting_files.html' if view=='meetings' else 'docs_collection.html' if view!='recent' else 'docs_workspace.html'
        return render_template(template, product=product, options=choices(),
                               templates=templates, files=files, view=view)

    @app.post('/docs/new')
    def canvas_new():
        product = request.form.get('product','docs')
        if product not in ('docs','paper','sheets','form'):
            abort(400)
        title = request.form.get('title','').strip()[:160] or ('无标题电子表格' if product=='sheets' else '无标题文档')
        body = request.form.get('body','')[:200000]
        if product=='form':
            title, body='新表单',json.dumps(['问题 1'],ensure_ascii=False)
        template = rows('SELECT * FROM canvas_templates WHERE id=? AND product=?', (request.form.get('template'), product))
        if template:
            title, body = template[0]['title'], template[0]['body']
        number = save('INSERT INTO canvas_files(product,title,body) VALUES(?,?,?)', (product,title,body))
        return redirect(url_for('canvas_editor', number=number))

    @app.route('/docs/file/<int:number>', methods=['GET','POST'])
    def canvas_editor(number):
        matches = rows('SELECT * FROM canvas_files WHERE id=?', (number,))
        if not matches:
            abort(404)
        document = matches[0]
        if request.method=='POST':
            action = request.form.get('action')
            if action in ('starred','trashed'):
                save(f'UPDATE canvas_files SET {action}=1-{action} WHERE id=?',(number,))
            else:
                if document['product']=='form':
                    try:
                        questions=json.loads(request.form['body'])
                        if not isinstance(questions,list) or not all(isinstance(value,str) for value in questions) or len(request.form['body'])>200000:
                            abort(400)
                    except ValueError:
                        abort(400)
                save('UPDATE canvas_files SET title=?,body=?,revision=revision+1 WHERE id=?',
                     (request.form['title'][:160],request.form['body'][:200000],number))
            return jsonify(ok=True)
        if document['product']=='form':
            return render_template('docs_form.html',document=document,questions=json.loads(document['body']))
        cells = [line.split('\t') for line in document['body'].split('\n')]
        return render_template('docs_editor.html', document=document, cells=cells)

    @app.route('/scheduler/me/welcome', methods=['GET','POST'])
    @app.get('/scheduler/me/appts')
    def booking_page():
        if request.method=='POST':
            form = request.form
            if form.get('remove'):
                save('DELETE FROM scheduler_pages WHERE id=?',(form['remove'],))
            else:
                duration = form.get('duration',type=int)
                if duration not in (15,30,45,60) or not form.get('title','').strip():
                    abort(400)
                save('INSERT INTO scheduler_pages(title,duration,day,start,guest) VALUES(?,?,?,?,?)',
                     (form['title'][:100],duration,form['day'][:10],form['start'][:5],form.get('guest','')[:120]))
            return redirect('/scheduler/me/appts')
        baseline = app.jinja_env.globals.get('baseline_clock')
        if not baseline:
            context = {}
            app.update_template_context(context)
            baseline = context['baseline_clock']
        today = datetime.fromisoformat(baseline)
        days = [today+timedelta(days=offset) for offset in range(5)]
        return render_template('scheduler_welcome.html', days=days, pages=rows('SELECT * FROM scheduler_pages'))
