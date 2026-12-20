#!/usr/bin/env python3
"""Разовая закачка открытых наборов (20.12.2026, находки проверки баз):
- JST Macrohistory R6 (macrohistory.net, CC BY-NC-SA 4.0) -> macro/JST_macrohistory_R6.xlsx
- SEC BDC Report 2012–2026 (sec.gov, public domain) -> sec/bdc_report/bdc_report_ГГГГ.csv
- первая закачка 49 отраслей Френча и excess bond premium ФРС (дальше их обновляет tools/update.py).
Файл пишется, только если он не пустой и похож на ожидаемый формат."""
import io, os, sys, time, urllib.request, zipfile
from pathlib import Path
SEC_UA = os.environ.get('SEC_USER_AGENT') or 'g-bot research admin@example.com'
def get(url, ua):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': ua}), timeout=120) as r: return r.read()
        except Exception as e:
            err = e; time.sleep(5 * (k + 1))
    raise err
ok = bad = 0
try:
    x = get('https://www.macrohistory.net/app/download/9834512569/JSTdatasetR6.xlsx', 'g-bot-data (research)')
    if x[:2] != b'PK' or len(x) < 100_000: raise ValueError(f'не xlsx ({len(x)} Б)')
    Path('macro/JST_macrohistory_R6.xlsx').write_bytes(x); ok += 1; print('JST', len(x))
except Exception as e: bad += 1; print('JST', e)
FF = 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/'
for name, z in {'IND49_daily.csv': '49_Industry_Portfolios_daily_CSV.zip', 'IND49_monthly.csv': '49_Industry_Portfolios_CSV.zip'}.items():
    try:
        zf = zipfile.ZipFile(io.BytesIO(get(FF + z, 'g-bot-data updater (research)')))
        Path('factors', name).write_bytes(zf.read(zf.namelist()[0])); ok += 1; print('FF', name)
    except Exception as e: bad += 1; print('FF', name, e)
try:
    d = get('https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv', 'g-bot-data updater (research)')
    if not d[:200].decode('utf-8', 'replace').lower().lstrip().startswith('date'): raise ValueError('чужой заголовок')
    Path('macro/FED_excess_bond_premium_monthly.csv').write_bytes(d); ok += 1; print('EBP', len(d))
except Exception as e: bad += 1; print('EBP', e)
B = 'https://www.sec.gov/files/investment/data/other/business-development-company-report/'
names = {y: f'business-development-company-{y}.csv' for y in (2024, 2025, 2026)}
names.update({y: f'business_development_company_{y}.csv' for y in (2012, 2013, 2014, 2015, 2017, 2018, 2019, 2020, 2021, 2022, 2023)})
names[2016] = 'business_development_company.csv'
out = Path('sec/bdc_report'); out.mkdir(parents=True, exist_ok=True)
for y, n in sorted(names.items()):
    try:
        d = get(B + n, SEC_UA); t = d[:300].decode('utf-8', 'replace').lower()
        if 'cik' not in t or '<html' in t: raise ValueError('не CSV отчёта BDC')
        (out / f'bdc_report_{y}.csv').write_bytes(d); ok += 1; print('BDC', y, len(d))
    except Exception as e: bad += 1; print('BDC', y, e)
    time.sleep(0.5)
print(f'скачано {ok}, ошибок {bad}')
sys.exit(1 if bad else 0)
