from contextlib import closing
import json
from flask import render_template, request


def install(app, get_conn):
    @app.get('/explore/')
    def explore():
        category = request.args.get('topic', '')
        with closing(get_conn()) as conn:
            rows = conn.execute('SELECT d.*,c.icon,c.joined FROM discovery d JOIN communities c USING(name) ORDER BY d.rowid').fetchall()
        categories = ('访问量最多 游戏 互联网文化 问答与故事 影视 科技 流行文化 胜地与旅行 商业与金融 体育 教育与职业 新闻与政治 '
                      '时尚与美容 食品与饮料 交通工具 音乐 人文与法律 阅读与写作 家居与园艺 动漫与角色扮演 科学 可收藏品与其他爱好 艺术 健康与幸福 灵异 自然与户外').split()
        groups = {}
        if category == '访问量最多':
            groups[category] = sorted(rows, key=lambda row: float(row['weekly'].rstrip('万')) * (10000 if '万' in row['weekly'] else 1), reverse=True)
        elif category in categories:
            groups[category] = [row for row in rows if row['category']==category]
        else:
            groups['为你推荐'] = rows if request.args.get('more') else rows[:6]
            for topic in ['问答与故事','游戏','互联网文化','艺术','体育','科技','商业与金融','音乐']:
                groups[topic] = [row for row in rows if row['category']==topic]
        return render_template('discovery.html', groups=groups, category=category,
                               categories=categories, explore=True, section='explore')

    @app.get('/search/')
    def search_results():
        query = request.args.get('q','').strip()[:350]
        scope = request.args.get('community','')
        tab = request.args.get('type','all')
        filters = dict(all='全部',posts='帖子',communities='社区',media='媒体',comments='评论',users='个人资料')
        with closing(get_conn()) as conn:
            posts = conn.execute('''SELECT p.*,coalesce(c.icon,u.icon) icon FROM viewer_posts p LEFT JOIN communities c ON c.name=p.community
                LEFT JOIN u_entries u ON u.post_id=p.id LEFT JOIN discovery_posts d ON d.post_id=p.id WHERE NOT hidden AND (?='' OR p.community=? COLLATE NOCASE)
                AND (instr(lower(title||' '||body||' r/'||community||' u/'||author),lower(?))>0 OR (lower(?)='localllama' AND d.kind='search'))
                AND (?!='media' OR image!='') ORDER BY CASE WHEN d.kind='search' THEN d.position ELSE 9999 END,score DESC''',(scope,scope,query,query,tab)).fetchall()
            communities = []
            for row in conn.execute('SELECT c.*,s.metadata FROM communities c JOIN r_subs s USING(name) ORDER BY c.joined DESC,c.rowid'):
                data = json.loads(row['metadata'])
                if (query.casefold()=='localllama' and row['name']=='LocalLLM') or query.casefold() in ('r/'+row['name']+' '+data['description']).casefold():
                    communities.append(dict(row,description=data['description'],weekly=data['stats'][0][0] if data['stats'] else ''))
            comments = conn.execute('''SELECT r.*,p.title,p.community FROM comments r JOIN viewer_posts p ON p.id=r.post_id
                WHERE NOT r.removed AND (?='' OR p.community=? COLLATE NOCASE) AND instr(lower(r.body||' '||r.author),lower(?))>0 ORDER BY r.score DESC''',(scope,scope,query)).fetchall()
            users = conn.execute("SELECT * FROM viewer_profiles WHERE instr(lower('u/'||name||' '||display||' '||bio), lower(?))>0",(query,)).fetchall()
        if query.casefold() == 'localllama':
            communities.sort(key=lambda row: row['name'] != 'LocalLLaMA')
        return render_template('discovery.html', query=query, tab=tab, scope=scope, filters=filters, communities=communities,
                               posts=posts, comments=comments, users=users)
