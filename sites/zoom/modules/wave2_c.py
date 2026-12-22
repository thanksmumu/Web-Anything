import csv
import io
import json
from contextlib import closing
from pathlib import Path
from flask import abort, jsonify, render_template, request


def install(app, get_conn):
    vectors = json.loads((Path(app.static_folder) / 'wave2_c/vectors.json').read_text())

    def rows(sql, args=()):
        with closing(get_conn()) as conn:
            return [dict(row) for row in conn.execute(sql, args)]

    def page(template, title, **data):
        options = {row['name']:row['value'] for row in rows('SELECT * FROM workplace_options')}
        return render_template(template+'.html',title=title,vc=vectors, wc_options=options, **data)

    @app.get('/billing')
    @app.get('/billing/discover_more_products')
    def workplace_plans():
        title={'/billing':'套餐管理','/billing/payment':'计费管理','/billing/report':'付款历史记录'}.get(request.path,'了解更多产品')
        return page('billing_plans',title,products=rows('SELECT * FROM workplace_products ORDER BY id'))

    @app.get('/user/personalContact')
    @app.get('/contacts')
    def workplace_people():
        personal = request.path.startswith('/user/')
        return page('user_contacts','个人联系人' if personal else '联系人',personal=personal,
                    people=rows('SELECT * FROM workplace_contacts WHERE team<=? ORDER BY starred DESC,name',(int(not personal),)))

    @app.post('/api/workplace/contact')
    def workplace_contact():
        fields = ('name','email','company','phone','work','mobile','home','fax')
        with closing(get_conn()) as conn, conn:
            if 'csv' in request.files:
                try:
                    upload=request.files['csv'].stream.read(1024*1024+1)
                    if len(upload)>1024*1024:
                        return jsonify(error='文件过大'),400
                    reader=csv.DictReader(io.StringIO(upload.decode('utf-8-sig')))
                    contacts=[]
                    for entry in reader:
                        entry={str(key).lower().strip():(value or '').strip()[:180] for key,value in entry.items() if key}
                        name=entry.get('name') or entry.get('名字和姓氏') or ' '.join((entry.get('first name',''),entry.get('last name',''))).strip()
                        if name:
                            contacts.append((name,entry.get('email') or entry.get('电子邮件'),entry.get('company') or request.form.get('group'),entry.get('phone')))
                except (UnicodeError,csv.Error):
                    return jsonify(error='请选择 UTF-8 CSV 文件'),400
                if not contacts:
                    return jsonify(error='未找到联系人，请下载CSV示例'),400
                conn.executemany('INSERT INTO workplace_contacts(name,email,company,phone) VALUES(?,?,?,?)',contacts)
            else:
                values=[request.form.get(field,'').strip()[:180] for field in fields]
                if not values[0]:
                    return jsonify(error='请输入名字和姓氏'),400
                if request.form.get('id'):
                    conn.execute('UPDATE workplace_contacts SET name=?,email=?,company=?,phone=?,work=?,mobile=?,home=?,fax=? WHERE id=?',values+[request.form['id']])
                else:
                    conn.execute('INSERT INTO workplace_contacts(name,email,company,phone,work,mobile,home,fax) VALUES(?,?,?,?,?,?,?,?)',values)
        return jsonify(ok=True)

    @app.get('/recording')
    @app.get('/recordings')
    @app.get('/wc/recordings')
    @app.get('/recordings/<int:record_id>')
    @app.get('/user/meeting/summary')
    def workplace_files(record_id=None):
        summary=request.path=='/user/meeting/summary'
        tab=request.args.get('tab','mine')
        query=request.args.get('q','').strip()[:150]
        args=[int(tab=='trash'),query,request.args.get('start') or '0000',request.args.get('end') or '9999']
        files=rows('''SELECT * FROM workplace_recordings WHERE trash=? AND instr(lower(title||transcript||id),lower(?))>0
                      AND recorded BETWEEN ? AND ? ORDER BY recorded DESC''',args)
        if tab=='shared':
            files=[entry for entry in files if entry['shared']]
        if summary:
            files=rows('''SELECT r.* FROM workplace_recordings r LEFT JOIN workplace_summary_state s ON s.id=CAST(r.id AS TEXT)
                          WHERE r.shared=1 AND r.trash=0 AND coalesce(s.removed,0)=0 AND coalesce(s.trash,0)=?
                          AND instr(lower(r.title||r.summary||r.id),lower(?))>0 AND r.recorded BETWEEN ? AND ?''',args) if tab!='mine' else []
            if tab!='shared' and rows("SELECT name FROM sqlite_master WHERE name='meeting_sessions'"):
                files.extend(rows('''SELECT m.code id,coalesce(z.topic,m.code) title,m.summary,coalesce(z.day,?) recorded,u.display_name host
                          FROM meeting_sessions m JOIN portal_user u ON u.id=1 LEFT JOIN zoom_meetings z ON z.id=m.meeting_id
                          LEFT JOIN workplace_summary_state s ON s.id=m.code
                          WHERE m.summary!='' AND coalesce(s.removed,0)=0 AND coalesce(s.trash,0)=?
                          AND instr(lower(m.code||m.summary||coalesce(z.topic,'')),lower(?))>0
                          AND coalesce(z.day,?) BETWEEN ? AND ?''',(app.config['BASELINE_DATE'],*args[:2],app.config['BASELINE_DATE'],*args[2:])))
        record=next(iter(rows('SELECT * FROM workplace_recordings WHERE id=?',(record_id,))),None)
        if record_id and not record:
            abort(404)
        return page('recording_library','摘要' if summary else '录制文件',summary=summary,tab=tab,query=query,files=files,record=record)

    @app.get('/refer')
    def workplace_refer():
        return page('refer_program','推荐计划')

    @app.get('/mypartnerportal/s/login')
    def workplace_partner():
        return page('mypartnerportal_gate','Zoom Partner Portal')

    hub_views={'/hub/recent':'所有文件','/hub/meetings':'所有会议资产','/hub/mine/recording':'录制文件',
               '/hub/mine/summary':'摘要','/hub/trash':'废纸篓','/hub/spaces':'共享文件夹','/hub/space/my-docs':'我的文件'}

    file_kinds = ('board', 'diagram', 'folder')
    mate_kinds = ('task', 'automation', 'project')

    def hub_files():
        stamp = app.config['BASELINE_DATE']
        files = [dict(item, href='/hub/home?item='+str(item['id']), location='Zoom Hub', stamp=stamp)
                 for item in rows('SELECT * FROM workplace_items WHERE kind IN (?,?,?) ORDER BY id DESC', file_kinds)]
        files.extend(dict(item, href='/docs/file/'+str(item['id']), kind='canvas', location='Canvas', stamp=stamp)
                     for item in rows('SELECT id,title,body AS content,starred,trashed AS trash FROM canvas_files ORDER BY revision DESC,id DESC'))
        return files

    @app.get('/hub/recent')
    @app.get('/hub/meetings')
    @app.get('/hub/mine/recording')
    @app.get('/hub/mine/summary')
    @app.get('/hub/trash')
    @app.get('/hub/spaces')
    @app.get('/hub/space/my-docs')
    def hub_library():
        view=hub_views[request.path]
        term=request.args.get('q','').strip().lower()
        scope=request.args.get('scope','recent')
        kind=request.args.get('kind','')
        trash=int(view=='废纸篓')
        resources=[]
        items=hub_files()
        if view in ('所有文件','我的文件','废纸篓','共享文件夹'):
            resources=[item for item in items if item['trash']==trash and (view!='共享文件夹' or item['kind']=='folder')]
        if view in ('所有会议资产','录制文件','摘要','废纸篓'):
            for item in rows('SELECT * FROM workplace_recordings WHERE trash=? ORDER BY recorded DESC',(trash,)):
                if view=='摘要' and not item['summary']:
                    continue
                destination='/hub/mine/summary?detail=' if view=='摘要' else '/recordings/'
                resources.append(dict(item,href=destination+str(item['id']),kind='recording',location='Summaries' if view=='摘要' else 'Recordings',stamp=item['recorded'][:10]))
        if view=='摘要' and request.args.get('detail'):
            selected=next((item for item in resources if str(item['id'])==request.args['detail']),None)
            if selected:
                return page('hub_assets','Zoom Hub',items=items,library=view,resources=resources,scope=scope,selected_summary=selected)
        if trash and request.args.get('group')=='recordings':
            resources=[item for item in resources if item['kind']=='recording']
        if trash and request.args.get('group')=='files':
            resources=[item for item in resources if item['kind']!='recording']
        visible=[item for item in resources if term in item['title'].lower() and (not kind or item['kind']==kind)
                 and (scope!='starred' or item.get('starred')) and (scope!='shared' or item.get('shared'))
                 and (not request.args.get('date') or item['stamp']==request.args['date'])]
        surface='hub_assets' if view in ('所有会议资产','录制文件','摘要') else 'hub_collections'
        return page(surface,'Zoom Hub',items=items,library=view,resources=visible,scope=scope)

    @app.get('/ai')
    @app.get('/hub/home')
    @app.get('/app/wb')
    @app.get('/us05whiteboard/wb/dashboard')
    def workplace_apps():
        template,title={'/ai':('ai_mate','ZoomMate | Your AI Teammate'),'/hub/home':('hub_home','主页 - Zoom Hub'),
                        '/app/wb':('us05whiteboard_dashboard','Zoom白板'),
                        '/us05whiteboard/wb/dashboard':('us05whiteboard_dashboard','Zoom Whiteboard')}[request.path]
        if template=='hub_home':
            items=hub_files()
        else:
            kinds=mate_kinds if template=='ai_mate' else ('board','diagram','project')
            items=rows('SELECT * FROM workplace_items WHERE kind IN (?,?,?) ORDER BY id DESC',kinds)
        selected=next((item for item in items if item['kind']!='canvas' and not item['trash'] and str(item['id'])==request.args.get('item')),None)
        return page(template,title,items=items,selected=selected,prompts=rows('SELECT * FROM workplace_prompts ORDER BY id'))

    @app.post('/api/workplace/action')
    def workplace_action():
        form=request.form
        action=form.get('action')
        key=form.get('id')
        with closing(get_conn()) as conn, conn:
            if action=='dismiss' and key in ('cookie','cards','promo','quota'):
                conn.execute("INSERT OR REPLACE INTO workplace_options VALUES(?,'hidden')",(key,))
            elif action=='summary-trash' and key:
                conn.execute('''INSERT INTO workplace_summary_state(id,trash) VALUES(?,1)
                                ON CONFLICT(id) DO UPDATE SET trash=1-trash''',(key,))
            elif action=='summary-delete' and key:
                conn.execute('UPDATE workplace_summary_state SET removed=1 WHERE id=? AND trash=1',(key,))
            elif action in ('create','save','mate-save'):
                kind=form.get('kind')
                title=form.get('title','').strip()[:200]
                content=form.get('content','')[:30000]
                if not title or kind not in ('board','project','task','automation','folder','feedback','diagram'):
                    return jsonify(error='请输入名称'),400
                if action=='create':
                    if kind in ('board','diagram') and conn.execute("SELECT count(*) FROM workplace_items WHERE kind IN ('board','diagram') AND trash=0").fetchone()[0]>=3:
                        return jsonify(error='最多可以创建3个白板。'),400
                    key=conn.execute('INSERT INTO workplace_items(kind,title,content) VALUES(?,?,?)',(kind,title,content)).lastrowid
                else:
                    allowed=mate_kinds if action=='mate-save' else file_kinds+('project',)
                    if kind not in allowed or not conn.execute('UPDATE workplace_items SET title=?,content=? WHERE id=? AND kind=? AND trash=0',(title,content,key,kind)).rowcount:
                        abort(400)
            elif action in ('canvas-star','canvas-trash'):
                column='starred' if action=='canvas-star' else 'trashed'
                if not conn.execute(f'UPDATE canvas_files SET {column}=1-{column} WHERE id=?',(key,)).rowcount:
                    abort(400)
            elif action in ('star','trash','delete','mate-star','mate-trash','mate-delete'):
                allowed=mate_kinds if action.startswith('mate-') else file_kinds
                statement={'star':'UPDATE workplace_items SET starred=1-starred WHERE trash=0 AND ',
                           'trash':'UPDATE workplace_items SET trash=1-trash WHERE ',
                           'delete':'DELETE FROM workplace_items WHERE trash=1 AND '}[action.split('-')[-1]]
                if not conn.execute(statement+'id=? AND kind IN (?,?,?)',(key,*allowed)).rowcount:
                    abort(400)
            else:
                sql={'share':'UPDATE workplace_recordings SET shared=1-shared WHERE id=?',
                     'rec-trash':'UPDATE workplace_recordings SET trash=1-trash WHERE id=?','rec-delete':'DELETE FROM workplace_recordings WHERE id=? AND trash=1',
                     'favorite':'UPDATE workplace_contacts SET starred=1-starred WHERE id=?','remove':'DELETE FROM workplace_contacts WHERE id=?'}.get(action)
                if not sql or not conn.execute(sql,(key,)).rowcount:
                    abort(400)
        return jsonify(ok=True,id=key)
