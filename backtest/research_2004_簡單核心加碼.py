"""研究 2004（session D，新策略發想，接 2001／2003）：主策略擇時的真正貢獻——簡單核心＋同一套加碼 vs v3＋加碼
2001：v3 在參數鄰域頂端（挑選偏誤大）；2003：P／D／V 加碼穩健。問題：若核心換成幾乎沒有參數的規則，加上同一套加碼，差多少？
核心（00631L 模型價，85% 部位＝1.7x，其餘現金；換手成本 0.25%/單位；訊號週五收盤、隔天收盤成交）：
  A v3 1.7x（現行）
  A' v3 鄰域中位（研究 2001 的 400 組，取全期年化中位那組）1.7x —— 去掉挑選偏誤後的 v3
  B 長抱 1.0x（0050 模型）  C 長抱 1.7x
  D MA200 1.7x（週五 PX > MA200 在場，否則現金；無緩衝、無融資濾網）
  E MA200 ＋ v3 融資過熱濾網（只加這一個有經濟理由的濾網）
加碼：P 1x（不分狀態）、D 0.5x（不分狀態）、V 1x（核心「在場」時；長抱視為一直在場）——研究 2003 的函式，成本每邊 3 點
"""
import contextlib
import importlib.util
import io
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def load(name, fn):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fn))
    m = importlib.util.module_from_spec(spec)
    with contextlib.redirect_stdout(io.StringIO()):
        spec.loader.exec_module(m)
    return m


R3 = load("r2003", "research_2003_加碼規則同時擾動與成本.py")
R1 = load("r2001", "research_2001_主策略七參數同時擾動.py")
R2 = load("r2002", "research_2002_七參數鄰域平均部位.py")
V, bt = R1.V, R1.bt
D, idx, yrs = R3.D, R3.idx, R3.yrs
i0 = bt.DAYS.index(D[0])


def core_returns(exp, lev=1.7):
    """exp[i]＝第 i 天收盤後是否在場（0/1，含隔天成交延遲），回傳 D 期間每日報酬"""
    out = np.zeros(len(D))
    cur = exp[i0]
    for k in range(1, len(D)):
        i = i0 + k
        L = lev * cur
        if L <= 0:
            r = bt.RC
        elif L <= 1:
            r = L * bt.R1[i] + (1 - L) * bt.RC
        else:
            w = L - 1  # (L-1)*R2 + (2-L)*R1
            r = w * bt.R2[i] + (1 - w) * bt.R1[i]
        if exp[i] != cur:
            r -= bt.COST * lev * abs(exp[i] - cur)
            cur = exp[i]
        out[k] = r
    return out


def trend_exp(n=200, heat=False):
    M = bt.get_sma(n)
    st, pend, cur, out = 0, None, 0, [0] * V.N
    for i in range(V.N):
        if pend is not None:
            cur, pend = pend, None
        out[i] = cur
        if i < 260:
            continue
        hot = heat and V.hot_at(i)
        if heat and st == 1 and hot and not V.WE[i]:
            st = 0
        elif V.WE[i]:
            st = 1 if (V.PX[i] > M[i] and not hot) else 0
        if st != cur:
            pend = st
    return out


def overlays(state_d):
    """state_d：ds（台指期日）上的核心在場狀態，給 V 用"""
    R3.st = state_d
    return R3.p_add() + R3.d_add() + R3.v_add()


def to_ds(exp):
    bi = {d: i for i, d in enumerate(bt.DAYS)}
    return np.array([exp[bi[d]] if d in bi else 0 for d in R3.ds])


def stats(r):
    eq = np.cumprod(1 + r)
    cg = eq[-1] ** (bt.TD / len(r)) - 1
    mdd = (eq / np.maximum.accumulate(eq) - 1).min()
    seg = []
    for lo, hi in (("2002", "2013"), ("2013", "2099"), ("2020", "2099")):
        m = (yrs >= lo) & (yrs < hi)
        x = np.cumprod(1 + r[m])
        seg.append(x[-1] ** (bt.TD / m.sum()) - 1)
    yr = {y: np.prod(1 + r[yrs == y]) - 1 for y in sorted(set(yrs))}
    worst = min(yr.values())
    neg = sum(v < 0 for v in yr.values())
    return f"{cg:5.1%}／{mdd:6.1%}｜前 {seg[0]:5.1%} 後 {seg[1]:5.1%} 2020～ {seg[2]:5.1%}｜虧損年 {neg:2d}、最差年 {worst:+.0%}"


def main():
    v3e = [int(x > 0) for x in R2.exposure()]
    # v3 鄰域中位（2001 同一批 400 組，全期年化中位那組）
    import random
    rnd = random.Random(2001)
    pool = []
    for _ in range(400):
        th = rnd.uniform(0.13, 0.22)
        kw = dict(ma_n=rnd.randint(45, 75), band_n=rnd.uniform(0, 0.02), ma_x=rnd.randint(60, 100),
                  band_x=rnd.uniform(0.0125, 0.0375), th=th, zth=rnd.uniform(1.5, 2.5),
                  reentry=min(rnd.uniform(0.09, 0.16), th - 0.01))
        pool.append((R1.run(*R1.PER[0], **kw)[0], kw))
    pool.sort(key=lambda x: x[0])
    med_kw = pool[200][1]
    mede = [int(x > 0) for x in R2.exposure(**med_kw)]
    ones = [1] * V.N
    cores = [
        ("A  v3 1.7x（現行）", v3e, 1.7),
        ("A' v3 鄰域中位 1.7x", mede, 1.7),
        ("B  長抱 1.0x", ones, 1.0),
        ("C  長抱 1.7x", ones, 1.7),
        ("D  MA200 1.7x", trend_exp(200), 1.7),
        ("E  MA200＋融資過熱 1.7x", trend_exp(200, heat=True), 1.7),
    ]
    L = ["研究 2004：簡單核心＋同一套加碼（P 1x、D 0.5x、V 1x）vs v3＋加碼；2002～2026-11", f"A' 參數：{ {k: round(v, 3) for k, v in med_kw.items()} }", ""]
    L.append(f"{'核心':22s} {'只有核心':58s} ｜ 核心＋加碼")
    for name, exp, lev in cores:
        c = core_returns(exp, lev)
        o = overlays(to_ds(exp))
        L.append(f"{name:22s} {stats(c)} ｜ {stats(c + o)}")
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2004_簡單核心加碼.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
