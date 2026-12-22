import json
from pathlib import Path


def annotate(publication, plot):
    levels = {
        14024: (4200, 20, 0), 14025: (1.1800, .001, 4), 14026: (4200, 20, 0),
        14046: (63000, 500, 0), 14047: (1.1120, .001, 4), 14048: (4100, 25, 0),
    }
    labels = {
        14024: [(65, 52, 'CHoCH'), (122, 42, 'BOS'), (187, 89, 'MSS'), (262, 107, 'Bearish Supply Zone'), (268, 117, 'Buy Stops'), (280, 155, '4hr FVG'), (301, 211, 'SSL TARGET')],
        14025: [(33, 27, 'Higher Liquidity Sweep'), (164, 54, 'MSS'), (311, 88, 'PRIMARY TARGET'), (257, 134, 'If Market Closes Here'), (257, 139, 'Then 1H / 4H Break Move'), (290, 145, 'BOS'), (295, 210, 'Potential Bullish Order Block')],
        14026: [(171, 15, 'XAUUSD/GOLD Bearish Drop'), (108, 70, 'CHoCH'), (176, 57, 'BOS'), (233, 112, 'MSS'), (303, 105, 'BEARISH FVG RETRACEMENT ZONE'), (252, 168, 'POTENTIAL SELL-SIDE LIQUIDITY (SSL)'), (252, 201, 'LOWER TIMEFRAME LIQUIDITY TARGET')],
        14046: [(240, 29, 'SUPPLY ZONE'), (236, 111, 'Potential Bullish BOS'), (161, 122, 'MSS'), (188, 143, 'C.H'), (222, 176, 'ORDER BLOCK'), (151, 219, 'Lower Liquidity Sweep')],
        14047: [(334, 26, 'Target point'), (239, 102, 'Supply zone'), (258, 136, 'Resistance'), (145, 164, 'Liquidity Sweep'), (255, 157, 'BOS'), (297, 179, 'FVG'), (313, 187, 'Order Block'), (290, 204, 'Liquidity Sweep')],
        14048: [(212, 26, 'SUPPLY ZONE'), (295, 34, 'Target Area'), (103, 85, 'Major Liquidity Sweep'), (170, 145, 'BOS'), (250, 139, 'BOS'), (276, 165, 'ORDER BLOCK'), (199, 190, 'BOS'), (200, 219, 'Liquidity Sweep')],
    }
    if publication not in levels:
        return
    start, step, precision = levels[publication]
    plot['axis'] = [f'{start-step*index:,.{precision}f}' for index in range(24)]
    plot['notes'] = labels[publication]
    plot['projection'] = {
        14025: ['M282 202 Q301 185 297 145', 'M302 202 Q343 152 317 90'],
        14026: ['M181 23 Q262 -4 297 117', 'M299 136 Q307 73 350 194', 'M306 138 Q310 88 328 158'],
        14048: ['M297 112 L305 155 L308 149 L311 155 L320 126'],
    }.get(publication, [])
    plot['direction'] = 'short' if publication in (14024, 14026) else 'long'
    plot['zones'] = [zone for zone in plot['zones'] if zone[1] != 206 or zone[2] != 22]
    plot['zones'].extend({
        14024: [[300,98,54,14,'#fbd6da'],[250,98,77,14,'#d6c7c9']],
        14025: [[256,202,138,13,'#dedede']],
        14026: [[281,107,118,10,'#fbdfe2'],[250,161,149,11,'#eee'],[250,194,149,12,'#eee']],
        14046: [[55,19,335,15,'#fbbbbc'],[272,34,60,132,'#c6f0f6'],[273,166,59,28,'#eee']],
        14047: [[196,94,116,13,'#fbbbbc'],[231,128,81,13,'#fbbbbc'],[280,178,95,14,'#ccc']],
        14048: [[295,35,48,120,'#c6f0f6'],[259,155,70,16,'#ddd']],
    }[publication])


def apply_seed(conn):
    conn.execute('UPDATE wa_authors SET avatar=? WHERE name=?',
                 ('/static/wave2_c/extra-830b98722fb13e6b4372.png', 'TradeFlow_Signals'))
    conn.execute('CREATE TABLE profile_ranges(publication INTEGER PRIMARY KEY, plot TEXT NOT NULL)')
    plots = json.loads(Path(__file__).with_name('profile_ranges.json').read_text())
    for publication, plot in plots.items():
        annotate(int(publication), plot)
        conn.execute('INSERT INTO profile_ranges VALUES (?,?)', (publication, json.dumps(plot)))
        conn.execute('UPDATE wa_publications SET image=? WHERE id=?',
                     (f'/publications/profile/{publication}/chart.svg', publication))
