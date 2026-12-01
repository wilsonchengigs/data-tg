"""研究 2011（session D，稽核／機制，接 2010）：融資過熱拆解
融資金額÷加權 ＝ 融資張數 ×（融資金額÷張數 ÷ 加權）＝ 張數 × 「融資股相對價」Q
2010：只用張數 → 有害。這題看 Q（融資標的平均價相對大盤）單獨能否重現現行濾網的效果。
A 現行過熱日（2002～）當天 張數偏離、Q 偏離 的分布（誰在撐起偏離）
B 偏離序列彼此的相關
C Q 取代現行（偏離 >th 或 z>2，回補 th−5%），th 5／7.5／10／12.5／15%；Q 序列循環平移 200 次安慰劑（全期年化）
"""
import csv
import math
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

N = V.N
raw = {}
with open(os.path.join(HERE, "short_margin_daily.csv"), encoding="utf-8") as f:
    for r in csv.DictReader(f):
        raw[r["date"]] = (float(r["margin_shares"]), float(r["margin_money"]))
S, MON, last = [], [], None
for d in V.DAYS:
    last = raw.get(d, last)
    S.append(last[0] if last else None)
    MON.append(last[1] if last else None)
Q = [None if (s is None or not s) else m / s / p for s, m, p in zip(S, MON, V.PX)]


def dev_z(x, n=250):
    dev, z = [None] * N, [None] * N
    for i in range(n - 1, N):
        w = x[i - n + 1:i + 1]
        if any(v is None for v in w):
            continue
        a = sum(w) / n
        sd = math.sqrt(sum((v - a) ** 2 for v in w) / n)
        dev[i] = x[i] / a - 1
        z[i] = (x[i] - a) / sd if sd else 0.0
    return dev, z


SD, SZ = dev_z(S)
QD, QZ = dev_z(Q)
DEV0, Z0 = V.DEV, V.Z


def periods(**kw):
    rs = [V.run(a, b, **kw) for a, b in V.PER]
    rs.append(V.run(*V.REAL, real=True, **kw))
    return rs


def fmt(rs):
    return " | ".join(f"{c:.1%}/{m:.1%}" for c, m in rs)


def corr(a, b):
    xs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    mx = st.mean(x for x, _ in xs)
    my = st.mean(y for _, y in xs)
    sxy = sum((x - mx) * (y - my) for x, y in xs)
    sx = math.sqrt(sum((x - mx) ** 2 for x, _ in xs))
    sy = math.sqrt(sum((y - my) ** 2 for _, y in xs))
    return sxy / sx / sy


def with_series(dev, z, **kw):
    V.DEV, V.Z = dev, z
    try:
        return kw.pop("_fn", periods)(**kw)
    finally:
        V.DEV, V.Z = DEV0, Z0


def main():
    i0 = V.DAYS.index(next(d for d in V.DAYS if d >= "2002-01-01"))
    base = periods()
    L = ["研究 2011：融資過熱拆解（金額÷指數 ＝ 張數 × 融資股相對價 Q）", f"v3（現行）  {fmt(base)}", ""]
    hot = [i for i in range(i0, N) if V.hot_at(i) and SD[i] is not None and QD[i] is not None]
    L.append(f"A 現行過熱日 {len(hot)} 天：金額偏離 中位 {st.median(V.DEV[i] for i in hot):+.1%}｜張數偏離 中位 {st.median(SD[i] for i in hot):+.1%}｜Q 偏離 中位 {st.median(QD[i] for i in hot):+.1%}")
    both = sum(SD[i] > 0 and QD[i] > 0 for i in hot)
    L.append(f"  張數、Q 都 >0：{both}／{len(hot)}；只有 Q>0：{sum(SD[i] <= 0 < QD[i] for i in hot)}；只有張數>0：{sum(QD[i] <= 0 < SD[i] for i in hot)}")
    rng_ = range(i0, N)
    L.append(f"B 偏離相關（2002～）：金額×張數 {corr([V.DEV[i] for i in rng_], [SD[i] for i in rng_]):.2f}、金額×Q {corr([V.DEV[i] for i in rng_], [QD[i] for i in rng_]):.2f}、張數×Q {corr([SD[i] for i in rng_], [QD[i] for i in rng_]):.2f}")
    qd = [QD[i] for i in rng_ if QD[i] is not None]
    L.append(f"  Q 偏離分布：5% {sorted(qd)[len(qd)//20]:+.1%}、中位 {st.median(qd):+.1%}、95% {sorted(qd)[len(qd)*19//20]:+.1%}；金額偏離 95% {sorted(V.DEV[i] for i in rng_ if V.DEV[i] is not None)[len(qd)*19//20]:+.1%}")
    L.append("\nC Q 取代現行（Q 偏離 >th 或 z>2，回補 th−5%）｜Q 平移 200 次")
    rnd = random.Random(2011)
    shifts = [rnd.randint(250, N - 250) for _ in range(200)]
    for th in (0.05, 0.075, 0.10, 0.125, 0.15):
        rs = with_series(QD, QZ, th=th, reentry=th - 0.05)
        w = all(rs[j][0] > base[j][0] for j in range(4))
        sims = sorted(with_series(QD[-s:] + QD[:-s], QZ[-s:] + QZ[:-s], _fn=lambda **k: V.run(*V.PER[0], **k), th=th, reentry=th - 0.05)[0] for s in shifts)
        p = (sum(x >= rs[0][0] for x in sims) + 1) / 201
        L.append(f"  th {th:5.1%}  {fmt(rs)}{' ✅四段都勝' if w else ''}｜平移中位 {sims[100]:.1%} p {p:.3f}")
        print(L[-1], flush=True)
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2011_融資過熱拆解.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
