import base64
import csv
import hashlib
import io
import json
import re
from contextlib import closing
from pathlib import Path

from flask import abort, g, jsonify, render_template, request, Response, redirect, session
import sqlite3
import zipfile


def unpack(row):
    if not row:
        abort(404)
    return {**json.loads(row['details']), **dict(row)}


def preview(item):
    if item.get('preview'):
        return item['preview']
    if item['href'].endswith('/titanic'):
        return [['PassengerId','Survived','Pclass','Sex','Age','Fare'],[1,0,3,'male',22,7.25],[2,1,1,'female',38,71.2833],[3,1,3,'female',26,7.925],[4,1,1,'female',35,53.1],[5,0,3,'male',35,8.05]]
    if 'name-that-llm-pipeline' in item['href']:
        return [['Step','Files'],['Readers','infer_lora.py'],['Predictions','oof_*.npz'],['Configuration','labels']]
    return [['Field','Value']]+[[key.title(),item[key]] for key in ('title','owner','section','meta','description','usability','framework') if item.get(key)]


def install(app, get_conn):
    @app.get('/learn-guide')
    def wb_guide_index():
        return redirect('/learn-guides')

    rolling_path = '/c/titanic/discussion/6240'
    @app.before_request
    def wb_settings_entry():
        if (request.path=='/settings' and request.method=='GET' and not g.guest
                and request.args.get('tab','account')=='account'):
            return render_template('settings_account.html',title='Settings')

    @app.post(rolling_path + '/comments/<int:ident>/vote')
    def wb_rolling_vote(ident):
        if g.guest:
            abort(401)
        with closing(get_conn()) as conn,conn:
            if not conn.execute('UPDATE wb_rolling_comments SET voted=1-voted WHERE id=?',(ident,)).rowcount:
                abort(404)
        order = request.args.get('sort')
        if order not in ('newest','oldest','votes'):
            order = 'hotness'
        return redirect(f'{rolling_path}?sort={order}#comment-{ident}',303)

    reactions = [('yay','yay.svg',4), ('love','love.svg',26),
                 ('kaggle','kaggle-k-gradient.png',15), ('surprise','surprise.svg',2)]

    @app.context_processor
    def rolling_context():
        if request.path != rolling_path:
            return {}
        with closing(get_conn()) as conn:
            selected = {row[0] for row in conn.execute(
                "SELECT target FROM wb_read_actions WHERE scope=? AND action='react'", (rolling_path,))}
            sort = request.args.get('sort','hotness')
            ordering = {'newest':'id DESC','oldest':'id','votes':'votes+voted DESC,position'}.get(sort,'position')
            replies = conn.execute('SELECT * FROM wb_rolling_comments ORDER BY '+ordering).fetchall()
        return dict(rolling_comments=replies, rolling_order=sort, rolling_reactions=reactions, rolling_totals=selected,
                    rolling_selected=set() if g.guest else selected)

    @app.post(rolling_path + '/reaction')
    def rolling_reaction():
        if g.guest:
            abort(401)
        choice = request.form.get('choice', type=int)
        if choice not in range(len(reactions)):
            abort(400)
        with closing(get_conn()) as conn, conn:
            removed = conn.execute("DELETE FROM wb_read_actions WHERE scope=? AND action='react' AND target=?",
                                   (rolling_path,choice)).rowcount
            if not removed:
                conn.execute("INSERT INTO wb_read_actions VALUES(?,'react',?)", (rolling_path,choice))
        return redirect(rolling_path+'#reactions',303)

    @app.get('/colinmorris')
    def wb_python_instructor():
        with closing(get_conn()) as conn:
            books=conn.execute("SELECT 'Colin Morris' AS author,l.title,m.tutorial AS path FROM lesson_material m JOIN learn_lessons l USING(position) WHERE l.course='/learn/python' ORDER BY m.position").fetchall()
        return render_template('code_info.html',author_books=books,active_nav='code')

    @app.route('/keyajeni',methods=['GET','POST'])
    def wb_keya_profile():
        with closing(get_conn()) as conn,conn:
            if request.method=='POST':
                if g.guest:return redirect('/account/login',303)
                if not conn.execute("DELETE FROM wb_read_actions WHERE scope='/keyajeni' AND action='follow' AND target=0").rowcount:
                    conn.execute("INSERT INTO wb_read_actions VALUES('/keyajeni','follow',0)")
                return redirect('/keyajeni',303)
            following=not g.guest and bool(conn.execute("SELECT 1 FROM wb_read_actions WHERE scope='/keyajeni' AND action='follow'").fetchone())
            member=json.loads(conn.execute("SELECT body FROM wb_reading_material WHERE name='keyajeni'").fetchone()[0])
        return render_template('sarveshchhetri_public_page.html',profile=member,title=member['name'],tabs={'About':0},section='about',following=following)

    @app.get('/c/titanic/discussion')
    def wb_legacy_discussion():
        return app.view_functions['wb_detail'](slug='titanic',tab='discussion')

    @app.before_request
    def wb_private_draft_alias():
        if request.method in ('GET','HEAD') and re.fullmatch(r'/code/[\w.-]+/notebook[0-9a-f]{10}/edit',request.path):
            if g.guest:
                return redirect('/account/login',303)
            with closing(get_conn()) as conn:
                row=conn.execute('SELECT 1 FROM code_books WHERE path=?',(request.path[:-5],)).fetchone()
            if not row:
                return redirect('/code/new',303)

    @app.get('/learn-guide/5-day-agents-vibecoding/resource/<int:unit>/<int:part>')
    def wb_guide_resource(unit,part):
        with closing(get_conn()) as conn:
            sections=json.loads(conn.execute("SELECT body FROM wb_reading_material WHERE name='guide'").fetchone()[0])
        if unit>=len(sections) or part>=len(sections[unit]['parts']):abort(404)
        label,host=sections[unit]['parts'][part]
        if not host:abort(404)
        heading=next((row['parts'][0][0] for row in reversed(sections[:unit+1]) if row['tag']=='IMG'),'')
        return render_template('learn_resource.html',title=label,host=host,heading=heading,
            passage=''.join(pair[0] for pair in sections[unit]['parts']),unit=unit)

    @app.before_request
    def wb_learning_articles():
        if request.path not in ('/learn-guides','/learn-course-certificates') or request.method not in ('GET','HEAD'):
            return
        with closing(get_conn()) as conn:
            article=conn.execute('SELECT * FROM public_guides WHERE path=?',(request.path,)).fetchone()
        if article:
            return render_template('learn_article.html',course=article,body=article['body'])

    @app.context_processor
    def wb_lessons():
        kind={'/learn-guide/5-day-agents-vibecoding':'guide','/learn/pandas':'pandas','/code/colinmorris/hello-python':'python'}.get(request.path)
        if not kind and not request.path.startswith('/code/colinmorris/') and request.path!='/kishor1123':return {}
        with closing(get_conn()) as conn:
            if request.path=='/kishor1123':
                pins=conn.execute('SELECT * FROM wb_pinned_work ORDER BY rowid').fetchall()
                books=conn.execute("SELECT path,title FROM code_books WHERE path LIKE '/code/kishor1123/%'").fetchall()
                return dict(pins=pins,profile_books=books)
            material=conn.execute('SELECT body FROM wb_reading_material WHERE name=?',(kind,)).fetchone()
            steps=conn.execute("SELECT l.title,m.tutorial FROM learn_lessons l JOIN lesson_material m USING(position) WHERE course='/learn/python' ORDER BY l.position").fetchall() if request.path.startswith('/code/') else []
            guide=conn.execute('SELECT title FROM public_guides WHERE path=?',(request.path,)).fetchone() if kind=='guide' else None
            return dict(material=json.loads(material[0]) if material else [],steps=steps,guide_title=guide[0] if guide else None)

    @app.get('/katsudonchan')
    @app.get('/hanwenzh')
    def wb_public_author():
        with closing(get_conn()) as conn:
            books=conn.execute('SELECT path,title FROM code_books WHERE path LIKE ?',('/code'+request.path+'/%',)).fetchall()
            topics=conn.execute('SELECT forum,id,title FROM wc_topics WHERE author=?',('Hanwen Zhang' if request.path=='/hanwenzh' else 'udon',)).fetchall()
        return render_template('katsudonchan_profile.html',books=books,topics=topics,staff=request.path=='/hanwenzh')

    @app.post('/api/wave2-b/reading')
    def wb_read_action():
        if g.guest:abort(401)
        scope=request.form.get('scope','')
        action=request.form.get('action','')
        target=request.form.get('target',0,type=int)
        if not re.fullmatch(r'/(?:code/[\w.-]+/[\w.-]+/comments|discussions/[\w-]+/\d+|katsudonchan|hanwenzh|kishor1123)',scope):abort(400)
        with closing(get_conn()) as conn,conn:
            if action=='reply':
                text=request.form.get('body','').strip()[:10000]
                if not text:abort(400)
                conn.execute('INSERT INTO wb_thread_messages(scope,parent,body) VALUES(?,?,?)',(scope,target,text))
            elif action in ('follow','vote','react'):
                if not conn.execute('DELETE FROM wb_read_actions WHERE scope=? AND action=? AND target=?',(scope,action,target)).rowcount:
                    conn.execute('INSERT INTO wb_read_actions VALUES(?,?,?)',(scope,action,target))
            else:abort(400)
        return redirect(scope+'#comment-'+str(target),303)

    @app.context_processor
    def reading_context():
        if not request.path.startswith(('/discussions','/code/','/katsudonchan','/hanwenzh','/kishor1123')):return {}
        with closing(get_conn()) as conn:
            actions=set() if g.guest else set(map(tuple,conn.execute('SELECT action,target FROM wb_read_actions WHERE scope=?',(request.path,))))
            threads=conn.execute('SELECT * FROM wb_thread_messages WHERE scope=? ORDER BY id',(request.path,)).fetchall()
            replies=conn.execute('SELECT * FROM wb_public_replies ORDER BY id').fetchall() if request.path=='/discussions/product-announcements/697874' else []
            own_replies=set() if g.guest else {row[0] for row in conn.execute("SELECT DISTINCT topic FROM wc_replies WHERE author='Jordan Chen'")}
            sources=[row[0] for row in conn.execute("SELECT title FROM wb_catalog WHERE kind='datasets' AND created=0 ORDER BY rowid LIMIT 30")] if request.path=='/code/new' or request.path.endswith('/edit') else []
        return dict(read_actions=actions,thread_messages=threads,public_replies=replies,own_replies=own_replies,reader_guest=g.guest,editor_sources=sources)

    @app.post('/api/wave2-b/sign-out')
    def wb_sign_out():
        with closing(get_conn()) as conn,conn:
            conn.execute("UPDATE wb_notebook_access SET signed_in=0 WHERE handle='demo_kaggler'")
        session.clear()
        return jsonify(url='/code')

    @app.before_request
    def wb_code_access():
        if not (request.path=='/code' or request.path.startswith(('/code/','/api/code/','/api/wave2-b/voters'))):
            return
        with closing(get_conn()) as conn:
            g.notebook_guest=g.guest or not conn.execute("SELECT signed_in FROM wb_notebook_access WHERE handle='demo_kaggler'").fetchone()[0]
        if not g.notebook_guest:return
        if request.method=='POST':return jsonify(error='Sign in required'),401
        if request.path.startswith(('/code/demo_kaggler/','/code/authors/demo_kaggler','/code/new')) or request.path.endswith('/edit'):
            return redirect('/code')

    def public(name):
        with closing(get_conn()) as conn:
            row=conn.execute('SELECT content FROM wb_public_data WHERE name=?',(name,)).fetchone()
            return json.loads(row[0]) if row else []

    @app.context_processor
    def public_context():
        if request.path.startswith('/benchmarks'):
            with closing(get_conn()) as conn:
                rows=conn.execute('SELECT * FROM wb_tasks WHERE ? OR href NOT LIKE ? ORDER BY votes+voted DESC,rowid',(not g.guest,'/benchmarks/tasks/demo_kaggler/%')).fetchall()
                models=sorted({name for row in rows for name in re.findall(r'(?:GPT-|Gemini |Claude Opus |DeepSeek-|Grok )[\w.-]+', row['description'])})
                return dict(task_rows=rows,task_models=models)
        if getattr(g,'notebook_guest',False):
            return dict(public_data=public,saved_links=[],notebook_guest=True,current_user=None)
        return dict(public_data=public)

    @app.get('/api/wave2-b/voters')
    def wb_voters():
        path=request.args.get('path','')
        with closing(get_conn()) as conn:
            book=conn.execute('SELECT voted FROM code_books WHERE path=?',(path,)).fetchone()
        names=public('voters') if path=='/code/benhamner/python-data-visualizations' else []
        return jsonify((['Jordan Chen'] if not g.notebook_guest and book and book['voted'] else [])+names)

    def download_page(parent,filename):
        return render_template('code_download.html',title=filename,filename=filename,
                               parent=parent,active_nav=parent.split('/')[1])

    @app.get('/code/rizz01107/name-that-llm-stylometry-tf-idf-ensemble')
    def wb_unavailable_notebook():
        return render_template('code_info.html',active_nav='code',unavailable=True,title='Notebook unavailable')

    @app.get('/code/<owner>/<slug>/download')
    def wb_notebook_download(owner,slug):
        path=f'/code/{owner}/{slug}'
        with closing(get_conn()) as conn:
            version=request.args.get('version',type=int)
            if version:
                row=conn.execute('SELECT cells FROM code_versions WHERE path=? AND version=?',(path,version)).fetchone()
            else:
                row=conn.execute('SELECT cells FROM code_books WHERE path=?',(path,)).fetchone()
        if not row:abort(404)
        if 'text/html' in request.headers.get('Accept',''):
            parent = f'{path}?version={version}' if version else path
            return download_page(parent,slug+'.ipynb')
        cells=[]
        execution=0
        for item in json.loads(row['cells']):
            cell=dict(cell_type=item['kind'],source=item['text'],metadata={})
            if item['kind']=='code':
                execution+=1
                output=item.get('output','')
                cell.update(execution_count=execution if output else None,outputs=[dict(output_type='stream',name='stdout',text=output)] if output else [])
                if re.fullmatch(r'iris-(?:[3-9]|1[0-5])\.png',item.get('plot','')):
                    plot=Path(app.static_folder,'wave2_b','iris',item['plot']).read_bytes()
                    cell['execution_count']=execution
                    cell['outputs'].append(dict(output_type='display_data',metadata={},
                                                data={'image/png':base64.b64encode(plot).decode('ascii')}))
            cells.append(cell)
        document=dict(cells=cells,metadata=dict(language_info=dict(name='python')),nbformat=4,nbformat_minor=4)
        return Response(json.dumps(document),mimetype='application/x-ipynb+json',headers={'Content-Disposition':f'attachment; filename="{slug}.ipynb"'})

    @app.get('/code/docs')
    def wb_code_docs():
        return render_template('code_info.html',active_nav='code')

    @app.get('/code/authors/<owner>')
    def wb_code_author(owner):
        with closing(get_conn()) as conn:
            books=conn.execute('SELECT * FROM code_books WHERE path LIKE ?',('/code/'+owner+'/%',)).fetchall()
        if not books:abort(404)
        return render_template('code_info.html',author_books=books,active_nav='code')

    @app.get('/code/benhamner/python-data-visualizations/files/<filename>')
    def wb_iris(filename):
        if filename not in ('Iris.csv','database.sqlite','output.zip'):abort(404)
        if 'text/html' in request.headers.get('Accept',''):
            return download_page(request.path.split('/files/')[0],filename)
        rows=public('iris')
        columns=['Id','SepalLengthCm','SepalWidthCm','PetalLengthCm','PetalWidthCm','Species']
        if filename=='Iris.csv':
            stream=io.StringIO()
            csv.writer(stream).writerows([columns]+rows)
            payload=stream.getvalue()
        elif filename=='database.sqlite':
            with closing(sqlite3.connect(':memory:')) as conn:
                conn.execute('CREATE TABLE Iris(Id INTEGER PRIMARY KEY,SepalLengthCm REAL,SepalWidthCm REAL,PetalLengthCm REAL,PetalWidthCm REAL,Species TEXT)')
                conn.executemany('INSERT INTO Iris VALUES(?,?,?,?,?,?)',rows)
                payload=conn.serialize()
        elif filename=='output.zip':
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,'w'):pass
            payload=stream.getvalue()
        else:abort(404)
        return Response(payload,mimetype='application/octet-stream',headers={'Content-Disposition':f'attachment; filename="{filename}"'})

    @app.post('/benchmarks/tasks/create')
    def wb_task_create():
        title=request.form.get('title','').strip()[:150]
        if not title:abort(400)
        with closing(get_conn()) as conn,conn:
            href='/benchmarks/tasks/demo_kaggler/task-'+str(conn.execute('SELECT count(*)+1 FROM wb_tasks').fetchone()[0])
            conn.execute('INSERT INTO wb_tasks VALUES(?,?,?,?,0,0)',(href,title,request.form.get('description','')[:5000],'Jordan Chen · Just now'))
        return redirect(href)

    @app.route('/benchmarks/tasks/<owner>/<slug>',methods=['GET','POST'])
    def wb_task_detail(owner,slug):
        with closing(get_conn()) as conn,conn:
            if request.method=='POST':
                conn.execute('UPDATE wb_tasks SET voted=1-voted WHERE href=?',(request.path,))
                return redirect('/benchmarks/tasks' if request.args.get('from')=='tasks' else request.path)
            task=conn.execute('SELECT * FROM wb_tasks WHERE href=?',(request.path,)).fetchone()
            if not task:abort(404)
        return render_template('benchmarks_task.html',task=task,title=task['title'],active_nav='benchmarks')

    @app.get('/competitions')
    @app.get('/datasets')
    @app.get('/models')
    @app.get('/arenas')
    @app.get('/datasets/new')
    @app.get('/models/new')
    def wb_listing():
        kind = request.path.split('/')[1]
        with closing(get_conn()) as conn:
            hero = conn.execute('SELECT image FROM wb_art WHERE kind=?',(kind,)).fetchone()[0]
            rows = [unpack(row) for row in conn.execute('SELECT * FROM wb_catalog WHERE kind=? ORDER BY created DESC,rowid',(kind,))]
        if g.guest:
            rows = [row for row in rows if not row.get('created')]
        groups = {}
        for row in rows:
            if row['section'] not in ('Results','Community','Discussion'):
                groups.setdefault(row['section'],[]).append(row)
        if kind == 'competitions' and 'Getting Started' in groups:
            groups = {'Getting Started': groups['Getting Started'], **groups}
        featured = sorted((row for row in rows if row.get('featured')),key=lambda row:row['featured'])
        template='models_catalog.html' if kind=='models' else 'competitions_catalog.html'
        return render_template(template,kind=kind,groups=groups,rows=rows,hero=hero,featured=featured,active_nav=kind)

    @app.get('/competitions/<slug>/writeups/<article>')
    @app.get('/arenas/<slug>/<any(rules,leaderboard):article>')
    def wb_missing(slug, article):
        with closing(get_conn()) as conn:
            goose = conn.execute("SELECT image FROM wb_art WHERE kind='missing'").fetchone()[0]
        return render_template('competitions_missing.html',goose=goose)

    @app.get('/c/<slug>')
    @app.get('/c/<slug>/<tab>')
    @app.get('/competitions/<slug>')
    @app.get('/competitions/<slug>/<tab>')
    @app.get('/competitions/<slug>/discussion/<int:topic>')
    @app.get('/<any(datasets,models):kind>/<owner>/<slug>')
    @app.get('/<any(datasets,models):kind>/<owner>/<slug>/<tab>')
    @app.get('/arenas/<slug>')
    def wb_detail(slug, tab='overview', topic=None, kind='competitions', owner=None):
        if slug == 'titanic' and tab == 'notebooks':
            tab = 'code'
        if request.path.startswith('/arenas/'):
            kind='arenas'
        href = '/'+kind+'/'+(owner+'/' if owner else '')+slug
        with closing(get_conn()) as conn:
            item = unpack(conn.execute('SELECT * FROM wb_catalog WHERE href=?',(href,)).fetchone())
            current = None
            if topic is not None:
                tab='discussion'
                current=conn.execute('SELECT * FROM wb_topics WHERE href=?',(request.path,)).fetchone()
                if not current:
                    abort(404)
                current=dict(current)
                current['activity']=conn.execute('SELECT * FROM topic_activity WHERE href=?',(request.path,)).fetchone()
                current['related']=conn.execute('SELECT title,href FROM wb_topics WHERE parent=? AND href<>? ORDER BY length(body)>0 DESC,rowid DESC LIMIT 4',(href,request.path)).fetchall()
            parent=current['href'] if current else href
            if kind=='datasets' and tab=='suggestions':
                parent += '/suggestions'
            topics=conn.execute('''SELECT t.*,l.pinned,l.comments,
                EXISTS(SELECT 1 FROM home_bookmarks b WHERE b.href=t.href) AS saved
                FROM wb_topics t LEFT JOIN discussion_listing l USING(href)
                WHERE t.parent=? ORDER BY l.pinned DESC, l.position, t.rowid DESC''',(href,)).fetchall()
            item['watching']=not g.guest and bool(conn.execute('SELECT 1 FROM discussion_watch WHERE href=?',(href,)).fetchone())
            comments=conn.execute('SELECT * FROM wb_comments WHERE parent=? ORDER BY id',(parent,)).fetchall()
            item['thread_counts'] = dict(conn.execute('SELECT parent,count(*) FROM wb_comments WHERE parent IN (?,?) GROUP BY parent',(href,href+'/suggestions')))
            submissions=conn.execute('SELECT * FROM wb_submissions WHERE parent=? ORDER BY score DESC,id DESC',(href,)).fetchall()
            saved=bool(conn.execute('SELECT 1 FROM home_bookmarks WHERE href=?',(href,)).fetchone())
            related=conn.execute("SELECT path AS href,title FROM code_books WHERE instr(meta,?) OR lower(title) LIKE ? OR path LIKE ? LIMIT 12",(href,'%'+item['title'].split()[0].lower()+'%','%'+slug.split('-')[0]+'%')).fetchall()
        if tab=='download' and kind=='models':
            with closing(get_conn()) as conn:
                upload=conn.execute('SELECT * FROM wb_model_files WHERE href=?',(href,)).fetchone()
            if 'text/html' in request.headers.get('Accept',''):
                return download_page(href,upload['filename'] if upload else slug+'.zip')
            if upload:
                return Response(upload['payload'],mimetype='application/octet-stream',headers={'Content-Disposition':'attachment; filename="'+upload['filename']+'"'})
            variation=request.args.get('variation','int3-t4-p0' if slug=='kimi-k3-int3-t4' else 'default')
            if not re.fullmatch('[a-zA-Z0-9_-]{1,80}',variation):abort(400)
            if slug=='kimi-k3-int3-t4' and not re.fullmatch('int3-t4-p[0-7]',variation):abort(404)
            manifest=dict(model=href[8:],framework=item['framework'],variation=variation,description=item['description'])
            if slug=='kimi-k3-int3-t4':
                manifest['files']=[dict(filename='LICENSE',sha256=hashlib.sha256(public('license').encode()).hexdigest())]
            if request.args.get('file')=='manifest.json':
                return Response(json.dumps(manifest,indent=2),mimetype='application/json',headers={'Content-Disposition':'attachment; filename="manifest.json"'})
            data=io.BytesIO()
            with zipfile.ZipFile(data,'w') as archive:
                archive.writestr('manifest.json',json.dumps(manifest,indent=2))
                if slug=='kimi-k3-int3-t4':archive.writestr('LICENSE',public('license'))
            return Response(data.getvalue(),mimetype='application/zip',headers={'Content-Disposition':f'attachment; filename="{variation}.zip"'})
        if tab=='download' and kind=='datasets':
            selection=request.args.get('format','')
            if 'text/html' in request.headers.get('Accept',''):
                return redirect(href+'?download=1')
            if selection=='croissant':
                metadata={'@context':{'@vocab':'https://schema.org/','cr':'http://mlcommons.org/croissant/'},'@type':'Dataset','name':item['title'],'description':item.get('description',''),'creator':{'@type':'Person','name':item.get('owner','')},'license':item.get('license',''),'distribution':[{'@type':'cr:FileObject','@id':'archive','name':slug+'.zip','contentUrl':href+'/download?format=zip','encodingFormat':'application/zip'}]}
                return Response(json.dumps(metadata,indent=2),mimetype='application/ld+json',headers={'Content-Disposition':'attachment; filename="croissant.json"'})
            if item.get('readme'):
                lines=[]
                for tag,text in item['readme']:
                    if tag=='table':
                        rows=text.splitlines()
                        rows.insert(1,'\t'.join(['---']*len(rows[0].split('\t'))))
                        text='\n'.join('| '+row.replace('\t',' | ')+' |' for row in rows)
                    lines.append({'h1':'# ','h2':'## '}.get(tag,'')+text)
                payload='\n\n'.join(lines);filename='README.md';mime='text/markdown'
            else:
                contents=io.StringIO();csv.writer(contents).writerows(preview(item))
                payload=contents.getvalue();filename=item.get('filename') or 'preview.csv';mime='text/csv'
                if not re.fullmatch(r'[\w .-]+\.csv',filename,re.I):filename='preview.csv'
            if selection=='zip':
                buffer=io.BytesIO()
                with zipfile.ZipFile(buffer,'w') as files:
                    files.writestr(zipfile.ZipInfo(filename),payload)
                payload=buffer.getvalue();filename=slug+'.zip';mime='application/zip'
            return Response(payload,mimetype=mime,headers={'Content-Disposition':f'attachment; filename="{filename}"'})
        if tab=='download':
            if 'text/html' in request.headers.get('Accept',''):
                return redirect(href+'/data#explorer')
            stream=io.StringIO()
            csv.writer(stream).writerows(preview(item))
            return Response(stream.getvalue(),mimetype='text/csv',headers={'Content-Disposition':'attachment; filename="preview.csv"'})
        tabs=['Overview','Data','Code','Models','Discussion','Leaderboard','Rules']
        if kind=='datasets':tabs=['Data Card','Code','Discussion','Suggestions']
        if kind=='models':tabs=['Model Card','Code','Discussion','Competitions']
        if kind=='arenas':tabs=['Arena','Leaderboard']
        if slug=='petfinder-ai-fur-good':tabs=['Overview','Writeups','Data','Code','Discussion','Rules']
        if slug=='fortify-dojo-army-strategy-challenge':tabs=['Overview','Writeups','Code','Discussion','Rules']
        if tab in ('data-card','model-card','arena'):tab='overview'
        template='models_detail.html' if kind=='models' else 'competitions_detail.html'
        return render_template(template,item=item,kind=kind,tab=tab,tabs=tabs,topic=current,topics=topics,comments=comments,submissions=submissions,saved=saved,related=related,preview=preview(item),active_nav=kind)

    @app.post('/api/wave2-b/<action>')
    def wb_action(action):
        form=request.form
        href=form.get('href','')
        text=form.get('body','').strip()[:12000]
        title=form.get('title','').strip()[:150]
        with closing(get_conn()) as conn, conn:
            if action=='create':
                kind=form.get('kind')
                slug=re.sub('[^a-z0-9]+','-',title.lower()).strip('-') or 'project'
                if kind not in ('datasets','models','competitions') or not title:
                    return jsonify(error='Enter a title.'),400
                href='/'+kind+'/'+('' if kind=='competitions' else 'demo_kaggler/')+slug
                details=dict(owner='Jordan Chen',description=text,meta=form.get('visibility','Private'),usability='0.0',time='just now',framework=form.get('framework','PyTorch'),icon='/static/shared/avatar.svg')
                upload=request.files.get('file')
                if kind=='models':
                    details.update(mode=form.get('mode','File'),source=form.get('source','')[:4000])
                    if upload and upload.filename:
                        payload=upload.read(1048577)
                        if len(payload)>1048576:return jsonify(error='File exceeds 1 MB.'),400
                        details['filename']=re.sub('[^A-Za-z0-9_.-]','_',upload.filename)[:100]
                elif upload and upload.filename:
                    try:
                        details['preview']=[row[:30] for row in list(csv.reader(io.StringIO(upload.stream.read(100000).decode('utf-8-sig'))))[:50] if row]
                        details['filename']=upload.filename[:100]
                    except (UnicodeError,csv.Error):return jsonify(error='Choose a valid CSV file.'),400
                if not conn.execute("INSERT OR IGNORE INTO wb_catalog(href,kind,title,section,details,created) VALUES(?,?,?,'Your Work',?,1)",(href,kind,title,json.dumps(details))).rowcount:
                    return jsonify(error='That title is already in use.'),409
                if kind=='models' and details.get('filename'):
                    conn.execute('INSERT OR REPLACE INTO wb_model_files VALUES(?,?,?)',(href,details['filename'],payload))
                conn.execute('INSERT OR IGNORE INTO home_catalog VALUES(?,?)',(href,title))
                if kind=='datasets':conn.execute("UPDATE home_stats SET total=total+1 WHERE title='Datasets'")
                return jsonify(url=href)
            table='wb_topics' if '/discussion/' in href else 'wb_catalog'
            row=conn.execute(f'SELECT * FROM {table} WHERE href=?',(href,)).fetchone()
            if not row:abort(404)
            if action=='watch' and table=='wb_catalog':
                if conn.execute('DELETE FROM discussion_watch WHERE href=?',(href,)).rowcount:
                    return jsonify(active=False)
                conn.execute('INSERT INTO discussion_watch VALUES(?)',(href,))
                return jsonify(active=True)
            if action=='upvote':
                conn.execute(f'UPDATE {table} SET voted=1-voted WHERE href=?',(href,))
                return jsonify(active=not row['voted'],count=row['votes']+1-row['voted'])
            if action=='react' and table=='wb_topics':
                conn.execute('UPDATE wb_topics SET reacted=1-reacted WHERE href=?',(href,))
                return jsonify(active=not row['reacted'])
            if action=='bookmark':
                if conn.execute('DELETE FROM home_bookmarks WHERE href=?',(href,)).rowcount:return jsonify(active=False)
                icon=json.loads(row['details']).get('icon') if table=='wb_catalog' else row['icon']
                conn.execute('INSERT INTO home_bookmarks VALUES(?,?,?)',(href,row['title'],('../'+icon[8:]) if icon else 'new-site-logo-light.svg'))
                return jsonify(active=True)
            if action=='join' and table=='wb_catalog' and row['kind']=='competitions':
                if not row['joined']:
                    conn.execute('UPDATE wb_catalog SET joined=1 WHERE href=?',(href,))
                    conn.execute('INSERT OR IGNORE INTO competition_entries VALUES(?)',(href,))
                    conn.execute("UPDATE home_stats SET total=total+1 WHERE title='Competitions'")
                return jsonify(url=href)
            if action=='submit' and table=='wb_catalog' and row['joined']:
                upload=request.files.get('file')
                try:
                    raw=upload.stream.read(2000000).decode('utf-8-sig') if upload and upload.filename else form.get('csv','')
                    lines=[line for line in csv.reader(io.StringIO(raw)) if line]
                    if len(lines)<2 or len(lines[0])<2 or any(len(line)!=len(lines[0]) for line in lines):raise ValueError
                    if href == '/competitions/titanic':
                        if (len(lines) != 419 or lines[0] != ['PassengerId','Survived']
                                or {line[0].strip() for line in lines[1:]} != {str(pid) for pid in range(892,1310)}
                                or any(line[1].strip() not in ('0','1') for line in lines[1:])):
                            return jsonify(error='Expected 418 rows with unique PassengerId values 892–1309 and binary Survived predictions.'),400
                except (UnicodeError,ValueError,csv.Error):return jsonify(error='Include a CSV header and at least one prediction.'),400
                score=round(int(hashlib.sha256(raw.encode()).hexdigest()[:6],16)/0xffffff,5)
                conn.execute('INSERT INTO wb_submissions(parent,filename,description,score,entries) VALUES(?,?,?,?,?)',(href,upload.filename if upload and upload.filename else 'submission.csv',text,score,len(lines)-1))
                return jsonify(url=href+'/leaderboard')
            if action=='topic' and title and text and table=='wb_catalog':
                number=conn.execute('SELECT coalesce(max(rowid),0)+800000 FROM wb_topics').fetchone()[0]
                path=href+'/discussion/'+str(number)
                conn.execute("INSERT INTO wb_topics VALUES(?,?,?,'Jordan Chen','just now',?,'/static/shared/avatar.svg',0,0,0)",(path,href,title,text))
                conn.execute('INSERT INTO home_catalog VALUES(?,?)',(path,title))
                conn.execute("UPDATE home_stats SET total=total+1 WHERE title='Discussions'")
                return jsonify(url=path)
            if action=='comment' and text:
                if form.get('scope')=='suggestions' and href.startswith('/datasets/'):
                    href += '/suggestions'
                conn.execute("INSERT OR IGNORE INTO wb_comments(parent,author,body) VALUES(?,'Jordan Chen',?)",(href,text))
                return jsonify(ok=True)
            return jsonify(error='Complete all required fields.'),400
