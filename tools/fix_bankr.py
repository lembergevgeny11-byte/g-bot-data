"""Разовая чистка sec/history/bankr (16.12.2026, по замечанию 5 проверки Проекта_123).

1. Дубли efts: одна подача 8-K приходила несколько раз (основной документ и приложения) — оставляем
   одну строку на (event, cik, accession). Строки делистинга с одним accession и разными CIK
   (подача от нескольких эмитентов) — не дубли, остаются.
2. До 23.08.2004 (поиск по тексту "Chapter 11"): match=text делится на text_item3 (в 8-K старый
   пункт 3 «Bankruptcy or Receivership») и text_other (шум). Ничего не удаляется.
3. Квартал 2004q3 пересобирается заново (tools/history_drip.py): раньше 8-K старого формата
   с 01.07 по 22.08.2004 в него не попадали.
Повторный запуск безопасен. Бэкап до чистки — ветка claude/backup-bankr-2026-12-16 (коммит 590a752).
"""
import csv, glob, gzip, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import history_drip as hd

tot0 = tot1 = 0
for f in sorted(glob.glob("sec/history/bankr/*.csv.gz")):
    if f.endswith("2004q3.csv.gz"):
        continue
    with gzip.open(f, "rt", newline="") as h:
        r = list(csv.reader(h))
    head, rows = r[0], r[1:]
    seen, out = set(), []
    for x in rows:
        if x[7] == "text":
            x[7] = hd.text_match(x[5].split(";"))
        k = (x[0], x[1], x[6])
        if k not in seen:
            seen.add(k)
            out.append(x)
    tot0 += len(rows); tot1 += len(out)
    if out != rows:
        hd.write_csv_gz(f, head, out)
print("строк было", tot0, "стало", tot1)
hd.log(f"чистка bankr (tools/fix_bankr.py): дубли efts убраны, строк {tot0} → {tot1} (без 2004q3); "
       f"match=text разделён на text_item3/text_other")
msg = hd.sec_bankr_unit("2004q3")
hd.log(f"sec_bankr 2004q3 пересобран (8-K старого формата с 01.07.2004): {msg}")
print("2004q3:", msg)
