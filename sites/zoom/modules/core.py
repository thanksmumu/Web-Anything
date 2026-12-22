from contextlib import closing
from db import load_site_config
from flask import abort, jsonify, render_template, request


def install(app, get_conn):
    config = load_site_config()
    handoffs = {item['href'].partition('?')[0]:item['label'] for item in config['nav_items']}
    for group in [config['account_nav'],*config['admin_nav'].values()]:
        handoffs.update({path:name for name,path in group})
    handoffs.update({'/wc/home':'Zoom Workplace','/wc/chat':'Team Chat','/wc/calendar':'Zoom Calendar',
                     '/zh-cn/join':'加入会议','/zh-cn/test':'测试 Zoom','/meeting/schedule':'安排会议',
                     '/start/videomeeting':'主持会议','/developers':'Zoom Developers',
                     '/developers/support':'开发人员支持','/investors':'投资者','/learning/learn':'Zoom学习中心'})

    @app.before_request
    def uninstalled_portal_link():
        if request.url_rule is None and request.method == 'GET' and request.path in handoffs:
            return portal('boundary.html',handoffs[request.path])

    def portal(template, title, **context):
        with closing(get_conn()) as conn:
            prefs = dict(conn.execute('SELECT * FROM portal_preferences'))
        return render_template(template, title=title, prefs=prefs, **context)

    @app.get('/account')
    def portal_account():
        return portal('account.html', '账户信息')

    @app.get('/legal')
    @app.get('/trust')
    @app.get('/compliance')
    @app.get('/contact-sales')
    @app.get('/privacy')
    @app.get('/terms')
    def portal_external_service():
        labels={'legal':'法律声明','trust':'信任中心','compliance':'合规','contact-sales':'联系销售人员',
                'privacy':'隐私声明','terms':'服务条款'}
        if request.path=='/privacy':
            return portal('privacy_notice.html',labels['privacy'])
        if request.path in ('/trust','/compliance','/legal','/terms'):
            return portal('policies.html',labels[request.path[1:]],labels=labels)
        return portal('boundary.html', labels[request.path[1:]])

    @app.get('/myhome')
    @app.get('/profile')
    def portal_profile():
        return portal('profile.html', '我的个人信息')

    @app.get('/profile/privacy')
    def portal_privacy():
        return portal('privacy.html', '数据与隐私')

    @app.get('/profile/setting')
    @app.get('/search')
    def portal_settings():
        tab = request.args.get('tab', 'Zoom AI')
        query = request.args.get('q', '').strip()[:120]
        with closing(get_conn()) as conn:
            if query:
                rows = conn.execute('''SELECT * FROM portal_settings WHERE instr(lower(title||coalesce(description,'')||coalesce(category,'')),lower(?))>0
                                       ORDER BY id''',(query,)).fetchall()
            else:
                rows = conn.execute('SELECT * FROM portal_settings WHERE tab=? ORDER BY id',(tab,)).fetchall()
        sections = {}
        for row in rows:
            name = (row['tab']+' / ' if query else '') + (row['category'] or tab)
            sections.setdefault(name, []).append(row)
        return portal('settings.html','设置', sections=sections,query=query,tab=tab)

    @app.post('/api/portal/profile')
    def portal_update():
        fields = {'first_name','last_name','display_name','pronouns','job','department','company','location',
                  'phone','timezone','language','date_format','time_format','pmi','host_key'}
        values = {key:value.strip() for key,value in request.form.items() if key in fields}
        if not values or any(len(value)>120 or (not value and key in {'first_name','last_name','display_name'})
                             for key,value in values.items()):
            return jsonify(error='请填写有效信息'),400
        with closing(get_conn()) as conn, conn:
            for key, value in values.items():
                conn.execute(f'UPDATE portal_user SET {key}=? WHERE id=1',(value,))
        return jsonify(ok=True)

    @app.post('/api/portal/preference')
    def portal_preference():
        name = request.form.get('name','')
        value = request.form.get('value','')
        if not value or len(value)>32:
            abort(400)
        with closing(get_conn()) as conn, conn:
            if name.startswith('feature:') and value in ('1','0'):
                feature = name.partition(':')[2]
                aliases = {'17':'163','163':'17','18':'165','165':'18','98':'167','167':'98'}
                result = conn.execute('''UPDATE portal_settings SET enabled=? WHERE enabled IS NOT NULL
                    AND id IN (?,?)''', (value,feature,aliases.get(feature)))
            else:
                result = conn.execute('UPDATE portal_preferences SET value=? WHERE name=?',(value,name))
            if not result.rowcount:
                abort(404)
        return jsonify(ok=True)

    @app.route('/events/eo/<path:event>',methods=['GET','POST'])
    @app.route('/events',methods=['GET','POST'])
    def event_hub(event=None):
        with closing(get_conn()) as conn,conn:
            if request.method=='POST':
                conn.execute("UPDATE portal_preferences SET value=1-value WHERE name='event_follow'")
            follow=conn.execute("SELECT value FROM portal_preferences WHERE name='event_follow'").fetchone()[0]
        if request.method=='POST':
            return jsonify(following=str(follow)=='1')
        return portal('events.html','Zoom Customer Success Events Hub',following=str(follow)=='1')

    @app.get('/careers')
    def careers():
        return portal('careers.html','Zoom Careers - Imagine what you can be')

    @app.get('/zh-cn/download')
    @app.get('/download')
    def download_center():
        return portal('download.html','下载中心')

    @app.get('/service/<string:label>')
    def portal_boundary(label):
        return portal('boundary.html',label)
