"""研究 2007（session D，稽核）：v3 訊號對資料雜訊的穩健性
動機：v3 在 2001 的七參數鄰域裡落在前 1～6%，懷疑有一部分來自「剛好擦過門檻」的週五。
做法：只擾動「判斷用」的序列，報酬序列（bt.R2／00631L 真實價）維持真實：
  A 加權收盤（訊號用）每天乘上 (1+ε)，ε~N(0, σ)，σ 0.05／0.1／0.2／0.3%；均線由擾動後的價格重算
  B 融資÷指數比率每天乘上 (1+ε)，σ 0.25／0.5／1%；偏離、z 重算
  C A 0.1% ＋ B 0.5% 同時
每組 100 次；看 全期／前段／後段／真實 的年化與回檔分布、v3 原值的百分位、回檔破 50% 的比例。
另列：週五收盤離進場線（MA60×1.01）／出場線（MA80×0.975）在 ±0.3% 以內的次數（擦邊判斷）。
"""
import math
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

N = V.N
PX0 = list(V.PX)
RATIO0 = list(V.RATIO)
M60_0, M80_0, DEV0, Z0 = V.M60, V.M80, V.DEV, V.Z


def sma(xs, n):
    out, s = [None] * len(xs), 0.0
    for i, x in enumerate(xs):
        s += x
        if i >= n:
            s -= xs[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def dev_z(ratio, n=250):
    dev, z = [None] * N, [None] * N
    for i in range(n - 1, N):
        w = ratio[i - n + 1:i + 1]
        if any(v is None for v in w):
            continue
        avg = sum(w) / n
        sd = math.sqrt(sum((v - avg) ** 2 for v in w) / n)
        dev[i] = ratio[i] / avg - 1
        z[i] = (ratio[i] - avg) / sd if sd else 0.0
    return dev, z


def setsig(px, m60, m80, dev, z):
    V.PX, V.M60, V.M80, V.DEV, V.Z = px, m60, m80, dev, z


def evaluate():
    rs = [V.run(a, b) for a, b in V.PER]
    rs.append(V.run(*V.REAL, real=True))
    return rs


def scenario(rng, sp, sr):
    if sp:
        px = [p * (1 + rng.gauss(0, sp)) for p in PX0]
        m60, m80 = sma(px, 60), sma(px, 80)
    else:
        px, m60, m80 = PX0, M60_0, M80_0
    if sr:
        ratio = [None if r is None else r * (1 + rng.gauss(0, sr)) for r in RATIO0]
        dev, z = dev_z(ratio)
    else:
        dev, z = DEV0, Z0
    setsig(px, m60, m80, dev, z)
    try:
        return evaluate()
    finally:
        setsig(PX0, M60_0, M80_0, DEV0, Z0)


def near_count(tol=0.003):
    i0 = next(i for i, d in enumerate(V.DAYS) if d >= "2002-01-01")
    ne = nx = 0
    for i in range(max(i0, 260), N):
        if not V.WE[i]:
            continue
        if abs(PX0[i] / (M60_0[i] * 1.01) - 1) < tol:
            ne += 1
        if abs(PX0[i] / (M80_0[i] * 0.975) - 1) < tol:
            nx += 1
    return ne, nx


def pct_rank(xs, v):
    return sum(x < v for x in xs) / len(xs)


def main():
    base = evaluate()
    names = ["全期", "前段", "後段", "真實"]
    L = ["研究 2007：v3 訊號對資料雜訊的穩健性（只擾動判斷用序列，報酬用真實；每組 100 次）",
         "v3 原值：" + " | ".join(f"{n} {c:.1%}/{m:.1%}" for n, (c, m) in zip(names, base))]
    ne, nx = near_count()
    L.append(f"2002～ 週五收盤離進場線 ±0.3% 內 {ne} 次、離出場線 ±0.3% 內 {nx} 次\n")
    grid = [("A 價格 σ0.05%", 0.0005, 0), ("A 價格 σ0.1%", 0.001, 0), ("A 價格 σ0.2%", 0.002, 0),
            ("A 價格 σ0.3%", 0.003, 0), ("B 融資 σ0.25%", 0, 0.0025), ("B 融資 σ0.5%", 0, 0.005),
            ("B 融資 σ1%", 0, 0.01), ("C 價格0.1%+融資0.5%", 0.001, 0.005)]
    for k, (lab, sp, sr) in enumerate(grid):
        rng = random.Random(2007 + k)
        runs = [scenario(rng, sp, sr) for _ in range(100)]
        L.append(f"【{lab}】")
        for j, n in enumerate(names):
            cs = sorted(r[j][0] for r in runs)
            ms = sorted(r[j][1] for r in runs)
            L.append(f"  {n} 年化 中位 {st.median(cs):.1%}（5～95% {cs[4]:.1%}～{cs[94]:.1%}）v3 百分位 {pct_rank(cs, base[j][0]):.0%}"
                     f"｜回檔 中位 {st.median(ms):.1%}（最差 {ms[0]:.1%}）")
        bad = sum(r[0][1] < -0.5 for r in runs)
        L.append(f"  全期回檔破 50%：{bad}/100")
        print("\n".join(L[-6:]), flush=True)
    out = "\n".join(L)
    with open(os.path.join(HERE, "結果_研究2007_訊號資料雜訊.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")
    print("\n" + out)


if __name__ == "__main__":
    main()
