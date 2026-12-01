"""研究 2015（session D，新資料，使用者 12/01 指定）：借券賣出餘額對主策略的影響
資料：backtest/sbl_weekly.csv（證交所 TWT93U 合計列，每週最後交易日；借券賣出當日餘額，股；2012-03 起有數字）
借券賣出多半是法人放空／避險；餘額長期成長（2013 約 40 億股 → 2026 約 180 億股），所以看「相對近 52 週平均的偏離」與 z。
另做「借券÷融資張數」（類似券資比）：融資張數來自 short_margin_daily.csv。
A 事件研究：每週偏離五等分 → 之後 4／13 週加權報酬（2013～）
B v3 濾網（與現行融資過熱聯集）：借券偏離 >th 或 z>2 → 出場且不進場（週資料，週五收盤後生效），th 10／20／30%；比值版同
  驗收看 2013～ 與 00631L 真實 2015-09～（借券資料沒有 2002～2012 前段）；指標序列循環平移 200 次（家族最大值）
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
rows = [r for r in csv.DictReader(open(os.path.join(HERE, "sbl_weekly.csv"), encoding="utf-8")) if int(r["sbl_bal"]) > 0]
WD = [r["date"] for r in rows]
SBL = [float(r["sbl_bal"]) for r in rows]
ms = {r["date"]: float(r["margin_shares"]) for r in csv.DictReader(open(os.path.join(HERE, "short_margin_daily.csv"), encoding="utf-8"))}
msd = sorted(ms)
MS = [ms[msd[bisect.bisect_right(msd, d) - 1]] * 1000 for d in WD]  # 融資張數→股
RAT = [a / b for a, b in zip(SBL, MS)]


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
PER = [("2013-01-01", "2026-12-31"), ("2013-01-01", "2019-12-31"), ("2020-01-01", "2026-12-31")]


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
    L = ["研究 2015：借券賣出餘額（證交所 TWT93U 週資料）", f"資料 {WD[0]}～{WD[-1]}，{len(WD)} 週；借券餘額 {SBL[0] / 1e8:.0f} 億股 → {SBL[-1] / 1e8:.0f} 億股；借券÷融資 {RAT[0]:.2f} → {RAT[-1]:.2f}"]
    series = {"借券": dz(SBL), "借券÷融資": dz(RAT)}
    # A 事件研究
    idx = {d: i for i, d in enumerate(DAYS)}
    L.append("\nA 偏離五等分 → 之後加權報酬（2013～；週五收盤起算）")
    for name, (dev, _) in series.items():
        pts = []
        for k, d in enumerate(WD):
            if dev[k] is None or d < "2013" or d not in idx:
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
    L.append(f"\nB v3 濾網（現行融資過熱 或 借券過高 → 出場且不進場）｜2013～ | 2013～2019 | 2020～ | 真實 2015-09～")
    L.append(f"  v3（現行）                 {fmt(base)}")
    rnd = random.Random(2015)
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
        L.append(f"    家族（3 組最佳 2013～ {best:.1%}）平移最佳中位 {sims[100]:.1%}｜p {p:.3f}")
        print("\n".join(L[-5:]), flush=True)
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2015_借券賣出.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
