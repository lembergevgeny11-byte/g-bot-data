"""Цены из файлов SEC fails-to-deliver (www.sec.gov, public domain): закрытие предыдущего торгового дня по CUSIP, в том числе
по бумагам, которых уже нет на бирже. Берём CUSIP из sec/ftd_prices/cusips.txt, оставляем последнюю цену недели.
Цена без поправки на сплиты и дивиденды; день есть, только если по бумаге были непоставки.
Нужен SEC_USER_AGENT (SEC просит автоматические запросы называть себя). Выход: sec/ftd_prices/ftd_weekly.csv.gz"""
import csv, datetime as dt, gzip, io, os, sys, time, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
UA = os.environ.get('SEC_USER_AGENT')
if not UA: sys.exit('SEC_USER_AGENT не задан')
D = 'sec/ftd_prices/'
KEEP = set(open(D + 'cusips.txt').read().split())
def one(u):
    err = None
    for k in range(4):
        try:
            time.sleep(0.5)
            raw = urllib.request.urlopen(urllib.request.Request('https://www.sec.gov' + u, headers={'User-Agent': UA}), timeout=60).read()
            zf = zipfile.ZipFile(io.BytesIO(raw)); txt = zf.read(zf.namelist()[0]).decode('latin-1'); break
        except Exception as e: err = e; time.sleep(4 * (k + 1))
    else: return u, None, repr(err)
    out = {}
    for ln in txt.splitlines():
        p = ln.split('|')
        if len(p) < 6 or not p[0].isdigit() or len(p[0]) != 8: continue
        c = p[1].strip().upper()
        if c not in KEEP: continue
        try: v = float(p[-1])
        except ValueError: continue
        if v <= 0: continue
        d = dt.date(int(p[0][:4]), int(p[0][4:6]), int(p[0][6:])); w = d - dt.timedelta(days=d.weekday())
        if (c, w) not in out or out[(c, w)][0] < d: out[(c, w)] = (d, v, p[2].strip())
    return u, out, None
urls = open(D + 'urls.txt').read().split(); A = {}; bad = []
with ThreadPoolExecutor(3) as ex:                       # ≤ 6 запросов в секунду, лимит SEC — 10
    for u, o, e in ex.map(one, urls):
        if o is None: bad.append(u); print(u, e, flush=True); continue
        for k, v in o.items():
            if k not in A or A[k][0] < v[0]: A[k] = v
with gzip.open(D + 'ftd_weekly.csv.gz', 'wt', newline='') as f:
    w = csv.writer(f, lineterminator='\n'); w.writerow(['cusip', 'date', 'price', 'symbol'])
    for (c, _), (d, v, s) in sorted(A.items()): w.writerow([c, d, v, s])
print('файлов', len(urls), 'ошибок', len(bad), 'строк', len(A), 'CUSIP', len({k[0] for k in A}))
if len(bad) > 5: sys.exit(1)
