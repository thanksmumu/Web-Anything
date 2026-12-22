from contextlib import closing
from flask import redirect, render_template, request, url_for


def install(app, get_conn):
    @app.route('/mynotes/home', methods=['GET','POST'])
    def personal_notes():
        tab = request.args.get('tab','owned')
        selected = request.args.get('tag','')
        query = request.args.get('q','').strip()
        with closing(get_conn()) as conn, conn:
            def preference(key, value):
                conn.execute('INSERT OR REPLACE INTO zoom_shard_preferences(name,value) VALUES (?,?)',
                             ('mynotes:'+key,value))

            if request.method == 'POST':
                action = request.form.get('action')
                number = request.form.get('id',type=int)
                tag = request.form.get('tag','').strip()[:40]
                if action=='tag' and tag:
                    preference('tag:'+tag,tag)
                    return redirect(url_for('personal_notes',tag=tag))
                if action=='settings':
                    preference('sort','title' if request.form.get('sort')=='title' else 'recent')
                if action in ('starred','trashed'):
                    conn.execute(f'UPDATE zoom_materials SET {action}=1-{action} WHERE id=? AND kind=?',(number,'notes'))
                if action=='save':
                    values = (request.form.get('title','').strip()[:180] or 'Untitled',
                              request.form.get('content','')[:50000],app.config['BASELINE_DATE'])
                    if number:
                        conn.execute("UPDATE zoom_materials SET title=?,content=?,day=? WHERE id=? AND kind='notes'",(*values,number))
                    else:
                        number=conn.execute("INSERT INTO zoom_materials(title,content,day,kind) VALUES(?,?,?,'notes')",values).lastrowid
                    preference('note:'+str(number),tag)
                    return redirect(url_for('personal_notes'))
                return redirect(request.full_path)
            prefs=dict(conn.execute("SELECT substr(name,9),value FROM zoom_shard_preferences WHERE name LIKE 'mynotes:%'"))
            tags=sorted(value for key,value in prefs.items() if key.startswith('tag:'))
            notes=conn.execute("SELECT * FROM zoom_materials WHERE kind='notes' ORDER BY id DESC").fetchall()
            editing=next((note for note in notes if note['id']==request.args.get('edit',type=int)),None)
            visible=[note for note in notes if bool(note['trashed'])==(tab=='trash') and tab!='shared'
                     and (tab!='starred' or note['starred'])
                     and (not selected or prefs.get('note:'+str(note['id']))==selected)
                     and query.casefold() in (note['title']+' '+note['content']).casefold()]
            if prefs.get('sort')=='title':
                visible.sort(key=lambda note:note['title'].casefold())
            return render_template('mynotes.html',tab=tab,tags=tags,notes=visible,query=query,
                                   selected=selected,settings=prefs,editing=editing)
