#!/usr/bin/env python3
"""Обновляет открытые ряды g-bot-data прямо из первоисточников (без ключей).
FRED: каждый fred/<ID>.csv перекачивается с fredgraph.csv?id=<ID>.
Фама–Френч: factors/*.csv из ZIP на сайте Кеннета Френча (5 факторов, моментум, 49 отраслей).
ФРС: macro/FED_excess_bond_premium_monthly.csv (excess bond premium).
Составы S&P 500: sp500/*.csv из открытого набора fja05680/sp500 на GitHub.
Файл перезаписывается, только если новый не меньше 90% старого (защита от обрыва)."""
import io, sys, time, urllib.error, urllib.request, zipfile
from pathlib import Path
UA = {'User-Agent': 'g-bot-data updater (research)'}
def get(url):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r: return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (400, 403, 404): raise  # отказ сервера: повтор не поможет, а тратит минуты прогона
            err = e; time.sleep(5 * (k + 1))
        except Exception as e:
            err = e; time.sleep(5 * (k + 1))
    raise err
def save(path, data):
    p = Path(path); old = p.stat().st_size if p.exists() else 0
    if len(data) < 0.9 * old: print('SKIP (меньше старого)', p); return False
    p.write_bytes(data); return True
# 03.12.2026: макро из первоисточника FRED (только ряды без лицензий ICE/Moody's/UMich/Cboe)
EXTRA = ['PCEPI', 'PCEPILFE', 'CPILFESL', 'ICSA', 'CCSA', 'PAYEMS', 'JTSJOL', 'INDPRO', 'RSAFS', 'HOUST',
         'DFII10', 'DFII5', 'T10YIE', 'T5YIFR', 'DTWEXBGS', 'SOFR', 'DFF', 'NFCI', 'STLFSI4', 'WALCL',
         'RRPONTSYD', 'DCOILWTICO', 'GDP', 'A191RL1Q225SBEA']
# 30.12.2026, тест BT-P126 (потребитель): кредиты G.19, сбережения и траты BEA, авто, рознь Census, опрос банков ФРС
EXTRA += ['TOTALSL', 'REVOLSL', 'PSAVERT', 'PCE', 'PCEDG', 'PCES', 'DDURRA3M086SBEA', 'DPCERA3M086SBEA', 'TOTALSA', 'HSN1F',
          'RSFSDP', 'RSDBS', 'RSMVPD', 'DRSDCILM', 'STDSOTHCONS', 'DRCCLACBS']
# 20.12.2026: с 19.12 страница fredgraph.csv отвечает 403 на часть запросов из GitHub Actions.
# Если задан секрет FRED_API_KEY, ряды берутся через официальный API FRED (api.stlouisfed.org) —
# тот же CSV: observation_date,<ID>, пропуски пустые. Без ключа — как раньше, но с паузой между запросами.
import json, os
FRED_KEY = os.environ.get('FRED_API_KEY', '').strip()
def fred_csv(sid):
    if not FRED_KEY:
        return get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}')
    j = json.loads(get(f'https://api.stlouisfed.org/fred/series/observations?series_id={sid}&api_key={FRED_KEY}&file_type=json'))
    obs = j.get('observations') or []
    if not obs: raise ValueError('API FRED: пустой ряд')
    lines = [f'observation_date,{sid}'] + [f"{o['date']},{'' if o['value'] == '.' else o['value']}" for o in obs]
    return ('\n'.join(lines) + '\n').encode()
ok = bad = 0
names = sorted({f.stem for f in Path('fred').glob('*.csv')} | set(EXTRA))
print('FRED через', 'API (ключ задан)' if FRED_KEY else 'fredgraph.csv (ключа нет)')
for stem in names:
    f = Path('fred') / f'{stem}.csv'
    try: ok += save(f, fred_csv(stem))
    except Exception as e: bad += 1; print('FRED', stem, str(e).replace(FRED_KEY, '***') if FRED_KEY else e)
    time.sleep(0.6 if FRED_KEY else 2)
FF = 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/'
for name, z in {'FF5_daily.csv': 'F-F_Research_Data_5_Factors_2x3_daily_CSV.zip',
                'FF5_monthly.csv': 'F-F_Research_Data_5_Factors_2x3_CSV.zip',
                'MOM_daily.csv': 'F-F_Momentum_Factor_daily_CSV.zip',
                'MOM_monthly.csv': 'F-F_Momentum_Factor_CSV.zip'}.items():
    try:
        zf = zipfile.ZipFile(io.BytesIO(get(FF + z)))
        ok += save(Path('factors') / name, zf.read(zf.namelist()[0]))
    except Exception as e: bad += 1; print('FF', name, e)
# 20.12.2026: 49 отраслевых портфелей Френча (дневные и месячные; в файле таблицы value- и equal-weighted).
for name, z in {'IND49_daily.csv': '49_Industry_Portfolios_daily_CSV.zip',
                'IND49_monthly.csv': '49_Industry_Portfolios_CSV.zip'}.items():
    try:
        zf = zipfile.ZipFile(io.BytesIO(get(FF + z)))
        ok += save(Path('factors') / name, zf.read(zf.namelist()[0]))
    except Exception as e: bad += 1; print('FF', name, e)
# 20.12.2026: excess bond premium ФРС (Gilchrist–Zakrajšek), месячно с 1973; работа ФРС — public domain.
try:
    data = get('https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv')
    if not data[:200].decode('utf-8', 'replace').lower().lstrip().startswith('date'): raise ValueError('чужой заголовок')
    ok += save(Path('macro') / 'FED_excess_bond_premium_monthly.csv', data)
except Exception as e: bad += 1; print('EBP', e)
# 19.12.2026: составы S&P 500 из открытого набора fja05680/sp500 (автор обновляет вручную раз в 1–3 месяца).
# Берём файл, только если он прошёл проверки: заголовок, последняя дата не раньше нашей, размер не меньше 90%.
FJA = 'https://raw.githubusercontent.com/fja05680/sp500/master/'
SP = {'SP500_constituents_by_date_1996-2026.csv': ('S%26P%20500%20Historical%20Components%20%26%20Changes%20(Updated).csv', 'date,tickers'),
      'SP500_changes_since_2019.csv': ('sp500_changes_since_2019.csv', 'date,add,remove'),
      'SP500_tickers_in_out.csv': ('sp500_ticker_start_end.csv', 'ticker,start_date,end_date')}
def last_date(text):
    d = [l[:10] for l in text.splitlines() if l[:4].isdigit()]
    return max(d) if d else ''
for name, (src, head) in SP.items():
    f = Path('sp500') / name
    try:
        data = get(FJA + src); text = data.decode('utf-8')
        if not text.startswith(head): raise ValueError('чужой заголовок')
        old = f.read_text() if f.exists() else ''
        if last_date(text) < last_date(old): raise ValueError(f'дата {last_date(text)} раньше нашей {last_date(old)}')
        if text == old: continue
        if save(f, data): ok += 1; print('S&P 500:', name, last_date(old), '->', last_date(text))
    except Exception as e: bad += 1; print('SP500', name, e)
print(f'обновлено {ok}, ошибок {bad}')
sys.exit(1 if bad and not ok else 0)
