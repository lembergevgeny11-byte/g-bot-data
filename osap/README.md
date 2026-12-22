# osap/ — Open Source Asset Pricing (Chen–Zimmermann), бумаги S&P 500

Источник: Chen, A. Y. and T. Zimmermann (2022), "Open Source Cross-Sectional Asset Pricing", *Critical Finance Review* 11(2), 207–264. Данные: https://www.openassetpricing.com/ (Hugging Face OpenSourceAP/CrossSection, Predictors.parquet), лицензия CC BY 4.0. Сохранено 19.12.2026, только нужные колонки и только бумаги, когда-либо входившие в S&P 500 (по sp500/SP500_tickers_in_out.csv).

Файлы:
- `osap_sp500_short_interest_eps_revisions_1973-2025.parquet` — строка = бумага × месяц: `ticker`, `jb_label`, `permno`, `yyyymm`, `ShortInterest` (short interest Compustat / число акций, середина месяца, с 1973), `AnalystRevision` (изменение среднего прогноза EPS IBES к прошлому месяцу, с 1976), `REV6` (сумма изменений прогноза EPS за 6 мес., делённая на цену, с 1976), `ChNAnalyst` (падение числа аналитиков за 3 мес., 0/1). Знаки и определения — как в SignalDoc.csv OSAP.
- `osap_sp500_eps_growth_forecast.parquet` — для PEG (22.12.2026): `fgr5yrLag` (прогноз роста EPS на 5 лет, IBES, %, обновляется раз в год в июне с лагом от полугода), `sfe`, `FEPS`, `ForecastDispersion`; ключ permno. Код: tools/osap_growth_forecast.py, тот же workflow с forecast=true.
- `osap_sp500_revenue_growth.parquet` — для BT-P96 (22.12.2026): `MeanRankRevGrowth` (ранг роста выручки за 5 лет; ранг обратный: меньше = рост быстрее), `EP`, `RevenueSurprise`, `AssetGrowth`; ключ permno. Покрытие с 1990-х около 90%, в 1970-х 43%. С ростом выручки за год связь только 0,20. Код: tools/osap_columns.py, тот же workflow с columns и name.
- `osap_permno_ticker_map_sp500.csv` — привязка permno CRSP к тикеру. Своя: OSAP тикеров не даёт; пары найдены по совпадению максимальной дневной доходности месяца (MaxRet OSAP против цен набора Johnbrick123/sp500-data), `hits` — совпавших месяцев, `overlap` — общих месяцев, `share` — доля. Один permno ↔ один ярлык. `jb_label` с суффиксом -ГГГГММ различает переиспользованные тикеры.

Проверка 19.12.2026: сопоставлено 1 149 из 1 209 тикеров S&P 500 (выбывших 683 из 737), медиана доли совпавших месяцев 99,8%. Код: tools/osap_check.py, запуск .github/workflows/oneoff_osap_check.yml (save=true).
