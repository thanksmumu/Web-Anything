import json
import secrets
from contextlib import closing
from flask import abort, redirect, render_template, request, session


def install(app, get_conn):
    @app.before_request
    def protect_private_routes():
        if session.get('signed_out') and request.path not in ('/api/old/account','/_reset','/api/reset'):
            if request.method not in ('GET','HEAD','OPTIONS'):
                abort(403)
            path = request.path.lower().rstrip('/')
            if path.endswith('/application') and path.startswith('/r/'):
                return redirect('/login/')
            if path in ('/user/'+name+'/'+tab for name in ('demo_redditor','me') for tab in ('saved','upvoted','downvoted','hidden')):
                return render_template('access_denied.html', protected=True)
            if path.startswith(('/chat','/notifications','/submit','/message')) or path=='/user/me' or path.startswith('/user/me/') or path.endswith('/submit') or request.args.get('feed') in ('saved','upvoted','hidden','following'):
                return redirect('/login/')

    @app.get('/developers/apps/<slug>')
    def app_document(slug):
        with closing(get_conn()) as conn:
            record = conn.execute('SELECT * FROM directory_apps WHERE slug=?',(slug,)).fetchone()
            if not record:
                abort(404)
            apps = conn.execute('SELECT * FROM directory_apps WHERE slug<>?',(slug,)).fetchall()
            return render_template('app_document.html', record=record, blocks=json.loads(record['blocks']), apps=apps)

    @app.route('/message/compose',methods=['GET','POST'])
    def compose_mail():
        owner = session.setdefault('r_owner',secrets.token_urlsafe(24))
        recipient = request.values.get('to','')[:80]
        sent = False
        with closing(get_conn()) as conn, conn:
            if request.method=='POST':
                title = request.form.get('subject','').strip()[:100]
                body = request.form.get('body','').strip()[:10000]
                if not recipient or not title or not body:
                    abort(400)
                conn.execute('INSERT INTO mod_mail(owner,recipient,title,body) VALUES(?,?,?,?)',(owner,recipient,title,body))
                sent = True
            return render_template('compose_mail.html',recipient=recipient,sent=sent)
