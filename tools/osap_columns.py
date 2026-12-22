#!/usr/bin/env python3
"""Любые признаки Open Source Asset Pricing (Chen–Zimmermann, CC BY 4.0) по бумагам S&P 500, с выбывшими.
Запуск: osap_columns.py Predictors.parquet "MeanRankRevGrowth,EP" имя; пишет osap/osap_sp500_<имя>.parquet (ключ permno × yyyymm)."""
import re
import sys
import pandas as pd, pyarrow.parquet as pq

src, cols, name = sys.argv[1:4]
assert re.fullmatch(r'[a-z0-9_]+', name), 'имя: латиница, цифры, _'
names = pq.read_schema(src).names
want = [c.strip() for c in cols.split(',') if c.strip()]
missing = [c for c in want if c not in names]
if missing:
    sys.exit(f'нет колонок {missing}; похожие на рост и прибыль: {[c for c in names if any(k in c.lower() for k in ("sale", "rev", "grow", "prof", "roe", "ep"))]}')
m = pd.read_csv('osap/osap_permno_ticker_map_sp500.csv')[['permno', 'ticker', 'jb_label']]
o = pq.read_table(src, columns=['permno', 'yyyymm'] + want).to_pandas()
o['permno'] = o.permno.astype('int64'); o['yyyymm'] = o.yyyymm.astype('int64')
t = o.merge(m, on='permno').dropna(subset=want, how='all')
t = t[['ticker', 'jb_label', 'permno', 'yyyymm'] + want].sort_values(['ticker', 'jb_label', 'yyyymm'])
t.to_parquet(f'osap/osap_sp500_{name}.parquet', index=False, compression='zstd')
print(len(t), t.ticker.nunique(), t.yyyymm.min(), t.yyyymm.max()); print(t[want].describe().to_string())
