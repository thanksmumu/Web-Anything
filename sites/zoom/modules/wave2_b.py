import json
from contextlib import closing
from datetime import date, datetime, timedelta
from calendar import monthrange
from pathlib import Path

from flask import abort, jsonify, redirect, render_template, request, url_for
from db import load_site_config


def install(app, get_conn):
    assets = Path(app.static_folder) / 'wave2_b'
    icons = json.loads((assets / 'icons.json').read_text(encoding='utf-8'))
    clock = datetime.fromisoformat(load_site_config()['baseline_clock'])
    today = clock.date().isoformat()

    def rows(query, args=()):
        with closing(get_conn()) as conn:
            return [dict(item) for item in conn.execute(query, args)]

    def write(query, args=()):
        with closing(get_conn()) as conn, conn:
            return conn.execute(query, args).lastrowid

    def page(template, title, **data):
        preferences = {row['name']:row['value'] for row in rows('SELECT * FROM zoom_shard_preferences')}
        return render_template(template+'.html', title=title, vectors=icons, options=preferences,
                               today=today, has_image=lambda name:(assets/name).is_file(), **data)

    @app.post('/api/wave2-b/preference')
    def zoom_b_preference():
        value = '1' if request.form.get('value') == '1' else '0'
        write('UPDATE zoom_shard_preferences SET value=? WHERE name=?',(value, request.form.get('name')))
        return jsonify(ok=True)

    def meeting_by_id(number):
        matches = rows('SELECT * FROM zoom_meetings WHERE id=?',(number,))
        return matches[0] if matches else abort(404)

    def attachments(item):
        selected = json.loads(item['preferences'])
        resources = []
        if selected.get('document'):
            resources.extend(rows("SELECT title,'/docs/file/'||id AS href FROM canvas_files WHERE id=? AND trashed=0", (selected['document'],)))
        if selected.get('board'):
            resources.extend(rows("SELECT title,'/us05whiteboard/wb/dashboard?item='||id AS href FROM workplace_items WHERE id=? AND kind IN ('board','diagram') AND trash=0", (selected['board'],)))
        return resources

    @app.get('/meeting')
    @app.get('/wc/meetings')
    def b_meetings():
        tab = request.args.get('tab','upcoming')
        meetings = rows('SELECT * FROM zoom_meetings ORDER BY day,start')
        for item in meetings:
            if item['status']=='upcoming' and item['day']<today and not item['recurring']:
                item['status']='previous'
        if tab=='files':
            visible = [dict(item,resource=resource) for item in meetings for resource in attachments(item)]
        else:
            visible = [item for item in meetings if item['status']==tab or (tab=='templates' and item['template'])]
        offset = {'previous': -3, 'files': -1}.get(tab, 0)
        year, month = divmod(clock.year * 12 + clock.month - 1 + offset, 12)
        first = date(year, month + 1, min(clock.day, monthrange(year, month + 1)[1]))
        last = clock.date() - timedelta(days=int(tab == 'previous'))
        return page('meeting_index','会议',tab=tab,meetings=visible,
                    range_start=first.isoformat() if offset else '', range_end=last.isoformat() if offset else '')

    @app.route('/meeting/schedule', methods=['GET','POST'])
    def b_schedule():
        number = request.args.get('edit', type=int)
        if request.args.get('personal')=='1' and not number:
            personal = rows("SELECT id FROM zoom_meetings WHERE personal=1 AND status='upcoming' ORDER BY id DESC LIMIT 1")
            if personal:
                number = personal[0]['id']
        source = number or request.args.get('template',type=int)
        try:
            selected_day = date.fromisoformat(request.args.get('day',today)).isoformat()
        except ValueError:
            selected_day = today
        meeting = meeting_by_id(source) if source else dict(topic='我的会议',day=selected_day,start='10:00',minutes=30,
            timezone='(GMT+08:00) 北京，上海',passcode='682491',waiting=1,personal=request.args.get('personal')=='1')
        if request.method=='POST':
            form = request.form
            try:
                day = date.fromisoformat(form['day'].replace('/','-')).isoformat()
                time = datetime.strptime(form['time']+' '+form['period'],'%I:%M %p').strftime('%H:%M')
                duration = int(form['hours'])*60+int(form['minutes'])
            except ValueError:
                abort(400)
            if not form['topic'].strip() or not 1<=duration<=1440 or (not number and day < today):
                abort(400)
            fields = dict(topic=form['topic'].strip()[:200],day=day,start=time,minutes=duration,
                recurring=form.get('repeat','') if 'recurring' in form else '',passcode=form.get('passcode','')[:24],
                waiting=int('waiting' in form),invitees=form.get('invitees','')[:3000],description=form.get('description','')[:5000],
                timezone=form['timezone'],personal=int(form.get('personal')=='1'),
                preferences=json.dumps({key:form.get(key,'')[:120] for key in (
                    'encryption','ai','questions','auto_summary','notes','audience','chat','host_video',
                    'guest_video','interpretation','early','mute','document','board','workflow')},ensure_ascii=False))
            with closing(get_conn()) as conn, conn:
                if number:
                    conn.execute('UPDATE zoom_meetings SET '+','.join(key+'=:'+key for key in fields)+' WHERE id=:id',dict(fields,id=number))
                else:
                    number = conn.execute('SELECT coalesce(max(id),83124560000)+1 FROM zoom_meetings').fetchone()[0]
                    conn.execute('INSERT INTO zoom_meetings(id,'+','.join(fields)+') VALUES(:id,:'+ ',:'.join(fields)+')',dict(fields,id=number))
            return redirect(url_for('b_meeting_detail',number=number))
        return page('meeting_schedule','编辑会议' if number else '安排会议',meeting=meeting,
                    templates=rows('SELECT * FROM zoom_meetings WHERE template=1'),hour=int(meeting['start'][:2]),
                    documents=rows('SELECT id,title FROM canvas_files WHERE trashed=0 ORDER BY id DESC'),
                    boards=rows("SELECT id,title FROM workplace_items WHERE kind IN ('board','diagram') AND trash=0 ORDER BY id DESC"),
                    settings=json.loads(meeting.get('preferences','{}')))

    @app.route('/meeting/<int:number>',methods=['GET','POST'])
    def b_meeting_detail(number):
        item = meeting_by_id(number)
        if request.method=='POST':
            action = request.form.get('action')
            if action=='delete':
                write('DELETE FROM zoom_meetings WHERE id=?',(number,))
                return redirect('/meeting')
            if action=='template':
                write('UPDATE zoom_meetings SET template=1-template WHERE id=?',(number,))
                return redirect('/meeting?tab=templates')
        return page('meeting_detail',item['topic'],item=item,resources=attachments(item))

    @app.get('/personal-devices')
    def b_devices():
        return page('personal_devices_index','个人设备')

    @app.get('/investors')
    def b_investors():
        return page('investors_index','投资者关系')

    @app.route('/clips',methods=['GET','POST'])
    @app.route('/clips/library',methods=['GET','POST'])
    def b_clips():
        if request.method=='POST':
            message = request.form.get('feedback','').strip()[:2000]
            if message:
                write("INSERT INTO zoom_materials(kind,content,day) VALUES('feedback',?,?)",(message,today))
            return redirect('/clips/library?sent=1')
        labels = ['通知','最近','我的剪辑','我的播放列表','已与我共享','已加星标','废纸篓']
        tab = request.args.get('tab',1,type=int)
        return page('clips_library',labels[tab] if 0<=tab<len(labels) else labels[1],labels=labels,tab=tab)

    @app.route('/notes',methods=['GET','POST'])
    @app.route('/slides',methods=['GET','POST'])
    def b_materials():
        kind = request.path.strip('/')
        if request.method=='POST':
            form = request.form
            number = form.get('id',type=int)
            action = form.get('action')
            if action in ('starred','trashed'):
                write(f'UPDATE zoom_materials SET {action}=1-{action} WHERE id=? AND kind=?',(number,kind))
            elif action=='remove':
                write('DELETE FROM zoom_materials WHERE id=? AND kind=? AND trashed=1',(number,kind))
            else:
                args = (form.get('title','').strip()[:180] or '无标题',form.get('content','')[:50000],today,kind)
                if number:
                    write('UPDATE zoom_materials SET title=?,content=?,day=? WHERE kind=? AND id=?',(*args,number))
                else:
                    write('INSERT INTO zoom_materials(title,content,day,kind) VALUES(?,?,?,?)',args)
            return redirect(request.full_path)
        return page(kind+'_index','笔记' if kind=='notes' else '幻灯片',kind=kind,
            tab=request.args.get('tab','mine'),classic=request.args.get('mode')=='classic',
            materials=rows('SELECT * FROM zoom_materials WHERE kind=? ORDER BY id DESC',(kind,)),
            themes=rows('SELECT * FROM zoom_presentations'))

    @app.route('/marketplace',methods=['GET','POST'])
    @app.route('/learning/learn/public/catalog/view/214',methods=['GET','POST'])
    @app.route('/learning/learn',methods=['GET','POST'])
    def b_catalog():
        market = request.path=='/marketplace'
        table, flag = ('zoom_apps','installed') if market else ('zoom_courses','saved')
        number = request.values.get('id',type=int)
        if request.method=='POST':
            write(f'UPDATE {table} SET {flag}=1-{flag} WHERE title=(SELECT title FROM {table} WHERE id=?)',(number,))
            return redirect(request.full_path)
        section = 'Zoom Workplace Administration' if request.path.endswith('/view/214') else request.args.get('section','')
        query = request.args.get('q','').strip().lower()
        groups = {}
        entries = rows(f'SELECT * FROM {table} ORDER BY id')
        selected = next((item for item in entries if item['id']==number),None)
        for item in entries:
            text = ' '.join(str(value) for value in item.values()).lower()
            if query and query not in text:
                continue
            if section=='My library' and not item[flag]:
                continue
            phrase = {'AI Apps':'ai ', 'Apps for Zoom Chat':'chat','Customer Experience':'customer',
                      'Zoom Meetings':'meeting','Zoom Webinars':'webinar','Zoom Chat':'chat',
                      'Zoom Phone':'phone','Broadcasting & Streaming':'stream','Business System Integrator':'integrat',
                      'Carrier Provider Exchange':'provider','Zoom Contact Center':'contact center'}.get(section,section.lower())
            if section and section not in (item['section'],'My library') and phrase not in text:
                continue
            groups.setdefault(item['section'],[]).append(item)
        return page('marketplace_index' if market else 'learning_index','Marketplace' if market else 'Zoom Learning Center',
                    groups=groups,section=section,query=query,selected=selected,promos=rows('SELECT * FROM zoom_promos'),
                    sections=list(dict.fromkeys(item['section'] for item in entries)))
