"""Одна таблица OSAP по бумагам S&P 500 вместо трёх. python3 tools/osap_merge.py
Ключ permno × yyyymm; привязка тикеров у трёх файлов обязана совпадать. Исходные файлы остаются: их читают старые тесты.
Месяцы после 12.2025 у MeanRankRevGrowth и AssetGrowth это перенос годовых отчётов вперёд (до 10.2027), не прогноз."""
import os
import numpy as np, pandas as pd
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'osap'); K = ['permno', 'yyyymm']
SRC = ['osap_sp500_short_interest_eps_revisions_1973-2025', 'osap_sp500_eps_growth_forecast', 'osap_sp500_revenue_growth']
parts = [pd.read_parquet(os.path.join(D, f + '.parquet')) for f in SRC]
for p in parts: assert not p.duplicated(K).any()
names = pd.concat([p[['permno', 'ticker', 'jb_label']] for p in parts]).drop_duplicates()
assert not names.permno.duplicated().any(), names[names.permno.duplicated(keep=False)]
m = parts[0].drop(columns=['ticker', 'jb_label'])
for p in parts[1:]: m = m.merge(p.drop(columns=['ticker', 'jb_label']), on=K, how='outer', validate='1:1')
m = names.merge(m, on='permno', validate='1:m').sort_values(K).reset_index(drop=True)
for p in parts:                                                                     # ни одно значение не потеряно и не изменено
    c = [x for x in p.columns if x not in ('ticker', 'jb_label')]
    pd.testing.assert_frame_equal(p[c].sort_values(K).reset_index(drop=True), p[K].merge(m[c], on=K).sort_values(K).reset_index(drop=True))
m.to_parquet(os.path.join(D, 'osap_sp500.parquet'), index=False, compression='zstd')
print(m.shape, m.permno.nunique(), m.yyyymm.min(), m.yyyymm.max()); print(m.notna().sum().to_string())
print('бесконечности', np.isinf(m.select_dtypes('float')).sum().to_dict()); print('последний месяц', {c: int(m.loc[m[c].notna(), 'yyyymm'].max()) for c in m.columns[4:]})
