#!/usr/bin/env python3
"""Разовая проверка (19.12.2026): можно ли сопоставить коды permno набора Open Source Asset Pricing
(Chen–Zimmermann, CC BY 4.0) с тикерами S&P 500 и сколько дают ShortInterest и AnalystRevision.
Сопоставление: MaxRet (макс. дневная доходность месяца) из OSAP против посчитанной по открытым ценам
Johnbrick123/sp500-data. Результат — в out/ (артефакт прогона), в репозиторий не кладётся."""
import sys, pandas as pd, numpy as np, pyarrow.parquet as pq
from pathlib import Path
osap, jbp, tio = sys.argv[1:4]
out = Path('out'); out.mkdir(exist_ok=True)
schema = pq.read_schema(osap).names
print('колонок в Predictors:', len(schema))
want = [c for c in ['permno', 'yyyymm', 'MaxRet', 'ShortInterest', 'AnalystRevision', 'REV6', 'ChNAnalyst'] if c in schema]
print('берём:', want, 'нет:', set(['MaxRet', 'ShortInterest', 'AnalystRevision', 'REV6']) - set(want))
o = pq.read_table(osap, columns=want).to_pandas()
o['permno'] = o.permno.astype('int64'); o['yyyymm'] = o.yyyymm.astype('int64')
print('OSAP строк', len(o), 'permno', o.permno.nunique(), 'месяцы', o.yyyymm.min(), o.yyyymm.max())
# MaxRet из цен Johnbrick
p = pd.read_parquet(jbp, columns=['date', 'ticker', 'adj_close'])
p = p.sort_values(['ticker', 'date'])
p['ret'] = p.groupby('ticker').adj_close.pct_change()
p['yyyymm'] = p.date.dt.year * 100 + p.date.dt.month
j = p.dropna(subset=['ret']).groupby(['ticker', 'yyyymm']).ret.max().reset_index(name='mx')
j = j[j.yyyymm >= 199001]
om = o.dropna(subset=['MaxRet'])[['permno', 'yyyymm', 'MaxRet']]
om = om[om.yyyymm >= 199001]
best = None
for lag in (-1, 0, 1):
    a = j.copy(); a['yyyymm'] = (pd.to_datetime(a.yyyymm.astype(str), format='%Y%m') + pd.DateOffset(months=lag)).dt.strftime('%Y%m').astype(int)
    a['k'] = (a.mx * 1000).round().astype('int64'); b = om.copy(); b['k'] = (b.MaxRet * 1000).round().astype('int64')
    m = a.merge(b, on=['yyyymm', 'k'])
    c = m.groupby(['ticker', 'permno']).size().reset_index(name='hits')
    print('сдвиг', lag, 'совпадений', len(m), 'пар с ≥12 совпадениями', (c.hits >= 12).sum())
    if best is None or (c.hits >= 12).sum() > best[1]: best = (lag, (c.hits >= 12).sum(), c, a)
lag, _, c, a = best
print('берём сдвиг', lag)
cand = c[c.hits >= 12].copy()
# пересечение месяцев у пары: сколько месяцев есть и там и там
am = a[['ticker', 'yyyymm']]; bm = om[['permno', 'yyyymm']]
ov = cand[['ticker', 'permno']].merge(am, on='ticker').merge(bm, on=['permno', 'yyyymm'])
ov = ov.groupby(['ticker', 'permno']).size().rename('overlap').reset_index()
cand = cand.merge(ov, on=['ticker', 'permno']); cand['share'] = cand.hits / cand.overlap
cand = cand[cand.share >= 0.7].sort_values(['hits', 'share'], ascending=False)
c = cand
top = cand.drop_duplicates('ticker').drop_duplicates('permno')  # один к одному, лучшие пары
top['base'] = top.ticker.str.replace(r'-\d{6}$', '', regex=True)
top.to_csv(out / 'permno_ticker_map.csv', index=False)
print('ярлыков сопоставлено', len(top), 'из', a.ticker.nunique(), '; доля совпавших месяцев медиана', top.share.median())
# покрытие членов S&P 500 с 1996
t = pd.read_csv(tio)
mem = set(t.ticker)
hit = set(top.base)
print('тикеров S&P 500 (fja) всего', len(mem), 'сопоставлено', len(mem & hit))
dead = t[t.end_date.notna()]
print('выбывшие: всего', dead.ticker.nunique(), 'сопоставлено', len(set(dead.ticker) & hit))
# покрытие сигналов по годам для сопоставленных
mp = top[['permno', 'base']]
s = o.merge(mp, on='permno')
s['year'] = s.yyyymm // 100
cols = [x for x in ['ShortInterest', 'AnalystRevision', 'REV6'] if x in s]
cov = s.groupby('year').agg(**{f'{x}_тикеров': (x, lambda v, s=s: 0) for x in []}, n=('base', 'nunique'))
for x in cols:
    cov[x] = s.dropna(subset=[x]).groupby('year').base.nunique()
cov = cov.loc[1990:]
cov.to_csv(out / 'signal_coverage_by_year.csv'); print(cov.to_string())
for x in cols:
    print(x, 'первая дата', s.dropna(subset=[x]).yyyymm.min(), 'последняя', s.dropna(subset=[x]).yyyymm.max())
c.head(3000).to_csv(out / 'candidates_top.csv', index=False)

# --- сохранение (запуск с --save): таблица по бумагам S&P 500 в osap/ ---
if '--save' in sys.argv:
    od = Path('osap'); od.mkdir(exist_ok=True)
    keep = top[top.base.isin(mem)][['ticker', 'base', 'permno', 'hits', 'overlap', 'share']]
    keep = keep.rename(columns={'ticker': 'jb_label', 'base': 'ticker'})
    keep.sort_values(['ticker', 'jb_label']).to_csv(od / 'osap_permno_ticker_map_sp500.csv', index=False)
    sig = [x for x in ['ShortInterest', 'AnalystRevision', 'REV6', 'ChNAnalyst'] if x in o]
    tab = o[o.permno.isin(keep.permno)].merge(keep[['permno', 'ticker', 'jb_label']], on='permno')
    tab = tab.dropna(subset=sig, how='all')[['ticker', 'jb_label', 'permno', 'yyyymm'] + sig]
    tab = tab[tab.yyyymm <= 202512].sort_values(['ticker', 'jb_label', 'yyyymm'])
    tab.to_parquet(od / 'osap_sp500_short_interest_eps_revisions_1973-2025.parquet', index=False, compression='zstd')
    print('сохранено:', len(tab), 'строк,', tab.ticker.nunique(), 'тикеров,', tab.yyyymm.min(), '…', tab.yyyymm.max())
