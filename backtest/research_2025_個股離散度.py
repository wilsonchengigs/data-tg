"""研究 2025（session D，新指標）：個股報酬橫斷面離散度
資料：backtest/stock_closes/YYYY.csv.gz（證交所 MI_INDEX 每日收盤，2012-12～）；只用 4 碼、非 00 開頭的普通股
每日報酬＝收盤 ÷ 前一個交易日收盤 − 1，|報酬| > 10.5% 視為除權息／分割等未調整跳動，丟掉
D＝當日各股報酬的四分位距（IQR，穩健離散度）；D20＝20 日平均；X＝D20 ÷ 過去 250 日 D20 平均 − 1
另 RS＝當日各股報酬中位數 − 加權報酬 的 20 日累計（中小型股相對權值股）
A X、RS 五等分 → 之後 20／60 日加權報酬（週五，2014～，分 2014～2019／2020～）
B v3 濾網（與融資過熱聯集）：B1 X 高於 80／90／95 分位、B2 X 低於 20／10／5 分位；家族平移 100 次
四段：2014～ | 2014～2019 | 2020～ | 真實 2015-09～
"""
import csv
import gzip
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

N, DAYS, PX = V.N, V.DAYS, V.PX
IDX = {d: i for i, d in enumerate(DAYS)}
close = {}
for y in range(2012, 2027):
    p = os.path.join(HERE, "stock_closes", f"{y}.csv.gz")
    if not os.path.exists(p):
        continue
    for r in csv.DictReader(gzip.open(p, "rt", encoding="utf-8")):
        c = r["code"]
        if len(c) != 4 or c.startswith("00"):
            continue
        try:
            v = float(r["close"].replace(",", ""))
        except ValueError:
            continue
        close.setdefault(r["date"], {})[c] = v
SD = sorted(d for d in close if d in IDX)
D, MED = [None] * N, [None] * N
for a, b in zip(SD, SD[1:]):
    pa, pb = close[a], close[b]
    rs = sorted(pb[c] / pa[c] - 1 for c in pb if c in pa and pa[c] > 0)
    rs = [x for x in rs if abs(x) <= 0.105]
    if len(rs) < 300:
        continue
    n = len(rs)
    i = IDX[b]
    D[i] = rs[int(0.75 * (n - 1))] - rs[int(0.25 * (n - 1))]
    MED[i] = rs[n // 2] - (PX[i] / PX[i - 1] - 1)
D20, X, RS = [None] * N, [None] * N, [None] * N
for i in range(N):
    w = D[i - 19:i + 1] if i >= 19 else []
    if w and all(v is not None for v in w):
        D20[i] = sum(w) / 20
        RS[i] = sum(MED[i - 19:i + 1])
    w2 = [v for v in D20[max(0, i - 249):i + 1] if v is not None]
    if D20[i] is not None and len(w2) >= 200:
        X[i] = D20[i] / (sum(w2) / len(w2)) - 1
PER = [("2014-01-01", "2026-12-31"), ("2014-01-01", "2019-12-31"), ("2020-01-01", "2026-12-31")]
HOT0 = V.hot_at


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
    return " | ".join(f"{r[0]:.1%}/{r[1]:.1%}" for r in rs)


def shift(x, s):
    f = next(i for i in range(N) if x[i] is not None)
    seg = x[f:]
    s %= len(seg)
    return x[:f] + seg[-s:] + seg[:-s]


def q(x, p):
    v = sorted(a for a in x if a is not None)
    return v[int(p * (len(v) - 1))]


def pct(x, v):
    a = [t for t in x if t is not None]
    return sum(1 for t in a if t < v) / len(a)


def main():
    nd = sum(1 for v in D if v is not None)
    L = ["研究 2025：個股報酬橫斷面離散度（上市普通股，IQR）", f"有效日數 {nd}（{SD[0]}～{SD[-1]}）；D 中位 {st.median(v for v in D if v is not None):.2%}"]
    fr = [i for i in range(N) if V.WE[i] and DAYS[i] >= "2014" and i + 60 < N and X[i] is not None]
    L.append(f"週五樣本 {len(fr)}；全部 20 日 {st.mean(PX[i + 20] / PX[i] - 1 for i in fr):+.2%}、60 日 {st.mean(PX[i + 60] / PX[i] - 1 for i in fr):+.2%}")
    for name, Y in (("X（離散度相對一年）", X), ("RS（中位股 − 加權 20 日）", RS)):
        pts = sorted((Y[i], PX[i + 20] / PX[i] - 1, PX[i + 60] / PX[i] - 1, DAYS[i]) for i in fr)
        k = len(pts) // 5
        L.append(f"\nA {name} 五等分 → 之後加權報酬")
        for g in range(5):
            seg = pts[g * k:(g + 1) * k] if g < 4 else pts[4 * k:]
            a = [p[2] for p in seg if p[3] < "2020"]
            b = [p[2] for p in seg if p[3] >= "2020"]
            L.append(f"  Q{g + 1}（{seg[0][0]:+.1%}～{seg[-1][0]:+.1%}）20 日 {st.mean(p[1] for p in seg):+.2%}、60 日 {st.mean(p[2] for p in seg):+.2%}｜2014～19 {st.mean(a) if a else float('nan'):+.2%}（{len(a)}）｜2020～ {st.mean(b) if b else float('nan'):+.2%}（{len(b)}）")
    i = max(k for k in range(N) if X[k] is not None)
    L.append(f"\n目前（{DAYS[i]}）：D20 {D20[i]:.2%}、X {X[i]:+.1%}（分位 {pct(X, X[i]):.0%}）、RS {RS[i]:+.1%}（分位 {pct(RS, RS[i]):.0%}）")
    base = periods()
    L.append("\nB v3 濾網（融資過熱 或 離散度條件 → 出場且不進場）｜2014～ | 2014～2019 | 2020～ | 真實 2015-09～")
    L.append(f"  v3（現行）                {fmt(base)}")
    print("\n".join(L), flush=True)
    rnd = random.Random(2025)
    f0 = next(k for k in range(N) if X[k] is not None)
    shifts = [rnd.randint(120, N - f0 - 120) for _ in range(100)]
    for name, ps, sg in (("B1 X 高於", (0.80, 0.90, 0.95), 1), ("B2 X 低於", (0.20, 0.10, 0.05), -1)):
        ths = [q(X, p) for p in ps]

        def flag(Y, th):
            return [Y[j] is not None and sg * (Y[j] - th) > 0 for j in range(N)]
        best = -1
        for p, th in zip(ps, ths):
            rs = periods(flag(X, th))
            best = max(best, rs[0][0])
            w = all(rs[j][0] > base[j][0] for j in range(4))
            L.append(f"  {name} {p:.0%} 分位（{th:+.1%}） {fmt(rs)}{' ✅四段都勝' if w else ''}")
            print(L[-1], flush=True)
        sims = sorted(max(periods(flag(shift(X, s), th))[0][0] for th in ths) for s in shifts)
        pv = (sum(x >= best for x in sims) + 1) / (len(sims) + 1)
        L.append(f"    家族（最佳 2014～ {best:.1%}）平移最佳中位 {sims[50]:.1%}｜p {pv:.3f}")
        print(L[-1], flush=True)
    with open(os.path.join(HERE, "結果_研究2025_個股離散度.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
