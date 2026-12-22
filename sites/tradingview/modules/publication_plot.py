import json
from contextlib import closing

from flask import Response, abort, render_template


def install(app,get_conn):
    @app.get('/publications/profile/<int:publication>/chart.svg')
    def profile_plot(publication):
        with closing(get_conn()) as conn:
            row = conn.execute('''SELECT p.title,r.plot FROM profile_ranges r
                                  JOIN wa_publications p ON p.id=r.publication
                                  WHERE r.publication=?''',(publication,)).fetchone()
        if not row:
            abort(404)
        return Response(render_template('profile_plot.svg', title=row[0], **json.loads(row[1])),
                        mimetype='image/svg+xml')

    @app.get('/publications/<key>/chart.svg')
    def publication_chart(key):
        with closing(get_conn()) as conn:
            row = conn.execute('SELECT data FROM publication_series WHERE id=?',(key,)).fetchone()
        if not row:
            abort(404)
        series = json.loads(row[0])
        def ordinate(value):
            return round(series['first']+(series['high']-value)*series['gap']/series['step'],1)
        return Response(render_template('publication_plot.svg', key=key, series=series, ordinate=ordinate),mimetype='image/svg+xml')
