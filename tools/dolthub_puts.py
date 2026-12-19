#!/usr/bin/env python3
"""Путы из DoltHub post-no-preference/options (CC BY-SA 4.0) -> options/dolthub_puts/<SYM>_puts_2019-2026.csv.
Запрос по одной дате (пн/ср/пт): диапазонные запросы у DoltHub падают по таймауту. Каждая дата сверяется
с COUNT(*) в DoltHub; при ошибке — до 5 повторов, а неудачная дата печатается, а не пропускается молча.
Запуск: python3 tools/dolthub_puts.py 2019-01-01 2026-12-18 [SPY,XLB,XLE,XLF,XLK,XLP]"""
import csv, json, sys, urllib.parse, urllib.request, datetime as dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
SY = (sys.argv[3] if len(sys.argv) > 3 else 'SPY,XLB,XLE,XLF,XLK,XLP').split(',')
F = ['date', 'act_symbol', 'expiration', 'strike', 'bid', 'ask', 'vol', 'delta', 'gamma', 'theta', 'vega']
IN = ','.join(f"'{s}'" for s in SY)
def q(sql):
    u = 'https://www.dolthub.com/api/v1alpha1/post-no-preference/options/master?q=' + urllib.parse.quote(sql)
    for _ in range(5):
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'g-bot-data'}), timeout=90).read())
            if d['query_execution_status'] == 'Success': return d['rows']
        except Exception: pass
    return None
def day(d):
    n = q(f"SELECT act_symbol, COUNT(*) n FROM option_chain WHERE date='{d}' AND act_symbol IN ({IN}) AND call_put='Put' GROUP BY act_symbol")
    if n is None: return d, None, None
    exp = {r['act_symbol']: int(r['n']) for r in n}
    if not exp: return d, [], exp
    r = q(f"SELECT {','.join(F)} FROM option_chain WHERE date='{d}' AND act_symbol IN ({IN}) AND call_put='Put' ORDER BY act_symbol,expiration,strike")
    return d, r, exp
a, b = (dt.date.fromisoformat(x) for x in sys.argv[1:3])
days = [(a + dt.timedelta(i)).isoformat() for i in range((b - a).days + 1) if (a + dt.timedelta(i)).weekday() in (0, 2, 4)]
rows, bad = [], []
with ThreadPoolExecutor(8) as ex:
    for d, r, exp in ex.map(day, days):
        if r is None: bad.append(d); continue
        got = {}
        for x in r: got[x['act_symbol']] = got.get(x['act_symbol'], 0) + 1
        if got != exp: bad.append(d); continue
        rows += [{k: x[k] for k in F} for x in r]
out = Path('options/dolthub_puts'); out.mkdir(parents=True, exist_ok=True)
for s in SY:
    rs = sorted((x for x in rows if x['act_symbol'] == s), key=lambda x: (x['date'], x['expiration'], float(x['strike'])))
    with open(out / f'{s}_puts_2019-2026.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, F); w.writeheader(); w.writerows(rs)
print(len(rows), 'строк;', 'не скачаны даты:', bad or 'нет')
