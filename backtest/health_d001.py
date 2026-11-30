"""D-001 日內順勢（候選 #10 放寬版）每月健康檢查：用台指期真實 1 分 K（backtest/tx_1min.csv，每天自動累積）
重算每天的訊號與損益，對照 research/決策紀錄.md 的撤回條件：
  1. 上線（2026-11-30）後滾動 12 個月真實損益 < 0
  2. 台指期真實資料滿 60 天時每筆 < +0.05%
  3. 連續 6 個月虧損
條件判斷與日報相同：前一天收盤後主策略空手 或 加權 < 20 日線；且台指 VIX（近 3 日中位）≥20 或前晚美國 VIX ≥18
進出場：09:05 基準；10:30 漲跌 ≥0.5% 或 09:30～12:30 首次 ±1% 順勢；反向 0.75% 停損；13:25 出；成本 3 點（停損 5 點）
用法：python -X utf8 backtest/health_d001.py（結果寫到 backtest/結果_D001健康檢查.txt）
"""
import csv
import json
import os
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import report  # noqa: E402

LIVE = "2026-11-30"


def load_tx():
    raw = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(HERE, "tx_1min.csv"), encoding="utf-8")):
        if r["session"] != "day":
            continue
        t = r["ts"][11:16]
        raw[r["trade_day"]].append((int(t[:2]) * 60 + int(t[3:5]) - 540, float(r["close"])))
    return {d: np.array(sorted(v)) for d, v in raw.items() if len(v) >= 200}


def at(a, mm):
    j = np.searchsorted(a[:, 0], mm, side="right") - 1
    return a[max(j, 0), 1]


def trade(a):
    o = at(a, 5); mins = a[:, 0].astype(int); cl = a[:, 1]; cand = []
    tr = at(a, 90) / o - 1
    if abs(tr) >= 0.005:
        cand.append((90, 1 if tr > 0 else -1))
    idx = np.nonzero((mins >= 30) & (mins <= 210) & (np.abs(cl / o - 1) >= 0.01))[0]
    if len(idx):
        cand.append((int(mins[idx[0]]), 1 if cl[idx[0]] > o else -1))
    if not cand:
        return None
    mm, s = min(cand); e = at(a, mm); lvl = e * (1 - s * 0.0075)
    hit = np.nonzero((mins > mm) & (mins <= 265) & (s * (cl - lvl) <= 0))[0]
    r = s * (cl[hit[0]] / e - 1) - 5 / e if len(hit) else s * (at(a, 265) / e - 1) - 3 / e
    return s, r * 100


def vix_tw():
    url = "https://raw.githubusercontent.com/salmonmisosoup/leverage-dashboard/HEAD/data/vixtwn.csv"
    with report.urlopen_retry(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})) as res:
        rows = [ln.split(",") for ln in res.read().decode("utf-8").splitlines()[1:] if ln.strip()]
    return [(d, float(v)) for d, v in rows if v]


def vix_us():
    url = "https://query1.finance.yahoo.com/v8/finance/chart/%5EVIX?range=2y&interval=1d"
    with report.urlopen_retry(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})) as res:
        r = json.loads(res.read().decode("utf-8"))["chart"]["result"][0]
    ny = timezone(timedelta(hours=-5))
    return [(datetime.fromtimestamp(t, ny).strftime("%Y-%m-%d"), c)
            for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c]


def main():
    tx = load_tx()
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y%m%d")
    closes = report.taiex_daily(today, months=16)
    heat = report.heat_series(report.load_margin_ratio())
    tw, us = vix_tw(), vix_us()
    rows = []
    for d in sorted(tx):
        dd = d.replace("-", "")
        prev = [x for x in closes if x[0] < dd]
        if len(prev) < 100:
            continue
        main_on = report.strategy_state(prev, heat)[0]
        ok, why = report.intraday_cond(prev, main_on)
        p3 = [v for x, v in tw if x < d][-3:]
        tv = sorted(p3)[len(p3) // 2] if p3 else 0
        pu = [v for x, v in us if x < d]
        uv = pu[-1] if pu else 0
        if not (ok and (tv >= report.INTRA_TW_VIX or uv >= report.INTRA_US_VIX)):
            continue
        q = trade(tx[d])
        rows.append((d, q))
    trades = [(d, q[1]) for d, q in rows if q]
    x = np.array([r for _, r in trades]) if trades else np.array([])
    live = [(d, r) for d, r in trades if d >= LIVE]
    mo = defaultdict(float)
    for d, r in live:
        mo[d[:7]] += r
    out = [f"🩺 D-001 日內順勢健康檢查（台指期真實 1 分 K，{min(tx)}～{max(tx)}，共 {len(tx)} 個交易日）",
           f"・條件成立 {len(rows)} 天、有進場 {len(trades)} 筆：合計 {x.sum():+.1f}%、每筆 {x.mean() if len(x) else 0:+.2f}%、勝率 {np.mean(x > 0) if len(x) else 0:.0%}（1 倍名目）",
           f"・上線（{LIVE}）後：{len(live)} 筆、合計 {sum(r for _, r in live):+.1f}%｜每月：" + ("、".join(f"{m} {v:+.1f}%" for m, v in sorted(mo.items())) or "尚無")]
    flags = []
    last12 = [r for d, r in live if d >= (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")]
    if live and len(mo) >= 12 and sum(last12) < 0:
        flags.append("滾動 12 個月真實損益 < 0")
    if len(tx) >= 60 and len(x) and x.mean() < 0.05:
        flags.append(f"真實資料滿 60 天但每筆只有 {x.mean():+.2f}%（< +0.05%）")
    ms = [v for _, v in sorted(mo.items())]
    if len(ms) >= 6 and all(v < 0 for v in ms[-6:]):
        flags.append("連續 6 個月虧損")
    out.append("⛔ 觸發撤回條件：" + "；".join(flags) + " → 依決策紀錄 D-001 停用，請回覆確認" if flags
               else "✅ 未觸發撤回條件（決策紀錄 D-001）")
    if len(tx) < 60:
        out.append(f"　台指期真實資料 {len(tx)} 天，滿 60 天後再評估 2 倍（約 2027-01 初）")
    txt = "\n".join(out)
    open(os.path.join(HERE, "結果_D001健康檢查.txt"), "w", encoding="utf-8").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
