"""研究 2016（session D，新資料，使用者 12/01 指定）：外資持股比例對主策略的影響
資料：backtest/qfii_weekly.csv（證交所 MI_QFIIS_cat，依產業加總，每週最後交易日，2005～）
外資持股比例 ＝ 外資持股數 ÷ 總發行股數（排除 ETF；股數加權，不是市值加權）；另看半導體類
與研究 69（外資買賣超「金額」流量）不同：這裡是「持股比例」存量，及其 4／13 週變化（百分點）
A 事件研究：13 週變化五等分 → 之後 4／13 週加權報酬（2006～）
B v3 濾網（與現行融資過熱聯集）：外資持股 13 週減少 > x 百分點 → 出場且不進場（週五後生效），x 0.5／1.0／1.5；全市場、半導體兩版
  四段：2006～ | 2006～2012 | 2013～ | 真實 2015-09～；變化序列循環平移 200 次（家族最大值）
"""
import csv
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

N, DAYS = V.N, V.DAYS
rows = list(csv.DictReader(open(os.path.join(HERE, "qfii_weekly.csv"), encoding="utf-8")))
WD = [r["date"] for r in rows]
ALL = [int(r["foreign_ex_etf"]) / int(r["issued_ex_etf"]) * 100 for r in rows]
SEMI = [int(r["semi_foreign"]) / int(r["semi_issued"]) * 100 if int(r["semi_issued"]) else None for r in rows]


def chg(x, n):
    return [None if k < n or x[k] is None or x[k - n] is None else x[k] - x[k - n] for k in range(len(x))]


def to_daily(wflag):
    out, j = [False] * N, -1
    for i, d in enumerate(DAYS):
        while j + 1 < len(WD) and WD[j + 1] <= d:
            j += 1
        out[i] = wflag[j] if j >= 0 else False
    return out


HOT0 = V.hot_at
PER = [("2006-01-01", "2026-12-31"), ("2006-01-01", "2012-12-31"), ("2013-01-01", "2026-12-31")]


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


def main():
    L = ["研究 2016：外資持股比例（證交所 MI_QFIIS_cat 週資料，排除 ETF，股數加權）",
         f"資料 {WD[0]}～{WD[-1]}，{len(WD)} 週；全市場 {ALL[0]:.1f}% → {ALL[-1]:.1f}%（最高 {max(ALL):.1f}% @ {WD[ALL.index(max(ALL))]}、最低 {min(ALL):.1f}%）；半導體 {SEMI[0]:.1f}% → {SEMI[-1]:.1f}%"]
    idx = {d: i for i, d in enumerate(DAYS)}
    L.append("\nA 13 週變化五等分 → 之後加權報酬（2006～）")
    for name, x in (("全市場", ALL), ("半導體", SEMI)):
        c13 = chg(x, 13)
        pts = []
        for k, d in enumerate(WD):
            if c13[k] is None or d < "2006" or d not in idx:
                continue
            i = idx[d]
            if i + 65 >= N:
                continue
            pts.append((c13[k], V.PX[i + 20] / V.PX[i] - 1, V.PX[i + 65] / V.PX[i] - 1))
        pts.sort()
        q = len(pts) // 5
        cells = []
        for g in range(5):
            seg = pts[g * q:(g + 1) * q] if g < 4 else pts[4 * q:]
            cells.append(f"Q{g + 1}（{seg[0][0]:+.2f}～{seg[-1][0]:+.2f} 百分點）4 週 {st.mean(p[1] for p in seg):+.2%}、13 週 {st.mean(p[2] for p in seg):+.2%}")
        L.append(f"  {name}（{len(pts)} 週）：\n    " + "\n    ".join(cells))
    base = periods()
    L.append("\nB v3 濾網（現行融資過熱 或 外資持股 13 週減少 > x 百分點 → 出場且不進場）｜2006～ | 2006～2012 | 2013～ | 真實")
    L.append(f"  v3（現行）                {fmt(base)}")
    rnd = random.Random(2016)
    shifts = [rnd.randint(52, len(WD) - 52) for _ in range(200)]
    XS = (0.5, 1.0, 1.5)
    for name, x in (("全市場", ALL), ("半導體", SEMI)):
        c13 = chg(x, 13)
        best = -1
        for th in XS:
            wf = [c is not None and c < -th for c in c13]
            rs = periods(to_daily(wf))
            best = max(best, rs[0][0])
            w = all(rs[j][0] > base[j][0] for j in range(4))
            L.append(f"  {name} x {th:.1f}（{sum(wf):3d} 週）{fmt(rs)}{' ✅四段都勝' if w else ''}")
        sims = []
        for s in shifts:
            c2 = c13[-s:] + c13[:-s]
            sims.append(max(periods(to_daily([c is not None and c < -th for c in c2]))[0][0] for th in XS))
        sims.sort()
        p = (sum(v >= best for v in sims) + 1) / 201
        L.append(f"    家族（3 組最佳 2006～ {best:.1%}）平移最佳中位 {sims[100]:.1%}｜p {p:.3f}")
        print("\n".join(L[-5:]), flush=True)
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2016_外資持股.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
