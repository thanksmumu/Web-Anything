import json
import re
from contextlib import closing
from flask import abort,g,jsonify,redirect,render_template,request


PROFILE=['competitions','datasets','models','code','discussion','writeups','benchmarks','followers']
QWEN='/models/qwen-lm/qwen2.5'
CARD=QWEN+'/Transformers/14b/1'
RESULTS={'task':('16696','Text Generation',118,922),'datatype':('14104','Text',123,1069),'query':('transformers','transformers',115,697)}
LABELS={'code':'Public Notebooks','datasets':'Public Datasets','models':'Public Models','competitions':'Completed Competitions','discussion':'Discussion Posts','writeups':'Public Writeups','benchmarks':'Public Benchmarks','followers':'Followers','qwen-discussion':'Discussions','qwen-code':'Model Notebooks','qwen-competitions':'Competitions'}
FACETS={'datasets':['Owner','Type','Size','License','Tags'],'models':['Owner','Size','Task','Language'],'code':['Owner','Tags','Language'],'discussion':['Post type','Forum','Tags'],'writeups':['Tags','Project','Solution','Hackathon'],'benchmarks':['Owner','Type'],'qwen-code':['Score','Comments'],'qwen-discussion':['Post type']}


def install(app,get_conn):
    def hydrate(conn,record):
        entry=dict(record);entry['meta']=json.loads(entry['meta']);href=entry['href']
        if g.guest:entry.update(saved=0,voted=0,owned=0)
        target='/public/entry/'+str(entry['id'])
        if href==QWEN:target=CARD
        elif href=='/models/qwen-lm/qwen-3':target=href+'/Transformers/14b-base/1'
        elif href=='/models/qwen-lm/qwen-3-embedding':target=href+'/Transformers/8b/1'
        elif href and conn.execute('SELECT 1 FROM wb_catalog WHERE href=? UNION SELECT 1 FROM code_books WHERE path=?',(href,href)).fetchone():target=href
        elif entry['section']=='followers':target=href
        entry['target']=target
        text=' '.join(entry['meta']);attributes={}
        if href:attributes['Owner']=href.strip('/').split('/')[1] if href.count('/')>1 else href[1:]
        size=re.search(r'([\d.]+) (kB|MB|GB|TB)',text,re.I)
        if size:attributes['Size']=size[2].upper()
        if entry['section']=='discussion':
            attributes['Post type']='Comment' if entry['title'].startswith('Comment on') else 'Topic'
            if len(entry['meta'])>3:attributes['Forum']=entry['meta'][3]
        if entry['section']=='benchmarks':attributes['Type']=text.split()[0]
        if entry['section']=='writeups':attributes['Hackathon']='Hackathon Writeup'
        if 'Score:' in text:attributes['Score']='With score'
        if 'comments' in text:attributes['Comments']='With comments' if not re.search(r'\b0 comments',text) else 'No comments'
        if entry['section']=='datasets':
            details=conn.execute('SELECT details FROM wb_catalog WHERE href=?',(href,)).fetchone()
            if details:
                detail=json.loads(details[0]);attributes['License']=detail.get('license','');attributes['Tags']=detail.get('tags',[]);attributes['Type']='Image' if 'Image' in attributes['Tags'] else 'CSV'
        entry['attributes']=attributes
        return entry

    def directory(conn,section):
        entries=[hydrate(conn,row) for row in conn.execute('SELECT * FROM directory_entries WHERE section=? ORDER BY position,id',(section,))]
        facets={}
        if section in RESULTS:
            facets.update({name:[] for name in ['Framework','Publisher','Language','License','Size','Usability Rating','Fine Tunable']})
        for label in FACETS.get(section,[]):
            values=set()
            for entry in entries:
                value=entry['attributes'].get(label)
                if value:values.update(value if isinstance(value,list) else [value])
            facets[label]=sorted(values)
        return dict(listing=section,directory_rows=entries,heading=LABELS.get(section,''),facets=facets,
                    watching=not g.guest and bool(conn.execute('SELECT 1 FROM directory_subscriptions WHERE section=?',(section,)).fetchone()))

    @app.before_request
    def directory_state():
        if request.method not in ('GET','HEAD'):return
        if request.path=='/models':
            for key,(value,label,total,variations) in RESULTS.items():
                if request.args.get(key,'').strip().casefold()==value:
                    with closing(get_conn()) as conn:
                        hero=conn.execute("SELECT image FROM wb_art WHERE kind='models'").fetchone()[0]
                        return render_template('model_results.html',kind='models',active_nav='models',hero=hero,selected=label,total=total,variations=variations,**directory(conn,key))
        if request.path=='/deeplumiere' and request.args.get('tab','').lower() in PROFILE:
            return redirect('/deeplumiere/'+request.args['tab'].lower())

    @app.get('/deeplumiere/<any(competitions,datasets,models,code,discussion,writeups,benchmarks,followers):section>')
    def profile_directory(section):
        with closing(get_conn()) as conn:
            profile=json.loads(conn.execute("SELECT payload FROM competition_resources WHERE path='/deeplumiere'").fetchone()[0])
            followed=not g.guest and bool(conn.execute("SELECT 1 FROM ca_profile_follows WHERE handle='deeplumiere'").fetchone())
            return render_template('deeplumiere_member.html',page=profile,followed=followed,tab=section.title(),**directory(conn,section))

    @app.get(QWEN)
    def qwen_card():return redirect(CARD)

    @app.get(QWEN+'/<any(code,discussion,competitions):section>')
    def qwen_browser(section):
        with closing(get_conn()) as conn:
            item=conn.execute('SELECT * FROM wc_variants WHERE path=?',(CARD,)).fetchone()
            info=json.loads(item['contents']);info.update(json.loads(conn.execute('SELECT payload FROM wc_model_details WHERE path=?',(CARD,)).fetchone()[0]))
            return render_template('qwen_browser.html',item=item,info=info,title=item['title'],active_nav='models',**directory(conn,'qwen-'+section))

    @app.get('/public/entry/<int:entry_id>')
    def public_entry(entry_id):
        with closing(get_conn()) as conn:
            row=conn.execute('SELECT * FROM directory_entries WHERE id=?',(entry_id,)).fetchone()
            if not row:abort(404)
            return render_template('directory_entry.html',entry=hydrate(conn,row))

    def member_summary():
        with closing(get_conn()) as conn:
            row=conn.execute("SELECT * FROM directory_entries WHERE section='followers' AND href=?",(request.path,)).fetchone()
            if not row:abort(404)
            return render_template('directory_entry.html',entry=hydrate(conn,row))

    with closing(get_conn()) as conn:
        for record in conn.execute("SELECT href FROM directory_entries WHERE section='followers'"):
            if re.fullmatch(r'/[\w-]+',record[0]):app.add_url_rule(record[0],view_func=member_summary)

    @app.post('/api/directory/<action>')
    def directory_action(action):
        with closing(get_conn()) as conn,conn:
            if action=='follow':
                section='qwen-discussion'
                active=not conn.execute('DELETE FROM directory_subscriptions WHERE section=?',(section,)).rowcount
                if active:conn.execute('INSERT INTO directory_subscriptions VALUES(?)',(section,))
                return jsonify(active=active)
            if action=='topic':
                title=request.form.get('title','').strip();body=request.form.get('body','').strip()
                if not title or not body:abort(400)
                entry=conn.execute("INSERT INTO directory_entries(section,position,title,meta,href,icon,image,votes,owned) VALUES('qwen-discussion',-1,?,?,'','forum','/static/shared/avatar.svg',0,1)",(title[:160],json.dumps(['Jordan Chen · just now',body[:12000]])))
                return redirect('/public/entry/'+str(entry.lastrowid),303)
            column={'vote':'voted','save':'saved'}.get(action)
            if not column:abort(404)
            entry_id=request.form.get('id',type=int)
            row=conn.execute('SELECT * FROM directory_entries WHERE id=?',(entry_id,)).fetchone()
            if not row:abort(404)
            active=not row[column]
            if row['href']:conn.execute(f'UPDATE directory_entries SET {column}=? WHERE href=?',(active,row['href']))
            else:conn.execute(f'UPDATE directory_entries SET {column}=? WHERE id=?',(active,entry_id))
            return jsonify(active=active)
