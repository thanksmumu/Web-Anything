"""Deterministic financial and historical fixtures for the China ranking views.

The export supplies the public overview columns. The auxiliary ranking dataset
is fictional, is never used for a quote or a public company description, and
is regenerated only during seed construction.
"""
import json
import math
import random
import re
from statistics import pstdev


def number(text):
    match = re.search(r'([-+\.0-9]+)\s*([KMBT]?)', text.replace('−','-').replace(',',''))
    return float(match[1])*1000**' KMBT'.index(match[2] or ' ') if match else 0


def apply_seed(conn):
    market = random.Random('SZSE')
    benchmark = [market.gauss(0, .01) for _ in range(756)]
    for code, payload in conn.execute('SELECT code,payload FROM wb_china_quotes').fetchall():
        item = json.loads(payload)
        price, change, volume, relative, cap, pe, eps = map(number, item['values'][:7])
        rng = random.Random('SZSE:'+code)
        revenue = cap * rng.uniform(.14, 1.8)
        employees = max(1, round(revenue/rng.uniform(220000, 4500000)))
        income = cap/pe if pe else eps*cap/max(price, .01)
        cash = cap*rng.uniform(.01,.3)
        beta = rng.uniform(.2,2.2)
        returns = [beta*tick+rng.gauss(.0001,.016) for tick in benchmark]
        returns[-1] = change/100
        prices = [price]
        for daily in reversed(returns):
            prices.append(prices[-1]/(1+daily))
        gains = sum(max(0,value) for value in returns[-14:])
        losses = sum(max(0,-value) for value in returns[-14:])
        rsi = 100*gains/(gains+losses)
        item['metrics'] = [income, pstdev(returns[-21:]), employees, cash, income/employees,
                           revenue/employees, beta, price/prices[252]-1, revenue, rsi,
                           price/max(prices),price/min(prices),price/max(prices[:253]),price/min(prices[:253])]
        conn.execute('UPDATE wb_china_quotes SET payload=? WHERE code=?', (json.dumps(item,ensure_ascii=False),code))
