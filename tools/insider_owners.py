"""Инсайдеры: формы SEC 3/4/5 с владельцами, 2006q1 и дальше (набор DERA «Insider Transactions Data Sets»).

Прежний набор (g-bot, sec_insider_nonderiv_2006_2026) не содержит владельцев, поэтому долю инсайдеров по нему
посчитать нельзя. Здесь из каждого квартального архива берутся шесть таблиц:
  sub    — подача: дата, форма, эмитент, тикер, признак плана 10b5-1, исходная дата для исправлений;
  owner  — владелец: CIK и роль (директор / офицер / владелец 10%), без имён и адресов;
  trans  — сделки с обычными бумагами: код, акции, цена, остаток после сделки;
  hold   — остатки без сделок;
  dtrans, dhold — то же для производных: там лежат акции класса B и паи, обмениваемые на обычные акции.
Свободный текст «характер владения» заменён хешем: он нужен только чтобы различать счета одного владельца.
Выход: _upload/insider/<квартал>_<таблица>.parquet. Запуск: python3 tools/insider_owners.py 2006q1 2026q3
"""
import io
import os
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
import zlib

import pandas as pd

UA = os.environ.get("SEC_USER_AGENT")
URL = "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/{}_form345.zip"
PAGE = "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets"
OUT = "_upload/insider"
COLS = {
    "sub": ("SUBMISSION", ["ACCESSION_NUMBER", "FILING_DATE", "PERIOD_OF_REPORT", "DATE_OF_ORIG_SUB", "DOCUMENT_TYPE",
                           "ISSUERCIK", "ISSUERTRADINGSYMBOL", "NO_SECURITIES_OWNED", "NOT_SUBJECT_SEC16", "AFF10B5ONE"]),
    "owner": ("REPORTINGOWNER", ["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP", "RPTOWNER_TITLE"]),
    "trans": ("NONDERIV_TRANS", ["ACCESSION_NUMBER", "NONDERIV_TRANS_SK", "SECURITY_TITLE", "TRANS_DATE", "TRANS_FORM_TYPE",
                                 "TRANS_CODE", "EQUITY_SWAP_INVOLVED", "TRANS_SHARES", "TRANS_PRICEPERSHARE",
                                 "TRANS_ACQUIRED_DISP_CD", "SHRS_OWND_FOLWNG_TRANS", "DIRECT_INDIRECT_OWNERSHIP",
                                 "NATURE_OF_OWNERSHIP"]),
    "hold": ("NONDERIV_HOLDING", ["ACCESSION_NUMBER", "NONDERIV_HOLDING_SK", "SECURITY_TITLE", "SHRS_OWND_FOLWNG_TRANS",
                                  "DIRECT_INDIRECT_OWNERSHIP", "NATURE_OF_OWNERSHIP"]),
    # акции класса B и паи, которые меняются на обычные акции, эмитенты пишут в таблицу производных
    "dtrans": ("DERIV_TRANS", ["ACCESSION_NUMBER", "DERIV_TRANS_SK", "SECURITY_TITLE", "CONV_EXERCISE_PRICE", "TRANS_DATE", "TRANS_CODE",
                               "TRANS_SHARES", "TRANS_ACQUIRED_DISP_CD", "UNDLYNG_SEC_TITLE", "UNDLYNG_SEC_SHARES",
                               "SHRS_OWND_FOLWNG_TRANS", "DIRECT_INDIRECT_OWNERSHIP", "NATURE_OF_OWNERSHIP"]),
    "dhold": ("DERIV_HOLDING", ["ACCESSION_NUMBER", "DERIV_HOLDING_SK", "SECURITY_TITLE", "CONV_EXERCISE_PRICE", "UNDLYNG_SEC_TITLE",
                                "UNDLYNG_SEC_SHARES", "SHRS_OWND_FOLWNG_TRANS", "DIRECT_INDIRECT_OWNERSHIP", "NATURE_OF_OWNERSHIP"]),
}
DATES = ["FILING_DATE", "PERIOD_OF_REPORT", "DATE_OF_ORIG_SUB", "TRANS_DATE"]
NUMS = ["UNDLYNG_SEC_SHARES", "CONV_EXERCISE_PRICE", "TRANS_SHARES", "TRANS_PRICEPERSHARE", "SHRS_OWND_FOLWNG_TRANS"]


def quarters(a, b):
    y, q = int(a[:4]), int(a[5])
    while (y, q) <= (int(b[:4]), int(b[5])):
        yield f"{y}q{q}"
        y, q = (y, q + 1) if q < 4 else (y + 1, 1)


def fetch(url):
    for i in range(6):   # sec.gov изредка отвечает 404 на существующий архив, повтор помогает
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=180) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise SystemExit(f"{url}: HTTP 403")
            print(url, "HTTP", e.code, "повтор", flush=True)
            time.sleep(5 * (i + 1))
        except OSError:
            time.sleep(5 * (i + 1))
    raise SystemExit(f"{url}: не скачалось")


def links():
    """Адреса с самой страницы SEC: у части кварталов имя файла или папка отличаются от общего вида."""
    page = fetch(PAGE).decode("utf-8", "replace")
    out = {}
    for href in re.findall(r'href="([^"]+\.zip)"', page):
        m = re.search(r"(20\d\d)[-_]?q([1-4])", os.path.basename(href), re.I)
        if m:
            out[f"{m[1]}q{m[2]}"] = href if href.startswith("http") else "https://www.sec.gov" + href
    return out


def main(first, last):
    if not UA:
        raise SystemExit("Нет секрета SEC_USER_AGENT")
    os.makedirs(OUT, exist_ok=True)
    url = links()
    print("на странице SEC кварталов:", len(url), {q: u for q, u in url.items() if u != URL.format(q)}, flush=True)
    for q in quarters(first, last):
        z = zipfile.ZipFile(io.BytesIO(fetch(url.get(q, URL.format(q)))))
        names = {os.path.basename(n).upper(): n for n in z.namelist()}
        log = []
        for key, (table, cols) in COLS.items():
            with z.open(names[table + ".TSV"]) as f:
                d = pd.read_csv(f, sep="\t", dtype=str, quoting=3, on_bad_lines="warn", encoding_errors="replace")
            missing = [c for c in cols if c not in d]
            d = d.reindex(columns=cols)
            for c in DATES:
                if c in d:
                    d[c] = pd.to_datetime(d[c], format="%d-%b-%Y", errors="coerce")
            for c in NUMS:
                if c in d:
                    d[c] = pd.to_numeric(d[c], errors="coerce")
            if "NATURE_OF_OWNERSHIP" in d:
                s = d.pop("NATURE_OF_OWNERSHIP").fillna("").str.strip().str.lower()
                d["NATURE_HASH"] = [zlib.crc32(v.encode()) if v else 0 for v in s]
            d.to_parquet(f"{OUT}/{q}_{key}.parquet", compression="zstd", index=False)
            log.append(f"{key} {len(d)}" + (f" нет колонок {missing}" if missing else ""))
        print(q, "; ".join(log), flush=True)
        time.sleep(0.5)


if __name__ == "__main__":
    main(*sys.argv[1:3])
