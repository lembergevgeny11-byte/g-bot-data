#!/usr/bin/env python3
"""Обновляет открытые ряды g-bot-data прямо из первоисточников (без ключей).
FRED: каждый fred/<ID>.csv перекачивается с fredgraph.csv?id=<ID>.
Фама–Френч: factors/*.csv из ZIP на сайте Кеннета Френча.
Файл перезаписывается, только если новый не меньше 90% старого (защита от обрыва)."""
import io, sys, time, urllib.request, zipfile
from pathlib import Path
UA = {'User-Agent': 'g-bot-data updater (research)'}
def get(url):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r: return r.read()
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
ok = bad = 0
names = sorted({f.stem for f in Path('fred').glob('*.csv')} | set(EXTRA))
for stem in names:
    f = Path('fred') / f'{stem}.csv'
    try: ok += save(f, get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={stem}'))
    except Exception as e: bad += 1; print('FRED', stem, e)
FF = 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/'
for name, z in {'FF5_daily.csv': 'F-F_Research_Data_5_Factors_2x3_daily_CSV.zip',
                'FF5_monthly.csv': 'F-F_Research_Data_5_Factors_2x3_CSV.zip',
                'MOM_daily.csv': 'F-F_Momentum_Factor_daily_CSV.zip',
                'MOM_monthly.csv': 'F-F_Momentum_Factor_CSV.zip'}.items():
    try:
        zf = zipfile.ZipFile(io.BytesIO(get(FF + z)))
        ok += save(Path('factors') / name, zf.read(zf.namelist()[0]))
    except Exception as e: bad += 1; print('FF', name, e)
print(f'обновлено {ok}, ошибок {bad}')
sys.exit(1 if bad and not ok else 0)
