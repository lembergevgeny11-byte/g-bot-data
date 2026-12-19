#!/usr/bin/env python3
"""Разовая сверка (19.12.2026): short interest sovai/short_selling (Hugging Face, лицензия не указана)
против osap/ (Chen–Zimmermann). Сырые данные sovai не сохраняются и не выкладываются — в лог только сводка."""
import sys, pandas as pd, numpy as np
sv, osp = sys.argv[1:3]
s = pd.read_parquet(sv)
print('sovai колонки:', list(s.columns)); print('строк', len(s))
s = s.reset_index() if 'ticker' not in s.columns else s
s['date'] = pd.to_datetime(s['date'])
print('даты', s.date.min().date(), '…', s.date.max().date(), 'тикеров', s.ticker.nunique())
print('шаг дат (медиана, дней):', s.sort_values(['ticker','date']).groupby('ticker').date.diff().dt.days.median())
if 'short_interest' in s and 'number_of_shares' in s:
    s['si'] = s.short_interest / s.number_of_shares
else:
    s['si'] = s.short_percentage / (100 if s.short_percentage.median() > 1 else 1)
if 'short_percentage' in s:
    print('short_percentage медиана', s.short_percentage.median(), '; si медиана', s.si.median())
s = s[np.isfinite(s.si) & (s.si >= 0)]
s['yyyymm'] = s.date.dt.year * 100 + s.date.dt.month
s['d15'] = (s.date.dt.day - 15).abs()
m = s.sort_values('d15').drop_duplicates(['ticker', 'yyyymm'])[['ticker', 'yyyymm', 'si']]
o = pd.read_parquet(osp, columns=['ticker', 'yyyymm', 'ShortInterest']).dropna()
o = o.groupby(['ticker', 'yyyymm']).ShortInterest.mean().reset_index()
best = None
for lag in (-1, 0, 1):
    mm = m.copy()
    mm['yyyymm'] = (pd.to_datetime(mm.yyyymm.astype(str), format='%Y%m') + pd.DateOffset(months=lag)).dt.strftime('%Y%m').astype(int)
    j = mm.merge(o, on=['ticker', 'yyyymm'])
    j = j[j.ShortInterest > 0]
    j['rel'] = (j.si / j.ShortInterest - 1).abs()
    print(f'сдвиг {lag}: пар {len(j)}, тикеров {j.ticker.nunique()}, медиана |откл.| {j.rel.median():.3f}, в пределах 10% {(j.rel<0.1).mean():.1%}, корреляция {j[["si","ShortInterest"]].corr().iloc[0,1]:.3f}')
    if best is None or j.rel.median() < best[1]: best = (lag, j.rel.median(), j)
lag, _, j = best
print('лучший сдвиг', lag)
j['year'] = j.yyyymm // 100
y = j.groupby('year').agg(pairs=('rel', 'size'), med=('rel', 'median'), w10=('rel', lambda r: (r < 0.1).mean()))
print(y.round(3).to_string())
t = j.groupby('ticker').agg(pairs=('rel', 'size'), med=('rel', 'median')).query('pairs>=24').sort_values('med', ascending=False)
print('тикеры с наибольшим расхождением (≥24 месяцев):', ', '.join(f'{k} {v:.2f}' for k, v in t.med.head(20).items()))
print('доля тикеров с медианой расхождения <10%:', f'{(t.med<0.1).mean():.1%}', 'из', len(t))
