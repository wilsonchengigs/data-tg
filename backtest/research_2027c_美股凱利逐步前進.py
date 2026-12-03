"""研究 2027c：逐步前進凱利（不偷看未來）
每年初用「至今為止」的日報酬估凱利槓桿 L*（格點搜尋，含成本），實際用 k·L*（k＝1、1/2、1/4，上限 3 倍），持有一年。
變體：買進持有／200 日線（L* 只用 200 日線上方的日子估）。第一個估計用 10 年資料，所以評估期從 1998 起。
對照：同期 1x 買進持有、200 日線 1x、研究 2027b 的波動凱利 k0.25 N60（同期截取）。
"""
import importlib.util
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def mod(fn, nm):
    spec = importlib.util.spec_from_file_location(nm, os.path.join(HERE, fn))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


R = mod("research_2027_美股凱利槓桿.py", "r2027")
lines = []


def P(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    lines.append(s)


def kelly_fast(r, rf, lo=0, hi=6, step=0.05):
    best, bL = -9, 0
    for L in np.arange(lo, hi + 1e-9, step):
        if L > 1:
            x = L * r - (L - 1) * (rf + R.SPREAD / 252) - R.FEE / 252
        else:
            x = L * r + (1 - L) * rf
        if (x <= -1).any():
            continue
        g = np.log1p(x).mean()
        if g > best:
            best, bL = g, L
    return bL


def lev(L, r, rf):
    return np.where(L > 1, L * r - (L - 1) * (rf + R.SPREAD / 252) - R.FEE / 252, L * r + (1 - L) * rf)


def cagr_mdd(x):
    lw = np.cumsum(np.log1p(x))
    return np.exp(lw[-1] / len(x) * 252) - 1, 1 - np.exp(lw - np.maximum.accumulate(lw)).min(), x.mean() / x.std() * np.sqrt(252)


def seg_report(name, x, dates):
    out = []
    for lab, m in [("1998～", dates >= "1998"), ("1998～2012", (dates >= "1998") & (dates < "2012-07")), ("2012-07～", dates >= "2012-07")]:
        c, d, s = cagr_mdd(x[m])
        out.append(f"{lab} {c*100:5.1f}%/{d*100:3.0f}%/S{s:.2f}")
    P(f"  {name:<26} " + " ｜ ".join(out))



for nm in ["SP500TR", "NDX"]:
    rows = R.build(nm)
    d = np.array([x[0] for x in rows]); r = np.array([x[1] for x in rows]); rf = np.array([x[2] for x in rows])
    on = np.array([x[4] is not None and x[3] >= x[4] for x in rows])
    years = sorted({x[:4] for x in d if x >= "1998"})
    P(f"\n==== {nm} ====")
    P("  每年估出的全凱利 L*（買進持有／200日線上方）：")
    Lbh = np.zeros(len(r)); Lma = np.zeros(len(r))
    est = []
    for y in years:
        past = d < y
        k1 = kelly_fast(r[past], rf[past])
        k2 = kelly_fast(r[past & on], rf[past & on])
        cur = np.char.startswith(d.astype(str), y)
        Lbh[cur] = k1; Lma[cur] = k2
        est.append(f"{y}:{k1:.2f}/{k2:.2f}")
    for i in range(0, len(est), 8):
        P("    " + "  ".join(est[i:i + 8]))
    P("  （年化/最大回檔/Sharpe）")
    seg_report("1x 買進持有", lev(np.ones(len(r)), r, rf), d)
    seg_report("200日線 1x", lev(np.where(on, 1.0, 0), r, rf), d)
    for k in (1.0, 0.5, 0.25):
        seg_report(f"逐步凱利 買進持有 k{k}", lev(np.minimum(3, k * Lbh), r, rf), d)
    for k in (1.0, 0.5, 0.25):
        seg_report(f"逐步凱利 200日線 k{k}", lev(np.where(on, np.minimum(3, k * Lma), 0), r, rf), d)
    # 波動凱利 k0.25 N60（同 2027b）
    ex = r - rf; cs = np.concatenate([[0], np.cumsum(ex)])
    Lv = np.ones(len(r))
    for i in range(60, len(r)):
        var = r[i - 60:i].var()
        mu = cs[i] / i if i > 250 else 0.0002
        Lv[i] = max(0, min(3, 0.25 * mu / var))
    seg_report("波動凱利 k0.25 N60", lev(Lv, r, rf), d)

open(os.path.join(HERE, "結果_研究2027c_美股凱利逐步前進.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
