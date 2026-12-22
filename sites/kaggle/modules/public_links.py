from contextlib import closing

from flask import abort, redirect, render_template


def install(app, get_conn):
    @app.get('/kernels/fork-version/<int:version_id>')
    def fork_version(version_id):
        with closing(get_conn()) as conn:
            book = conn.execute('SELECT path FROM notebook_forks WHERE version_id=?', (version_id,)).fetchone()
        if not book:
            abort(404)
        return redirect(book['path'] + '/edit')

    @app.get('/benchmarks/build')
    def build_benchmark():
        return redirect('/benchmarks?create=true')

    @app.get('/benchmarks/<owner>/<slug>/arena')
    def benchmark_arena(owner, slug):
        with closing(get_conn()) as conn:
            arena = conn.execute("SELECT href FROM wb_catalog WHERE kind='arenas' AND href=?", ('/arenas/'+slug,)).fetchone()
        if not arena:
            abort(404)
        return redirect(arena['href'])

    @app.get('/<handle>')
    def contributor(handle):
        with closing(get_conn()) as conn:
            person = conn.execute('SELECT * FROM public_authors LEFT JOIN ranking_people ON handle=username WHERE handle=?', (handle,)).fetchone()
            if not person:
                abort(404)
            ranks = conn.execute('SELECT * FROM rankings WHERE username=?', (handle,)).fetchall()
            entries = conn.execute('''SELECT path AS href,title,'Code' AS kind FROM code_books WHERE instr(path,?)=1
                UNION SELECT href,title,kind FROM wb_catalog WHERE instr(href,?)=1 OR instr(href,?)=1
                UNION SELECT href,title,'Discussion' FROM wb_topics WHERE author=?''',
                ('/code/'+handle+'/', '/datasets/'+handle+'/', '/models/'+handle+'/', person['display_name'])).fetchall()
        return render_template('author.html', person=person, ranks=ranks, entries=entries)
