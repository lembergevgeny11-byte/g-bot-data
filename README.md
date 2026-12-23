# g-bot-data — открытые рыночные данные G-Bot

Только данные из открытых источников, которые можно свободно распространять. Портфеля, ключей и личных данных здесь нет.
Цены Yahoo / Tiingo / Massive / EODHD и др. сюда **не кладутся** (их условия запрещают публикацию) — они в приватном g-bot, Gemini получает их через Drive-мост (`ЗАПРОС_ДАННЫХ_…`).

Все файлы с прямыми ссылками — в [CATALOG.md](CATALOG.md). Ссылка на любой файл:
`https://raw.githubusercontent.com/lembergevgeny11-byte/g-bot-data/main/<путь>`

| Папка | Что | Источник | Обновление |
|---|---|---|---|
| `fred/` | ставки UST 3M/2Y/10Y/30Y, спреды 10Y−2Y и 10Y−3M, ставка ФРС, CPI, M2, безработица, рецессии | FRED (St. Louis Fed) | пн–пт автоматически |
| `factors/` | Фама–Френч 5 факторов и моментум, день/месяц; 49 отраслевых портфелей (IND49_*, value- и equal-weighted, с 07.1926) | Kenneth R. French Data Library | пн–пт автоматически |
| `macro/` | CPI с 1913, макро с 1854, ВВП, 10Y с 1953, Шиллер (дивиденды, прибыль, CAPE с 1871); excess bond premium ФРС с 1973 (`FED_excess_bond_premium_monthly.csv`); JST Macrohistory R6 — 18 стран, 1870–2020 (`JST_macrohistory_R6.xlsx`) | FRED, Robert Shiller, Federal Reserve Board (Gilchrist–Zakrajšek), Jordà–Schularick–Taylor (CC BY-NC-SA 4.0: только некоммерческое использование, ссылаться на Jordà, Schularick, Taylor 2017) | вручную; EBP — пн–пт автоматически |
| `sp500/` | составы S&P 500 по датам с 1996, входы/выходы тикеров, изменения с 2019 | открытый набор fja05680 / Википедия | пн–пт автоматически из fja05680/sp500 (новые даты появляются, когда автор набора обновит его; имя файла с «1996-2026» сохранено ради путей в коде) |
| `options/dolthub_puts/` | путы SPY, 11 секторных SPDR (XLB, XLC, XLE, XLF, XLI, XLK, XLP, XLRE, XLU, XLV, XLY) и EQNR 2019–2020 (bid/ask, IV, греки), пн/ср/пт 05.2019–12.2026 | DoltHub post-no-preference/options (CC BY-SA 4.0) | вручную, `tools/dolthub_puts.py` |
| `osap/` | **брать `osap_sp500.parquet`** (всё в одной таблице, ключ permno; остальные файлы — архив): short interest (с 1973) и ревизии прогнозов EPS (с 1976) по бумагам S&P 500, помесячно, со своей привязкой permno → тикер | Open Source Asset Pricing, Chen–Zimmermann (CC BY 4.0) | разово 19.12.2026, `tools/osap_check.py` (oneoff_osap_check.yml, save=true) |
| `sec/` | число акций в обращении 2009–2026, XBRL 604 компаний (**архив**: прибыль с 2021 неверна у 46 компаний; брать v2 — папка проекта `db_fix_22-12/`); `sec/bdc_report/` — годовые списки всех BDC 2012–2026 (номер 814-, CIK, название, дата и тип последнего отчёта) | SEC EDGAR, SEC BDC Report (public domain) | вручную (`tools/extra_sources.py`, oneoff_extra_sources.yml) |
| `sec/reit_bdc_2026-12-20/` | **архив** (исправленные v2 — в приватном g-bot, релиз `data-fixed-2026-12-22`): погашения долга REIT, показатели BDC из 10-K. Раньше лежало в релизе `data-cboe-sec-2026-12-20` | SEC EDGAR (public domain) | разово 20.12.2026 |
| `sec/ftd_prices/` | недельные цены 3 130 CUSIP из 13F value-фондов, включая выбывшие с биржи, 07.2009–11.2026: `ftd_weekly.csv.gz` (cusip, date, price, symbol). Закрытие предыдущего торгового дня, без поправки на сплиты и дивиденды; день есть, только если по бумаге были непоставки | SEC fails-to-deliver (public domain) | разово 21.12.2026, `tools/ftd_prices.py` (oneoff_ftd_prices.yml); другие бумаги — дописать CUSIP в `cusips.txt` и запустить |
| `sec/history/` | банкротства (8-K п.1.03 с 23.08.2004, `match=items`; раньше — по тексту «Chapter 11»: `text_item3` — в 8-K старый пункт 3 «Bankruptcy or Receivership», надёжнее; `text_other` — много ложных, для бэктестов не брать; дубли efts убраны 16.12.2026, `tools/fix_bankr.py`), делистинги (Form 25), снятие с регистрации (15-12B/G) с 2001; N-PORT фондов с 2019q4 — в Releases `history-nport` | SEC EDGAR (public domain) | ежедневно порциями, `tools/history_drip.py` |

Не выложено намеренно: спреды ICE BofA (BAML*, авторские права ICE), индекс Case-Shiller (S&P), индексы Cboe.
Обновление: `.github/workflows/update.yml` (секретов не требует). Каталог: `tools/catalog.py`.
