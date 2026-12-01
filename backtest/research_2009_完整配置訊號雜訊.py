"""研究 2009（session D，稽核，接 2007）：完整配置（v3 1.7x＋P 1x＋D 0.5x＋V 1x，研究 2004 的 A）對主策略訊號雜訊的穩健性
2007 只看主策略 2x：年化穩、回檔 -33% 是好運路徑。問題：加上加碼規則後，對外說的「35.7%／-28.5%」是否同樣脆弱？
只擾動 v3 判斷用序列（加權收盤 → 均線、融資÷指數 → 偏離／z）；加碼規則自己的訊號（夜盤、S&P、背離、成交金額）不動，
V 依「核心在場」狀態，所以會跟著核心變；報酬序列維持真實。每組 100 次。
"""
import os
import random
import statistics as st
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import importlib.util  # noqa: E402


def load(name, fn):
    import contextlib
    import io
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fn))
    m = importlib.util.module_from_spec(spec)
    with contextlib.redirect_stdout(io.StringIO()):
        spec.loader.exec_module(m)
    return m


R4 = load("r2004", "research_2004_簡單核心加碼.py")
R7 = load("r2007", "research_2007_訊號資料雜訊.py")
V, bt, R2, R3 = R4.V, R4.bt, R4.R2, R4.R3
assert V is R7.V is R2.V
yrs = R4.yrs
SMA0 = R2.R.sma


def full_config():
    exp = [int(x > 0) for x in R2.exposure()]
    c = R4.core_returns(exp, 1.7)
    o = R4.overlays(R4.to_ds(exp))
    return c + o, c


def stats(r):
    eq = np.cumprod(1 + r)
    cg = eq[-1] ** (bt.TD / len(r)) - 1
    mdd = (eq / np.maximum.accumulate(eq) - 1).min()
    seg = []
    for lo, hi in (("2002", "2013"), ("2013", "2099"), ("2020", "2099")):
        m = (yrs >= lo) & (yrs < hi)
        x = np.cumprod(1 + r[m])
        seg.append(x[-1] ** (bt.TD / m.sum()) - 1)
    return [cg, mdd] + seg


def noisy(rng, sp, sr):
    def go():
        return [stats(x) for x in full_config()]
    if not sp and not sr:
        return go()
    if sp:
        px = [p * (1 + rng.gauss(0, sp)) for p in R7.PX0]
        m60, m80 = R7.sma(px, 60), R7.sma(px, 80)
    else:
        px, m60, m80 = R7.PX0, R7.M60_0, R7.M80_0
    if sr:
        ratio = [None if r is None else r * (1 + rng.gauss(0, sr)) for r in R7.RATIO0]
        dev, z = R7.dev_z(ratio)
    else:
        dev, z = R7.DEV0, R7.Z0
    R7.setsig(px, m60, m80, dev, z)
    cache = {}
    R2.R.sma = lambda n: cache.setdefault(n, R7.sma(V.PX, n))
    try:
        return go()
    finally:
        R7.setsig(R7.PX0, R7.M60_0, R7.M80_0, R7.DEV0, R7.Z0)
        R2.R.sma = SMA0


def main():
    names = ["全期年化", "最大回檔", "前段", "後段", "2020～"]
    base_full, base_core = noisy(None, 0, 0)
    L = ["研究 2009：完整配置（v3 1.7x＋P 1x＋D 0.5x＋V 1x）對主策略訊號雜訊的穩健性；2002～2026-11；每組 100 次",
         "原值 完整配置：" + "、".join(f"{n} {v:.1%}" for n, v in zip(names, base_full)),
         "原值 只有核心：" + "、".join(f"{n} {v:.1%}" for n, v in zip(names, base_core)), ""]
    grid = [("價格 σ0.1%", 0.001, 0), ("價格 σ0.2%", 0.002, 0), ("融資 σ0.5%", 0, 0.005),
            ("融資 σ1%", 0, 0.01), ("價格0.1%+融資0.5%", 0.001, 0.005)]
    for k, (lab, sp, sr) in enumerate(grid):
        rng = random.Random(2009 + k)
        runs = [noisy(rng, sp, sr) for _ in range(100)]
        L.append(f"【{lab}】")
        for part, j0 in (("完整配置", 0), ("只有核心", 1)):
            cells = []
            for j, n in enumerate(names):
                xs = sorted(r[j0][j] for r in runs)
                b = (base_full if j0 == 0 else base_core)[j]
                pr = sum(x < b for x in xs) / len(xs)
                cells.append(f"{n} 中位 {st.median(xs):.1%}（5% {xs[4]:.1%}／95% {xs[94]:.1%}）原值百分位 {pr:.0%}")
            L.append(f"  {part}：" + "；".join(cells))
        print("\n".join(L[-3:]), flush=True)
    out = "\n".join(L)
    with open(os.path.join(HERE, "結果_研究2009_完整配置訊號雜訊.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")
    print("\n" + out)


if __name__ == "__main__":
    main()
