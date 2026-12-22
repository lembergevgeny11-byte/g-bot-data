#!/usr/bin/env python3
"""Прогноз роста EPS на 5 лет и P/E по прогнозу из Open Source Asset Pricing (Chen–Zimmermann, CC BY 4.0) по бумагам S&P 500.
Нужны для PEG на момент времени (BT-P95). Привязка permno к тикеру — готовая, osap/osap_permno_ticker_map_sp500.csv.
Запуск: osap_growth_forecast.py Predictors.parquet; пишет osap/osap_sp500_eps_growth_forecast.parquet."""
import sys
import pandas as pd, pyarrow.parquet as pq

names = pq.read_schema(sys.argv[1]).names
print('похожие колонки:', [c for c in names if any(k in c.lower() for k in ('fgr', 'sfe', 'feps', 'forecast', 'entmult', 'pred'))])
want = [c for c in ('fgr5yrLag', 'sfe', 'FEPS', 'ForecastDispersion') if c in names]
m = pd.read_csv('osap/osap_permno_ticker_map_sp500.csv')[['permno', 'ticker', 'jb_label']]
o = pq.read_table(sys.argv[1], columns=['permno', 'yyyymm'] + want).to_pandas()
o['permno'] = o.permno.astype('int64'); o['yyyymm'] = o.yyyymm.astype('int64')
t = o.merge(m, on='permno').dropna(subset=want, how='all')
t = t[['ticker', 'jb_label', 'permno', 'yyyymm'] + want].sort_values(['ticker', 'jb_label', 'yyyymm'])
t.to_parquet('osap/osap_sp500_eps_growth_forecast.parquet', index=False, compression='zstd')
print(len(t), t.ticker.nunique(), t.yyyymm.min(), t.yyyymm.max()); print(t[want].describe().to_string())
print(t[t.yyyymm >= 201001].groupby(t.yyyymm // 100)[want].count().to_string())
