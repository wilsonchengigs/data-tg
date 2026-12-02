"""研究 2020（session D，新指標）：M1B 年增率（資金行情）
資料：backtest/ndc_components.csv 的「貨幣總計數M1B(百萬元)」月資料（1982～2026-09）
發布延遲：月資料延後 2 個月才使用（與研究 48 等國發會資料慣例相同）：第 m 月的值從 m+2 月第一個交易日起可用
指標：M1B 年增率 y；y 的 3 個月變化 dy（資金行情加速／減速）
A 事件研究（1998～）：每月初 y、dy 五等分 → 之後 3／6 個月加權報酬
B v3 濾網（與現行融資過熱聯集）：y < th（th 0／3／5%）或 dy < -k（k 1／2／3 百分點）→ 出場且不進場
  四段：2002～ | 2002～2012 | 2013～ | 真實；月序列循環平移 200 次（家族最大值）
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
M = {}
with open(os.path.join(HERE, "ndc_components.csv"), encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        v = r["貨幣總計數M1B(百萬元)"]
        if v:
            M[r["Date"]] = float(v)
MS = sorted(M)
Y = {m: M[m] / M[f"{int(m[:4]) - 1}{m[4:]}"] - 1 for m in MS if f"{int(m[:4]) - 1}{m[4:]}" in M}


def shift_month(m, k):
    y, mo = int(m[:4]), int(m[4:]) + k
    while mo > 12:
        y, mo = y + 1, mo - 12
    while mo < 1:
        y, mo = y - 1, mo + 12
    return f"{y}{mo:02d}"


YS = sorted(Y)
DY = {m: Y[m] - Y[shift_month(m, -3)] for m in YS if shift_month(m, -3) in Y}


def avail(series, d):
    """交易日 d 可用的最新值：資料月份 ≤ d 的月份 − 2"""
    m = shift_month(d[:4] + d[5:7], -2)
    return series.get(m)


def flag_daily(series, cond):
    return [(lambda v: v is not None and cond(v))(avail(series, d)) for d in DAYS]


HOT0 = V.hot_at


def periods(flag=None):
    if flag is not None:
        V.hot_at = lambda i, *a, **k: HOT0(i, *a, **k) or flag[i]
    try:
        rs = [V.run(a, b) for a, b in V.PER]
        rs.append(V.run(*V.REAL, real=True))
        return rs
    finally:
        V.hot_at = HOT0


def fmt(rs):
    return " | ".join(f"{c:.1%}/{m:.1%}" for c, m in rs)


def main():
    L = ["研究 2020：M1B 年增率（資金行情；國發會月資料、延後 2 個月使用）",
         f"資料 {MS[0]}～{MS[-1]}；最新 {YS[-1]} 年增 {Y[YS[-1]]:+.1%}、3 個月變化 {DY[YS[-1]]:+.1%}（{shift_month(YS[-1], 2)} 起可用）"]
    # A：每月第一個交易日
    firsts = [i for i in range(1, N) if DAYS[i][:7] != DAYS[i - 1][:7] and DAYS[i] >= "1998" and i + 126 < N]
    L.append("\nA 每月初五等分 → 之後 3／6 個月加權報酬（1998～）")
    for name, ser in (("年增率 y", Y), ("3 個月變化 dy", DY)):
        pts = sorted((avail(ser, DAYS[i]), V.PX[i + 63] / V.PX[i] - 1, V.PX[i + 126] / V.PX[i] - 1) for i in firsts if avail(ser, DAYS[i]) is not None)
        q = len(pts) // 5
        cells = []
        for g in range(5):
            seg = pts[g * q:(g + 1) * q] if g < 4 else pts[4 * q:]
            cells.append(f"Q{g + 1}（{seg[0][0]:+.1%}～{seg[-1][0]:+.1%}）3 月 {st.mean(p[1] for p in seg):+.2%}、6 月 {st.mean(p[2] for p in seg):+.2%}")
        L.append(f"  {name}（{len(pts)} 個月）：\n    " + "\n    ".join(cells))
    base = periods()
    L.append("\nB v3 濾網（現行融資過熱 或 資金退潮 → 出場且不進場）｜2002～ | 2002～2012 | 2013～ | 真實")
    L.append(f"  v3（現行）              {fmt(base)}")
    rnd = random.Random(2020)
    for name, ser, ths, cond in (("y <", Y, (0.0, 0.03, 0.05), lambda th: (lambda v: v < th)),
                                 ("dy <", DY, (-0.01, -0.02, -0.03), lambda th: (lambda v: v < th))):
        best = -1
        for th in ths:
            fl = flag_daily(ser, cond(th))
            rs = periods(fl)
            best = max(best, rs[0][0])
            share = sum(fl[i] for i in range(N) if DAYS[i] >= "2002") / sum(1 for d in DAYS if d >= "2002")
            w = all(rs[j][0] > base[j][0] for j in range(4))
            L.append(f"  {name} {th:+.0%}（{share:.0%} 的日子）{fmt(rs)}{' ✅四段都勝' if w else ''}")
        keys = sorted(ser)
        vals = [ser[k] for k in keys]
        sims = []
        for _ in range(200):
            s = rnd.randint(24, len(vals) - 24)
            sh = dict(zip(keys, vals[-s:] + vals[:-s]))
            sims.append(max(periods(flag_daily(sh, cond(th)))[0][0] for th in ths))
        sims.sort()
        p = (sum(v >= best for v in sims) + 1) / 201
        L.append(f"    家族（最佳 2002～ {best:.1%}）平移最佳中位 {sims[100]:.1%}｜p {p:.3f}")
        print("\n".join(L[-5:]), flush=True)
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2020_M1B.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
