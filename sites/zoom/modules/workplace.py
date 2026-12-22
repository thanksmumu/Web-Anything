from calendar import Calendar
from contextlib import closing
from datetime import datetime, date, timedelta
from flask import abort, request, render_template, redirect, url_for
from db import load_site_config


def install(app, get_conn):
    clock = datetime.fromisoformat(load_site_config()['baseline_clock'])

    @app.get('/')
    @app.get('/pricing')
    @app.get('/zh-cn/pricing')
    def public_zoom():
        with closing(get_conn()) as conn:
            return render_template('showcase.html', pricing=request.path!='/',
                products=conn.execute('SELECT * FROM showcase ORDER BY id').fetchall(),
                plans=conn.execute('SELECT * FROM price_plans ORDER BY id').fetchall())

    @app.get('/wc')
    @app.get('/wc/')
    @app.get('/wc/home')
    @app.get('/wc/calendar')
    @app.get('/app/wc/home')
    @app.get('/app/wc/calendar')
    @app.get('/app/wc/meetings')
    def workplace_home():
        try:
            month=date.fromisoformat(request.args.get('month',clock.strftime('%Y-%m'))+'-01')
            previous=(month-timedelta(days=1)).strftime('%Y-%m')
            following=(month+timedelta(days=32)).strftime('%Y-%m')
        except (ValueError,OverflowError):
            return redirect('/wc/calendar')
        with closing(get_conn()) as conn:
            weeks=Calendar().monthdatescalendar(month.year,month.month)
            meetings=[]
            for row in conn.execute('SELECT * FROM zoom_meetings ORDER BY day,start'):
                first=date.fromisoformat(row['day'])
                if row['recurring'] not in ('每天','每周','每月'):
                    if request.path.endswith('calendar') or row['status']=='upcoming':
                        meetings.append(dict(row))
                    continue
                for week in weeks:
                    for day in week:
                        if day < first or (row['recurring']=='每周' and first.weekday()!=day.weekday()):
                            continue
                        if row['recurring']=='每月' and first.day!=day.day:
                            continue
                        meetings.append(dict(row,day=day.isoformat()))
            meetings.sort(key=lambda item:(item['day'],item['start']))
            calendar_view = request.path.endswith(('calendar','meetings'))
            return render_template('calendar.html' if calendar_view else 'dashboard.html',title='Calendar' if calendar_view else 'Home',
                clock=clock, remembered=conn.execute("SELECT value FROM workplace_choices WHERE name='client_start'").fetchone(),
                meetings=meetings,today=clock.date(),month=month,weeks=weeks,
                previous=previous,following=following)

    @app.get('/app/wc/<code>/start')
    def app_preview(code):
        return render_template('client_preview.html',title='Meeting',code=code)

    @app.get('/app/wc/contacts')
    @app.get('/wc/contacts')
    def client_contacts():
        with closing(get_conn()) as conn:
            people = conn.execute('SELECT * FROM workplace_contacts ORDER BY starred DESC,name').fetchall()
            selected = next((person for person in people if person['id']==request.args.get('id',type=int)),None)
            return render_template('client_contacts.html', title='Contacts', people=people, selected=selected)

    @app.route('/app/wc/team-chat',methods=['GET','POST'])
    @app.route('/app/wc/chat',methods=['GET','POST'])
    @app.route('/chat',methods=['GET','POST'])
    @app.route('/wc/chat',methods=['GET','POST'])
    def team_chat():
        thread=request.args.get('thread','channel1')
        with closing(get_conn()) as conn,conn:
            channels=conn.execute('SELECT * FROM team_channels').fetchall()
            contacts=conn.execute('SELECT * FROM workplace_contacts ORDER BY starred DESC,name').fetchall()
            names={f"channel{item['id']}":item['name'] for item in channels}
            names.update({f"dm{item['id']}":item['name'] for item in contacts})
            if thread not in names:
                return redirect('/wc/chat')
            if request.method=='POST':
                body=request.form.get('message','').strip()[:4000]
                parent=request.form.get('reply',type=int)
                if parent is not None and not conn.execute('SELECT 1 FROM comments WHERE id=? AND entity_id=?',(parent,thread)).fetchone():
                    abort(400)
                if body:
                    conn.execute('INSERT INTO comments(entity_id,author,body,parent,stamp) SELECT ?,display_name,?,?,? FROM portal_user WHERE id=1',
                                 (thread,body,parent,clock.strftime('%H:%M')))
                return redirect(url_for('team_chat',thread=thread)+'#latest')
            messages=conn.execute('''SELECT message.*, original.body AS quote FROM comments message
                LEFT JOIN comments original ON original.id=message.parent AND original.entity_id=message.entity_id
                WHERE message.entity_id=? ORDER BY message.id''',(thread,)).fetchall()
            return render_template('team_chat.html',title='团队聊天',thread=thread,channels=channels,
                contacts=contacts,recipient=names[thread],messages=messages)
