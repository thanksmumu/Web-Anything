import json
from pathlib import Path


def apply_seed(conn):
    assets = json.loads((Path(__file__).resolve().parents[1]/'asset-manifest.json').read_text())
    animation = next(asset['path'] for asset in assets if asset.get('url')=='https://i.redd.it/b6u2a4ppqoeh1.gif')
    markup = conn.execute('SELECT markup FROM r_formats WHERE id=?',('oyzq6n8',)).fetchone()[0]
    markup = markup.split('<a href=')[0] + f'<a href="/{animation}"><img src="/{animation}" width="240" height="134" style="max-width:100%;object-fit:cover;border-radius:8px" alt="GIF"></a>'
    conn.execute('UPDATE r_formats SET markup=? WHERE id=?',(markup,'oyzq6n8'))
    handle = 'cedar_sketchbook'
    wave = conn.execute('SELECT wave FROM u_profiles WHERE name=?',('demo_redditor',)).fetchone()[0]
    cover = json.loads(conn.execute('SELECT metadata FROM r_subs WHERE name=?',('GamesOnReddit',)).fetchone()[0])['banner']
    metadata = dict(avatar=wave,banner=cover,karma='428',count=2,tenure='5 年',
                    trophies=[['/static/wave2_b/290d6adc0a33219668e77d0f.png','五年俱乐部'],
                              ['/static/wave2_b/40040209dfff830b10c35415.png','已验证电子邮件']])
    conn.execute('INSERT INTO u_profiles(name,display,bio,metadata,wave) VALUES(?,?,?,?,?)',
                 (handle,'Cedar','',json.dumps(metadata),wave))
    for index,(post_id,body) in enumerate((
            ('1qw60vu','I finally got a little pencil puzzle working. The part I struggled with was keeping the board legible on a phone.'),
            ('1xxtivv','I would check the clearance between the front fans and the end of the card before ordering. My case was a few millimeters short.'))):
        post = conn.execute('SELECT title,community,url,icon FROM posts JOIN communities ON community=name WHERE id=?',(post_id,)).fetchone()
        identifier = 'cedar_reply_'+str(index)
        created = '2026-12-1'+str(5-index)+'T12:00:00'
        conn.execute('INSERT INTO comments(id,author,post_id,parent_id,body,created,age,score) VALUES(?,?,?,?,?,?,?,?)',
                     (identifier,handle,post_id,'',body,created,str(index+1)+'天前',4-index))
        conn.execute('''INSERT INTO u_replies(id,author,post_id,parent,title,community,body,score,age,created,url,icon,responding,position)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                     (identifier,handle,post_id,'',post[0],post[1],body,4-index,str(index+1)+'天前',created,
                      '/r/'+post[1]+'/comments/'+post_id+'/comment/'+identifier+'/',post[3],'',index))
