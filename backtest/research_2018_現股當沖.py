"""研究 2018（session D，新資料）：現股當沖比率對主策略的影響
資料：backtest/daytrade_weekly.csv（證交所 TWTB4U 當日沖銷交易統計，每週最後交易日，2014-01～；rwd 新網址 404，用 exchangeReport）
指標：當沖買進金額占市場比重（%）；2014 開放後長期上升（2017-04 當沖證交稅減半），所以看相對近 52 週平均的偏離與 z
另看「當沖比重 × 融資偏離」：散戶投機熱（當沖）與借錢買（融資）同時偏高
A 事件研究：每週偏離五等分 → 之後 4／13 週加權報酬（2015～）
B v3 濾網（與現行融資過熱聯集）：偏離 >th 或 z>2 → 出場且不進場（週五後生效），th 10／20／30%；平移 200 次家族檢定
  四段：2015～ | 2015～2019 | 2020～ | 真實 2015-09～
"""
import bisect
import csv
import math
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

N, DAYS = V.N, V.DAYS
rows = [r for r in csv.DictReader(open(os.path.join(HERE, "daytrade_weekly.csv"), encoding="utf-8")) if float(r["dt_buy_pct"]) > 0]
WD = [r["date"] for r in rows]
SBL = [float(r["dt_buy_pct"]) for r in rows]  # 沿用變數名：主指標＝當沖買進金額占比
_bi = {d: i for i, d in enumerate(V.DAYS)}
RAT = []
for d in WD:  # 當沖占比 ×（1＋融資偏離），融資偏離取該週五（或之前最近）的 V.DEV
    i = _bi.get(d)
    while i is None and d > V.DAYS[0]:
        d = V.DAYS[bisect.bisect_right(V.DAYS, d) - 1]; i = _bi.get(d)
    dv = V.DEV[i] if i is not None and V.DEV[i] is not None else 0.0
    RAT.append(None)
    RAT[-1] = SBL[len(RAT) - 1] * (1 + dv)


def dz(x, n=52):
    dev, z = [None] * len(x), [None] * len(x)
    for i in range(n - 1, len(x)):
        w = x[i - n + 1:i + 1]
        a = sum(w) / n
        sd = math.sqrt(sum((v - a) ** 2 for v in w) / n)
        dev[i], z[i] = x[i] / a - 1, ((x[i] - a) / sd if sd else 0.0)
    return dev, z


def to_daily(wflag):
    out, j = [False] * N, -1
    for i, d in enumerate(DAYS):
        while j + 1 < len(WD) and WD[j + 1] <= d:
            j += 1
        out[i] = wflag[j] if j >= 0 else False
    return out


HOT0 = V.hot_at
PER = [("2015-01-01", "2026-12-31"), ("2015-01-01", "2019-12-31"), ("2020-01-01", "2026-12-31")]


def periods(flag=None):
    if flag is not None:
        V.hot_at = lambda i, *a, **k: HOT0(i, *a, **k) or flag[i]
    try:
        rs = [V.run(a, b) for a, b in PER]
        rs.append(V.run(*V.REAL, real=True))
        return rs
    finally:
        V.hot_at = HOT0


def fmt(rs):
    return " | ".join(f"{c:.1%}/{m:.1%}" for c, m in rs)


def flag_of(dev, z, th):
    return to_daily([dev[k] is not None and (dev[k] > th or z[k] > 2.0) for k in range(len(dev))])


def main():
    L = ["研究 2018：現股當沖比率（證交所 TWTB4U 週資料）", f"資料 {WD[0]}～{WD[-1]}，{len(WD)} 週；當沖買進金額占比 {SBL[0]:.1f}% → {SBL[-1]:.1f}%（最高 {max(SBL):.1f}% @ {WD[SBL.index(max(SBL))]}）"]
    series = {"當沖占比": dz(SBL), "當沖×融資": dz(RAT)}
    # A 事件研究
    idx = {d: i for i, d in enumerate(DAYS)}
    L.append("\nA 偏離五等分 → 之後加權報酬（2015～；週五收盤起算）")
    for name, (dev, _) in series.items():
        pts = []
        for k, d in enumerate(WD):
            if dev[k] is None or d < "2015" or d not in idx:
                continue
            i = idx[d]
            if i + 65 >= N:
                continue
            pts.append((dev[k], V.PX[i + 20] / V.PX[i] - 1, V.PX[i + 65] / V.PX[i] - 1))
        pts.sort()
        q = len(pts) // 5
        cells = []
        for g in range(5):
            seg = pts[g * q:(g + 1) * q] if g < 4 else pts[4 * q:]
            cells.append(f"Q{g + 1}（偏離 {seg[0][0]:+.0%}～{seg[-1][0]:+.0%}）4 週 {st.mean(p[1] for p in seg):+.2%}、13 週 {st.mean(p[2] for p in seg):+.2%}")
        L.append(f"  {name}（{len(pts)} 週）：\n    " + "\n    ".join(cells))
    base = periods()
    L.append(f"\nB v3 濾網（現行融資過熱 或 當沖過熱 → 出場且不進場）｜2015～ | 2015～2019 | 2020～ | 真實 2015-09～")
    L.append(f"  v3（現行）                 {fmt(base)}")
    rnd = random.Random(2018)
    shifts = [rnd.randint(52, len(WD) - 52) for _ in range(200)]
    for name, (dev, z) in series.items():
        best = -1
        for th in (0.10, 0.20, 0.30):
            fl = flag_of(dev, z, th)
            rs = periods(fl)
            best = max(best, rs[0][0])
            nwk = sum(1 for k in range(len(dev)) if dev[k] is not None and (dev[k] > th or z[k] > 2.0))
            w = all(rs[j][0] > base[j][0] for j in range(4))
            L.append(f"  {name} th {th:4.0%}（{nwk:3d} 週過高） {fmt(rs)}{' ✅四段都勝' if w else ''}")
        sims = []
        for s in shifts:
            d2, z2 = dev[-s:] + dev[:-s], z[-s:] + z[:-s]
            sims.append(max(periods(flag_of(d2, z2, th))[0][0] for th in (0.10, 0.20, 0.30)))
        sims.sort()
        p = (sum(x >= best for x in sims) + 1) / 201
        L.append(f"    家族（3 組最佳 2015～ {best:.1%}）平移最佳中位 {sims[100]:.1%}｜p {p:.3f}")
        print("\n".join(L[-5:]), flush=True)
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2018_現股當沖.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
