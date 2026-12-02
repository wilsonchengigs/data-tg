"""研究 2026（session D，新指標）：隔夜 vs 盤中報酬的拉鋸
資料：backtest/tx_daily_ohlc.csv 日盤（session=day），每天取成交量最大的月份（近月）
ON＝今日開盤 ÷ 昨日收盤 − 1（同一月份；換月日用新月份昨收，缺就略過）；ID＝今日收盤 ÷ 今日開盤 − 1
TW60＝過去 60 日 ON 累計 − ID 累計（隔夜強、盤中弱＝外部／散戶推、法人盤中賣）
A TW60 五等分、ON60、ID60 各自五等分 → 之後 20／60 日加權報酬（週五，1999～，分前段／後段）
B v3 濾網（與融資過熱聯集）：B1 TW60 高於 80／90／95 分位、B2 低於 20／10／5 分位；家族平移 100 次
"""
import collections
import csv
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

N, DAYS, PX = V.N, V.DAYS, V.PX
IDX = {d: i for i, d in enumerate(DAYS)}
rows = collections.defaultdict(dict)
for r in csv.DictReader(open(os.path.join(HERE, "tx_daily_ohlc.csv"), encoding="utf-8")):
    if r["session"] != "day":
        continue
    try:
        rows[r["date"]][r["month"]] = (float(r["open"]), float(r["close"]), int(r["volume"]))
    except ValueError:
        pass
ON, ID = [None] * N, [None] * N
prev = None
for d in sorted(rows):
    m = max(rows[d], key=lambda k: rows[d][k][2])
    o, c, v = rows[d][m]
    if d in IDX and v > 0:
        i = IDX[d]
        ID[i] = c / o - 1
        if prev and m in rows[prev] and rows[prev][m][1] > 0:
            ON[i] = o / rows[prev][m][1] - 1
    prev = d


def roll(x, n=60):
    out = [None] * N
    for i in range(n - 1, N):
        w = x[i - n + 1:i + 1]
        if sum(v is not None for v in w) >= n * 0.9:
            out[i] = sum(v for v in w if v is not None)
    return out


ON60, ID60 = roll(ON), roll(ID)
TW = [a - b if a is not None and b is not None else None for a, b in zip(ON60, ID60)]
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
    L = ["研究 2026：隔夜 vs 盤中報酬拉鋸（台指期近月日盤）"]
    yr = collections.defaultdict(lambda: [0.0, 0.0])
    for i in range(N):
        if ON[i] is not None and ID[i] is not None:
            yr[DAYS[i][:4]][0] += ON[i]
            yr[DAYS[i][:4]][1] += ID[i]
    L.append("各年 隔夜累計／盤中累計：" + "、".join(f"{y} {a:+.0%}/{b:+.0%}" for y, (a, b) in sorted(yr.items())))
    fr = [i for i in range(N) if V.WE[i] and DAYS[i] >= "1999" and i + 60 < N and TW[i] is not None]
    L.append(f"週五樣本 {len(fr)}；全部 20 日 {st.mean(PX[i + 20] / PX[i] - 1 for i in fr):+.2%}、60 日 {st.mean(PX[i + 60] / PX[i] - 1 for i in fr):+.2%}")
    for name, Y in (("TW60＝隔夜−盤中", TW), ("ON60 隔夜", ON60), ("ID60 盤中", ID60)):
        pts = sorted((Y[i], PX[i + 20] / PX[i] - 1, PX[i + 60] / PX[i] - 1, DAYS[i]) for i in fr)
        k = len(pts) // 5
        L.append(f"\nA {name} 五等分 → 之後加權報酬")
        for g in range(5):
            seg = pts[g * k:(g + 1) * k] if g < 4 else pts[4 * k:]
            a = [p[2] for p in seg if p[3] < "2013"]
            b = [p[2] for p in seg if p[3] >= "2013"]
            L.append(f"  Q{g + 1}（{seg[0][0]:+.1%}～{seg[-1][0]:+.1%}）20 日 {st.mean(p[1] for p in seg):+.2%}、60 日 {st.mean(p[2] for p in seg):+.2%}｜前段 {st.mean(a) if a else float('nan'):+.2%}（{len(a)}）｜後段 {st.mean(b) if b else float('nan'):+.2%}（{len(b)}）")
    i = max(k for k in range(N) if TW[k] is not None)
    L.append(f"\n目前（{DAYS[i]}）：ON60 {ON60[i]:+.1%}、ID60 {ID60[i]:+.1%}、TW60 {TW[i]:+.1%}（分位 {pct(TW, TW[i]):.0%}）")
    base = periods()
    L.append("\nB v3 濾網（融資過熱 或 拉鋸條件 → 出場且不進場）｜全期 | 前段 | 後段 | 真實 2015-09～")
    L.append(f"  v3（現行）                {fmt(base)}")
    print("\n".join(L), flush=True)
    rnd = random.Random(2026)
    shifts = [rnd.randint(250, N - 500) for _ in range(100)]
    for name, ps, sg in (("B1 TW60 高於", (0.80, 0.90, 0.95), 1), ("B2 TW60 低於", (0.20, 0.10, 0.05), -1)):
        ths = [q(TW, p) for p in ps]

        def flag(Y, th):
            return [Y[j] is not None and sg * (Y[j] - th) > 0 for j in range(N)]
        best = -1
        for p, th in zip(ps, ths):
            rs = periods(flag(TW, th))
            best = max(best, rs[0][0])
            w = all(rs[j][0] > base[j][0] for j in range(4))
            L.append(f"  {name} {p:.0%} 分位（{th:+.1%}） {fmt(rs)}{' ✅四段都勝' if w else ''}")
            print(L[-1], flush=True)
        sims = sorted(max(periods(flag(shift(TW, s), th))[0][0] for th in ths) for s in shifts)
        pv = (sum(x >= best for x in sims) + 1) / (len(sims) + 1)
        L.append(f"    家族（最佳全期 {best:.1%}）平移最佳中位 {sims[50]:.1%}｜p {pv:.3f}")
        print(L[-1], flush=True)
    with open(os.path.join(HERE, "結果_研究2026_隔夜盤中拉鋸.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
