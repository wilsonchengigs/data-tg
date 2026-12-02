"""研究 2019 新資料：證交所 STOCK_DAY 每月一次，抓 00631L（台灣50正2）、00632R（台灣50反1）每日成交金額與收盤
→ backtest/lev_etf_daily.csv：date,l_amt,l_close,r_amt,r_close（元）；可中斷續跑（已抓的月份記在 .months）
請求間隔 ≥4 秒；連續 5 次錯誤就停
用法：python -X utf8 backtest/build_lev_etf_daily.py
"""
import csv, os, sys, time
from datetime import date
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import report  # noqa: E402
OUT = os.path.join(HERE, "lev_etf_daily.csv"); MON = OUT + ".months"
done = set(open(MON, encoding="utf-8").read().split()) if os.path.exists(MON) else set()
rows = {}
if os.path.exists(OUT):
    for r in csv.DictReader(open(OUT, encoding="utf-8")):
        rows[r["date"]] = r
def months():
    y, m = 2014, 10
    t = date.today()
    while (y, m) <= (t.year, t.month):
        yield f"{y}{m:02d}"
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
def roc(d):
    a = d.split("/"); return f"{int(a[0]) + 1911}-{a[1]}-{a[2]}"
errs = 0
cur_ym = date.today().strftime("%Y%m")
for ym in months():
    if ym in done:
        continue
    for code, ka, kc in (("00631L", "l_amt", "l_close"), ("00632R", "r_amt", "r_close")):
        try:
            j = report.get_json(f"https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY?date={ym}01&stockNo={code}&response=json")
            errs = 0
        except Exception as ex:  # noqa: BLE001
            errs += 1; print(ym, code, "ERR", ex, flush=True)
            if errs >= 5:
                print("連續 5 次錯誤，停止", flush=True); sys.exit(1)
            time.sleep(30); continue
        for t in report.tables_of(j):
            for r in t.get("data", []):
                d = roc(str(r[0]).strip())
                rr = rows.setdefault(d, {"date": d, "l_amt": "", "l_close": "", "r_amt": "", "r_close": ""})
                rr[ka] = str(int(report.num(r[2]))); rr[kc] = str(report.num(r[6]))
        time.sleep(2)
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["date", "l_amt", "l_close", "r_amt", "r_close"]); w.writeheader()
        for d in sorted(rows): w.writerow(rows[d])
    if ym != cur_ym:
        with open(MON, "a", encoding="utf-8") as g: g.write(ym + "\n")
    print(ym, len(rows), flush=True)
