"""研究 2023（session D，新指標）：台股與美股的滾動相關性
加權日報酬 vs S&P500「台股該日前最後一個美股收盤」的日報酬（美股前一晚資訊隔天反映在台股）
C60＝60 日滾動相關係數；另看 C60 的 60 日變化 dC
A C60、dC 五等分 → 之後 20／60 日加權報酬（週五，1999～，分前段／後段）
B v3 濾網（與融資過熱聯集，每天檢查，成立 → 出場且不進場）：
  B1 C60 高於全樣本 80／90／95 分位（全球同步風險）；B2 C60 低於 20／10／5 分位（台股自走）
  家族：每類 3 組取最佳，C60 序列循環平移 100 次（價格／融資維持真實）
四段：全期 2002～ | 前段 2002～2012 | 後段 2013～ | 真實 2015-09～
"""
import bisect
import json
import math
import os
import random
import statistics as st
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

N, DAYS, PX = V.N, V.DAYS, V.PX
NY = timezone(timedelta(hours=-5))
g = json.load(open(os.path.join(HERE, "GSPC.json")))
SP = [(datetime.fromtimestamp(t, NY).strftime("%Y-%m-%d"), p) for t, p in zip(g["timestamp"], g["indicators"]["quote"][0]["close"]) if p]
SPD, SPP = [d for d, _ in SP], [p for _, p in SP]
US = [SPP[bisect.bisect_left(SPD, d) - 1] if bisect.bisect_left(SPD, d) > 0 else None for d in DAYS]
RT = [None] + [PX[i] / PX[i - 1] - 1 for i in range(1, N)]
RU = [None] + [(US[i] / US[i - 1] - 1) if US[i] and US[i - 1] else None for i in range(1, N)]
W = 60
C60 = [None] * N
for i in range(W, N):
    pr = [(RT[k], RU[k]) for k in range(i - W + 1, i + 1) if RT[k] is not None and RU[k] is not None]
    if len(pr) < 40:
        continue
    ax = sum(a for a, _ in pr) / len(pr)
    bx = sum(b for _, b in pr) / len(pr)
    sab = sum((a - ax) * (b - bx) for a, b in pr)
    sa = math.sqrt(sum((a - ax) ** 2 for a, _ in pr))
    sb = math.sqrt(sum((b - bx) ** 2 for _, b in pr))
    C60[i] = sab / (sa * sb) if sa and sb else None
DC = [C60[i] - C60[i - 60] if i >= 60 and C60[i] is not None and C60[i - 60] is not None else None for i in range(N)]
PER = [("2002-01-01", "2026-12-31"), ("2002-01-01", "2012-12-31"), ("2013-01-01", "2026-12-31")]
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
    L = ["研究 2023：台美滾動相關性（加權日報酬 vs 前一晚 S&P500 日報酬，60 日）"]
    fr = [i for i in range(N) if V.WE[i] and DAYS[i] >= "1999" and i + 60 < N and DC[i] is not None]
    L.append(f"週五樣本 {len(fr)}；全部 20 日 {st.mean(PX[i + 20] / PX[i] - 1 for i in fr):+.2%}、60 日 {st.mean(PX[i + 60] / PX[i] - 1 for i in fr):+.2%}")
    yr = {}
    for i in range(N):
        if C60[i] is not None:
            yr.setdefault(DAYS[i][:4], []).append(C60[i])
    L.append("各年平均 C60：" + "、".join(f"{y} {st.mean(v):.2f}" for y, v in sorted(yr.items()) if y >= "1999"))
    for name, X in (("C60", C60), ("dC（60 日變化）", DC)):
        pts = sorted((X[i], PX[i + 20] / PX[i] - 1, PX[i + 60] / PX[i] - 1, DAYS[i]) for i in fr)
        k = len(pts) // 5
        L.append(f"\nA {name} 五等分 → 之後加權報酬")
        for gq in range(5):
            seg = pts[gq * k:(gq + 1) * k] if gq < 4 else pts[4 * k:]
            a = [p[2] for p in seg if p[3] < "2013"]
            b = [p[2] for p in seg if p[3] >= "2013"]
            L.append(f"  Q{gq + 1}（{seg[0][0]:+.2f}～{seg[-1][0]:+.2f}）20 日 {st.mean(p[1] for p in seg):+.2%}、60 日 {st.mean(p[2] for p in seg):+.2%}｜前段 60 日 {st.mean(a) if a else float('nan'):+.2%}（{len(a)}）｜後段 {st.mean(b) if b else float('nan'):+.2%}（{len(b)}）")
    i = N - 1
    L.append(f"\n目前（{DAYS[i]}）：C60 {C60[i]:.2f}（分位 {pct(C60, C60[i]):.0%}）、dC {DC[i]:+.2f}（分位 {pct(DC, DC[i]):.0%}）")
    base = periods()
    L.append("\nB v3 濾網（融資過熱 或 相關性條件 → 出場且不進場）｜全期 | 前段 | 後段 | 真實 2015-09～")
    L.append(f"  v3（現行）                {fmt(base)}")
    print("\n".join(L), flush=True)
    fams = (("B1 C60 高於", (0.80, 0.90, 0.95), 1), ("B2 C60 低於", (0.20, 0.10, 0.05), -1))
    rnd = random.Random(2023)
    shifts = [rnd.randint(250, N - 500) for _ in range(100)]
    for name, ps, sg in fams:
        ths = [q(C60, p) for p in ps]

        def flag(Y, th):
            return [Y[j] is not None and sg * (Y[j] - th) > 0 for j in range(N)]
        best = -1
        for p, th in zip(ps, ths):
            rs = periods(flag(C60, th))
            best = max(best, rs[0][0])
            w = all(rs[j][0] > base[j][0] for j in range(4))
            L.append(f"  {name} {p:.0%} 分位（{th:+.2f}） {fmt(rs)}{' ✅四段都勝' if w else ''}")
            print(L[-1], flush=True)
        sims = sorted(max(periods(flag(shift(C60, s), th))[0][0] for th in ths) for s in shifts)
        pv = (sum(x >= best for x in sims) + 1) / (len(sims) + 1)
        L.append(f"    家族（最佳全期 {best:.1%}）平移最佳中位 {sims[50]:.1%}｜p {pv:.3f}")
        print(L[-1], flush=True)
    with open(os.path.join(HERE, "結果_研究2023_台美相關性.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
