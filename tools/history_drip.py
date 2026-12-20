"""Постепенная докачка истории (решение Евгения 13.12.2026: «не скачать всё сейчас, а сделать максимум со временем»).

Каждый прогон берёт небольшие порции, пока не кончится бюджет минут (--budget-min),
и запоминает, докуда дошёл, в sec/history/_state.json. Следующий прогон продолжает с того же места.

Источники по приоритету:
  1. sec_bankr — банкротства и делистинги по отчётам SEC, по кварталам от новых к старым (2026→2001):
       * 8-K с пунктом 1.03 (банкротство) — полнотекстовый поиск EDGAR (efts), с 23.08.2004 (match=items);
         до 23.08.2004 — 8-K с текстом "Chapter 11": match=text_item3, если в 8-K старый пункт 3
         «Bankruptcy or Receivership» (надёжнее), иначе match=text_other (много шума: упоминания чужих
         дел, клиентов, выхода из банкротства);
       * дубли efts (одна подача приходит несколько раз — основной документ и приложения) убираются
         по (event, cik, accession);
       * Form 25 / 25-NSE (делистинг) и 15-12B / 15-12G (снятие с регистрации) — квартальный индекс EDGAR form.idx.
  2. nport — отчёты фондов N-PORT (DERA), по кварталам 2019q4→: чистые активы и месячные доходности классов.
       Читает из zip только нужные таблицы через HTTP Range, не скачивая архив целиком (если сервер не даёт Range — качает целиком).
  2b. nport_ext — скрытые таблицы тех же архивов N-PORT (решение Евгения 20.12.2026, строка 69 листа «Базы данных»):
       чувствительность к ставке (DV01/DV100 по срокам) и к кредитному спреду IG/HY, месячные продажи/выкупы/реинвестирование,
       реализованная и нереализованная прибыль (всего и по классам активов), займы до и после 1 года, привилегированные акции;
       по долговым бумагам — доля чистых активов в дефолте, с просрочкой купона и с PIK (сумма PERCENTAGE по фонду-отчёту).
       Архив качается целиком во /tmp (таблица позиций большая, Range по кускам слишком медленный) и удаляется после квартала.
  3. finra (выключена по умолчанию) — дневной объём коротких продаж FINRA по месяцам с 2009-08 (только площадки FINRA; это не short interest).
       Фильтр тикеров: история S&P 500 из sp500/.
  (рейтинги 17g-7 — ждут адресов файлов агентств, см. README.)

Выход: sec/history/bankr/<квартал>.csv.gz (в репо), N-PORT (и nport_ext: <квартал>_ext_*.parquet) и FINRA — в _upload/, workflow кладёт их в Releases и удаляет.
Состояние sec/history/_state.json, журнал sec/history/_log.md (без User-Agent).
Скрипт ничего не удаляет и таблицы не меняет. Запуск: по расписанию, вручную или при правке этого файла.
"""
import argparse
import csv
import datetime as dt
import gzip
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

UA = os.environ.get("SEC_USER_AGENT", "g-bot research admin@example.com")
OUT = "sec/history"
UP = "_upload"
import re
IDX_RE = re.compile(r"\s*(.*?)\s+(\d+)\s+(\d{4}-\d{2}-\d{2})\s+(\S+)\s*$")
STATE = os.path.join(OUT, "_state.json")
LOG = os.path.join(OUT, "_log.md")
T0 = time.time()


# ---------- сеть ----------
LAST = {"code": None}


def get(url, headers=None, tries=4, binary=False):
    h = {"User-Agent": UA}
    h.update(headers or {})
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=90) as r:
                b = r.read()
                return b if binary else b.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            LAST["code"] = e.code
            if e.code in (403, 404):
                return None
            time.sleep(3 * (i + 1))
        except Exception:
            time.sleep(3 * (i + 1))
    return None


class RangeFile(io.RawIOBase):
    """Файл по HTTP с чтением кусками (Range) — чтобы zipfile брал только нужные таблицы."""

    def __init__(self, url):
        self.url, self.pos = url, 0
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            self.size = int(r.headers["Content-Length"])
            if r.headers.get("Accept-Ranges", "").lower() != "bytes":
                raise IOError("no range")

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        if n <= 0 or self.pos >= self.size:
            return b""
        end = min(self.pos + n, self.size) - 1
        b = get(self.url, {"Range": f"bytes={self.pos}-{end}"}, binary=True) or b""
        self.pos += len(b)
        return b

    def readinto(self, buf):
        b = self.read(len(buf))
        buf[: len(b)] = b
        return len(b)


# ---------- состояние ----------
def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {}


def save_state(st):
    os.makedirs(OUT, exist_ok=True)
    json.dump(st, open(STATE, "w"), indent=1, sort_keys=True)


def log(line):
    os.makedirs(OUT, exist_ok=True)
    with open(LOG, "a") as f:
        f.write(f"- {dt.datetime.utcnow():%Y-%m-%d %H:%M} UTC {line}\n")
    print(line, flush=True)


def write_csv_gz(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


# ---------- порции ----------
def quarters(first, last):
    """Список 'YYYYqN' от last к first (новые первыми)."""
    y, q = last
    out = []
    while (y, q) >= first:
        out.append(f"{y}q{q}")
        q -= 1
        if q == 0:
            y, q = y - 1, 4
    return out


def last_full_quarter(today):
    q = (today.month - 1) // 3
    return (today.year, q) if q else (today.year - 1, 4)


# ---------- 1. SEC банкротства ----------
_PROBED = False

def sec_bankr_unit(unit):
    y, q = int(unit[:4]), int(unit[-1])
    start = dt.date(y, 3 * q - 2, 1)
    end = (dt.date(y + (q == 4), (3 * q) % 12 + 1, 1) - dt.timedelta(days=1))
    rows = []
    # 8-K: пункт 1.03 (с 23.08.2004) или текст "Chapter 11" (раньше); квартал перехода 2004q3 — оба запроса
    cut = dt.date(2004, 8, 23)
    parts = []
    if start < cut:
        parts.append((False, start, min(end, cut - dt.timedelta(days=1))))
    if end >= cut:
        parts.append((True, max(start, cut), end))
    for use_items, a, b in parts:
        sec_bankr_8k(unit, use_items, a, b, rows)
    sec_bankr_index(unit, y, q, rows)
    seen, out = set(), []
    for r in rows:
        k = (r[0], r[1], r[6])
        if k not in seen:
            seen.add(k)
            out.append(r)
    write_csv_gz(f"{OUT}/bankr/{unit}.csv.gz",
                 ["event", "cik", "name", "form", "date", "items", "accession", "match"], out)
    nb = sum(r[0] == "bankruptcy_8k" for r in out)
    return f"{len(out)} строк, банкротств 8-K: {nb}"


def text_match(items):
    return "text_item3" if "3" in items else "text_other"


def sec_bankr_8k(unit, use_items, start, end, rows):
    query = '"Item 1.03"' if use_items else '"Chapter 11"'
    frm, total = 0, None
    while True:
        url = (f"https://efts.sec.gov/LATEST/search-index?q={urllib.parse.quote(query)}&forms=8-K"
               f"&dateRange=custom&startdt={start}&enddt={end}&from={frm}")
        txt = get(url)
        if txt is None:
            raise RuntimeError(f"efts недоступен: {unit}, HTTP {LAST['code']}")
        j = json.loads(txt)
        hits = j.get("hits", {}).get("hits", [])
        global _PROBED
        if not _PROBED and hits:
            _PROBED = True
            log(f"формат efts: ключи ответа {sorted(j)[:8]}, поля записи {sorted(hits[0].get('_source', {}))[:20]}")
        total = j.get("hits", {}).get("total", {}).get("value", 0)
        for h in hits:
            s = h.get("_source", {})
            items = s.get("items") or []
            if use_items and "1.03" not in items:
                continue
            rows.append(["bankruptcy_8k", ";".join(s.get("ciks", [])), ";".join(s.get("display_names", [])),
                         s.get("form", ""), s.get("file_date", ""), ";".join(items),
                         s.get("adsh", h.get("_id", "").split(":")[0]),
                         "items" if use_items else text_match(items)])
        frm += len(hits)
        if not hits or frm >= min(total, 10000):
            break
        time.sleep(0.15)
    if total and total > 10000:
        log(f"sec_bankr {unit}: efts >10000 совпадений, взяты первые 10000")


def sec_bankr_index(unit, y, q, rows):
    # Делистинги и снятие с регистрации: квартальный индекс (одна подача может быть от нескольких CIK — это не дубли)
    idx = get(f"https://www.sec.gov/Archives/edgar/full-index/{y}/QTR{q}/form.idx")
    if idx is None:
        raise RuntimeError(f"form.idx недоступен: {unit}, HTTP {LAST['code']}")
    kinds = {"25-NSE": "delist_25", "25": "delist_25", "15-12B": "dereg_15", "15-12G": "dereg_15"}
    for ln in idx.splitlines():
        form = ln.split(" ", 1)[0]
        if form in kinds:
            # формат: Form Type | Company Name | CIK | Date Filed | File Name (колонки фиксированной ширины)
            m = IDX_RE.match(ln[len(form):])
            if not m:
                continue
            name, cik, date, fname = m.groups()
            rows.append([kinds[form], cik, name, form, date, "", fname.split("/")[-1].replace(".txt", ""), "index"])


# ---------- 2. N-PORT ----------
NPORT_TABLES = {
    "SUBMISSION.tsv": ["ACCESSION_NUMBER", "FILING_DATE", "REPORT_DATE", "SUB_TYPE"],
    "REGISTRANT.tsv": ["ACCESSION_NUMBER", "CIK", "REGISTRANT_NAME"],
    "FUND_REPORTED_INFO.tsv": ["ACCESSION_NUMBER", "SERIES_ID", "SERIES_NAME", "TOTAL_ASSETS",
                               "TOTAL_LIABILITIES", "NET_ASSETS"],
    "MONTHLY_TOTAL_RETURN.tsv": None,  # все колонки (класс и доходности за 3 месяца)
}


def nport_unit(unit):
    import pandas as pd
    url = f"https://www.sec.gov/files/dera/data/form-n-port-data-sets/{unit}_nport.zip"
    tmp = None
    try:
        src = RangeFile(url)
        mode = "range"
    except Exception:
        b = get(url, binary=True)
        if b is None:
            raise RuntimeError(f"нет архива {unit}")
        tmp = f"/tmp/{unit}_nport.zip"
        open(tmp, "wb").write(b)
        src, mode = tmp, "full"
    out = {}
    with zipfile.ZipFile(src) as z:
        names = set(z.namelist())
        for t, cols in NPORT_TABLES.items():
            if t not in names:
                continue
            with z.open(t) as f:
                df = pd.read_csv(f, sep="\t", dtype=str, usecols=cols, on_bad_lines="skip", encoding_errors="replace")
            out[t.replace(".tsv", "")] = df
    if tmp:
        os.remove(tmp)
    sub = out["SUBMISSION"].merge(out["REGISTRANT"], on="ACCESSION_NUMBER", how="left")
    fri = out["FUND_REPORTED_INFO"].merge(sub, on="ACCESSION_NUMBER", how="left")
    os.makedirs(f"{UP}/nport", exist_ok=True)
    fri.to_parquet(f"{UP}/nport/{unit}_funds.parquet", index=False)
    if "MONTHLY_TOTAL_RETURN" in out:
        out["MONTHLY_TOTAL_RETURN"].to_parquet(f"{UP}/nport/{unit}_returns.parquet", index=False)
    return f"фондов-отчётов {len(fri)}, режим {mode}"


# ---------- 2b. N-PORT, скрытые таблицы ----------
NPORT_EXT_FRI = [
    "ACCESSION_NUMBER", "SERIES_ID", "TOTAL_ASSETS", "TOTAL_LIABILITIES", "NET_ASSETS", "ASSETS_INVESTED",
    "BORROWING_PAY_WITHIN_1YR", "CTRLD_COMPANIES_PAY_WITHIN_1YR", "OTHER_AFFILIA_PAY_WITHIN_1YR", "OTHER_PAY_WITHIN_1YR",
    "BORROWING_PAY_AFTER_1YR", "CTRLD_COMPANIES_PAY_AFTER_1YR", "OTHER_AFFILIA_PAY_AFTER_1YR", "OTHER_PAY_AFTER_1YR",
    "DELAYED_DELIVERY", "STANDBY_COMMITMENT", "LIQUIDATION_PREFERENCE", "CASH_NOT_RPTD_IN_C_OR_D",
    "CREDIT_SPREAD_3MON_INVEST", "CREDIT_SPREAD_1YR_INVEST", "CREDIT_SPREAD_5YR_INVEST", "CREDIT_SPREAD_10YR_INVEST",
    "CREDIT_SPREAD_30YR_INVEST", "CREDIT_SPREAD_3MON_NONINVEST", "CREDIT_SPREAD_1YR_NONINVEST", "CREDIT_SPREAD_5YR_NONINVEST",
    "CREDIT_SPREAD_10YR_NONINVEST", "CREDIT_SPREAD_30YR_NONINVEST", "IS_NON_CASH_COLLATERAL",
    "NET_REALIZE_GAIN_NONDERIV_MON1", "NET_UNREALIZE_AP_NONDERIV_MON1", "NET_REALIZE_GAIN_NONDERIV_MON2",
    "NET_UNREALIZE_AP_NONDERIV_MON2", "NET_REALIZE_GAIN_NONDERIV_MON3", "NET_UNREALIZE_AP_NONDERIV_MON3",
    "SALES_FLOW_MON1", "REINVESTMENT_FLOW_MON1", "REDEMPTION_FLOW_MON1", "SALES_FLOW_MON2", "REINVESTMENT_FLOW_MON2",
    "REDEMPTION_FLOW_MON2", "SALES_FLOW_MON3", "REINVESTMENT_FLOW_MON3", "REDEMPTION_FLOW_MON3",
]
DEBT_FLAGS = {"IS_DEFAULT": "default", "ARE_ANY_INTEREST_PAYMENT": "arrears", "IS_ANY_PORTION_INTEREST_PAID": "pik"}


def download(url, path, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r, open(path, "wb") as f:
                while True:
                    b = r.read(1 << 22)
                    if not b:
                        break
                    f.write(b)
            return path
        except urllib.error.HTTPError as e:
            LAST["code"] = e.code
            if e.code in (403, 404):
                break
            time.sleep(5 * (i + 1))
        except Exception:
            time.sleep(5 * (i + 1))
    if os.path.exists(path):
        os.remove(path)
    raise RuntimeError(f"не скачан {url.rsplit('/', 1)[-1]} (код {LAST['code']})")


def nport_ext_unit(unit, src=None):
    import numpy as np
    import pandas as pd
    url = f"https://www.sec.gov/files/dera/data/form-n-port-data-sets/{unit}_nport.zip"
    tmp = src or download(url, f"/tmp/{unit}_nport.zip")
    os.makedirs(f"{UP}/nport", exist_ok=True)
    msg = []

    def rd(z, t, cols, **kw):
        want = set(cols)
        return pd.read_csv(z.open(t), sep="\t", dtype=str, usecols=lambda c: c in want,
                           on_bad_lines="skip", encoding_errors="replace", **kw)

    try:
        with zipfile.ZipFile(tmp) as z:
            names = set(z.namelist())
            fri = rd(z, "FUND_REPORTED_INFO.tsv", NPORT_EXT_FRI)
            fri.to_parquet(f"{UP}/nport/{unit}_ext_info.parquet", index=False)
            msg.append(f"info {len(fri)}")
            if "INTEREST_RATE_RISK.tsv" in names:
                with z.open("INTEREST_RATE_RISK.tsv") as f:
                    irr = pd.read_csv(f, sep="\t", dtype=str, on_bad_lines="skip", encoding_errors="replace")
                irr.to_parquet(f"{UP}/nport/{unit}_ext_rate_risk.parquet", index=False)
                msg.append(f"rate_risk {len(irr)}")
            if "MONTHLY_RETURN_CAT_INSTRUMENT.tsv" in names:
                with z.open("MONTHLY_RETURN_CAT_INSTRUMENT.tsv") as f:
                    cat = pd.read_csv(f, sep="\t", dtype=str, on_bad_lines="skip", encoding_errors="replace")
                cat.to_parquet(f"{UP}/nport/{unit}_ext_gain_by_cat.parquet", index=False)
                msg.append(f"gain_by_cat {len(cat)}")
            if {"DEBT_SECURITY.tsv", "FUND_REPORTED_HOLDING.tsv"} <= names:
                ids = {"debt": []}
                ids.update({k: [] for k in DEBT_FLAGS.values()})
                for ch in rd(z, "DEBT_SECURITY.tsv", ["HOLDING_ID", *DEBT_FLAGS], chunksize=2_000_000):
                    hid = pd.to_numeric(ch["HOLDING_ID"], errors="coerce")
                    ok = hid.notna()
                    ids["debt"].append(hid[ok].astype("int64").to_numpy())
                    for col, key in DEBT_FLAGS.items():
                        if col in ch:
                            y = ok & ch[col].fillna("").str.upper().eq("Y")
                            ids[key].append(hid[y].astype("int64").to_numpy())
                ids = {k: np.unique(np.concatenate(v)) if v else np.array([], dtype="int64") for k, v in ids.items()}
                parts = []
                for ch in rd(z, "FUND_REPORTED_HOLDING.tsv", ["HOLDING_ID", "ACCESSION_NUMBER", "PERCENTAGE", "CURRENCY_VALUE"],
                             chunksize=2_000_000):
                    hid = pd.to_numeric(ch["HOLDING_ID"], errors="coerce").fillna(-1).astype("int64").to_numpy()
                    debt = np.isin(hid, ids["debt"])
                    if not debt.any():
                        continue
                    ch = ch[debt]
                    hid = hid[debt]
                    pct = pd.to_numeric(ch["PERCENTAGE"], errors="coerce").fillna(0.0).to_numpy()
                    val = pd.to_numeric(ch["CURRENCY_VALUE"], errors="coerce").fillna(0.0).to_numpy()
                    d = {"ACCESSION_NUMBER": ch["ACCESSION_NUMBER"].to_numpy(), "n_debt": 1, "debt_pct": pct, "debt_value": val}
                    for key in DEBT_FLAGS.values():
                        m = np.isin(hid, ids[key])
                        d[f"n_{key}"] = m.astype("int64")
                        d[f"{key}_pct"] = np.where(m, pct, 0.0)
                        d[f"{key}_value"] = np.where(m, val, 0.0)
                    parts.append(pd.DataFrame(d).groupby("ACCESSION_NUMBER").sum())
                if parts:
                    agg = pd.concat(parts).groupby(level=0).sum().reset_index()
                    agg.to_parquet(f"{UP}/nport/{unit}_ext_debt_flags.parquet", index=False)
                    msg.append(f"debt_flags {len(agg)} (бумаг: долг {len(ids['debt'])}, дефолт {len(ids['default'])}, "
                               f"просрочка {len(ids['arrears'])}, PIK {len(ids['pik'])})")
    finally:
        if src is None and os.path.exists(tmp):
            os.remove(tmp)
    return ", ".join(msg)


# ---------- 3. FINRA ----------
_KEEP = None


def finra_universe():
    global _KEEP
    if _KEEP is not None:
        return _KEEP
    import pandas as pd
    tick = set()
    with open("sp500/SP500_tickers_in_out.csv") as f:
        tick |= {r["ticker"].strip().upper() for r in csv.DictReader(f)}
    tick |= {t.replace("-", ".") for t in tick}
    _KEEP = tick
    return tick


def finra_unit(unit):
    import pandas as pd
    keep = finra_universe()
    y, m = int(unit[:4]), int(unit[5:7])
    d = dt.date(y, m, 1)
    agg, days_ok = {}, 0
    while d.month == m:
        if d.weekday() < 5:
            pref = ["CNMS"] if d >= dt.date(2018, 8, 1) else ["FNSQ", "FNYX", "FNRA", "FNQC"]
            got = False
            for p in pref:
                txt = get(f"https://cdn.finra.org/equity/regsho/daily/{p}shvol{d:%Y%m%d}.txt")
                if not txt:
                    continue
                got = True
                lines = txt.splitlines()
                head = lines[0].split("|")
                ix = {h.strip(): i for i, h in enumerate(head)}
                for ln in lines[1:]:
                    s = ln.split("|")
                    if len(s) < len(head) or not s[0].isdigit():
                        continue
                    sym = s[ix["Symbol"]].strip().upper()
                    if sym not in keep:
                        continue
                    a = agg.setdefault((d.isoformat(), sym), [0.0, 0.0, p])
                    a[0] += float(s[ix["ShortVolume"]] or 0)
                    a[1] += float(s[ix["TotalVolume"]] or 0)
                    if a[2] != p:
                        a[2] = "TRF_sum"
            days_ok += got
        d += dt.timedelta(days=1)
    df = pd.DataFrame([(k[0], k[1], v[0], v[1], v[2]) for k, v in agg.items()],
                      columns=["date", "symbol", "short_vol", "total_vol", "src"])
    os.makedirs(f"{UP}/finra", exist_ok=True)
    df.to_parquet(f"{UP}/finra/{unit}.parquet", index=False)
    return f"дней с файлами {days_ok}, строк {len(df)}"


# ---------- главный цикл ----------
def plan(today):
    lq = last_full_quarter(today)
    months = []
    y, m = 2009, 8
    while (y, m) < (today.year, today.month):
        months.append(f"{y}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return [
        ("sec_bankr", quarters((2001, 1), lq), sec_bankr_unit),
        ("nport", list(reversed(quarters((2019, 4), lq))), nport_unit),
        ("nport_ext", list(reversed(quarters((2019, 4), lq))), nport_ext_unit),
        ("finra", list(reversed(months)), finra_unit),
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget-min", type=float, default=12, help="жёсткий бюджет минут на прогон")
    ap.add_argument("--only", default="sec_bankr,nport,nport_ext", help="через запятую: sec_bankr,nport,nport_ext,finra (finra выключена до решения по условиям FINRA)")
    ap.add_argument("--max-units", type=int, default=999)
    a = ap.parse_args()
    st = load_state()
    log(f"старт: SEC_USER_AGENT задан: {'да' if os.environ.get('SEC_USER_AGENT') else 'НЕТ'}, бюджет {a.budget_min} мин, источники {a.only}")
    today = dt.date.today()
    only = set(filter(None, a.only.split(",")))
    done_now = 0
    for name, units, fn in plan(today):
        if only and name not in only:
            continue
        s = st.setdefault(name, {"done": [], "failed": {}})
        fails_row = 0
        for u in units:
            if u in s["done"]:
                continue
            if (time.time() - T0) / 60 > a.budget_min or done_now >= a.max_units:
                save_state(st)
                log(f"бюджет исчерпан, остановка перед {name} {u}")
                return
            try:
                msg = fn(u)
                s["done"].append(u)
                s["failed"].pop(u, None)
                fails_row = 0
                log(f"{name} {u}: {msg}")
            except Exception as e:
                s["failed"][u] = str(e)[:200]
                log(f"{name} {u}: ОШИБКА {e}")
                fails_row += 1
                if fails_row >= 3:
                    log(f"{name}: 3 ошибки подряд, источник пропущен в этом прогоне")
                    break
            done_now += 1
            save_state(st)
        # приоритет: пока банкротства не собраны целиком, остальное не трогаем
        if name == "sec_bankr" and len(s["done"]) < len(units):
            break
    save_state(st)
    log("все порции на сегодня выполнены")


if __name__ == "__main__":
    main()
