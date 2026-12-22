"""13F: позиции каждого управляющего по кварталам, все архивы SEC «Form 13F Data Sets» с 2013 года.

Нужны, чтобы считать изменение доли фондов по одним и тем же управляющим: число отчётов выросло
с ~3,5 до ~9 тысяч в квартал, и общая сумма растёт сама по себе от новых подающих.
Из каждого архива берутся:
  sub — отчёт: ACCESSION_NUMBER, CIK управляющего, период, дата подачи, вид отчёта и поправки (без имён и адресов),
        число строк и сумма с итоговой страницы для сверки (TABLEENTRYTOTAL, TABLEVALUETOTAL);
  pos — позиции в акциях (SSHPRNAMTTYPE = SH) без опционов, сложенные по отчёту и CUSIP: sh (акции), val (стоимость).
Ловушка: val до отчётов, поданных 03.01.2023, в тысячах долларов, позже в долларах, часть подающих ошибается.
Выход: _upload/f13/<архив>_sub.parquet и _pos.parquet. Запуск: python3 tools/f13_positions.py
"""
import os
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile

import pandas as pd

UA = os.environ.get("SEC_USER_AGENT")
PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"
OUT = "_upload/f13"
TMP = "_f13_tmp.zip"
SUB = ["ACCESSION_NUMBER", "FILING_DATE", "SUBMISSIONTYPE", "CIK", "PERIODOFREPORT"]
COV = ["ACCESSION_NUMBER", "ISAMENDMENT", "AMENDMENTNO", "AMENDMENTTYPE", "REPORTTYPE"]
SUM = ["ACCESSION_NUMBER", "TABLEENTRYTOTAL", "TABLEVALUETOTAL"]
INF = ["ACCESSION_NUMBER", "CUSIP", "VALUE", "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"]


def fetch(url, path):
    for i in range(6):   # sec.gov изредка отвечает 404 на существующий архив, повтор помогает
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r, open(path, "wb") as f:
                while block := r.read(1 << 20):
                    f.write(block)
            return
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise SystemExit(f"{url}: HTTP 403")
            print(url, "HTTP", e.code, "повтор", flush=True)
        except OSError as e:
            print(url, type(e).__name__, "повтор", flush=True)
        time.sleep(5 * (i + 1))
    raise SystemExit(f"{url}: не скачалось")


def table(z, name, cols, **kw):
    path = next(n for n in z.namelist() if os.path.basename(n).upper() == name + ".TSV")
    return pd.read_csv(z.open(path), sep="\t", dtype=str, quoting=3, on_bad_lines="warn", encoding_errors="replace",
                       usecols=lambda c: c.upper() in cols, **kw)


def main():
    if not UA:
        raise SystemExit("Нет секрета SEC_USER_AGENT")
    os.makedirs(OUT, exist_ok=True)
    fetch(PAGE, TMP)
    page = open(TMP, encoding="utf-8", errors="replace").read()
    urls = sorted({h if h.startswith("http") else "https://www.sec.gov" + h
                   for h in re.findall(r'href="([^"]*form13f[^"]*\.zip)"', page, re.I)})
    print("архивов на странице SEC:", len(urls), flush=True)
    if len(urls) < 50:
        raise SystemExit("архивов меньше ожидаемого, страница SEC изменилась")
    for u in urls:
        name = os.path.basename(u)[:-4]
        fetch(u, TMP)
        with zipfile.ZipFile(TMP) as z:
            sub = table(z, "SUBMISSION", SUB).rename(columns=str.upper)
            for n, cols in (("COVERPAGE", COV), ("SUMMARYPAGE", SUM)):
                sub = sub.merge(table(z, n, cols).rename(columns=str.upper).drop_duplicates("ACCESSION_NUMBER"),
                                on="ACCESSION_NUMBER", how="left")
            for c in ("FILING_DATE", "PERIODOFREPORT"):
                sub[c] = pd.to_datetime(sub[c], format="%d-%b-%Y", errors="coerce")
            for c in ("TABLEENTRYTOTAL", "TABLEVALUETOTAL"):
                sub[c] = pd.to_numeric(sub[c], errors="coerce")
            rows, parts = [], []
            for d in table(z, "INFOTABLE", INF, chunksize=1_000_000):
                d = d.rename(columns=str.upper)
                rows.append(d.groupby("ACCESSION_NUMBER").size())
                d = d[(d.SSHPRNAMTTYPE.str.upper() == "SH") & d.PUTCALL.isna()]
                d = d.assign(CUSIP=d.CUSIP.str.upper().str.strip(), sh=pd.to_numeric(d.SSHPRNAMT, errors="coerce"),
                             val=pd.to_numeric(d.VALUE, errors="coerce"))
                parts.append(d.groupby(["ACCESSION_NUMBER", "CUSIP"])[["sh", "val"]].sum())
        pos = pd.concat(parts).groupby(level=[0, 1]).sum().reset_index()
        sub["rows"] = sub.ACCESSION_NUMBER.map(pd.concat(rows).groupby(level=0).sum())
        sub["archive"] = name
        sub.to_parquet(f"{OUT}/{name}_sub.parquet", compression="zstd", index=False)
        pos.to_parquet(f"{OUT}/{name}_pos.parquet", compression="zstd", index=False)
        lost = (sub.rows < sub.TABLEENTRYTOTAL).sum()
        print(f"{name}: отчётов {len(sub)}, позиций {len(pos)}, строк меньше заявленного у {lost}", flush=True)
        time.sleep(0.5)
    os.remove(TMP)


if __name__ == "__main__":
    sys.exit(main())
