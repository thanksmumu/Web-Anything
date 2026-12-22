import json
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode

from flask import abort, redirect, render_template, request


def install(app, get_conn):
    root = Path(__file__).parent
    locales = json.loads((root / 'test_locales.json').read_text())
    apps = json.loads((root / 'market_links.json').read_text())

    @app.get('/<lang>/test')
    def translated_test(lang):
        if lang not in locales:
            abort(404)
        return render_template('test_meeting.html', testing=True, locale=lang,
                               copy=locales[lang], languages=locales)

    @app.get('/app/profile')
    def workplace_profile():
        return redirect('/profile')

    @app.get('/app/wc/<int:meeting>/join')
    def expired_meeting(meeting):
        return render_template('expired_meeting.html')

    @app.get('/shophappy')
    @app.get('/portal/developers')
    @app.get('/portal/ai')
    @app.get('/portal/app/wc/<any(home,calendar,contacts):product>')
    @app.get('/portal/app/wc/<int:meeting>/start')
    @app.get('/portal/mypartnerportal/s/login')
    def unavailable_portal_destination(**kwargs):
        lang = request.args.get('lang', 'en')
        if lang not in locales:
            lang = 'en'
        return render_template('portal_missing.html', copy=locales[lang], languages=locales,
                               locale=lang, public_error=True)

    for link in json.loads((root / 'portal_destinations.json').read_text()):
        app.add_url_rule(link, 'portal_destination_'+link, unavailable_portal_destination)

    @app.get('/apps')
    @app.get('/apps/<slug>')
    def app_listing(slug=None):
        if not slug:
            return redirect('/marketplace')
        if slug in apps:
            return redirect('/marketplace?id='+str(apps[slug]))
        return redirect('/marketplace?'+urlencode({'q':slug}))

    @app.get('/learn/public/catalog/view/<int:course>')
    def course_listing(course):
        if course == 214:
            return redirect('/learning/learn/public/catalog/view/214')
        return redirect('/learning/learn?id='+str(course))

    @app.get('/c/<topic>')
    @app.get('/c/<topic>/<item>')
    def developer_forum(topic, item=None):
        if topic=='changelog':
            return redirect('/developers/changelog')
        return render_template('boundary.html', title='Zoom Developer Forum · '+topic.replace('-', ' '))

    @app.get('/user/<any(build,installed,"apps-dashboard"):section>')
    def app_account(section):
        return redirect({'build':'/developers','installed':'/marketplace?section=My+library',
                         'apps-dashboard':'/marketplace'}[section])

    @app.get('/docs/<any("api-reference",api,"meeting-sdk","ai-services",mcp,rtms,integrations,guides,chat,"video-sdk"):section>')
    @app.get('/docs/<any("api-reference",api,"meeting-sdk","ai-services",mcp,rtms,integrations,guides,chat,"video-sdk"):section>/<path:article>')
    def docs_alias(section, article=''):
        if section == 'api-reference':
            section = 'api'
            if article == 'webhook-reference':
                article = 'rest/webhook-reference'
        path = '/developers/docs/'+section+('/'+article if article else '')
        if app.url_map.bind('localhost').test(path):
            return redirect(path)
        term={'guides':'OAuth','chat':'Team Chat','video-sdk':'Video SDK'}.get(section,(article or section).replace('-',' '))
        return redirect('/developers/search?'+urlencode({'term':term}))

    destinations = {'join':'/join', 'download':'/download','pricing':'/pricing','signin':'/myhome',
                    'privacy':'/privacy','terms':'/terms','legal':'/legal','trust':'/trust',
                    'trust/legal-compliance':'/compliance','contactsales':'/contact-sales',
                    'support-plans/developer':'/developers/support','products/online-whiteboard':'/app/wb',
                    'virtual-backgrounds':'/download#backgrounds','cookie-policy':'/privacy'}
    services = ('customer/all','global-services','livedemo','media-kit','support-plans','team','zoom-esg',
                'acceptable-use-guidelines','products/contactcenter/features/virtual-agent',
                'products/contactcenter/features/workforce-engagement-management',
                'marketplace-developer-agreement','signup','zoom-ventures','about','accessibility','contact')

    def localized_link(lang, feature):
        if lang not in locales and lang not in ('en-us','en-gb','pt-br','zh','da'):
            abort(404)
        if feature in destinations:
            return redirect(destinations[feature])
        return render_template('boundary.html', title=feature.split('/')[-1].replace('-', ' ').title())

    for feature in (*destinations, *services):
        app.add_url_rule('/<lang>/'+feature, 'localized_'+feature, localized_link, defaults={'feature':feature})

    @app.get('/blueprints/collections/<slug>')
    def blueprint_collection(slug):
        return redirect('/developers/blueprints?'+urlencode({'topic':slug.title()}))

    @app.get('/blueprints/<slug>')
    def blueprint_detail(slug):
        with closing(get_conn()) as connection:
            row=connection.execute("SELECT position FROM developer_entries WHERE path='blueprints' AND destination=? ORDER BY position LIMIT 1",('/blueprints/'+slug,)).fetchone()
        if row:
            return redirect('/developers/blueprints?item='+str(row[0]))
        return redirect('/developers/blueprints?'+urlencode({'q':slug.replace('-',' ')}))

    @app.get('/error/<int:code>')
    def portal_error(code):
        return unavailable_portal_destination()

    @app.get('/<any('+','.join('"'+locale+'"' for locale in locales)+'):locale>')
    def locale_root(locale):
        return redirect('/?'+urlencode({'lang':locale}))

    services_by_path={'/customer/all':'Zoom Customers','/livedemo':'Request a Demo',
                      '/meeting/rooms':'Zoom Rooms','/new-topic':'Zoom Developer Forum',
                      '/about':'About Zoom','/accessibility':'Accessibility','/login':'Zoom Careers · Sign In',
                      '/dashboard':'Zoom Careers · Dashboard','/feature':'Zoom Features'}
    for path,title in services_by_path.items():
        app.add_url_rule(path,'service_boundary_'+path,lambda name=title: render_template('boundary.html',title=name))

    @app.get('/developers/docs/meeting-sdk/<any(android,ios,macos,web):platform>')
    def platform_guide(platform):
        references={'android':124,'ios':125,'macos':126,'web':128}
        return redirect('/developers/reference/'+str(references[platform]))

    aliases = {'/account/integration':'/marketplace','/account/user':'/account','/adminhome':'/account',
               '/account/privacy':'/profile/privacy','/APAC':'/careers','/developers/docs/api/meetings':'/developers/reference/1',
               '/developers/docs/api/meetings/ma':'/developers/reference/1?type=Master+API',
               '/api-reference/zoom-api/ma':'/developers/reference/1?type=Master+API',
               '/api-reference/zoom-api/methods':'/developers/docs/api',
               '/ai-ml':'/ai','/all-abilities':'/service/Accessibility','/apac':'/careers',
               '/belonging-at-zoom':'/careers','/benefits':'/careers','/developers/docs':'/developers',
               '/api-reference/zoom-api':'/developers/docs/api','/blueprints/collections':'/developers/blueprints'}
    aliases.update({'/blueprints':'/developers/blueprints','/blueprints/all':'/developers/blueprints',
                    '/changelog':'/developers/changelog','/blog':'/developers/blog',
                    '/learn':'/learning/learn','/learningcenter':'/learning/learn','/livetraining':'/learning/learn',
                    '/learn/mycourses':'/learning/learn?section=My+library','/go':'/download',
                    '/hardware':'/personal-devices','/integrations':'/marketplace','/me/appts':'/scheduler/me/appts',
                    '/meetings':'/hub/meetings','/mine/recording':'/hub/mine/recording','/mine/summary':'/hub/mine/summary'})
    for section in ('brighthire','career-paths','EMEA','emea','engineering','feed','feed/atom','feed/rss2',
                    'imagine-what-you-can-be','imagine-what-you-can-old','job-results','old-belonging-at-zoom'):
        aliases['/'+section]='/careers?'+urlencode({'section':section})
    for path, destination in aliases.items():
        app.add_url_rule(path, 'handoff_'+path, lambda target=destination: redirect(target))

    @app.get('/hc/en-us')
    @app.get('/hc/en-us/<path:article>')
    def support_articles(article=''):
        return render_template('boundary.html',title='Zoom Support Center')

    @app.get('/blog/<slug>')
    @app.get('/changelog/<path:slug>')
    def developer_news(slug):
        target = '/developers'+request.path
        if app.url_map.bind('localhost').test(target):
            return redirect(target)
        return redirect('/developers/'+request.path.split('/')[1])
