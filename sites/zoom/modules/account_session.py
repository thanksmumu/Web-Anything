from contextlib import closing
from secrets import token_hex

from flask import redirect, render_template, request, session


def install(app, get_conn):
    @app.before_request
    def authorize_workspace():
        if request.endpoint in ('static', 'health', 'reset', 'favicon', 'public_zoom', 'public_landing'):
            return
        with closing(get_conn()) as conn, conn:
            if request.method == 'POST':
                conn.execute('BEGIN IMMEDIATE')
            bound = conn.execute("SELECT 1 FROM sqlite_master WHERE name='account_access'").fetchone()
            if bound:
                owner = conn.execute('SELECT owner FROM account_access').fetchone()
                if not owner or owner[0] != session.get('workspace'):
                    session.clear()
                    return render_template('account_boundary.html'), 403
            if 'workspace' not in session:
                session['workspace'] = token_hex(24)
            if not bound and request.method == 'POST':
                conn.execute('CREATE TABLE account_access(owner TEXT PRIMARY KEY)')
                conn.execute('INSERT INTO account_access VALUES(?)', (session['workspace'],))

    @app.get('/zh-cn')
    def public_landing():
        return redirect('/')

    @app.route('/service/将我从所有会话退出登录', methods=['GET', 'POST'])
    @app.post('/account/logout')
    def end_access():
        if request.method == 'GET':
            return render_template('account_boundary.html', confirm=True)
        with closing(get_conn()) as conn, conn:
            conn.execute('DELETE FROM account_access')
        session.clear()
        return redirect('/')
