from contextlib import closing
from urllib.parse import urlsplit

from flask import abort, redirect, render_template, request


def install(app, get_conn):
    @app.get('/settings/account')
    def account_settings():
        return redirect('/settings')

    @app.before_request
    def normalized_model():
        if request.path.startswith('/models/') and request.path.endswith('/') and request.method in ('GET','HEAD'):
            return redirect(request.path.rstrip('/'), 308)

    @app.get('/models/qwen-lm/<any("qwen-3","qwen-3-embedding"):slug>')
    def qwen_family(slug):
        with closing(get_conn()) as conn:
            record = conn.execute('SELECT path FROM wc_variants WHERE instr(path,?)=1 ORDER BY path LIMIT 1', (request.path+'/',)).fetchone()
        if not record:
            abort(404)
        return redirect(record['path'])

    @app.get('/<handle>/following')
    def followed_accounts(handle):
        if handle in ('deeplumiere', 'demo_kaggler'):
            return redirect('/'+handle+'?tab=Following')
        with closing(get_conn()) as conn:
            member = conn.execute('SELECT display_name FROM public_authors WHERE handle=?', (handle,)).fetchone()
        if not member:
            abort(404)
        return render_template('linked_content.html',title=member['display_name'],subtitle='Following',back='/'+handle)

    @app.get('/<author>/d/<owner>/<dataset>/<slug>/code')
    def legacy_notebook(author, owner, dataset, slug):
        notebook = '/code/'+author+'/'+slug
        with closing(get_conn()) as conn:
            if conn.execute('SELECT 1 FROM code_books WHERE path=?',(notebook,)).fetchone():
                return redirect(notebook)
            siblings = conn.execute('SELECT title,path href FROM code_books WHERE instr(lower(meta),?)>0',('/datasets/'+owner+'/'+dataset,)).fetchall()
        return render_template('linked_content.html', title=slug.replace('-', ' ').title(), subtitle=author+' · '+owner+'/'+dataset, rows=siblings, heading='Related notebooks', unavailable=True)

    @app.get('/code/<author>/code/deleted/<int:identifier>')
    def deleted_notebook(author, identifier):
        return render_template('linked_content.html',title='Notebook deleted',subtitle=author,back='/'+author+'/code',unavailable=True)

    @app.get('/oembed/kernel')
    def notebook_embed():
        path = urlsplit(request.args.get('url','')).path
        with closing(get_conn()) as conn:
            if conn.execute('SELECT 1 FROM code_books WHERE path=? AND path LIKE ? AND path NOT LIKE ?', (path,'/code/%','/code/demo_kaggler/%')).fetchone():
                return redirect(path)
        return render_template('linked_content.html',title='Embed a notebook',heading='Notebook URL',embed=True)

    @app.get('/organizations/qwen-lm')
    @app.get('/organizations/qwen-lm/models')
    def qwen_organization():
        with closing(get_conn()) as conn:
            rows=conn.execute("""SELECT title,href,json_extract(details,'$.description') description,json_extract(details,'$.icon') image
                FROM wb_catalog WHERE href LIKE '/models/qwen-lm/%' ORDER BY votes DESC""").fetchall()
        return render_template('linked_content.html',title='Qwen',subtitle='qwen-lm',image=rows[0]['image'],heading='Models',rows=rows)
