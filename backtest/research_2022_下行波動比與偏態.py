"""研究 2022（session D，新指標）：下行波動比與報酬偏態
指標（加權日報酬，60 日視窗）：
  DR＝下跌日報酬的均方根 ÷ 上漲日報酬的均方根（>1＝跌時波動較大）
  SK＝60 日報酬偏態
A 五等分 → 之後 20／60 日加權報酬（週五，1999～），分前段（～2012）／後段
B v3 濾網（與融資過熱聯集，每天檢查，成立 → 出場且不進場）：
  B1 DR 高於全樣本 80／90／95 分位；B2 SK 低於 20／10／5 分位；B3 SK 高於 80／90／95 分位
  家族：每類 3 組取最佳，指標序列循環平移 100 次（價格／融資維持真實）
四段：全期 2002～ | 前段 2002～2012 | 後段 2013～ | 真實 2015-09～
"""
import math
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

N, DAYS, PX = V.N, V.DAYS, V.PX
R = [0.0] + [PX[i] / PX[i - 1] - 1 for i in range(1, N)]
W = 60
DR, SK = [None] * N, [None] * N
for i in range(W, N):
    w = R[i - W + 1:i + 1]
    dn = [x * x for x in w if x < 0]
    up = [x * x for x in w if x > 0]
    if len(dn) >= 5 and len(up) >= 5:
        DR[i] = math.sqrt(sum(dn) / len(dn)) / math.sqrt(sum(up) / len(up))
    m = sum(w) / W
    sd = math.sqrt(sum((x - m) ** 2 for x in w) / W)
    SK[i] = sum((x - m) ** 3 for x in w) / W / sd ** 3 if sd else 0.0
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


def main():
    L = ["研究 2022：下行波動比（DR）與報酬偏態（SK），加權 60 日"]
    fr = [i for i in range(N) if V.WE[i] and DAYS[i] >= "1999" and i + 60 < N and DR[i] is not None]
    L.append(f"週五樣本 {len(fr)}；全部 20 日 {st.mean(PX[i + 20] / PX[i] - 1 for i in fr):+.2%}、60 日 {st.mean(PX[i + 60] / PX[i] - 1 for i in fr):+.2%}")
    for name, X in (("DR", DR), ("SK", SK)):
        pts = sorted((X[i], PX[i + 20] / PX[i] - 1, PX[i + 60] / PX[i] - 1, DAYS[i]) for i in fr)
        k = len(pts) // 5
        L.append(f"\nA {name} 五等分 → 之後加權報酬")
        for g in range(5):
            seg = pts[g * k:(g + 1) * k] if g < 4 else pts[4 * k:]
            a = [p[2] for p in seg if p[3] < "2013"]
            b = [p[2] for p in seg if p[3] >= "2013"]
            L.append(f"  Q{g + 1}（{seg[0][0]:+.2f}～{seg[-1][0]:+.2f}）20 日 {st.mean(p[1] for p in seg):+.2%}、60 日 {st.mean(p[2] for p in seg):+.2%}｜前段 60 日 {st.mean(a):+.2%}（{len(a)}）｜後段 {st.mean(b):+.2%}（{len(b)}）")
    i = N - 1
    L.append(f"\n目前（{DAYS[i]}）：DR {DR[i]:.2f}（分位 {sum(1 for x in DR if x is not None and x < DR[i]) / sum(1 for x in DR if x is not None):.0%}）、SK {SK[i]:+.2f}（分位 {sum(1 for x in SK if x is not None and x < SK[i]) / sum(1 for x in SK if x is not None):.0%}）")
    base = periods()
    L.append("\nB v3 濾網（融資過熱 或 指標條件 → 出場且不進場）｜全期 | 前段 | 後段 | 真實 2015-09～")
    L.append(f"  v3（現行）                {fmt(base)}")
    print("\n".join(L), flush=True)
    fams = (("B1 DR 高於", DR, (0.80, 0.90, 0.95), 1), ("B2 SK 低於", SK, (0.20, 0.10, 0.05), -1), ("B3 SK 高於", SK, (0.80, 0.90, 0.95), 1))
    rnd = random.Random(2022)
    shifts = [rnd.randint(250, N - 500) for _ in range(100)]
    for name, X, ps, sg in fams:
        ths = [q(X, p) for p in ps]

        def flag(Y, th):
            return [Y[j] is not None and sg * (Y[j] - th) > 0 for j in range(N)]
        best = -1
        for p, th in zip(ps, ths):
            fl = flag(X, th)
            rs = periods(fl)
            best = max(best, rs[0][0])
            w = all(rs[j][0] > base[j][0] for j in range(4))
            L.append(f"  {name} {p:.0%} 分位（{th:+.2f}） {fmt(rs)}{' ✅四段都勝' if w else ''}")
            print(L[-1], flush=True)
        sims = sorted(max(periods(flag(shift(X, s), th))[0][0] for th in ths) for s in shifts)
        pv = (sum(x >= best for x in sims) + 1) / (len(sims) + 1)
        L.append(f"    家族（最佳全期 {best:.1%}）平移最佳中位 {sims[50]:.1%}｜p {pv:.3f}")
        print(L[-1], flush=True)
    with open(os.path.join(HERE, "結果_研究2022_下行波動比與偏態.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
