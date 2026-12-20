#!/usr/bin/env python3
"""20.12.2026: сводка по двум наборам без лицензии перед приватным релизом в g-bot (релиз делает Евгений).
Ничего не сохраняет и не выкладывает: в лог только коммит источника, имена файлов, размеры, sha256 и покрытие."""
import hashlib, io, json, re, subprocess, sys, urllib.request, zipfile
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'g-bot-data (research)'}), timeout=300) as r: return r.read()
sha = lambda b: hashlib.sha256(b).hexdigest()
ONLY_DC = len(sys.argv) > 1
# 1. sovai/bankruptcy (Hugging Face)
if ONLY_DC: info = {'siblings': []}
else:
  info = None
if info is None: info = json.loads(get('https://huggingface.co/api/datasets/sovai/bankruptcy'))
rev = info.get('sha'); ONLY_DC or print('sovai/bankruptcy commit', rev, 'lastModified', info.get('lastModified'), 'gated', info.get('gated'), 'license', (info.get('cardData') or {}).get('license'))
files = [s['rfilename'] for s in info.get('siblings', [])]; print('files', files)
import pyarrow.parquet as pq
for f in files:
    url = f'https://huggingface.co/datasets/sovai/bankruptcy/resolve/{rev}/{f}'
    b = get(url); print('FILE', f, len(b), 'sha256', sha(b), 'url', url)
    if f.endswith('.parquet'):
        t = pq.read_table(io.BytesIO(b)); print('  rows', t.num_rows, 'cols', t.column_names)
        if 'date' in t.column_names:
            d = t.column('date').to_pylist(); print('  date', min(d), max(d))
        if 'ticker' in t.column_names: print('  tickers', len(set(t.column('ticker').to_pylist())))
# 2. danpelis/DividendChampionPredictor (GitHub)
head = subprocess.run(['git', 'ls-remote', 'https://github.com/danpelis/DividendChampionPredictor', 'HEAD'], capture_output=True, text=True).stdout.split()[0]
url = f'https://codeload.github.com/danpelis/DividendChampionPredictor/zip/{head}'
b = get(url); print('DC commit', head, 'zip', len(b), 'sha256', sha(b), 'url', url)
z = zipfile.ZipFile(io.BytesIO(b)); names = [n for n in z.namelist() if not n.endswith('/')]
print('  files total', len(names), 'license-like', [n for n in names if re.search(r'licen', n, re.I)])
data = [n for n in names if '/data/' in n]
print('  data files', len(data), 'bytes', sum(z.getinfo(n).file_size for n in data))
for n in sorted(data)[:5] + ['...'] + sorted(data)[-5:]: print('   ', n)
ext = {}
for n in data: ext[n.rsplit('.', 1)[-1]] = ext.get(n.rsplit('.', 1)[-1], 0) + 1
print('  data ext', ext)
xl = sorted(n for n in data if n.endswith(('.xls', '.xlsx')))
from collections import Counter
print('  xls folders', Counter(n.rsplit('/', 1)[0].split('/', 1)[1] for n in xl))
for n in xl[:4] + xl[-4:]: print('   XL', n.split('/', 1)[1], z.getinfo(n).file_size)
other = Counter(n.split('/', 1)[1].split('/')[1] if n.count('/') > 2 else '.' for n in data)
print('  data subfolders', other)
