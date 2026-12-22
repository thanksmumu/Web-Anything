import json
from pathlib import Path


def apply_seed(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS help_topics(title TEXT PRIMARY KEY, count_label TEXT)')
    conn.executemany('INSERT OR REPLACE INTO help_topics VALUES(?,?)',json.loads(Path(__file__).with_name('support.json').read_text()))
    conn.execute("DELETE FROM home_items WHERE section='symbols' AND title LIKE '%?exchange=%' AND substr(title,1,instr(title,'?')-1) IN (SELECT title FROM home_items WHERE section='symbols')")
    conn.execute("DELETE FROM wb_symbols WHERE code LIKE '%?exchange=%' AND substr(code,1,instr(code,'?')-1) IN (SELECT code FROM wb_symbols)")
    options={'Source':['S&P 500 Index','Nasdaq 100','Dow Jones Industrial Average'],'Size by':['Market cap','Volume','Equal'],'Color by':['Change 1D, %','Performance 1W, %','Performance 1M, %'],'Group by':['Sector','Industry','None']}
    conn.execute('INSERT OR REPLACE INTO wa_menus(product,choices) VALUES(?,?)',('heatmap_stock',json.dumps(options)))
