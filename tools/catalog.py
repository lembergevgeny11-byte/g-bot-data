#!/usr/bin/env python3
"""Пишет CATALOG.md: каждый файл с прямой ссылкой raw, размером, датой первой и последней строки."""
import csv, gzip, datetime
from pathlib import Path
RAW = 'https://raw.githubusercontent.com/lembergevgeny11-byte/g-bot-data/main/'
rows = []
for p in sorted(Path('.').rglob('*')):
    if not p.is_file() or p.parts[0] in ('.git', '.github', 'tools') or p.name in ('README.md', 'CATALOG.md'): continue
    span = ''
    if p.suffix == '.csv':
        try:
            lines = [l for l in p.read_text(errors='replace').splitlines() if l[:4].isdigit()]
            if lines: span = f'{lines[0].split(",")[0]} … {lines[-1].split(",")[0]}'
        except Exception: pass
    rows.append(f'| `{p.as_posix()}` | {p.stat().st_size // 1024} КБ | {span} | {RAW}{p.as_posix()} |')
now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
Path('CATALOG.md').write_text(f'# Каталог g-bot-data (обновлён {now})\n\n| Файл | Размер | Период | Прямая ссылка |\n|---|---|---|---|\n' + '\n'.join(rows) + '\n')
print(len(rows), 'файлов в каталоге')
