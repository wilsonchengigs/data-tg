"""研究 2015／2016 新資料：證交所每週（該週最後交易日）抓兩份全市場資料，可中斷續跑
1) TWT93U 融券／借券賣出餘額 → backtest/sbl_weekly.csv：date,short_bal,sbl_bal（股，合計列：融券今日餘額、借券賣出當日餘額）
2) MI_QFIIS_cat 外資持股（依產業）→ backtest/qfii_weekly.csv：date,issued,foreign,issued_ex_etf,foreign_ex_etf,semi_issued,semi_foreign（股）
3) TWTB4U 當日沖銷交易統計（研究 2018，2014 起）→ backtest/daytrade_weekly.csv：date,dt_shares,dt_share_pct,dt_buy_amt,dt_buy_pct,dt_sell_amt,dt_sell_pct
   （注意：rwd 新網址回 404，要用 exchangeReport 舊網址）
證交所會擋大量請求：每次請求間隔 ≥4 秒（get_json 本身 sleep 2 秒＋這裡 2 秒）；連續 5 次錯誤就停（隔一陣子再跑會從斷點接）
用法：python -X utf8 backtest/build_sbl_qfii_weekly.py [sbl|qfii|dt|both] [起始日 YYYY-MM-DD]
"""
import csv
import os
import sys
import time
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import bt  # noqa: E402
import report  # noqa: E402

WHICH = sys.argv[1] if len(sys.argv) > 1 else "both"
START = sys.argv[2] if len(sys.argv) > 2 else "2005-01-01"


def week_ends():
    days = list(bt.DAYS)
    with open(os.path.join(ROOT, "data", "taiex_daily.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = f"{r['date'][:4]}-{r['date'][4:6]}-{r['date'][6:]}"
            if d > days[-1]:
                days.append(d)
    ends = {}
    for d in days:
        ends[date.fromisoformat(d).isocalendar()[:2]] = d
    today = date.today().isoformat()
    return [d for d in sorted(ends.values()) if START <= d < today]


def sbl_row(j):
    for t in report.tables_of(j):
        for r in t.get("data", []):
            if str(r[1]).strip() == "合計":
                return [int(report.num(r[6])), int(report.num(r[12]))]
    return None


def qfii_row(j):
    iss = fo = iss_x = fo_x = s_iss = s_fo = 0
    n = 0
    for t in report.tables_of(j):
        for r in t.get("data", []):
            name = str(r[0]).strip()
            a, b = report.num(r[2]), report.num(r[3])
            iss += a
            fo += b
            n += 1
            if name != "ETF" and "受益證券" not in name:
                iss_x += a
                fo_x += b
            if "半導體" in name:
                s_iss, s_fo = a, b
    return [int(iss), int(fo), int(iss_x), int(fo_x), int(s_iss), int(s_fo)] if n else None


def dt_row(j):
    for t in report.tables_of(j):
        rows = t.get("data", [])
        if rows and len(rows[0]) >= 6:
            r = rows[0]
            return [int(report.num(r[0])), report.num(r[1]), int(report.num(r[2])), report.num(r[3]), int(report.num(r[4])), report.num(r[5])]
        return None
    return None


JOBS = {
    "sbl": ("sbl_weekly.csv", ["date", "short_bal", "sbl_bal"],
            "https://www.twse.com.tw/rwd/zh/marginTrading/TWT93U?date={d}&response=json", sbl_row),
    "qfii": ("qfii_weekly.csv", ["date", "issued", "foreign", "issued_ex_etf", "foreign_ex_etf", "semi_issued", "semi_foreign"],
             "https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS_cat?date={d}&response=json", qfii_row),
    "dt": ("daytrade_weekly.csv", ["date", "dt_shares", "dt_share_pct", "dt_buy_amt", "dt_buy_pct", "dt_sell_amt", "dt_sell_pct"],
           "https://www.twse.com.tw/exchangeReport/TWTB4U?response=json&date={d}&selectType=All", dt_row),
}


def run(key):
    fn, header, url, parse = JOBS[key]
    out = os.path.join(HERE, fn)
    done = set()
    if os.path.exists(out):
        with open(out, encoding="utf-8") as f:
            done = {r["date"] for r in csv.DictReader(f)}
    none_file = out + ".none"
    nones = set(open(none_file, encoding="utf-8").read().split()) if os.path.exists(none_file) else set()
    new = not os.path.exists(out)
    f = open(out, "a", encoding="utf-8", newline="")
    w = csv.writer(f)
    if new:
        w.writerow(header)
    errs = 0
    for d in week_ends():
        if d in done or d in nones:
            continue
        try:
            j = report.get_json(url.format(d=d.replace("-", "")))
            errs = 0
        except Exception as ex:  # noqa: BLE001
            errs += 1
            print(key, d, "ERR", ex, flush=True)
            if errs >= 5:
                print(key, "連續 5 次錯誤，停止（證交所可能在擋），稍後再跑會接續", flush=True)
                return False
            time.sleep(30)
            continue
        row = parse(j) if j.get("stat") == "OK" else None
        if row is None:
            with open(none_file, "a", encoding="utf-8") as g:
                g.write(d + "\n")
            print(key, d, "none", flush=True)
        else:
            w.writerow([d] + row)
            f.flush()
            print(key, d, row, flush=True)
        time.sleep(2)
    return True


if __name__ == "__main__":
    for k in (["sbl", "qfii"] if WHICH == "both" else [WHICH]):
        if not run(k):
            break
