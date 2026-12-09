from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import quote

from flask import abort, render_template, request

BASE = Path(__file__).resolve().parent
PAGES = json.loads((BASE / 'airport-guide-provenance.json').read_text())['pages']
TEMPLATES = {page['local_route']: page['template'] for page in PAGES}

TOP20_AIRPORTS: dict[str, dict] = {
    'PEK': {'city': '北京', 'name': '北京首都国际机场', 'region': '国内枢纽', 'terminals': 'T2、T3航站楼', 'phone': '010-96158', 'transit': '首都机场线地铁直达东直门/北新桥（约25分钟）、机场大巴覆盖城区各大商圈。'},
    'PKX': {'city': '北京', 'name': '北京大兴国际机场', 'region': '国内枢纽', 'terminals': '单一体超大型五指廊航站楼', 'phone': '010-96158', 'transit': '大兴机场线地铁19分钟直达草桥站，京雄城际高铁直连北京西站。'},
    'SHA': {'city': '上海', 'name': '上海虹桥国际机场', 'region': '国内枢纽', 'terminals': 'T1、T2航站楼', 'phone': '021-96990', 'transit': '地铁2号线、10号线、17号线及虹桥火车站无缝换乘。'},
    'PVG': {'city': '上海', 'name': '上海浦东国际机场', 'region': '国内枢纽', 'terminals': 'T1、T2航站楼及S1/S2卫星厅', 'phone': '021-96990', 'transit': '磁浮列车8分钟至龙阳路，地铁2号线与市域机场线直通市区与虹桥。'},
    'CAN': {'city': '广州', 'name': '广州白云国际机场', 'region': '国内枢纽', 'terminals': 'T1、T2航站楼', 'phone': '020-96158', 'transit': '地铁3号线北延段直达机场南（T1）与机场北（T2）。'},
    'SZX': {'city': '深圳', 'name': '深圳宝安国际机场', 'region': '国内枢纽', 'terminals': 'T3航站楼及卫星厅', 'phone': '0755-23456789', 'transit': '地铁11号线机场快线直达福田与前海，穗深城际铁路直达航站楼。'},
    'CTU': {'city': '成都', 'name': '成都双流国际机场', 'region': '国内枢纽', 'terminals': 'T1、T2航站楼', 'phone': '028-85205555', 'transit': '地铁10号线、19号线快速直达市区，距市中心仅约30分钟车程。'},
    'HGH': {'city': '杭州', 'name': '杭州萧山国际机场', 'region': '国内枢纽', 'terminals': 'T3、T4航站楼', 'phone': '0571-96299', 'transit': '地铁1号线、7号线、19号线机场快线直通杭州东站与西湖核心区。'},
    'WUH': {'city': '武汉', 'name': '武汉天河国际机场', 'region': '国内枢纽', 'terminals': 'T2、T3航站楼', 'phone': '027-96577', 'transit': '地铁2号线与汉孝城际铁路无缝接入交通中心。'},
    'XIY': {'city': '西安', 'name': '西安咸阳国际机场', 'region': '国内枢纽', 'terminals': 'T2、T3、T5航站楼', 'phone': '029-96788', 'transit': '地铁14号线直达西安北站，机场大巴通达钟楼与大雁塔。'},
    'CKG': {'city': '重庆', 'name': '重庆江北国际机场', 'region': '国内枢纽', 'terminals': 'T2、T3航站楼', 'phone': '023-966666', 'transit': '轨道交通3号线、10号线直通解放碑与重庆北站。'},
    'TAO': {'city': '青岛', 'name': '青岛胶东国际机场', 'region': '国内枢纽', 'terminals': '海星造型一体化航站楼', 'phone': '0532-96567', 'transit': '地铁8号线与济青高铁青岛机场站立体换乘。'},
    'CSX': {'city': '长沙', 'name': '长沙黄花国际机场', 'region': '国内枢纽', 'terminals': 'T1、T2航站楼', 'phone': '0731-96777', 'transit': '地铁6号线及长沙磁浮快线19分钟直达长沙南站。'},
    'NKG': {'city': '南京', 'name': '南京禄口国际机场', 'region': '国内枢纽', 'terminals': 'T1、T2航站楼', 'phone': '025-96066', 'transit': '地铁S1号线机场线直达南京南站。'},
    'XMN': {'city': '厦门', 'name': '厦门高崎国际机场', 'region': '国内枢纽', 'terminals': 'T3、T4航站楼', 'phone': '0592-96363', 'transit': '地处厦门本岛，BRT快速公交与空港快线20分钟可达市区与鼓浪屿码头。'},
    'KMG': {'city': '昆明', 'name': '昆明长水国际机场', 'region': '国内枢纽', 'terminals': 'T1单体航站楼', 'phone': '0871-96566', 'transit': '地铁6号线直达塘子巷，空港快线覆盖市区各片区。'},
    'DLC': {'city': '大连', 'name': '大连周水子国际机场', 'region': '国内枢纽', 'terminals': 'T1航站楼', 'phone': '0411-96600', 'transit': '地铁2号线机场站出站即达航站楼，距青泥洼桥商圈仅25分钟。'},
    'TSN': {'city': '天津', 'name': '天津滨海国际机场', 'region': '国内枢纽', 'terminals': 'T1、T2航站楼', 'phone': '022-96777', 'transit': '地铁2号线直达天津站，机场巴士直通滨海新区。'},
    'CGO': {'city': '郑州', 'name': '郑州新郑国际机场', 'region': '国内枢纽', 'terminals': 'T2航站楼', 'phone': '0371-96666', 'transit': '城郊线地铁与郑机城际铁路无缝对接郑州东站。'},
    'SYX': {'city': '三亚', 'name': '三亚凤凰国际机场', 'region': '国内枢纽', 'terminals': 'T1、T2航站楼', 'phone': '0898-9612333', 'transit': '海南环岛高铁凤凰机场站步行直达，机场大巴通达三亚湾、亚龙湾及海棠湾。'},
}

CURATED_EXTRA_AIRPORTS: dict[str, dict] = {
    'HKG': {'city': '香港', 'name': '香港国际机场（赤鱲角机场）', 'region': '中国港澳台', 'terminals': '一号客运大楼（T1）', 'phone': '+852-2181-8888', 'transit': '机场快线24分钟直达中环香港站，港珠澳大桥口岸接驳巴士及城巴A线全天候运营。'},
    'MFM': {'city': '澳门', 'name': '澳门国际机场', 'region': '中国港澳台', 'terminals': '主客运大楼', 'phone': '+853-2886-1111', 'transit': '澳门轻轨氹仔线直达机场站，免费发财车与巴士通达路氹及澳门半岛。'},
    'TPE': {'city': '台北', 'name': '台北桃园国际机场', 'region': '中国港澳台', 'terminals': '第一、第二航厦', 'phone': '+886-3-273-5081', 'transit': '桃园机场捷运直达车约35分钟抵达台北车站，高铁接驳车15分钟至桃园高铁站。'},
    'TSA': {'city': '台北', 'name': '台北松山机场', 'region': '中国港澳台', 'terminals': '第一、第二航厦', 'phone': '+886-2-8770-3430', 'transit': '台北捷运文湖线松山机场站无缝衔接市区核心。'},
    'ICN': {'city': '首尔', 'name': '首尔仁川国际机场', 'region': '国际机场', 'terminals': 'T1、T2航站楼', 'phone': '+82-1577-2600', 'transit': 'AREX机场铁路直通列车43分钟直达首尔站，机场豪华大巴覆盖明洞、弘大及江南。'},
    'GMP': {'city': '首尔', 'name': '首尔金浦国际机场', 'region': '国际机场', 'terminals': '国内及国际航站楼', 'phone': '+82-1661-2626', 'transit': '地铁5号线、9号线与AREX机场线20分钟可达弘大与首尔站。'},
    'HND': {'city': '东京', 'name': '东京羽田国际机场', 'region': '国际机场', 'terminals': 'T1、T2、T3（国际）航站楼', 'phone': '+81-3-5757-8111', 'transit': '东京单轨电车13分钟抵滨松町，京急空港线直通品川、浅草及银座方向。'},
    'NRT': {'city': '东京', 'name': '东京成田国际机场', 'region': '国际机场', 'terminals': 'T1、T2、T3航站楼', 'phone': '+81-476-34-8000', 'transit': '京成Skyliner 36分钟直达日暮里/上野，JR成田特快N’EX直通东京、新宿与涩谷。'},
    'KIX': {'city': '大阪', 'name': '大阪关西国际机场', 'region': '国际机场', 'terminals': 'T1、T2航站楼', 'phone': '+81-72-455-2500', 'transit': '南海电铁Rapi:t特快34分钟直达难波，JR关空特急HARUKA直通天王寺与京都站。'},
    'SIN': {'city': '新加坡', 'name': '新加坡樟宜国际机场', 'region': '国际机场', 'terminals': 'T1、T2、T3、T4及星耀樟宜', 'phone': '+65-6595-6868', 'transit': '地铁东西线樟宜机场站直连市区，星耀樟宜室内瀑布与航站楼步行互通。'},
    'BKK': {'city': '曼谷', 'name': '曼谷素万那普国际机场', 'region': '国际机场', 'terminals': '主航站楼与SAT-1卫星厅', 'phone': '+66-2-132-1888', 'transit': '机场快线Airport Rail Link 26分钟直达帕亚泰站换乘BTS轻轨。'},
    'DMK': {'city': '曼谷', 'name': '曼谷廊曼国际机场', 'region': '国际机场', 'terminals': 'T1（国际）、T2（国内）', 'phone': '+66-2-535-1111', 'transit': '红线城轨直达曼谷中央车站，A1/A2机场巴士直连Mo Chit轻轨站。'},
    'TFU': {'city': '成都', 'name': '成都天府国际机场', 'region': '国内机场', 'terminals': 'T1、T2航站楼', 'phone': '028-86906666', 'transit': '地铁18号线直达快车33分钟至火车南站，成自宜高铁直连机场高铁站。'},
    'HRB': {'city': '哈尔滨', 'name': '哈尔滨太平国际机场', 'region': '国内机场', 'terminals': 'T2航站楼', 'phone': '0451-96368', 'transit': '机场大巴1/2/3/4号线通达中央大街、哈尔滨站及会展中心。'},
    'URC': {'city': '乌鲁木齐', 'name': '乌鲁木齐地窝堡国际机场', 'region': '国内机场', 'terminals': 'T2、T3、T4航站楼', 'phone': '0991-96556', 'transit': '乌鲁木齐地铁1号线直达国际机场站，通往市区南门与铁路局。'},
    'SHE': {'city': '沈阳', 'name': '沈阳桃仙国际机场', 'region': '国内机场', 'terminals': 'T3航站楼', 'phone': '024-96833', 'transit': '地铁2号线南延线与有轨电车2号线直达航站楼。'},
    'HAK': {'city': '海口', 'name': '海口美兰国际机场', 'region': '国内机场', 'terminals': 'T1、T2航站楼', 'phone': '0898-966114', 'transit': '海南环岛高铁美兰站地下通道直连航站楼，10分钟可达海口东站。'},
    'FOC': {'city': '福州', 'name': '福州长乐国际机场', 'region': '国内机场', 'terminals': 'T1航站楼', 'phone': '0591-96363', 'transit': '机场空港快线多条线路覆盖五一广场、福州站与福州南站。'},
}


def _parse_directory_from_list_template() -> dict[str, dict]:
    """Extract all domestic & international airports from capture-airport-guides-1123-list.html."""
    directory: dict[str, dict] = {}
    for code, info in TOP20_AIRPORTS.items():
        directory[code] = dict(info, code=code)
    for code, info in CURATED_EXTRA_AIRPORTS.items():
        directory[code] = dict(info, code=code)

    list_path = BASE / 'templates' / 'capture-airport-guides-1123-list.html'
    if not list_path.exists():
        return directory
    raw = list_path.read_text()

    # Domestic: <li><b title="城市">...</b><a title="机场名" ... data-source-href=".../airport-xxx">...</a></li>
    dom_pat = re.compile(
        r'<li>\s*<b[^>]*>([^<]+)</b>\s*<a[^>]*title="([^"]+)"[^>]*data-source-href="[^"]*/booking/airport-([a-zA-Z0-9]+)"',
        re.S,
    )
    for city, airport_name, code in dom_pat.findall(raw):
        c = code.upper()
        if c not in directory:
            directory[c] = {
                'code': c,
                'city': city.strip(),
                'name': airport_name.strip(),
                'region': '国内机场',
            }

    # International: <a title="香港赤腊角机场" ... data-source-href=".../international/hkg-58-inairport.html">...</a>
    intl_pat = re.compile(
        r'<a[^>]*title="([^"]+)"[^>]*data-source-href="[^"]*/international/([a-zA-Z0-9]+)-[^"]*"[^>]*>([^<]*)</a>',
        re.S,
    )
    for full_title, code, short_name in intl_pat.findall(raw):
        c = code.upper()
        if c not in directory:
            city_guess = full_title.replace(short_name, '').strip() or full_title.replace('机场', '').strip()
            directory[c] = {
                'code': c,
                'city': city_guess,
                'name': full_title.strip(),
                'region': '国际/港澳台机场',
            }
    return directory


AIRPORT_DIRECTORY = _parse_directory_from_list_template()

_BTN_RESEARCH_RE = re.compile(r'<input\b[^>]*\bid="btn_research"[^>]*>', re.IGNORECASE)
_DOM_LINK_RE = re.compile(
    r'(<a\b(?![^>]*\shref=)[^>]*data-source-href="[^"]*/booking/airport-([a-zA-Z0-9]+)(/[^"?#]*)?[^"]*")',
    re.IGNORECASE,
)
_INTL_LINK_RE = re.compile(
    r'(<a\b(?![^>]*\shref=)[^>]*data-source-href="[^"]*/international/([a-zA-Z0-9]+)-[^"]*")',
    re.IGNORECASE,
)

SLUG_TO_CODE: dict[str, str] = {
    'changle': 'FOC',
    'shoudu': 'PEK',
    'daxing': 'PKX',
    'hongqiao': 'SHA',
    'pudong': 'PVG',
    'baiyun': 'CAN',
    'baoan': 'SZX',
    'shuangliu': 'CTU',
    'tianfu': 'TFU',
    'xiaoshan': 'HGH',
    'tianhe': 'WUH',
    'xianyang': 'XIY',
    'jiangbei': 'CKG',
    'jiaodong': 'TAO',
    'huanghua': 'CSX',
    'lukou': 'NKG',
    'gaoqi': 'XMN',
    'changshui': 'KMG',
    'zhoushuizi': 'DLC',
    'binhai': 'TSN',
    'xinzheng': 'CGO',
    'fenghuang': 'SYX',
    'taoxian': 'SHE',
    'meilan': 'HAK',
    'taiping': 'HRB',
}


def _ensure_btn_research_value(html: str) -> str:
    def _patch(match):
        tag = match.group(0)
        if 'value=' in tag.lower():
            return tag
        return tag[:-1] + ' value="搜索">'
    return _BTN_RESEARCH_RE.sub(_patch, html)


def _activate_airport_list_links(html: str) -> str:
    def _dom_sub(m):
        raw_slug = m.group(2).lower()
        code = SLUG_TO_CODE.get(raw_slug, raw_slug).lower()
        sub = (m.group(3) or '').rstrip('/')
        target = f'/flights/airports/{code}{sub}'
        return f'{m.group(1)} href="{target}"'

    html = _DOM_LINK_RE.sub(_dom_sub, html)
    html = _INTL_LINK_RE.sub(lambda m: f'{m.group(1)} href="/flights/airports/{m.group(2).lower()}"', html)
    return html


def _build_airport_context(code: str, section: str) -> dict:
    c = code.upper()
    entry = AIRPORT_DIRECTORY.get(c)
    if entry:
        city = entry['city']
        name = entry['name']
        region = entry.get('region', '国内机场')
        terminals = entry.get('terminals', 'T1/T2 航站楼（以当日航司值机柜台提示为准）')
        phone = entry.get('phone', '机场问询服务台 / 携程7×24客服 95010')
        transit_summary = entry.get(
            'transit',
            f'{name}配备机场大巴、出租车/网约车专用上客通道及携程专车接送机服务，通往{city}市区便捷顺畅。',
        )
    else:
        city = (request.args.get('city') or c).strip()[:24]
        name = (request.args.get('name') or f'{city}机场（{c}）').strip()[:40]
        region = '国际/港澳台机场' if request.args.get('region') == 'intl' else '航空港指南'
        terminals = '主航站楼（请提前查看航班值机柜台信息）'
        phone = '携程7×24小时机票服务热线 95010 / 400-830-6666'
        transit_summary = f'{name}提供机场专线巴士、正规出租车及预约接送机服务，轻松衔接市区与周边交通枢纽。'

    is_intl = '国际' in region or '港澳台' in region
    checkin_tip = '国际及中国港澳台航班建议提前3小时到达航站楼办理值机、行李托运与边检手续，通常于起飞前45-60分钟截载。' if is_intl else '国内航班建议提前90-120分钟抵达航站楼办理值机与安检，通常于起飞前35-45分钟停止办理乘机手续。'

    default_origin = '北京' if city == '上海' else '上海'
    flights_to_url = f'/flights/results?origin={quote(default_origin)}&destination={quote(city)}&date=2026-11-04&trip=oneway'
    flights_from_url = f'/flights/results?origin={quote(city)}&destination={quote(default_origin)}&date=2026-11-04&trip=oneway'
    hotels_url = f'/hotels/results?destination={quote(city)}'

    return {
        'code': c,
        'code_lower': c.lower(),
        'city': city,
        'name': name,
        'region': region,
        'terminals': terminals,
        'phone': phone,
        'transit_summary': transit_summary,
        'checkin_tip': checkin_tip,
        'is_intl': is_intl,
        'section': section,
        'default_origin': default_origin,
        'flights_to_url': flights_to_url,
        'flights_from_url': flights_from_url,
        'hotels_url': hotels_url,
        'popular_airports': [
            {'code': k.lower(), 'name': TOP20_AIRPORTS[k]['name'], 'city': TOP20_AIRPORTS[k]['city']}
            for k in ('PEK', 'PKX', 'SHA', 'PVG', 'CAN', 'SZX', 'CTU', 'HGH', 'XIY', 'SYX')
        ],
        'intl_airports': [
            {'code': k.lower(), 'name': CURATED_EXTRA_AIRPORTS[k]['name'], 'city': CURATED_EXTRA_AIRPORTS[k]['city']}
            for k in ('HKG', 'MFM', 'TPE', 'ICN', 'HND', 'NRT', 'SIN', 'BKK')
        ],
    }


def install(app):
    @app.get('/flights/airports')
    def airport_collection():
        rendered = render_template(TEMPLATES['/flights/airports'])
        return _activate_airport_list_links(rendered)

    @app.get('/flights/airports/<path:detail>')
    def airport_information(detail: str):
        clean_detail = detail.strip('/')
        if not clean_detail or '..' in clean_detail or not re.fullmatch(r'[a-zA-Z0-9/_.-]+', clean_detail):
            abort(404)

        template = TEMPLATES.get('/flights/airports/' + clean_detail)
        if template is not None:
            rendered = render_template(template)
            rendered = _ensure_btn_research_value(rendered)
            rendered = _activate_airport_list_links(rendered)
            return rendered

        # Fallback high-fidelity airport guide for all non-Top-20 domestic/international airports & sub-sections
        parts = clean_detail.split('/')
        raw_code = parts[0].lower()
        for prefix in ('airport-', 'intl-'):
            if raw_code.startswith(prefix):
                raw_code = raw_code[len(prefix):]
        raw_code = raw_code.split('-')[0].split('.')[0]
        raw_code = SLUG_TO_CODE.get(raw_code, raw_code).lower()
        if not re.fullmatch(r'[a-zA-Z0-9]{2,16}', raw_code):
            abort(404)

        sub = parts[1].lower() if len(parts) > 1 else ''
        if 'jiaotong' in sub or 'transport' in sub:
            section = 'transport'
        elif 'dianhua' in sub or 'phone' in sub:
            section = 'phone'
        elif 'jianjie' in sub or 'intro' in sub:
            section = 'intro'
        else:
            section = 'overview'

        ctx = _build_airport_context(raw_code, section)
        return render_template('airport_fallback.html', airport=ctx, active_nav='flights', page_title=f"{ctx['name']}（{ctx['code']}）攻略 - 携程机票")
