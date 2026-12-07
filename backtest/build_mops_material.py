"""權值股重大訊息（研究 2034）→ backtest/mops_material.csv

來源：公開資訊觀測站「重大訊息主旨全部內容」查詢（mopsov ajax_t05st01，依公司＋民國年），公開免帳密
欄位：date（發言日期）、time（發言時間）、co、subject（主旨）
公司：2330 台積電、2317 鴻海、2454 聯發科、2308 台達電、2382 廣達；民國 99～115 年
慢速：沿用 build_tw_events.fetch（每請求 5 秒、快取 backtest/_events_cache/、21:15～21:50 暫停）
用法：python -X utf8 backtest/build_mops_material.py
"""
import csv
import datetime as dt
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from build_tw_events import COS, fetch, text  # noqa: E402


def main():
    rows = []
    for co in COS:
        n0 = len(rows)
        for y in range(99, 116):
            r = fetch(f"t05st01_{co}_{y}", "https://mopsov.twse.com.tw/mops/web/ajax_t05st01",
                      dict(encodeURIComponent=1, step=1, firstin=1, off=1, keyword4="", code1="", TYPEK2="", checkbtn="",
                           queryName="co_id", inpuType="co_id", TYPEK="all", co_id=co, year=str(y), month="", b_date="", e_date=""))
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", r, re.S):
                t = text(tr).strip()
                m = re.match(rf"{co} \S+ (\d{{2,3}})/(\d{{2}})/(\d{{2}}) (\d{{2}}:\d{{2}}:\d{{2}}) (.+)", t)
                if not m:
                    continue
                d = dt.date(int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3)))
                rows.append((d.isoformat(), m.group(4), co, m.group(5).strip()))
        print(f"{co}：{len(rows) - n0} 則", flush=True)
    rows = sorted(set(rows))
    with open(os.path.join(HERE, "mops_material.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "time", "co", "subject"])
        w.writerows(rows)
    print(f"寫入 mops_material.csv {len(rows)} 則")


if __name__ == "__main__":
    main()
