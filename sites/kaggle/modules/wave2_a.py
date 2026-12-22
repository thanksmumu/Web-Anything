import csv
import io
import json
import re
import zipfile
from pathlib import Path
from contextlib import closing
from urllib.parse import quote

from flask import abort, g, jsonify, redirect, render_template, request, Response, send_file


def unpack(row):
    if not row:
        abort(404)
    book = dict(row)
    book['cells'] = json.loads(book['cells'])
    return {**json.loads(book.pop('meta')), **book}


def get_book(conn, path):
    return unpack(conn.execute('SELECT * FROM code_books WHERE path=?', (path,)).fetchone())


def has_table(conn, name):
    return conn.execute('SELECT 1 FROM sqlite_master WHERE name=?', (name,)).fetchone()


def install(app, get_conn):
    archive = Path(app.static_folder) / 'wave2_a/titanic.zip'

    @app.context_processor
    def published_datasets():
        if request.path.split('/')[1] != 'sarveshchhetri':
            return {}
        with closing(get_conn()) as conn:
            if not has_table(conn, 'profile_pins'):
                return {}
            bio = conn.execute('SELECT bio FROM profile_bios WHERE handle=?', ('sarveshchhetri',)).fetchone()
            rows = conn.execute('''SELECT item.href,item.title,item.votes+item.voted AS score,
                                          item.details,pin.medal FROM wb_catalog item
                                   LEFT JOIN profile_pins pin ON pin.href=item.href AND pin.handle=?
                                   WHERE item.kind='datasets' AND item.created=0 AND item.href LIKE ?
                                   ORDER BY pin.position IS NULL,pin.position,item.rowid''',
                                ('sarveshchhetri','/datasets/sarveshchhetri/%')).fetchall()
        return dict(public_bio=bio[0] if bio else '',
                    published_work=[dict(row,meta=json.loads(row['details'])) for row in rows])

    @app.before_request
    def competition_visibility():
        if not getattr(g, 'guest', False) or not request.path.startswith(('/competitions/', '/c/')):
            return
        href = '/competitions/' + request.path.split('/', 3)[2]
        with closing(get_conn()) as conn:
            row = conn.execute("SELECT details FROM wb_catalog WHERE href=? AND kind='competitions' AND created=1", (href,)).fetchone()
            if row and json.loads(row['details']).get('meta') != 'Public':
                return redirect('/account/login', 303)

    def resource(conn, key, default=None):
        row = conn.execute('SELECT payload FROM competition_resources WHERE path=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    @app.before_request
    def competition_information():
        templates={'/docs/notebooks':'docs_notebooks.html','/c/about/host':'c_host.html'}
        if request.method not in ('GET','HEAD') or request.path not in templates:
            return
        with closing(get_conn()) as conn:
            page=resource(conn,request.path)
        if page:
            return render_template(templates[request.path],page=page)

    @app.route('/deeplumiere', defaults={'handle':'deeplumiere'}, methods=['GET','POST'])
    @app.route('/vishwaghori', defaults={'handle':'vishwaghori'}, methods=['GET','POST'])
    def competition_member(handle):
        with closing(get_conn()) as conn, conn:
            profile=resource(conn,'/'+handle)
            if not profile:
                abort(404)
            if request.method=='POST':
                if g.guest:
                    return redirect('/account/login',303)
                if not conn.execute('DELETE FROM ca_profile_follows WHERE handle=?',(handle,)).rowcount:
                    conn.execute('INSERT INTO ca_profile_follows VALUES(?)',(handle,))
                return redirect('/'+handle,303)
            followed=not g.guest and bool(conn.execute('SELECT 1 FROM ca_profile_follows WHERE handle=?',(handle,)).fetchone())
            tab=request.args.get('tab','About')
            if tab not in profile['tabs']:
                abort(404)
            items=[]
            if tab=='Code':
                items=conn.execute('SELECT title,path AS href FROM code_books WHERE path LIKE ?',('/code/'+handle+'/%',)).fetchall()
            elif tab=='Discussion':
                items=conn.execute('SELECT title,href FROM wb_topics WHERE author IN (?,?)',(handle,profile['name'])).fetchall()
            elif tab in ('Datasets','Competitions','Models'):
                items=conn.execute('SELECT title,href FROM wb_catalog WHERE created=0 AND kind=? AND instr(details,?)',(tab.lower(),handle)).fetchall()
            return render_template('deeplumiere_member.html',page=profile,followed=followed,tab=tab,items=items)

    @app.route('/proamari',methods=['GET','POST'])
    @app.get('/proamari/<any(competitions,datasets,code,discussion,followers,following):section>')
    def proamari_profile(section='about'):
        with closing(get_conn()) as conn, conn:
            profile=resource(conn,'/proamari')
            if not profile:
                abort(404)
            handle=profile['handle']
            if request.method=='POST':
                if g.guest:
                    return redirect('/account/login',303)
                if not conn.execute('DELETE FROM ca_profile_follows WHERE handle=?',(handle,)).rowcount:
                    conn.execute('INSERT INTO ca_profile_follows VALUES(?)',(handle,))
                return redirect('/proamari',303)
            followed=not g.guest and bool(conn.execute('SELECT 1 FROM ca_profile_follows WHERE handle=?',(handle,)).fetchone())
            entries=[]
            if section=='code':
                entries=conn.execute('SELECT title,path AS href FROM code_books WHERE path LIKE ?',('/code/'+handle+'/%',)).fetchall()
            elif section=='discussion':
                entries=conn.execute('SELECT title,href FROM wb_topics WHERE author IN (?,?)',(handle,profile['name'])).fetchall()
            elif section in ('competitions','datasets'):
                entries=conn.execute('SELECT title,href FROM wb_catalog WHERE created=0 AND kind=? AND instr(details,?)',(section,handle)).fetchall()
            return render_template('proamari_profile.html',page=profile,followed=followed,section=section,entries=entries)

    @app.route('/dennis6886', methods=['GET','POST'])
    @app.get('/dennis6886/<any(competitions,datasets,code,discussion,followers,following):section>')
    def competition_public_profile(section='about'):
        with closing(get_conn()) as conn, conn:
            profile=resource(conn,'public_profile')
            if not profile:
                abort(404)
            handle=profile['handle']
            if request.method=='POST':
                if not conn.execute('DELETE FROM ca_profile_follows WHERE handle=?',(handle,)).rowcount:
                    conn.execute('INSERT INTO ca_profile_follows VALUES(?)',(handle,))
                return redirect('/dennis6886',303)
            following=not g.guest and bool(conn.execute('SELECT 1 FROM ca_profile_follows WHERE handle=?',(handle,)).fetchone())
            items=[]
            if section=='code':
                items=conn.execute('SELECT title,path AS href FROM code_books WHERE path LIKE ?',('/code/'+handle+'/%',)).fetchall()
            elif section=='discussion':
                items=conn.execute('SELECT title,href FROM wb_topics WHERE author IN (?,?)',(handle,profile['name'])).fetchall()
            elif section in ('datasets','competitions'):
                items=conn.execute('SELECT title,href FROM wb_catalog WHERE created=0 AND kind=? AND instr(details,?)',(section,handle)).fetchall()
            return render_template('dennis6886_profile.html',profile=profile,section=section,following=following,items=items)

    @app.context_processor
    def competition_context():
        path = request.path
        if not path.startswith(('/competitions', '/c/titanic','/game-arena','/benchmarks/kaggle/')):
            return {}
        with closing(get_conn()) as conn:
            if path.startswith(('/game-arena','/benchmarks/kaggle/')):
                return dict(game_ranks=resource(conn,'games',{}), gameplay=resource(conn,'play',[]))
            path = path.replace('/c/titanic','/competitions/titanic')
            if path == '/competitions/titanic/notebooks':
                path = '/competitions/titanic/code'
            if path == '/competitions':
                return dict(competition_filters=resource(conn,'filters',{}), segment_order=resource(conn,'segment-order',{}),
                            segment_cards=resource(conn,'segment-cards',{}))
            parent = '/'.join(path.split('/')[:3])
            if parent == '/competitions/titanic':
                parent += '/overview'
            details = dict(supplement=resource(conn,parent,{}), content=resource(conn,path,{}),
                           comment_votes={row[0] for row in conn.execute('SELECT position FROM competition_comment_votes WHERE path=?',(path,))})
            references=resource(conn,'references',{})
            details['reference']=references.get(request.args.get('reference'))

            def local_links(html):
                def destination(match):
                    href=match.group(1)
                    if href in references:
                        return 'href="?reference='+quote(href,safe='')+'"'
                    return match.group(0)
                html=html.replace('href="/c/titanic/data">Data page', 'href="/competitions/titanic/data#file-explorer">Data page')
                html=html.replace('href="/c/titanic/data">competition data', 'href="/competitions/titanic/data#dataset-description">competition data')
                return re.sub(r'href="(/[^"<>]+)"',destination,html)

            if 'sections' in details['supplement']:
                details['supplement']['sections']=[local_links(body) for body in details['supplement']['sections']]
            if isinstance(details['content'],dict) and 'html' in details['content']:
                details['content']['html']=local_links(details['content']['html'])
                for reply in details['content'].get('comments',[]):
                    reply['body']=local_links(reply['body'])
            if '/discussion/' in path:
                details['reply_scores']=resource(conn,'votes',{}).get(path,[])
                choice=conn.execute('SELECT choice FROM competition_reactions WHERE path=?',(path,)).fetchone()
                details['public_reaction']=choice[0] if choice else -1
                details['reaction_choice']=-1 if g.guest else details['public_reaction']
            if path.endswith('/writeups'):
                details['covers']=resource(conn,'projects',[])
            if path=='/competitions/titanic/data':
                with zipfile.ZipFile(archive) as files:
                    details['files']={name:list(csv.reader(io.StringIO(files.read(name).decode('utf-8-sig'))))[:51] for name in files.namelist()}
            if path.endswith(('/code','/models')):
                details['book_paths']={row[0] for row in conn.execute('SELECT path FROM code_books')}
                details['saved_resources']=set() if g.guest else {row[0] for row in conn.execute('SELECT href FROM home_bookmarks')}
                if path=='/competitions/hack-ieee-ml-challenge/code':
                    for entry in details['content']:
                        entry['voted']=bool(conn.execute('SELECT 1 FROM competition_notebook_votes WHERE href=?',(entry['href'],)).fetchone())
                if path=='/competitions/titanic/code':
                    scores=resource(conn,'notebooks',{})
                    voted={row[0] for row in conn.execute('SELECT href FROM competition_notebook_votes')}
                    voted.update(row[0] for row in conn.execute('SELECT path FROM code_books WHERE voted=1'))
                    details['content']=[dict(entry,voted=entry['href'] in voted,votes=scores[entry['href']])
                                        for entry in details['content'] if entry['href'] in scores]
                if path in ('/competitions/titanic/code','/competitions/titanic/models'):
                    for position,entry in enumerate(details['content'],1):
                        if path+'#resource-'+str(position) in details['saved_resources']:
                            details['saved_resources'].add(entry['href'])
                if g.guest and path.endswith('/code'):
                    for entry in details['content']:
                        if isinstance(entry,dict) and entry.get('voted'):
                            entry.update(voted=False,votes=entry.get('votes',0)+1)
            return details

    @app.get('/competitions/5-day-ai-evaluation-intensive-course-with-google/overview/fa-qs')
    def intensive_faq():
        return app.view_functions['wb_detail'](slug='5-day-ai-evaluation-intensive-course-with-google')

    @app.post('/api/competitions/resource/<any(bookmark,vote):action>')
    def competition_resource(action):
        href=request.form.get('href','')
        with closing(get_conn()) as conn, conn:
            entries=resource(conn,'/competitions/titanic/code',[])+resource(conn,'/competitions/titanic/models',[])+resource(conn,'/competitions/hack-ieee-ml-challenge/code',[])
            entry=next((row for row in entries if row['href']==href),None)
            if not entry:
                abort(404)
            if href.startswith('/competitions/hack-ieee-ml-challenge/code#'):
                if action=='bookmark':
                    removed=conn.execute('DELETE FROM home_bookmarks WHERE href=?',(href,)).rowcount
                    if not removed:
                        conn.execute('INSERT INTO home_bookmarks VALUES(?,?,?)',(href,entry['title'],entry['icon'].replace('/static/','../') or 'avatar.svg'))
                    return jsonify(active=not removed)
                removed=conn.execute('DELETE FROM competition_notebook_votes WHERE href=?',(href,)).rowcount
                if not removed:
                    conn.execute('INSERT INTO competition_notebook_votes VALUES(?)',(href,))
                return jsonify(active=not removed,count=entry['votes']+int(not removed))
            if action=='bookmark':
                target=href
                if not conn.execute('SELECT 1 FROM code_books WHERE path=?',(href,)).fetchone():
                    page='/competitions/titanic/'+href.split('/')[1]
                    records=resource(conn,page,[])
                    if page.endswith('/code'):
                        scores=resource(conn,'notebooks',{})
                        records=[row for row in records if row['href'] in scores]
                    target=page+'#resource-'+str(records.index(entry)+1)
                removed=conn.execute('DELETE FROM home_bookmarks WHERE href=?',(target,)).rowcount
                if not removed:
                    conn.execute('INSERT INTO home_bookmarks VALUES(?,?,?)',(target,entry['title'],entry['icon'].replace('/static/','../') or 'avatar.svg'))
                conn.execute('UPDATE code_books SET saved=? WHERE path=?',(not removed,href))
                return jsonify(active=not removed)
            scores=resource(conn,'notebooks',{})
            if href not in scores:
                abort(400)
            if conn.execute('UPDATE code_books SET votes=votes+1-2*voted,voted=1-voted WHERE path=?',(href,)).rowcount:
                active=bool(conn.execute('SELECT voted FROM code_books WHERE path=?',(href,)).fetchone()[0])
            else:
                active=not conn.execute('DELETE FROM competition_notebook_votes WHERE href=?',(href,)).rowcount
                if active:
                    conn.execute('INSERT INTO competition_notebook_votes VALUES(?)',(href,))
            return jsonify(active=active,count=scores[href]+active)

    @app.post('/api/competitions/reaction')
    def competition_reaction():
        path=request.form.get('href','')
        choice=request.form.get('choice',-1,type=int)
        with closing(get_conn()) as conn, conn:
            topic=resource(conn,path,{})
            if '/discussion/' not in path or not 0<=choice<max(1,len(topic.get('reactions',[]))):
                abort(400)
            removed=conn.execute('DELETE FROM competition_reactions WHERE path=? AND choice=?',(path,choice)).rowcount
            if not removed:
                conn.execute('INSERT OR REPLACE INTO competition_reactions VALUES(?,?)',(path,choice))
            conn.execute('UPDATE wb_topics SET reacted=? WHERE href=?',(not removed,path))
            return jsonify(choice=-1 if removed else choice)

    @app.post('/api/wave2-b/create-competition')
    def competition_create():
        title=request.form.get('title','').strip()[:150]
        mode=request.form.get('format')
        if not title or mode not in ('Hackathon','Machine Learning Competition','AI Generated Competition'):
            return jsonify(error='Choose a competition type and enter a title.'),400
        slug=re.sub('[^a-z0-9]+','-',title.lower()).strip('-') or 'competition'
        href='/competitions/'+slug
        details=dict(owner='Jordan Chen',byline='Jordan Chen · '+mode,category='Hackathon' if mode=='Hackathon' else 'Competition',
                     description=request.form.get('body','').strip()[:12000],meta='Public' if request.form.get('visibility')=='Public' else 'Private',
                     time='just now',icon='/static/shared/avatar.svg')
        with closing(get_conn()) as conn,conn:
            if not conn.execute("INSERT OR IGNORE INTO wb_catalog(href,kind,title,section,details,created) VALUES(?,'competitions',?,'Your Work',?,1)",(href,title,json.dumps(details))).rowcount:
                return jsonify(error='That title is already in use.'),409
            if details['meta']=='Public':
                conn.execute('INSERT OR IGNORE INTO home_catalog VALUES(?,?)',(href,title))
        return jsonify(url=href)

    @app.get('/competitions/<slug>/overview/<section>')
    def competition_section(slug,section):
        return app.view_functions['wb_detail'](slug=slug)

    @app.get('/competitions/titanic/download')
    def titanic_files():
        if not request.args:
            return render_template('titanic_download.html')
        filename=request.args.get('file')
        if not filename:
            return send_file(archive,as_attachment=True)
        with zipfile.ZipFile(archive) as files:
            if filename not in files.namelist():
                abort(404)
            return send_file(io.BytesIO(files.read(filename)),mimetype='text/csv',download_name=filename,as_attachment=True)

    @app.get('/game-arena-faq')
    def game_faq():
        with closing(get_conn()) as conn:
            return render_template('game_arena_faq.html', paragraphs=resource(conn,'faq'))

    @app.post('/api/competitions/comment-vote')
    def competition_vote():
        path=request.form.get('href','')
        position=request.form.get('position',-1,type=int)
        with closing(get_conn()) as conn, conn:
            if not 0 <= position < len(resource(conn,path,{}).get('comments',[])):
                abort(400)
            removed=conn.execute('DELETE FROM competition_comment_votes WHERE path=? AND position=?',(path,position)).rowcount
            if not removed:
                conn.execute('INSERT INTO competition_comment_votes VALUES(?,?)',(path,position))
            return jsonify(active=not removed)

    @app.before_request
    def competition_gate():
        if request.method!='POST' or request.path not in ('/api/wave2-b/comment','/api/wave2-b/join','/api/wave2-b/submit'):
            return
        href=request.form.get('href','')
        if not href.startswith('/competitions/'):
            return
        if request.path.endswith('/comment'):
            return jsonify(error='Please verify your phone number to reply to this topic.'),403
        with closing(get_conn()) as conn:
            row=conn.execute('SELECT details FROM wb_catalog WHERE href=?',(href,)).fetchone()
            if row and json.loads(row[0]).get('verify'):
                return jsonify(error='To continue, please verify your identity'),403
        if href=='/competitions/titanic' and request.path.endswith('/submit'):
            upload=request.files.get('file')
            try:
                if upload and upload.filename:
                    data=upload.stream.read(2000001)
                    upload.stream.seek(0)
                    if len(data)>2000000:
                        raise ValueError
                    text=data.decode('utf-8-sig')
                else:
                    text=request.form.get('csv','')
                rows=[row for row in csv.reader(io.StringIO(text),strict=True) if row]
                if len(rows)!=419 or rows[0]!=['PassengerId','Survived']:
                    raise ValueError
                passengers=set()
                for passenger,prediction in rows[1:]:
                    if not passenger.strip().isdigit() or prediction.strip() not in ('0','1'):
                        raise ValueError
                    passengers.add(int(passenger))
                if passengers!=set(range(892,1310)):
                    raise ValueError
            except (UnicodeError,ValueError,csv.Error):
                return jsonify(error='Include the PassengerId,Survived header and exactly 418 predictions (0 or 1), one for each test passenger from 892 to 1309.'),400

    @app.get('/code')
    def notebook_index():
        with closing(get_conn()) as conn:
            groups = conn.execute('SELECT * FROM code_sections ORDER BY rowid').fetchall()
            books = [unpack(row) for row in conn.execute('SELECT * FROM code_books ORDER BY rowid')]
        return render_template('code_index.html', groups=groups, books=books, active_nav='code')

    @app.get('/code/new')
    def create_notebook():
        cells = [dict(kind='code', text='')]
        title = 'Untitled Notebook'
        if request.args.get('model'):
            with closing(get_conn()) as conn:
                models=resource(conn,'/competitions/titanic/models',[])
            model=next((entry for entry in models if entry['href']==request.args['model']),None)
            if not model:
                version_path=request.args['model']
                with closing(get_conn()) as conn:
                    entry=conn.execute('SELECT payload FROM wc_model_details WHERE path=?',(version_path,)).fetchone()
                    parent=conn.execute("SELECT title FROM wb_catalog WHERE kind='models' AND href=?",('/'.join(version_path.split('/')[:4]),)).fetchone()
                if entry:
                    details=json.loads(entry[0])
                    model={'href':version_path,'title':parent[0] if parent else details.get('title',version_path.split('/')[3])}
            if not model:
                abort(404)
            title=model['title']
            cells[0]['text']='import kagglehub\npath = kagglehub.model_download('+json.dumps(model['href'][8:])+')'
        if request.args.get('course'):
            with closing(get_conn()) as conn:
                lesson = conn.execute('SELECT * FROM learn_lessons WHERE course=? AND position=?',
                                      (request.args['course'], request.args.get('lesson',type=int))).fetchone()
            if lesson:
                title = 'Exercise: '+lesson['title']
                cells.insert(0, dict(kind='markdown',text=lesson['practice']))
        return render_template('code_edit.html', active_nav='code', book=dict(
            path='', title=title, cells=cells, version=0))

    @app.get('/code/<owner>/<slug>')
    @app.get('/code/<owner>/<slug>/<tab>')
    def notebook_view(owner, slug, tab='notebook'):
        path = f'/code/{owner}/{slug}'
        with closing(get_conn()) as conn, conn:
            book = get_book(conn, path)
            conn.execute('UPDATE code_books SET viewed=(SELECT MAX(viewed)+1 FROM code_books) WHERE path=?', (path,))
            versions = conn.execute('SELECT * FROM code_versions WHERE path=? ORDER BY version DESC', (path,)).fetchall()
            selected = request.args.get('version', type=int)
            if selected:
                version = next((item for item in versions if item['version'] == selected), None)
                if version:
                    book.update(title=version['title'], cells=json.loads(version['cells']), version=selected)
            comments = conn.execute('SELECT * FROM code_comments WHERE path=? ORDER BY id DESC', (path,)).fetchall()
        if tab == 'download':
            cells = [dict(cell_type=cell['kind'], source=cell['text'], metadata={},
                          **({'outputs': [], 'execution_count': None} if cell['kind']=='code' else {}))
                     for cell in book['cells']]
            return Response(json.dumps(dict(nbformat=4, nbformat_minor=4, cells=cells, metadata={})),
                            mimetype='application/x-ipynb+json',
                            headers={'Content-Disposition': f'attachment; filename="{slug}.ipynb"'})
        if tab == 'edit':
            if owner != 'demo_kaggler':
                book.update(parent=path, path='', title='Copy of '+book['title'], version=0)
            return render_template('code_edit.html', active_nav='code', book=book)
        if tab not in ('notebook','input','output','log','comments'):
            abort(404)
        return render_template('code_detail.html', book=book, active_nav='code', versions=versions,
                               tab=tab, comments=comments, own=owner=='demo_kaggler')

    @app.post('/api/code/<action>')
    def notebook_action(action):
        data = request.get_json()
        path = data.get('path','')
        with closing(get_conn()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            book = get_book(conn,path) if path else {}
            if action == 'save':
                title = data.get('title','').strip()[:150] or 'Untitled Notebook'
                cells = data.get('cells',[])
                if not isinstance(cells,list) or not 1 <= len(cells) <= 200 or any(
                        not isinstance(cell,dict) or cell.get('kind') not in ('markdown','code') or
                        not isinstance(cell.get('text'),str) for cell in cells):
                    abort(400)
                content = json.dumps(cells)
                if len(content)>2000000:
                    abort(413)
                if not path:
                    parent = data.get('parent') or None
                    meta = dict(language='Python', age='just now',avatar='/static/shared/avatar.svg',tags=[])
                    if parent:
                        origin = get_book(conn,parent)
                        meta.update({key:origin[key] for key in ('inputs','sources','competition','logo','tags','cover') if key in origin})
                    number = conn.execute('SELECT count(*)+1 FROM code_books WHERE category="Your Work"').fetchone()[0]
                    path = f'/code/demo_kaggler/notebook-{number}'
                    while conn.execute('SELECT 1 FROM code_books WHERE path=?',(path,)).fetchone():
                        number += 1
                        path = f'/code/demo_kaggler/notebook-{number}'
                    conn.execute('INSERT INTO code_books(path,title,author,category,meta,cells,parent) VALUES(?,?,?,?,?,?,?)',
                                 (path,title,'Jordan Chen','Your Work',json.dumps(meta),content,parent))
                    if has_table(conn,'home_stats'):
                        conn.execute("UPDATE home_stats SET total=(SELECT count(*) FROM code_books WHERE category='Your Work') WHERE title='Notebooks'")
                elif not path.startswith('/code/demo_kaggler/'):
                    abort(403)
                version = book.get('version',0)+1
                conn.execute('UPDATE code_books SET version=?,title=?,cells=? WHERE path=?',(version,title,content,path))
                conn.execute('UPDATE home_bookmarks SET title=? WHERE href=?',(title,path))
                conn.execute('INSERT INTO code_versions VALUES(?,?,?,?,?)',(path,version,title,content,data.get('note','')[:200]))
                if has_table(conn,'home_catalog'):
                    conn.execute('INSERT OR REPLACE INTO home_catalog VALUES(?,?)',(path,title))
                return jsonify(path=path, version=version)
            if not book:
                abort(400)
            if action=='vote':
                conn.execute('UPDATE code_books SET votes=votes+1-2*voted, voted=1-voted WHERE path=?',(path,))
            elif action=='bookmark':
                conn.execute('UPDATE code_books SET saved=1-saved WHERE path=?',(path,))
                if has_table(conn,'home_bookmarks'):
                    if book['saved']:
                        conn.execute('DELETE FROM home_bookmarks WHERE href=?',(path,))
                    else:
                        conn.execute('INSERT OR REPLACE INTO home_bookmarks VALUES(?,?,?)',
                                     (path,book['title'],book.get('avatar','').replace('/static/shared/','').replace('/static/wave2_a/','../wave2_a/') or 'avatar.svg'))
            elif action=='comment':
                body=data.get('body','').strip()
                if not body or len(body)>10000:
                    abort(400)
                conn.execute('INSERT INTO code_comments(path,body) VALUES(?,?)',(path,body))
            elif action=='delete-comment':
                conn.execute('DELETE FROM code_comments WHERE path=? AND id=?',(path,data['id']))
            else:
                abort(404)
            updated=get_book(conn,path)
            return jsonify(votes=updated['votes'],voted=updated['voted'],saved=updated['saved'])

    @app.get('/learn')
    def learn_index():
        with closing(get_conn()) as conn:
            courses=conn.execute('''SELECT c.*,COUNT(*) AS total,SUM(l.done) AS completed
                FROM learn_courses c JOIN learn_lessons l ON c.path=l.course GROUP BY c.rowid ORDER BY c.rowid''').fetchall()
            layouts=dict(conn.execute('SELECT * FROM learn_views'))
            if g.guest:
                courses=[dict(row,started=0,completed=0) for row in courses]
                layouts={'Courses':'grid','Guides':'grid'}
        return render_template('learn_index.html',courses=courses,layouts=layouts,active_nav='learn')

    @app.get('/learn/<slug>')
    @app.get('/learn-guide/<slug>')
    def learn_course(slug):
        with closing(get_conn()) as conn:
            course=conn.execute('SELECT * FROM learn_courses WHERE path=?',(request.path,)).fetchone()
            if not course:
                abort(404)
            lessons=conn.execute('SELECT * FROM learn_lessons WHERE course=? ORDER BY position',(request.path,)).fetchall()
            if g.guest:
                course=dict(course,started=0)
                lessons=[dict(row,done=0) for row in lessons]
            if request.path=='/learn/python':
                if not g.guest and has_table(conn,'course_reading'):
                    progress=conn.execute('SELECT tutorial FROM course_reading WHERE course=?',(request.path,)).fetchone()
                    if progress:
                        course=dict(course,started=1,reading=progress['tutorial'])
                links=conn.execute('SELECT * FROM lesson_material ORDER BY position').fetchall()
                lessons=[dict(row,**{key:link[key] for key in ('summary','tutorial','exercise')}) for row,link in zip(lessons,links)]
            if request.path=='/learn-guide/5-day-agents-vibecoding':
                guide=conn.execute('SELECT body FROM public_guides WHERE path=?',(request.path,)).fetchone()
                if guide:return render_template('learn_article.html',course=course,body=guide[0],active_nav='learn')
        number=request.args.get('lesson',type=int)
        lesson=next((row for row in lessons if row['position']==number),None)
        if lesson and request.path=='/learn/python' and not request.args.get('exercise'):
            return redirect(lesson['tutorial'])
        return render_template('learn_course.html',active_nav='learn',course=course,lessons=lessons,lesson=lesson,
                               upcoming=next((row['position'] for row in lessons if not row['done']),1))

    @app.get('/code/colinmorris/<lesson_slug>')
    def course_tutorial(lesson_slug):
        with closing(get_conn()) as conn:
            row=conn.execute('SELECT l.*,m.summary,m.exercise FROM learn_lessons l JOIN lesson_material m USING(position) WHERE course=? AND tutorial=?',('/learn/python',request.path)).fetchone()
            if not row:abort(404)
            course=conn.execute("SELECT * FROM learn_courses WHERE path='/learn/python'").fetchone()
        return render_template('learn_tutorial.html',course=course,lesson=dict(row,done=0) if g.guest else row,active_nav='code')

    @app.post('/api/learn/<action>')
    def learn_action(action):
        data=request.get_json()
        with closing(get_conn()) as conn,conn:
            if action=='layout' and data.get('layout') in ('grid','list'):
                conn.execute('UPDATE learn_views SET layout=? WHERE section=?',(data['layout'],data['section']))
            elif action in ('start','complete','undo'):
                path=data.get('course')
                if action!='start' and not conn.execute('SELECT 1 FROM learn_lessons WHERE course=? AND position=?', (path,data.get('position'))).fetchone():
                    abort(404)
                if not conn.execute('UPDATE learn_courses SET started=1 WHERE path=?',(path,)).rowcount:
                    abort(404)
                if action!='start':
                    conn.execute('UPDATE learn_lessons SET done=? WHERE course=? AND position=?',
                                 (int(action=='complete'),path,data['position']))
                    if has_table(conn,'home_stats'):
                        conn.execute('''UPDATE home_stats SET total=(SELECT count(*) FROM (SELECT course FROM learn_lessons
                            WHERE course LIKE '/learn/%' GROUP BY course HAVING MIN(done)=1)) WHERE title='Courses' ''')
            else:
                abort(400)
        return jsonify(ok=True)
