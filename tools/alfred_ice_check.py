#!/usr/bin/env python3
"""20.12.2026: отдаёт ли официальный API ALFRED (архивные версии FRED) полную историю рядов ICE BofA.
В лог — только число наблюдений и первая/последняя дата, без значений и без ключа."""
import json, os, urllib.request, urllib.error
KEY = os.environ.get('FRED_API_KEY', '').strip()
if not KEY: raise SystemExit('нет FRED_API_KEY')
def q(sid, rt):
    url = (f'https://api.stlouisfed.org/fred/series/observations?series_id={sid}&api_key={KEY}&file_type=json'
           + (f'&realtime_start={rt}&realtime_end={rt}' if rt else ''))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'g-bot-data (research)'}), timeout=120) as r: j = json.loads(r.read())
    except urllib.error.HTTPError as e:
        return f'HTTP {e.code} ' + e.read()[:200].decode('utf-8', 'replace').replace(KEY, '***')
    obs = [o for o in j.get('observations', []) if o.get('value') not in ('.', '')]
    return f"{len(obs)} знач., {obs[0]['date'] if obs else '-'} … {obs[-1]['date'] if obs else '-'}"
for sid in ('BAMLH0A0HYM2', 'BAMLC0A0CM', 'BAMLH0A0HYM2EY', 'BAMLC0A0CMEY'):
    for rt in ('', '2021-01-04', '2023-06-01', '2023-11-01'):
        print(sid, 'версия', rt or 'текущая', '->', q(sid, rt))
