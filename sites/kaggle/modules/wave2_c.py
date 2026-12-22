import io
import gzip
import tarfile
from flask import Response
import json
import zipfile
import secrets
import re
from flask import abort, g, jsonify, redirect, render_template, request, session


WORK = {
    'overview': ('All of Your Work', 'Tags Type Owner Privacy Groups', 'Recently Updated'),
    'collections': ('Your Collections', 'Privacy', 'Recently Updated'),
    'code': ('Your Notebooks', 'Owner Privacy Tags Language', 'Recently Run'),
    'datasets': ('Your Datasets', 'Owner Privacy Type Size License Tags', 'Recently Updated'),
    'models': ('Your Models', 'Owner Privacy Tags', 'Recently Updated'),
    'competitions': ('Your Competitions', 'Privacy Role Status Profile_visibility', 'Latest Launch Date'),
    'discussions': ('Your Discussions', 'Post_type', 'Recent Comments'),
    'writeups': ('Your Writeups', 'Tags Project Solution Hackathon', 'Recent Comments'),
    'benchmarks': ('Your Benchmarks', 'Owner Privacy', 'Recently Updated'),
    'bookmarks': ('Your Bookmarks', 'Type Tags', 'Recently Bookmarked')
}


def install(app, get_conn):
    def db():
        if 'wc_conn' not in g:
            g.wc_conn = get_conn()
        return g.wc_conn

    @app.teardown_appcontext
    def wc_close(error):
        conn = g.pop('wc_conn', None)
        if conn is not None:
            conn.close()

    def rows(sql, *params):
        return [dict(row) for row in db().execute(sql,params)]

    def one(sql, *params):
        row = db().execute(sql,params).fetchone()
        if not row:
            abort(404)
        return dict(row)

    def page(name, title, **kwargs):
        return render_template(name+'_page.html', title=title, art=dict(db().execute('SELECT * FROM wc_art')), **kwargs)

    def text(key, length=10000):
        value = request.form.get(key,'').strip()[:length]
        if not value:
            abort(400)
        return value

    def has_table(name):
        return bool(rows('SELECT name FROM sqlite_master WHERE name=?',name))

    def pipeline_archive():
        response=app.make_response(app.view_functions['wb_detail'](kind='datasets',owner='siddhantrajhans',slug='name-that-llm-pipeline-code',tab='download'))
        if response.mimetype!='application/zip':
            return response
        sample=io.BytesIO(response.get_data())
        with zipfile.ZipFile(sample,'a') as bundle:
            def add(name,content):
                bundle.writestr(zipfile.ZipInfo(name),content)
            add('SAMPLE.md','Small illustrative input, reader and stacking examples for the documented pipeline. Not the original training data, predictions or weights. Run run_cell.py from this directory.')
            add('q14_seth__args.json',json.dumps(dict(name='q14_seth',max_length=512,labels=['claude-fable-5','qwen3.8-max']),indent=2))
            add('s1set4_C0.1_stack.json',json.dumps(dict(readers=['q14_seth','ngram'],weights=[0.75,0.25],C=0.1),indent=2))
            add('qwen_groups.py','def group(prompt):\n    return prompt.strip().casefold().split("?", 1)[0]\n')
            add('infer_lora.py','def predict(scores, labels):\n    total = sum(scores)\n    return {label: score / total for label, score in zip(labels, scores)}\n')
            add('infer_ngram.py','def bigrams(text):\n    words = text.lower().split()\n    return list(zip(words, words[1:]))\n')
            add('run_cell.py','''import json
from pathlib import Path
from infer_lora import predict
from infer_ngram import bigrams
from qwen_groups import group

labels = json.loads(Path('q14_seth__args.json').read_text())['labels']
weights = json.loads(Path('s1set4_C0.1_stack.json').read_text())['weights']
prompt = group('Which model wrote this?')
scores = [predict([7, 3], labels), predict([len(bigrams(prompt)), 2], labels)]
print({label: sum(w * s[label] for w, s in zip(weights, scores)) for label in labels})
''')
        response.set_data(sample.getvalue())
        return response

    @app.before_request
    def wc_public_sections():
        if request.path in ('/alexchilton','/frankypatel','/ridham0512'):
            return wc_profile(request.path[1:])
        if request.path=='/learn-guide/5-day-agents-vibecoding' and request.method=='GET':
            course=one('SELECT * FROM learn_courses WHERE path=?',request.path)
            blocks=json.loads(one("SELECT body FROM wb_reading_material WHERE name='guide'")['body'])
            links=rows('SELECT * FROM wc_guide_links ORDER BY position')
            for block in blocks:
                for part in block['parts']:
                    if not part[1]:continue
                    label=' '.join(part[0].split()).casefold()
                    entry=next((link for link in links if link['label'].casefold()==label),None)
                    if entry:
                        links.remove(entry)
                        part[1]=entry['path'] if entry['host']=='www.kaggle.com' and entry['path'].startswith(('/competitions/','/code/','/learn/')) else '/learn-guide/5-day-agents-vibecoding/resources/'+str(entry['position'])
                        if label=='kaggle account':part[1]='/account/login' if g.guest else '/demo_kaggler'
                    else:
                        part[1]=None
            return render_template('learn_guide_article.html',course=course,blocks=blocks,active_nav='learn')
        if request.path in ('/sarveshchhetri','/neha447','/katsudonchan'):
            return wc_profile(request.path[1:])
        if request.method not in ('GET','HEAD'):
            return
        if request.path=='/models/andy2709/kimi-k3-int3-t4/download' and request.args.get('format')=='tar.gz':
            part=request.args.get('variation','int3-t4-p0')
            if not re.fullmatch('int3-t4-p[0-7]',part):abort(404)
            stream=io.BytesIO()
            with tarfile.open(fileobj=stream,mode='w') as archive:
                for name,body in [('manifest.json',json.dumps(dict(variation=part,model='andy2709/kimi-k3-int3-t4',weights_included=False))),('config.json',json.dumps(dict(model_type='kimi_k3',quantization_config=dict(bits=3,group_size=128)))),('README.md','Kimi-K3 INT3 for T4 — '+part+'\nMetadata sample only. No weights included.\n'),('download.py','import kagglehub\npath = kagglehub.model_download("andy2709/kimi-k3-int3-t4/pyTorch/'+part+'")\n')]:
                    data=body.encode();entry=tarfile.TarInfo(name);entry.size=len(data);archive.addfile(entry,io.BytesIO(data))
            return Response(gzip.compress(stream.getvalue(),mtime=0),mimetype='application/gzip',headers={'Content-Disposition':f'attachment; filename="{part}.tar.gz"'})
        if re.fullmatch(r'/[\w.-]+',request.path) and (request.endpoint is None or request.path=='/kishor1123'):
            handle=request.path[1:]
            members=rows('''SELECT m.image,coalesce(p.name,m.handle) name,o.title,o.slug FROM wc_members m
                JOIN wc_orgs o ON o.slug=m.org LEFT JOIN wc_directory_people p USING(org,handle)
                WHERE m.handle=? ORDER BY p.name IS NULL''',handle)
            datasets=rows("SELECT title,href,json_extract(details,'$.owner') owner FROM wb_catalog WHERE kind='datasets' AND created=0 AND instr(href,?)=1",'/datasets/'+handle+'/')
            if members or datasets or handle=='kishor1123':
                name=members[0]['name'] if members else datasets[0]['owner'] if datasets else 'kishor datta gupta'
                return page('kishor1123_profile',name,handle=handle,members=members,datasets=datasets)
        if request.path=='/datasets/siddhantrajhans/name-that-llm-pipeline-code/download' and request.args.get('format')=='zip':
            return pipeline_archive()
        if request.path=='/research-grants':
            grant=one('SELECT title,content FROM public_pages WHERE path=?',request.path)
            content=json.loads(grant['content'])
            return page('research_grants',grant['title'],lines=content['blocks'][0][1].splitlines(),rest=content['blocks'][1:],image=content['image'])
        if request.path=='/datasets':
            response=app.make_response(app.view_functions['wb_listing']())
            markup=response.get_data(as_text=True)
            if getattr(g,'guest',False):
                markup=markup.replace('data-open="wb-create"','data-guest-create')
            response.set_data(markup.replace('</head>','<link rel="stylesheet" href="/static/wave2_c/catalog.css"></head>').replace('</body>','<script defer src="/static/wave2_c/catalog.js"></script></body>'))
            return response
        if request.path=='/datasets/siddhantrajhans/name-that-llm-pipeline-code':
            response=app.make_response(app.view_functions['wb_detail'](kind='datasets',owner='siddhantrajhans',slug='name-that-llm-pipeline-code'))
            markup=response.get_data(as_text=True).replace('</head>','<link rel="stylesheet" href="/static/wave2_c/catalog.css"></head>')
            markup=markup.replace('<h2>README.md</h2>','<h2>README.md <small>(4.27 kB)</small></h2>')
            entry=one('SELECT details FROM wb_catalog WHERE href=?',request.path)
            data=json.loads(entry['details'])
            rail=render_template('datasets_explorer.html',dataset=data)
            markup=re.sub(r'<h3>Data Explorer</h3><a href="#explorer">README.md</a><h3>Metadata</h3><p>[^<]*</p>',lambda match:rail,markup,count=1)
            response.set_data(markup)
            return response

    @app.after_request
    def wc_guest_vote_state(response):
        if getattr(g,'guest',False) and response.mimetype=='text/html' and request.path in ('/datasets/siddhantrajhans/name-that-llm-pipeline-code','/models/andy2709/kimi-k3-int3-t4'):
            response.set_data(response.get_data(as_text=True).replace('aria-label="Upvote" aria-pressed="true"','aria-label="Upvote" aria-pressed="false"'))
        return response

    @app.get('/learn-guide/5-day-agents-vibecoding/resources/<int:position>')
    def wc_guide_resource(position):
        link=one('SELECT * FROM wc_guide_links WHERE position=?',position)
        return render_template('learn_guide_article.html',resource=link,active_nav='learn')

    @app.route('/<any(alexchilton,frankypatel,ridham0512):handle>/<section>',methods=['GET','POST'])
    @app.route('/<any(katsudonchan,neha447,sarveshchhetri):handle>/<section>',methods=['GET','POST'])
    def wc_profile(handle,section='about'):
        profile=one('SELECT * FROM wc_public_profiles WHERE handle=?',handle)
        tabs=json.loads(profile['tabs'])
        if section not in [label.lower() for label in tabs]:abort(404)
        if request.method=='POST':
            if g.guest:abort(401)
            with db() as conn:
                conn.execute('UPDATE wc_public_profiles SET following=1-following WHERE handle=?',(handle,))
            return redirect('/'+handle,303)
        items=[]
        if section=='code':items=rows('SELECT path href,title FROM code_books WHERE path LIKE ?', '/code/'+handle+'/%')
        elif section=='datasets':items=rows('SELECT href,title FROM wb_catalog WHERE href LIKE ? AND created=0','/datasets/'+handle+'/%')
        elif section=='discussion':items=rows("SELECT '/discussions/'||forum||'/'||id href,title FROM wc_topics WHERE author=?",profile['name'])
        if handle in ('alexchilton','frankypatel','ridham0512'):
            if section=='competitions' and handle!='alexchilton':
                items=rows("SELECT href,title FROM wc_cards WHERE source='ieee-cs-nirma' AND section='Competitions'")
            if section=='models':items=rows('SELECT path href,title FROM wc_variants WHERE path LIKE ?', '/models/'+handle+'/%')
            return page('alexchilton_public',profile['name'],profile=profile,tabs=tabs,section=section,items=items,following=bool(profile['following'] and not g.guest))
        return page('sarveshchhetri_public',profile['name'],profile=profile,tabs=tabs,section=section,items=items,following=bool(profile['following'] and not g.guest))

    def toggle_model_vote(owner, slug):
        if not private_access():
            return redirect('/account/login', 303)
        prefix = f'/models/{owner}/{slug}/'
        with db() as conn:
            conn.execute('''UPDATE wc_variants SET voted=1-(
                SELECT MAX(voted) FROM wc_variants WHERE instr(path,?)=1
            ) WHERE instr(path,?)=1''', (prefix, prefix))
        return redirect(request.path, 303)

    @app.get('/models/qwen-lm/<slug>/gguf')
    @app.route('/models/qwen-lm/<slug>/Gguf/<variant>/1', methods=['GET','POST'])
    def wc_gguf(slug, variant=None):
        options = rows('SELECT * FROM wc_gguf WHERE slug=? ORDER BY rowid', slug)
        if not options:
            abort(404)
        selected = next((option for option in options if option['variation']==variant), None)
        if not variant:
            return redirect(options[0]['source_path'])
        if not selected:
            abort(404)
        if request.method == 'POST':
            return toggle_model_vote('qwen-lm', slug)
        prefix = '/models/qwen-lm/'+slug+'/Transformers/'
        model = one('''SELECT * FROM wc_variants WHERE instr(path,?)=1
                       ORDER BY instr(path,?) DESC, path LIMIT 1''', prefix, '/'+variant+'-base/')
        info = json.loads(one('SELECT payload FROM wc_model_details WHERE path=?',model['path'])['payload'])
        return page('models_version', model['title'], info=info, item=model, owner='qwen-lm',
                    slug=slug, variant=variant, gguf=selected, options=options, active_nav='models')

    @app.get('/models/<owner>/<slug>/<framework>/<variant>')
    def wc_model_variation(owner, slug, framework, variant):
        if owner=='qwen-lm' and framework.casefold()=='gguf':
            return redirect(one('SELECT source_path FROM wc_gguf WHERE slug=? AND variation=?',slug,variant)['source_path'])
        versions = rows('SELECT path FROM wc_variants WHERE instr(path,?)=1 ORDER BY path DESC', request.path+'/')
        if versions:
            return redirect(versions[0]['path'])
        model = one('SELECT * FROM wc_competition_models WHERE path=?', request.path)
        return page('models_competition', model['title'], model=model, owner=owner, slug=slug,
                    framework=framework, variant=variant, active_nav='models')

    @app.get('/models/<owner>/<slug>/<framework>/<variant>/<int:version>')
    def canonical_version(owner, slug, framework, variant, version):
        match = one('SELECT path FROM wc_variants WHERE path=? COLLATE NOCASE', request.path)
        if match['path'] == request.path:
            abort(404)
        return redirect(match['path'], 308)

    @app.route('/models/<owner>/<slug>/PyTorch/<variant>/1', methods=['GET','POST'])
    @app.route('/models/<owner>/<slug>/Transformers/<variant>/1', methods=['GET','POST'])
    def wc_variant(owner,slug,variant):
        item=one('SELECT * FROM wc_variants WHERE path=?',request.path)
        if request.method=='POST':
            return toggle_model_vote(owner, slug)
        versions=rows('SELECT path FROM wc_variants WHERE instr(path,?)=1 ORDER BY path','/models/'+owner+'/'+slug+'/')
        info=json.loads(one('SELECT payload FROM wc_model_details WHERE path=?',request.path)['payload'])
        info.update(json.loads(one('SELECT content FROM wc_model_sections WHERE path=?',request.path)['content']))
        if request.args.get('preview')=='download' and info['filename'].startswith('README.md'):
            return Response(info['preview'],mimetype='text/markdown',headers={'Content-Disposition':'attachment; filename="README.md"'})
        gguf_path = None
        if 'GGUF' in info['frameworks'] and owner == 'qwen-lm':
            size = variant.removesuffix('-base')
            matches = rows('''SELECT source_path FROM wc_gguf WHERE slug=?
                              ORDER BY variation IN (?,?) DESC, rowid LIMIT 1''',
                           slug, size, size+'-instruct')
            if matches:
                gguf_path = matches[0]['source_path']
        return page('models_version',item['title'],info=info,item=item,owner=owner,slug=slug,variant=variant,versions=versions,gguf_path=gguf_path)

    @app.get('/docs/competitions')
    def wc_guide():
        return page('docs_competitions','How to Use Kaggle',blocks=rows('SELECT * FROM wc_guide ORDER BY position'),guides=rows('SELECT * FROM wc_docs ORDER BY rowid'))

    @app.before_request
    def wc_docs_index():
        if request.path=='/docs' and request.method in ('GET','HEAD'):
            return page('docs_index','How To Use Kaggle',guides=rows('SELECT * FROM wc_docs ORDER BY rowid'))

    @app.get('/c/titanic/discussion/6240')
    def wc_rolling_leaderboards():
        thread=one('SELECT * FROM wc_titanic_thread WHERE id=6240')
        if g.guest:thread['voted']=0
        return page('c_rolling',thread['title'],thread=thread,competition=one("SELECT title FROM wb_catalog WHERE href='/competitions/titanic'"))

    @app.get('/c/titanic')
    @app.get('/c/titanic/data')
    def wc_titanic():
        tab='data' if request.path.endswith('/data') else 'overview'
        response=app.make_response(app.view_functions['wb_detail'](slug='titanic',tab=tab))
        if response.status_code==200:
            response.set_data(response.get_data(as_text=True).replace('</body>','<script defer src="/static/wave2_c.js"></script></body>'))
        return response

    def private_access():
        account=one('SELECT signed_in,browser FROM wc_access LEFT JOIN wc_owner USING(handle)')
        return account['signed_in'] and (not account['browser'] or account['browser']==session.get('wc_browser'))

    @app.before_request
    def work_access():
        private=request.path.startswith('/work')
        writing=request.method=='POST' and request.path.startswith(('/work','/api/community','/discussions'))
        if private or writing:
            if not private_access():
                return redirect('/account/login',303)

    @app.post('/work/signout')
    def work_signout():
        with db() as conn:
            conn.execute('UPDATE wc_access SET signed_in=0')
        session.clear()
        return redirect('/account/login',303)

    @app.context_processor
    def work_identity():
        if has_table('wc_owner') and not private_access():
            return dict(current_user=None, saved_links=[], prefs={})
        return {}

    @app.get('/discussion')
    def wc_forums_alias():
        from urllib.parse import urlencode
        options = request.args.copy()
        options.setdefault('sort', 'recent-comments')
        return redirect('/discussions?' + urlencode(options, doseq=True))

    @app.route('/discussions', methods=['GET','POST'])
    @app.route('/discussions/<forum>', methods=['GET','POST'])
    @app.route('/discussions/<forum>/<int:topic>', methods=['GET','POST'])
    def wc_discussions(forum='',topic=0):
        forums = rows('SELECT * FROM wc_forums ORDER BY rowid')
        faces=dict(db().execute('SELECT slug,images FROM wc_forum_faces'))
        for entry in forums:
            if g.guest:
                entry['following'] = 0
            entry['images'] = json.loads(entry['images'])
            if entry['slug'] in faces:entry['images'][1:]=json.loads(faces[entry['slug']])
            latest=rows('SELECT id FROM wc_topics WHERE forum=? AND mine=1 ORDER BY id DESC LIMIT 1',entry['slug'])
            entry['latest']=('/discussions/'+entry['slug']+'/'+str(latest[0]['id'])) if latest else next((row['href'] for row in rows('SELECT href FROM wc_links WHERE href LIKE ?', '/discussions/'+entry['slug']+'/%')),None)
        category = next((item for item in forums if item['slug']==forum),None)
        if forum and forum!='across' and not category:
            abort(404)
        if request.method=='POST':
            with db() as conn:
                if topic:
                    if not one('SELECT mine FROM wc_topics WHERE id=? AND forum=?',topic,forum)['mine']:
                        return redirect(request.path+'#verification',303)
                    conn.execute("INSERT INTO wc_replies(topic,author,body) VALUES(?,'Jordan Chen',?)",(topic,text('body')))
                    conn.execute("UPDATE wc_topics SET comments=comments+1,meta='Last comment just now by Jordan Chen',position=(SELECT min(position)-1 FROM wc_topics) WHERE id=?",(topic,))
                    return redirect(request.path+'#comments',303)
                key = text('forum',64)
                one('SELECT slug FROM wc_forums WHERE slug=?',key)
                title = text('title',240)
                ident = conn.execute("INSERT INTO wc_topics(forum,title,author,body,meta,mine,position) VALUES(?,?,'Jordan Chen',?,'Posted just now',1,(SELECT min(position)-1 FROM wc_topics))",(key,title,text('body'))).lastrowid
                href = f'/discussions/{key}/{ident}'
                if has_table('home_catalog'):
                    conn.execute('INSERT OR REPLACE INTO home_catalog VALUES(?,?)',(href,title))
                    conn.execute("UPDATE home_stats SET total=total+1 WHERE title='Discussions'")
                conn.execute("UPDATE wc_forums SET recent='last post just now by Jordan Chen' WHERE slug=?",(key,))
                return redirect(href,303)
        if topic:
            post = one('SELECT * FROM wc_topics WHERE id=? AND forum=?',topic,forum)
            article = rows('SELECT blocks FROM wc_articles WHERE topic=?',topic)
            post['blocks'] = json.loads(article[0]['blocks']) if article else []
            reactions=rows('SELECT reaction FROM wc_reactions WHERE topic=?',topic)
            return page('discussions',post['title'],category=category,post=post,reaction=reactions[0]['reaction'] if reactions else '',replies=rows('SELECT * FROM wc_replies WHERE topic=?',topic))
        sql = '''SELECT *,EXISTS(SELECT 1 FROM wc_replies WHERE topic=wc_topics.id) AS replied,
                 (SELECT image FROM wc_portraits WHERE topic=wc_topics.id) AS avatar,
                 EXISTS(SELECT 1 FROM wc_pins WHERE topic=wc_topics.id) AS pinned,
                 (SELECT href FROM wc_links WHERE topic=wc_topics.id) AS destination FROM wc_topics'''
        topics = rows(sql+' WHERE forum=? ORDER BY position',forum) if forum else rows(sql+" WHERE mine=1 OR forum='across' OR saved=1 OR replied=1 ORDER BY mine DESC,position")
        if forum=='general' and request.args.get('sort','recent-comments')=='recent-comments':
            order={612235:0,429933:1,679960:2,60914:3,536048:4}
            topics.sort(key=lambda row:order.get(row['id'],len(order)) if row['pinned'] else len(order))
        for row in topics:
            dest=row['destination']
            row['href']=dest if dest and has_table('wb_topics') and rows('SELECT 1 FROM wb_topics WHERE href=?',dest) else f"/discussions/{row['forum']}/{row['id']}"
        return page('discussions',category['title'] if category else 'Discussions',forums=forums,category=category,topics=topics)

    @app.post('/discussions/react/<int:topic>')
    def wc_react(topic):
        post=one('SELECT forum FROM wc_topics WHERE id=?',topic)
        with db() as conn:
            conn.execute('DELETE FROM wc_reactions WHERE topic=?',(topic,))
            if request.form.get('reaction'):
                conn.execute('INSERT INTO wc_reactions VALUES(?,?)',(topic,text('reaction',24)))
        return redirect(f"/discussions/{post['forum']}/{topic}",303)

    @app.post('/api/community/<action>/<key>')
    def wc_action(action,key):
        queries = {
            'rolling':'UPDATE wc_titanic_thread SET votes=votes+1-2*voted,voted=1-voted WHERE id=?',
            'directory':'UPDATE wc_directory SET votes=votes+1-2*voted,voted=1-voted WHERE rowid=?',
            'upvote': 'UPDATE wc_topics SET votes=votes+1-2*voted,voted=1-voted WHERE id=?',
            'bookmark': 'UPDATE wc_topics SET saved=1-saved WHERE id=?',
            'follow': 'UPDATE wc_forums SET following=1-following WHERE slug=?',
            'reply': 'UPDATE wc_replies SET votes=1-votes WHERE id=?',
            'vote': 'UPDATE wc_cards SET votes=votes+1-2*voted,voted=1-voted WHERE href=(SELECT href FROM wc_cards WHERE id=?)',
        }
        if action not in queries:
            abort(400)
        with db() as conn:
            if not conn.execute(queries[action],(key,)).rowcount:
                abort(404)
            if action=='bookmark' and has_table('home_bookmarks'):
                info=one('SELECT * FROM wc_topics WHERE id=?',key)
                href=f"/discussions/{info['forum']}/{key}"
                if info['saved']:
                    conn.execute("INSERT OR REPLACE INTO home_bookmarks VALUES(?,?,'org-4.png')",(href,info['title']))
                else:
                    conn.execute('DELETE FROM home_bookmarks WHERE href=?',(href,))
        return jsonify(ok=True)

    def cards(where,*params):
        records=rows('SELECT * FROM wc_cards WHERE '+where+' ORDER BY id',*params)
        for row in records:
            if g.guest:
                row['voted']=0
            payload=json.loads(row['info'])
            values=payload['info']
            row.update(icon=payload['icon'],pics=payload['pics'],footer=payload['footer'],sourced=values[0]=='Sourced')
            if row['sourced']:
                values=values[1:]
            row['info']=values
            row['rankings']=[values[idx+1:idx+3] for idx,val in enumerate(values) if val in ('#1','#2','#3') and idx+2<len(values)]
            if not row['href'].startswith('/benchmarks/') and (not has_table('wb_catalog') or not rows('SELECT 1 FROM wb_catalog WHERE href=?',row['href'])):
                row['href']=f"/organizations/{row['source']}/items/{row['id']}"
        return records

    @app.get('/organizations/<slug>')
    @app.get('/organizations/<slug>/<tab>')
    @app.get('/organizations/<slug>/items/<int:item>')
    def wc_organization(slug,tab='overview',item=0):
        org=one('SELECT * FROM wc_orgs WHERE slug=?',slug)
        records=cards('source=?',slug)
        detail=next((row for row in records if row['id']==item),None)
        directory=rows('SELECT rowid AS id,* FROM wc_directory WHERE section=? ORDER BY rowid',tab) if slug=='google' else []
        if slug=='ieee-cs-nirma' and tab in ('datasets','competitions'):
            directory=rows('''SELECT c.id,c.href,c.href AS link,l.title,l.description,l.thumb,
                b.votes + b.voted AS votes,b.voted,p.amount AS prize FROM wc_cards c JOIN org_listing l USING(href)
                JOIN wb_catalog b USING(href) LEFT JOIN wc_prizes p USING(href)
                WHERE c.source=? AND lower(c.section)=? ORDER BY votes DESC''',slug,tab)
        if g.guest:
            for record in records+directory:record['voted']=0
        for entry in directory:
            description=entry['description']
            entry['facets']=''
            if tab=='competitions':
                entry['facets']='Active' if 'to go' in description else 'Completed' if 'ago' in description else ''
            if tab=='datasets':
                size=re.search(r'([\d.]+) (KB|MB|GB|TB)\s*$',description.upper())
                if size:
                    mb=float(size[1])*1024**(['KB','MB','GB','TB'].index(size[2])-1)
                    entry['facets']='Small (<10MB)' if mb<10 else 'Medium (10MB to 1GB)' if mb<=1024 else 'Large (>1GB)'
                if slug=='ieee-cs-nirma':
                    entry['facets']+=' MIT '+('Image Computer Vision Image Classification' if entry['href'].endswith('superimagenet') else 'CSV Classification Tabular Synthetic')
            if rows('SELECT 1 FROM wb_catalog WHERE href=?',entry['href']) or (tab=='benchmarks' and rows('SELECT 1 FROM wc_cards WHERE href=?',entry['href'])):
                entry['link']=entry['href']
            else:
                entry['link']=f"/organizations/google/{tab}/{entry['id']}"
        members=rows('''SELECT member.handle,coalesce(person.image,member.image) image,coalesce(person.name,member.handle) name
                        FROM wc_members member LEFT JOIN wc_directory_people person USING(org,handle)
                        WHERE member.org=? ORDER BY coalesce(person.position,member.rowid)''',slug)
        info=json.loads(org['info'])
        preview=rows('''SELECT handle,image FROM wc_member_preview JOIN wc_directory_people USING(org,handle)
                        WHERE org=? ORDER BY wc_member_preview.position''',slug)
        if preview:
            info['members']=[(person['handle'],person['image']) for person in preview]
            remaining=len(members)-len(preview)
            info['extra']=f'+{remaining}' if remaining>0 else ''
        if slug=='google':
            counts={entry['section']:entry['total'] for entry in rows('SELECT section,count(*) total FROM wc_directory GROUP BY section')}
            info['tabs']=[label.split()[0]+' ('+str(counts[label.split()[0].lower()])+')' if label.split()[0].lower() in counts else label for label in info['tabs']]
        return page('organizations',org['title'],org=info,slug=slug,tab=tab,detail=detail,records=records,directory=directory,members=members)

    @app.get('/organizations/google/<tab>/<int:entry>')
    def wc_directory(tab,entry):
        if tab=='items':
            return wc_organization('google',item=entry)
        record=one('SELECT rowid AS id,* FROM wc_directory WHERE rowid=? AND section=?',entry,tab)
        return page('organizations_entry',record['title'],record=record)

    @app.get('/organizations/<slug>/members/<handle>')
    def wc_member(slug,handle):
        member=one('''SELECT m.org,m.handle,coalesce(p.name,m.handle) name,coalesce(p.image,m.image) image
                      FROM wc_members m LEFT JOIN wc_directory_people p USING(org,handle) WHERE m.org=? AND m.handle=?''',slug,handle)
        return page('organizations_entry',member['name'],member=member,organization=one('SELECT title FROM wc_orgs WHERE slug=?',slug))

    @app.get('/docs/benchmarks')
    def wc_benchmark_guide():
        guide = one("SELECT title,description FROM wc_docs WHERE slug='benchmarks'")
        sections = rows('SELECT * FROM wc_benchmark_guide ORDER BY position')
        return page('benchmarks_guide', guide['title'], guide=guide, sections=sections,
                    guides=rows('SELECT * FROM wc_docs ORDER BY rowid'), active_nav='docs')

    @app.route('/benchmarks',methods=['GET','POST'])
    @app.get('/benchmarks/tasks')
    @app.get('/benchmarks/<owner>/<slug>')
    @app.get('/benchmarks/<owner>/<slug>/versions/<int:version>')
    def wc_benchmarks(owner='',slug='',version=None):
        if request.method=='POST':
            with db() as conn:
                href='/benchmarks/demo_kaggler/benchmark-'+str(one('SELECT max(id)+1 AS num FROM wc_cards')['num'])
                payload=dict(info=[text('description'),'Jordan Chen'],icon='/static/shared/avatar.svg',footer=['Updated','just now'],pics=[])
                conn.execute("INSERT INTO wc_cards(source,section,href,title,info,votes) VALUES('mine','Your Benchmarks',?,?,?,0)",(href,text('title',150),json.dumps(payload)))
                return redirect(href,303)
        if slug:
            if owner=='kaggle' and rows('SELECT 1 FROM wc_games WHERE slug=?',slug):
                return wc_games(slug)
            matches=cards('href=? OR href=?',request.path,f'/benchmarks/{owner}/{slug}')
            if not matches:
                abort(404)
            return page('benchmarks',matches[0]['title'],detail=matches[0])
        return page('benchmarks','Benchmarks',records=cards("source IN ('benchmarks','mine')"),tasks=request.path.endswith('/tasks'))

    @app.get('/game-arena')
    def wc_games(full=''):
        games=rows('SELECT * FROM wc_games ORDER BY rowid')
        current=full or request.args.get('game','game-arena')
        game=next((item for item in games if item['slug']==current),games[0])
        return page('game_arena',game['title'],games=games,game=game,scores=json.loads(game['scores']),full=full)

    @app.get('/progression')
    @app.get('/progression/<section>')
    def wc_progression(section='dashboard'):
        tabs={'dashboard':'Your Dashboard','about':'About Progression','competitions':'Competitions','datasets':'Datasets','code':'Code','badges':'Badges'}
        if section not in tabs:
            abort(404)
        return page('progression','Tracking Your Progress on Kaggle',badges=rows('SELECT * FROM wc_badges ORDER BY rowid'),tabs=tabs,tab=request.args.get('tab',tabs[section]))

    @app.get('/work')
    @app.get('/work/<tab>')
    @app.get('/work/collections/<int:collection>')
    def wc_work(tab='overview',collection=0):
        if tab not in WORK:
            abort(404)
        entries=rows("SELECT title,'/discussions/'||forum||'/'||id href,'discussions' kind,votes,id created,'Topics Public Created by you' tags FROM wc_topics WHERE mine=1")
        if tab=='overview':
            entries+=rows("SELECT title,'/work/drafts/'||id href,'code' kind,id created FROM wc_drafts")
        entries+=rows("SELECT body title,'/discussions/'||forum||'/'||topic||'#comments' href,'discussions' kind,r.votes,r.id created,'Comments Public Created by you' tags FROM wc_replies r JOIN (SELECT id,forum FROM wc_topics) t ON t.id=r.topic")
        entries+=rows("SELECT title,'/work/writeups/'||id href,'writeups' kind,'Private Project Created by you' tags FROM wc_writeups")
        entries+=rows("SELECT title,href,'benchmarks' kind FROM wc_cards WHERE source='mine'")
        entries+=rows("SELECT title,'/work/collections/'||id href,'collections' kind FROM wc_collections")
        if has_table('code_books'):
            entries+=rows("SELECT title,path href,'code' kind,votes,rowid created FROM code_books WHERE path LIKE '/code/demo_kaggler/%'")
        if has_table('wb_catalog'):
            entries+=rows("SELECT title,href,kind,votes,details,created AS owned FROM wb_catalog WHERE created=1 OR href IN (SELECT href FROM competition_entries UNION SELECT parent FROM wb_submissions)")
            entries+=rows("SELECT title,href,'discussions' kind FROM wb_topics WHERE author='Jordan Chen'")
        if tab=='bookmarks':
            entries=rows("SELECT title,href,'bookmarks' kind FROM home_bookmarks")
        if collection:
            group=one('SELECT * FROM wc_collections WHERE id=?',collection)
            entries=[entry for entry in entries if entry['href'] in json.loads(group['contents'])]
        elif tab!='overview':
            entries=[entry for entry in entries if entry['kind']==tab]
        heading,filters,sort=WORK[tab]
        for entry in entries:
            if 'tags' not in entry:
                entry['tags']='Private Created by you'
                if entry['kind']=='competitions':
                    entry['tags']='Visible '+('Host Private Unlaunched' if entry.get('owned') else 'Participant Public Active')
                elif entry['kind']=='datasets':
                    entry['tags']+=' Small (<10MB) '+entry.get('details','')
                elif entry['kind']=='discussions':
                    entry['tags']='Public Topics Created by you'
        return page('work','Your Work',tab=tab,tabs=WORK,heading=group['title'] if collection else heading,filters=filters.split(),sort=sort,entries=entries[::-1])

    @app.get('/work/drafts/<int:ident>')
    def wc_draft(ident):
        draft=one('SELECT * FROM wc_drafts WHERE id=?',ident)
        return page('work_draft',draft['title'],draft=draft)

    @app.post('/work/writeups')
    def wc_writeup_create():
        with db() as conn:
            ident=conn.execute('INSERT INTO wc_writeups(title,body) VALUES(?,?)',(text('title',180),text('body'))).lastrowid
        return redirect('/work/writeups/'+str(ident),303)

    @app.get('/work/writeups/<int:ident>')
    def wc_writeup(ident):
        item=one('SELECT * FROM wc_writeups WHERE id=?',ident)
        return page('work_writeup',item['title'],item=item)

    @app.post('/work/collections')
    def wc_collection():
        with db() as conn:
            ident=conn.execute('INSERT INTO wc_collections(title,contents) VALUES(?,?)',(text('title',100),json.dumps(request.form.getlist('href')))).lastrowid
        return redirect('/work/collections/'+str(ident),303)

    @app.post('/work/remove')
    def wc_remove():
        with db() as conn:
            for href in request.form.getlist('href'):
                if request.form.get('tab')!='bookmarks' and re.fullmatch(r'/work/(writeups|drafts)/\d+',href):
                    table='wc_writeups' if href.startswith('/work/writeups/') else 'wc_drafts'
                    deleted=conn.execute('DELETE FROM '+table+' WHERE id=?',(int(href.rsplit('/',1)[1]),))
                    if not deleted.rowcount:
                        abort(404)
                    conn.execute('DELETE FROM home_bookmarks WHERE href=?',(href,))
                    conn.execute('DELETE FROM home_catalog WHERE href=?',(href,))
                    for group in rows('SELECT id,contents FROM wc_collections'):
                        contents=json.loads(group['contents'])
                        if href in contents:
                            conn.execute('UPDATE wc_collections SET contents=? WHERE id=?',(json.dumps([value for value in contents if value!=href]),group['id']))
                    continue
                if request.form.get('tab')=='bookmarks':
                    conn.execute('DELETE FROM home_bookmarks WHERE href=?',(href,))
                    conn.execute('UPDATE code_books SET saved=0 WHERE path=?',(href,))
                    conn.execute("UPDATE wc_topics SET saved=0 WHERE '/discussions/'||forum||'/'||id=?",(href,))
                    continue
                if not conn.execute("SELECT 1 FROM code_books WHERE path=? AND path LIKE '/code/demo_kaggler/%' UNION SELECT 1 FROM wb_catalog WHERE href=? AND created=1 UNION SELECT 1 FROM wc_cards WHERE href=? AND source='mine' UNION SELECT 1 FROM wc_collections WHERE '/work/collections/'||id=?",(href,)*4).fetchone():
                    continue
                conn.execute('DELETE FROM home_catalog WHERE href=?',(href,))
                conn.execute('DELETE FROM code_versions WHERE path=?',(href,))
                conn.execute('DELETE FROM code_comments WHERE path=?',(href,))
                conn.execute('DELETE FROM wb_comments WHERE parent=?',(href,))
                conn.execute("DELETE FROM wc_collections WHERE '/work/collections/'||id=?",(href,))
                conn.execute("DELETE FROM wc_cards WHERE source='mine' AND href=?",(href,))
                if has_table('home_bookmarks'):
                    conn.execute('DELETE FROM home_bookmarks WHERE href=?',(href,))
                if has_table('code_books'):
                    conn.execute("DELETE FROM code_books WHERE path=? AND path LIKE '/code/demo_kaggler/%'",(href,))
                if has_table('wb_catalog'):
                    conn.execute('DELETE FROM wb_catalog WHERE created=1 AND href=?',(href,))
            conn.execute("UPDATE home_stats SET total=(SELECT count(*) FROM code_books WHERE path LIKE '/code/demo_kaggler/%') WHERE title='Notebooks'")
            conn.execute("UPDATE home_stats SET total=(SELECT count(*) FROM wb_catalog WHERE created=1 AND kind='datasets') WHERE title='Datasets'")
        return jsonify(ok=True)
