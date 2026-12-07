"""台積電月營收（研究 2035）→ backtest/tsmc_revenue.csv

來源：公開資訊觀測站「採用 IFRSs 後之月營業收入資訊」（mopsov ajax_t05st10_ifrs），公開免帳密
欄位：ym（yyyy-mm）、rev（本月營收，仟元）、rev_ly（去年同期）、yoy_pct（年增率 %）
期間：2009-12～最新；慢速沿用 build_tw_events.fetch（5 秒、快取、21:15～21:50 暫停）
用法：python -X utf8 backtest/build_tsmc_revenue.py
"""
import csv
import datetime as dt
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from build_tw_events import fetch, text  # noqa: E402


def num(s):
    return float(s.replace(",", ""))


def main():
    rows = []
    y, m = 2009, 12
    today = dt.date.today()
    while (y, m) < (today.year, today.month):
        ry = y - 1911
        r = fetch(f"rev_2330_{ry}{m:02d}", "https://mopsov.twse.com.tw/mops/web/ajax_t05st10_ifrs",
                  dict(encodeURIComponent=1, run="Y", step=0, yearmonth=f"{ry}{m:02d}", colorchg="", TYPEK="sii", co_id="2330",
                       off=1, year=str(ry), month=f"{m:02d}", firstin="true"))
        t = text(r)
        mm = re.search(r"本月 ([\d,]+) 去年同期 ([\d,]+) 增減金額 (-?[\d,]+) 增減百分比 (-?[\d.]+)", t)
        if mm:
            rows.append((f"{y}-{m:02d}", num(mm.group(1)), num(mm.group(2)), float(mm.group(4))))
        else:
            print("  無資料", y, m, flush=True)
        m += 1
        if m == 13:
            y, m = y + 1, 1
    with open(os.path.join(HERE, "tsmc_revenue.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ym", "rev", "rev_ly", "yoy_pct"])
        w.writerows(rows)
    print(f"寫入 tsmc_revenue.csv {len(rows)} 筆")


if __name__ == "__main__":
    main()
