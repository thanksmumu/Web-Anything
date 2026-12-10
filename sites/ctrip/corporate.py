from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from flask import jsonify, redirect, render_template, request, url_for

BASE = Path(__file__).resolve().parent
DEFAULT_DB = BASE / 'instance.db'

ENTERPRISE_SCALES = [
    '50人以下',
    '50-200人',
    '200-500人',
    '500-2000人',
    '2000-5000人',
    '5000人以上',
]

PAIN_POINTS = [
    {
        'id': 'policy',
        'tab_label': '差标超标管控难',
        'short_desc': '多职级城市差标自动拦截，事前审批更精准',
        'badge': '智能差标引擎',
        'headline': '多维度差标精细化管控，超标消费事前精准预警与拦截',
        'summary': (
            '支持按职级、城市等级、淡旺季及项目部门自定义机票折扣、酒店星级与高铁席别差标；'
            '员工预订时系统自动校验合规性，超标触发审批流或个人自付差额，从源头杜绝隐性超支。'
        ),
        'metrics': [
            {'value': '98.6%', 'label': '差标事前合规率'},
            {'value': '30%', 'label': '企业综合差旅降本'},
            {'value': '5分钟', 'label': '复杂差标规则上线'},
        ],
        'features': [
            '按一线/新一线/海外城市动态设定淡旺季酒店上限与提前预订天数规则',
            '同屏智能推荐协议价与低价航班，支持“省钱奖励”激励员工合规优选',
            '对接主流 OA / 飞书 / 钉钉 / 企业微信审批流，超标申请实时同步',
        ],
        'image': '/assets/finance/6c5495dd16edcb60d82da279.jpg',
        'image_alt': '企业差旅费用合规管控与预算分析',
        'actions': [
            {'label': '查询企业协议酒店', 'href': '/hotels', 'primary': True},
            {'label': '浏览商旅机票', 'href': '/flights', 'primary': False},
            {'label': '高铁车次直连', 'href': '/trains', 'primary': False},
        ],
    },
    {
        'id': 'reimburse',
        'tab_label': '垫资报销流程长',
        'short_desc': '公司月结免垫资、免贴票，行程结束自动归集',
        'badge': '免垫资免报销',
        'headline': '企业公对公月结授信，告别员工垫资与繁琐贴票报销',
        'summary': (
            '开通携程商旅企业月结账户后，员工预订机票、酒店、火车票及接送机均可直接企业支付，'
            '行程结束后自动归集数电票与行程单，彻底解放员工与财务的报销耗时。'
        ),
        'metrics': [
            {'value': '0垫资', 'label': '员工因公出行体验'},
            {'value': '85%', 'label': '报销处理时长缩减'},
            {'value': '100%', 'label': '电子发票自动归集'},
        ],
        'features': [
            '支持公对公月结、预存款及企业虚拟卡多种结算方式，灵活动态授信',
            '机票行程单、铁路电子客票、酒店专票统一开具，一笔账单清晰核销',
            '与金蝶、用友、SAP、汇联易等主流财务费控系统直连，自动生成凭证',
        ],
        'image': '/assets/finance/f5c9ef4aad939115ddb55ebe.png',
        'image_alt': '企业公对公月结与电子发票自动核销',
        'actions': [
            {'label': '预订商旅高铁票', 'href': '/trains', 'primary': True},
            {'label': '查看企业协议酒店', 'href': '/hotels', 'primary': False},
            {'label': '预订商务机票', 'href': '/flights', 'primary': False},
        ],
    },
    {
        'id': 'global',
        'tab_label': '全球资源比价难',
        'short_desc': '直连全球航司与百万酒店，大客户协议价同屏比选',
        'badge': '全球供应链直连',
        'headline': '覆盖 200+ 国家地区全品类资源，一站式透明比价直采',
        'summary': (
            '依托携程集团全球供应链优势，整合国内外 600+ 航司直连运价、170 万+ 酒店库存及'
            '海外地面交通资源，企业自有协议价与携程商旅大客户专享价同屏比选、实时锁价。'
        ),
        'metrics': [
            {'value': '200+', 'label': '覆盖全球国家与地区'},
            {'value': '170万+', 'label': '全球商务协议酒店'},
            {'value': '600+', 'label': '直连合作航空公司'},
        ],
        'features': [
            '企业三方协议价托管上云，系统自动比对公开最低价与企业协议价',
            '覆盖出海高频目的地（欧美、东南亚、中东、日韩）多币种结算与双语行程单',
            '支持国际联程机票智能组合、签证指引及海外接送机一站式预订',
        ],
        'image': '/assets/finance/8449ac1e4d2b90bc28d42a3f.png',
        'image_alt': '全球商旅出行值机与国际供应链资源',
        'actions': [
            {'label': '查询全球商旅机票', 'href': '/flights', 'primary': True},
            {'label': '浏览商务酒店资源', 'href': '/hotels', 'primary': False},
            {'label': '查看火车票与接驳', 'href': '/trains', 'primary': False},
        ],
    },
    {
        'id': 'finance',
        'tab_label': '财务对账效率低',
        'short_desc': '多维 BI 差旅报表，成本中心自动分摊对账',
        'badge': '业财税一体化',
        'headline': '自动化对账与多维成本中心分摊，差旅花费一目了然',
        'summary': (
            '按部门、项目编号、成本中心自动拆解每一笔差旅支出，提供月度对账明细、异常消费监测'
            '与碳排放统计报表，帮助 CFO 与行政团队实时掌控预算执行与节支空间。'
        ),
        'metrics': [
            {'value': '10倍', 'label': '财务月结对账提速'},
            {'value': '30+', 'label': '标准 BI 分析维度'},
            {'value': '99.9%', 'label': '账单与凭证匹配率'},
        ],
        'features': [
            '按项目/部门/员工多层级归集消费明细，支持一键导出标准审计账单',
            '自动识别高频退改、临时高价购票、重复预订等异常损耗并生成优化建议',
            '内置 ESG 差旅碳足迹核算模型，助力上市公司高效完成年度 ESG 披露',
        ],
        'image': '/assets/finance/3ac4576663db8cb759cb1514.jpg',
        'image_alt': '企业总部财务数字化与BI差旅分析中心',
        'actions': [
            {'label': '前往企业酒店目录', 'href': '/hotels', 'primary': True},
            {'label': '查看商旅航班时刻', 'href': '/flights', 'primary': False},
            {'label': '查看高铁差旅预订', 'href': '/trains', 'primary': False},
        ],
    },
    {
        'id': 'experience',
        'tab_label': '员工出行体验差',
        'short_desc': '7×24h 商旅专属管家，航变应急秒级改签护航',
        'badge': '员工安心出行',
        'headline': '全天候商旅专属客服与智能行程管家，让每次出差从容高效',
        'summary': (
            '为企业员工提供专属贵宾客服通道、航班延误/取消主动预警及一键改签方案，'
            '配合无缝衔接的机场接送、延迟退房礼遇及安全追踪预警，显著提升员工满意度。'
        ),
        'metrics': [
            {'value': '7×24h', 'label': '全球多语种人工护航'},
            {'value': '15秒', 'label': '商旅专线平均接通'},
            {'value': '99.2%', 'label': '商旅出行满意度'},
        ],
        'features': [
            '航班取消、天气预警自动推送备选改签方案，紧急时刻专属顾问代为协调',
            '支持同行程酒店免费延迟退房、早餐礼遇与积分权益同步累积',
            '员工出差安全地图实时掌握境外行程状态，突发事件秒级触达关怀',
        ],
        'image': '/assets/hotels/75e220abcf88d7c0147a4050.webp',
        'image_alt': '商务差旅精选酒店与高品质出行体验',
        'actions': [
            {'label': '预订商务精选酒店', 'href': '/hotels', 'primary': True},
            {'label': '查询直飞商务航班', 'href': '/flights', 'primary': False},
            {'label': '查询高铁动车时刻', 'href': '/trains', 'primary': False},
        ],
    },
]

CORPORATE_CASES = [
    {
        'industry': '先进制造 · 跨国出海',
        'company': '某全球新能源装备制造集团',
        'scale': '12,000+ 员工 · 覆盖 35 个海外办事处',
        'highlight': '年度综合差旅成本下降 24.5%，跨国月结对账周期由 12 天缩至 1.5 天',
        'summary': '通过携程商旅统一整合国内与欧洲、东南亚分支机构差旅入口，上线多币种月结与自动差标校验，解决海外散订价差大与报销核验难题。',
        'image': '/assets/finance/3ac4576663db8cb759cb1514.jpg',
    },
    {
        'industry': '生物医药 · 合规审计',
        'company': '某上市创新药研发企业',
        'scale': '3,800+ 员工 · 高频学术会议与临床巡查',
        'highlight': '差标事前合规率提升至 99.1%，员工垫资归零',
        'summary': '打通临床项目成本中心与审批流，学术出行预订自动关联项目号与预算额度，全量数电票直连财务系统自动入账。',
        'image': '/assets/finance/f5c9ef4aad939115ddb55ebe.png',
    },
    {
        'industry': '互联网科技 · 敏捷高效',
        'company': '某头部云计算与企业软件公司',
        'scale': '6,500+ 员工 · 高频国内一线城市往返',
        'highlight': '提前预订率提升 38%，员工出行满意度达 99.4%',
        'summary': '接入飞书/企业微信免登与 AI 行程规划，启用同屏比价与绿色低碳出行标识，兼顾快速审批体验与年度 ESG 减碳目标。',
        'image': '/assets/finance/8449ac1e4d2b90bc28d42a3f.png',
    },
]

CORPORATE_ENCYCLOPEDIA = [
    {
        'id': 'policy-guide',
        'category': '差旅合规',
        'title': '2026 企业差旅标准制定实战指南：如何平衡降本与员工体验？',
        'read_time': '约 5 分钟阅读',
        'summary': '结合一线至三线城市酒店淡旺季波动数据，拆解动态差标、提前购票窗口与弹性补贴三大核心机制。',
        'paragraphs': [
            '企业在制定差旅标准时，最常见的误区是采用“一刀切”的静态固定额度：在旺季或展会期间导致员工无法订到安全合规酒店，而在淡季又产生不必要的预算冗余。',
            '携程商旅建议采用“城市分级 + 淡旺季浮动系数 + 提前预订激励”的三层动态模型。例如，对上海、北京、深圳等核心商旅城市设置工作日与展会期弹性区间，同时鼓励机票提前 5–7 天锁定低折扣舱位。',
            '结合系统内置的事前拦截与个人差额自付功能，企业既可守住年度预算红线，又能赋予员工按需升级房型或航班的自主空间，实现成本与满意度的双赢。',
        ],
    },
    {
        'id': 'einvoice-guide',
        'category': '财务数智化',
        'title': '数电票时代的企业商旅对账与入账全流程升级方案',
        'read_time': '约 4 分钟阅读',
        'summary': '详述铁路电子客票、航空电子行程单及酒店数电专票如何实现统一归集、自动验真与零人工贴票。',
        'paragraphs': [
            '随着铁路客运与民航运输全面推行数字化电子发票，传统依赖员工收集纸质车票、粘贴报销单并由财务人工逐张核验的模式正加速退出历史舞台。',
            '通过携程商旅公对公月结模式，企业可按月接收结构化消费明细账单与汇总数电票，每笔机票、火车票、酒店消费均自动绑定出差申请单号与成本中心。',
            '财务系统通过标准 API 完成自动价税分离与凭证生成，平均可将千人规模企业的月度差旅核算工作量压缩 80% 以上，同时完整留存审计链路。',
        ],
    },
    {
        'id': 'overseas-care',
        'category': '出海差旅',
        'title': '中国企业出海商旅风险管控与 7×24 小时应急保障清单',
        'read_time': '约 6 分钟阅读',
        'summary': '从海外签证、国际联程退改、多币种合规结算到极端天气与安全预警，全面护航跨国商务团队。',
        'paragraphs': [
            '中资企业加速拓展东南亚、欧洲、中东与拉美市场，跨国出差频次显著上升。海外航线变动、时差沟通障碍与当地交通接驳成为最容易影响商务履约的风险点。',
            '携程商旅全球应急保障体系覆盖 200+ 国家与地区，提供 7×24 小时中英双语及多语种专属人工座席。当发生航班取消、极端天气或签证变更时，系统第一时间定位受影响员工并推送替代出行方案。',
            '企业管理者还可通过差旅安全看板实时掌握境外人员分布，确保每一趟跨国商旅都做到行前有预案、行中有守护、行后可追溯。',
        ],
    },
]

ABOUT_ESG_PILLARS = [
    {
        'key': 'community',
        'title': '社区友好',
        'en': 'Community Friendly',
        'metric': '30+',
        'metric_label': '携程度假农庄落地全国',
        'headline': '以乡村旅游振兴带动当地可持续增收',
        'description': '在全国多省市落地公益性质的携程度假农庄，培养乡村文旅运营人才，带动周边民宿、餐饮与农特产品消费升级，助力美丽乡村高质量发展。',
        'highlights': ['带动农庄所在地人均年增收超 4 万元', '累计培训乡村文旅从业人员超 2 万人次'],
        'image': '/assets/finance/a2800c5d934729b319aeb690.png',
    },
    {
        'key': 'environment',
        'title': '环境友好',
        'en': 'Environment Friendly',
        'metric': '1亿+',
        'metric_label': '低碳绿色出行累计人次',
        'headline': '践行 2050 净零排放承诺，普及低碳旅行标准',
        'description': '推出低碳酒店标准、新能源租车优先推荐及航班碳排放可视化标识，携手上下游产业链合作伙伴共同探索旅游业绿色转型路径。',
        'highlights': ['上线超过 10 万家低碳标准认证酒店', '电子合同与无纸化行程单累计减少纸张消耗数千吨'],
        'image': '/assets/finance/f5c9ef4aad939115ddb55ebe.png',
    },
    {
        'key': 'family',
        'title': '家庭友好',
        'en': 'Family Friendly',
        'metric': '10亿元',
        'metric_label': '程一代生育补贴专项基金',
        'headline': '打造生育友好与混合办公示范职场',
        'description': '面向全球符合条件的员工提供新生儿生育现金补贴，常态化推行每周混合办公制度，并持续完善母婴关爱与员工家庭旅行福利体系。',
        'highlights': ['常态化推行每周 2 天灵活居家混合办公', '多次获评亚洲最佳职场与家庭友好示范企业'],
        'image': '/assets/guides/dd368fb7c160d4385c2d38e3.jpg',
    },
    {
        'key': 'ecosystem',
        'title': '业态友好',
        'en': 'Ecosystem Friendly',
        'metric': '7×24h',
        'metric_label': '全球多语种行程安心守护',
        'headline': '携手全球生态伙伴共建高质量旅行体验',
        'description': '持续加大 AI 行程规划与数字基础设施投入，设立重大自然灾害保障基金与先行赔付机制，以境内 95010 热线与全球客服网络护航用户每一次出行。',
        'highlights': ['重大自然灾害保障基金覆盖全球突发行程退改', '为百万中小酒旅商家提供数字化收益管理工具'],
        'image': '/assets/finance/8449ac1e4d2b90bc28d42a3f.png',
    },
]

ABOUT_NEWS = [
    {
        'id': 'news-2026-q3-ai',
        'date': '2026-10-28',
        'tag': '技术创新',
        'title': '携程发布新一代 AI 行程规划引擎，覆盖全球 200+ 目的地实时智能编排',
        'summary': '融合实时航班、酒店房态、景区客流与多日路线优化模型，一键生成可执行、可预订的个性化旅行方案。',
        'image': '/assets/finance/3ac4576663db8cb759cb1514.jpg',
        'paragraphs': [
            '上海，2026年10月28日 —— 携程集团正式发布新一代 AI 行程助手升级版本，将大语言模型推理能力与携程覆盖全球 200 余个国家和地区的实时供应链数据深度融合。',
            '新引擎可根据旅客的同行人群（亲子、长辈、商旅或闺蜜）、预算区间、偏好节奏及出发日期，在数秒内生成包含交通衔接、酒店选址、景点预约时段和当地美食推荐的完整多日行程，并支持直接一键跳转预订与动态微调。',
            '携程研发团队表示，未来将持续打通“灵感激发—行程规划—行中履约—售后保障”全链路，让人工智能真正成为每一位旅行者贴心可靠的随身管家。',
        ],
    },
    {
        'id': 'news-2026-esg',
        'date': '2026-10-12',
        'tag': 'ESG 可持续发展',
        'title': '携程集团发布年度可持续发展进展：低碳旅行人次突破 1 亿大关',
        'summary': '携程度假农庄加速拓展中西部重点文旅乡村，低碳酒店认证体系获得国内外众多酒店集团响应。',
        'image': '/assets/finance/a2800c5d934729b319aeb690.png',
        'paragraphs': [
            '2026年10月12日，携程集团公布最新 ESG 可持续发展阶段成果。截至本季度，平台通过低碳酒店标识、绿色航班推荐及新能源租车服务，累计引导超过 1 亿人次用户选择环境友好型出行方案。',
            '在乡村振兴领域，携程度假农庄已在全国多地稳定运营逾 30 座标杆项目，平均带动所在地村民就业及文旅配套收入显著提升，形成“高端民宿引流 + 本地人才培养 + 农旅融合增收”的可持续模式。',
            '同时，携程集团家庭友好政策持续惠及海内外员工，生育补贴基金与常态化混合办公机制有效提升了组织凝聚力与员工幸福感。',
        ],
    },
    {
        'id': 'news-2026-tripbiz',
        'date': '2026-09-20',
        'tag': '企业商旅',
        'title': '携程商旅助力中资企业高质量出海，全球企业客户突破 15,000 家',
        'summary': '全新升级全球多币种月结与智能差标引擎，为跨国企业提供统一合规、透明高效的商旅数字化底座。',
        'image': '/assets/finance/8449ac1e4d2b90bc28d42a3f.png',
        'paragraphs': [
            '2026年9月20日，携程商旅（Trip.Biz）宣布其服务的全球大中型企业客户规模突破 15,000 家，涵盖智能制造、新能源、生物医药、金融科技及跨境电商等核心行业。',
            '针对中国企业出海面临的海外酒店直采难、国际机票改签复杂与多国财务合规痛点，携程商旅进一步强化了欧洲、东南亚及中东本地供应链直连，推出 7×24 小时多语种商旅应急响应专线。',
            '数据显示，通过全面启用携程商旅数字化差标管控与集中结算，企业平均可降低 18%–30% 的综合差旅支出，并显著缩短财务对账与报销周期。',
        ],
    },
    {
        'id': 'news-2026-inbound',
        'date': '2026-09-05',
        'tag': '文旅生态',
        'title': '携程携手上海及长三角核心景区推出“一站式智慧入园与入境游便利化”服务',
        'summary': '围绕上海迪士尼、东方明珠、外滩及周边古镇升级多语言导览与联票体验，进一步释放都市休闲消费活力。',
        'image': '/assets/guides/dd368fb7c160d4385c2d38e3.jpg',
        'paragraphs': [
            '2026年9月5日，携程集团宣布与上海及长三角地区多家标杆景区深化智慧文旅合作，围绕热门地标推出多语种攻略指引、错峰预约提醒及“机票+酒店+门票”组合优惠方案。',
            '针对海内外入境游客，携程同步优化了外卡支付指引、机场接送机衔接与多语种在线客服响应机制，帮助更多国际旅客无障碍感受上海都市风貌与江南人文魅力。',
            '旅客现可通过携程“攻略·景点”频道实时查阅上海热门景点排行、点评口碑与交通换乘指南，一站式规划周末及节假日行程。',
        ],
    },
]

ABOUT_JOBS = [
    {
        'title': '高级后端研发工程师（机酒供应链方向）',
        'location': '上海 · 凌空SOHO总部',
        'type': '社会招聘 · 全职',
        'summary': '负责高并发机票/酒店库存搜索与交易履约核心架构演进，支持千万级日活稳定运行。',
    },
    {
        'title': 'AI 算法工程师（智能行程与推荐）',
        'location': '上海 / 成都',
        'type': '社会招聘 / 校园招聘',
        'summary': '参与大模型在旅行行程规划、多目标排序与智能客服场景的算法研发与线上落地。',
    },
    {
        'title': '企业商旅高级解决方案顾问（Trip.Biz）',
        'location': '上海 / 北京 / 深圳',
        'type': '社会招聘 · 全职',
        'summary': '面向大型跨国及行业龙头企业，提供差旅数字化转型咨询、费控对接与降本方案设计。',
    },
    {
        'title': '多语种全球旅行体验师 / 客户保障专员',
        'location': '南通 / 成都 / 新加坡',
        'type': '社会招聘 / 校园招聘',
        'summary': '为全球旅客提供 7×24 小时贴心行程咨询与突发航变应急保障服务。',
    },
]


def _default_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DEFAULT_DB)
    conn.row_factory = sqlite3.Row
    return conn


def _mask_phone(phone: str) -> str:
    raw = (phone or '').strip()
    if len(raw) == 11 and raw.isdigit():
        return raw[:3] + '****' + raw[7:]
    if len(raw) >= 7:
        return raw[:3] + '****' + raw[-4:]
    return raw


def _format_ref(row_id: int) -> str:
    return f'BIZ202611{int(row_id):04d}'


def _ensure_corporate_table(conn: sqlite3.Connection) -> None:
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='corporate_inquiries'"
    ).fetchone()
    if not exists:
        from tools.seed_wave2_corporate import apply_seed
        apply_seed(conn)


def _serialize_inquiry(row: sqlite3.Row | dict) -> dict:
    item = dict(row)
    return {
        'id': int(item['id']),
        'ref_no': _format_ref(int(item['id'])),
        'company_name': item['company_name'],
        'contact_name': item['contact_name'],
        'masked_phone': _mask_phone(item['phone']),
        'scale': item['scale'],
        'pain_point': item['pain_point'],
        'created_at': item['created_at'],
    }


def _list_inquiries(connect_fn) -> list[dict]:
    conn = connect_fn()
    try:
        _ensure_corporate_table(conn)
        rows = conn.execute(
            """
            SELECT id, company_name, contact_name, phone, scale, pain_point, created_at
            FROM corporate_inquiries
            ORDER BY id DESC
            LIMIT 20
            """
        ).fetchall()
        return [_serialize_inquiry(row) for row in rows]
    finally:
        conn.close()


def install(app, connect=None):
    connect_fn = connect or _default_connect
    from account import get_session_state

    @app.get('/corporate', endpoint='corporate_home')
    def corporate_home():
        inquiries = _list_inquiries(connect_fn)
        submitted_ref = request.args.get('submitted', '').strip()
        return render_template(
            'corporate_home.html',
            page_title='携程商旅_差旅管理_TMC商旅平台',
            session_state=get_session_state(connect_fn),
            pain_points=PAIN_POINTS,
            scales=ENTERPRISE_SCALES,
            cases=CORPORATE_CASES,
            encyclopedia=CORPORATE_ENCYCLOPEDIA,
            inquiries=inquiries,
            submitted_ref=submitted_ref,
        )

    @app.get('/about', endpoint='about_ctrip')
    def about_ctrip():
        return render_template(
            'about_ctrip.html',
            page_title='关于携程',
            session_state=get_session_state(connect_fn),
            esg_pillars=ABOUT_ESG_PILLARS,
            news_list=ABOUT_NEWS,
            jobs=ABOUT_JOBS,
        )

    @app.get('/api/corporate/inquiries', endpoint='corporate_inquiries_list')
    def corporate_inquiries_list():
        return jsonify({'status': 'ok', 'inquiries': _list_inquiries(connect_fn)})

    @app.post('/api/corporate/inquire', endpoint='corporate_inquire')
    def corporate_inquire():
        is_json_req = request.is_json or 'application/json' in (request.headers.get('Accept') or '')
        payload = request.get_json(silent=True) if request.is_json else request.form

        company_name = (payload.get('company_name') or '').strip() if payload else ''
        contact_name = (payload.get('contact_name') or '').strip() if payload else ''
        phone = (payload.get('phone') or '').strip() if payload else ''
        scale = (payload.get('scale') or '').strip() if payload else ''
        pain_point = (payload.get('pain_point') or '').strip() if payload else ''

        errors = []
        if len(company_name) < 2 or len(company_name) > 80:
            errors.append('请输入有效的企业全称（2-80字）')
        if len(contact_name) < 1 or len(contact_name) > 40:
            errors.append('请输入联系人姓名')
        if not re.match(r'^(1\d{10}|0\d{2,3}-?\d{7,8}|400-?\d{3}-?\d{4})$', phone):
            errors.append('请输入有效的11位手机号或座机号')
        if not scale:
            scale = '50-200人'
        if not pain_point:
            pain_point = '差标超标管控难'

        if errors:
            if is_json_req:
                return jsonify({'status': 'error', 'message': errors[0], 'errors': errors}), 400
            return redirect(url_for('corporate_home') + '#consult-form')

        created_at = '2026-11-04 09:05'
        conn = connect_fn()
        try:
            _ensure_corporate_table(conn)
            cur = conn.execute(
                """
                INSERT INTO corporate_inquiries
                    (company_name, contact_name, phone, scale, pain_point, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (company_name, contact_name, phone, scale, pain_point, created_at),
            )
            row_id = int(cur.lastrowid)
            conn.commit()
            row = conn.execute(
                """
                SELECT id, company_name, contact_name, phone, scale, pain_point, created_at
                FROM corporate_inquiries WHERE id = ?
                """,
                (row_id,),
            ).fetchone()
        finally:
            conn.close()

        item = _serialize_inquiry(row)
        ref_no = item['ref_no']
        msg = f'已提交企业商旅顾问，预约单号 {ref_no}'

        if is_json_req:
            return jsonify({'status': 'ok', 'ref_no': ref_no, 'message': msg, 'inquiry': item}), 201
        return redirect(f'/corporate?submitted={ref_no}#consult-form')
