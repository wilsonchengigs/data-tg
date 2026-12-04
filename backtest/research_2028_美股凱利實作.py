"""研究 2028：NDX／S&P500 1/4 凱利波動目標的實作細節（接研究 2027）
- 再平衡頻率：每日／每週（週五收盤決定下週）／每月；另加「偏離門檻」再平衡（目標與現有槓桿差 > 0.2 才調）
- 槓桿上限：1（不借錢）、1.5、2、3
- 交易成本：每單位換手 0.05%（單邊，含價差），另測 0.2%
- k 鄰近：0.15、0.2、0.25、0.3、0.35；N：40、60、90
持有部位隨市場漂移（非每日再平衡時，實際槓桿 L_t 依當日報酬更新）。
評估：全期、前段（～2007-06）、後段；最大回檔 < 50%；63 日區塊拔靴 1000 次的 P(回檔>50%)。
"""
import importlib.util
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("r2027", os.path.join(HERE, "research_2027_美股凱利槓桿.py"))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
TD = 252
lines = []


def P(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    lines.append(s)


def target_lev(r, rf, k, N, cap):
    ex = r - rf
    cs = np.concatenate([[0], np.cumsum(ex)])
    L = np.ones(len(r))
    for i in range(N, len(r)):
        var = r[i - N:i].var()
        mu = cs[i] / i if i > 250 else 0.0002
        L[i] = max(0.0, min(cap, k * mu / var)) if var > 0 else 0
    return L


def simulate(r, rf, dates, tgt, freq="D", band=0.0, cost=0.0005):
    """tgt[i] 是用 i 之前資料算出的目標；回傳每日報酬（含成本）與年換手"""
    n = len(r)
    out = np.empty(n)
    cur = tgt[0]
    turn = 0.0
    for i in range(n):
        reb = False
        if freq == "D":
            reb = True
        elif freq == "W":
            reb = i == 0 or dates[i][:10] > dates[i - 1][:10] and _weekday(dates[i]) < _weekday(dates[i - 1])
        elif freq == "M":
            reb = i == 0 or dates[i][:7] != dates[i - 1][:7]
        if reb and abs(tgt[i] - cur) > band:
            turn += abs(tgt[i] - cur)
            c = abs(tgt[i] - cur) * cost
            cur = tgt[i]
        else:
            c = 0.0
        L = cur
        if L > 1:
            x = L * r[i] - (L - 1) * (rf[i] + R.SPREAD / TD) - R.FEE / TD
        else:
            x = L * r[i] + (1 - L) * rf[i]
        x -= c
        out[i] = x
        # 部位漂移：股票部位 L*(1+r)，淨值 (1+x)
        cur = L * (1 + r[i]) / (1 + x) if 1 + x > 0 else 0
    return out, turn / (n / TD)


_wd = {}


def _weekday(d):
    if d not in _wd:
        import datetime
        _wd[d] = datetime.date.fromisoformat(d).weekday()
    return _wd[d]


def cm(x):
    lw = np.cumsum(np.log1p(np.maximum(x, -0.999999)))
    return np.exp(lw[-1] / len(x) * TD) - 1, 1 - np.exp(lw - np.maximum.accumulate(lw)).min(), x.mean() / x.std() * np.sqrt(TD)


rng = np.random.default_rng(2028)


def boot_p(x, B=1000, BL=63):
    n = len(x)
    nb = n // BL + 1
    st = rng.integers(0, n - BL, size=(B, nb))
    idx = (st[:, :, None] + np.arange(BL)).reshape(B, -1)[:, :n]
    lw = np.cumsum(np.log1p(np.maximum(x[idx], -0.999999)), axis=1)
    mdd = 1 - np.exp(lw - np.maximum.accumulate(lw, axis=1)).min(axis=1)
    return np.mean(mdd > 0.5)


def rep(name, x, d):
    seg = []
    for lab, m in [("全期", np.ones(len(d), bool)), ("前段", d <= "2007-06-30"), ("後段", d > "2007-06-30")]:
        c, dd, s = cm(x[m])
        seg.append(f"{lab} {c*100:5.1f}%/{dd*100:3.0f}%/S{s:.2f}")
    return f"  {name:<34} " + " ｜ ".join(seg)


for nm in ["NDX", "SP500TR"]:
    rows = R.build(nm)
    d = np.array([x[0] for x in rows]); r = np.array([x[1] for x in rows]); rf = np.array([x[2] for x in rows])
    P(f"\n==================== {nm} ====================")
    base = target_lev(r, rf, 0.25, 60, 3.0)
    P("【1】再平衡頻率／門檻（k0.25 N60 上限 3，成本 0.05%）  年化/回檔/Sharpe，年換手，拔靴 P(回檔>50%)")
    for freq, band in [("D", 0), ("D", 0.2), ("W", 0), ("W", 0.2), ("M", 0), ("M", 0.2)]:
        x, t = simulate(r, rf, d, base, freq, band)
        P(rep(f"{freq} 門檻{band}", x, d) + f" ｜ 換手 {t:4.1f}x/年 ｜ 拔靴 {boot_p(x)*100:3.0f}%")
    P("【2】槓桿上限（每週＋門檻 0.2）")
    for cap in [1.0, 1.5, 2.0, 3.0]:
        x, t = simulate(r, rf, d, target_lev(r, rf, 0.25, 60, cap), "W", 0.2)
        P(rep(f"上限 {cap}", x, d) + f" ｜ 換手 {t:4.1f}x/年 ｜ 拔靴 {boot_p(x)*100:3.0f}%")
    P("【3】交易成本 0.2%（每週＋門檻 0.2，上限 3）")
    x, t = simulate(r, rf, d, base, "W", 0.2, cost=0.002)
    P(rep("成本 0.2%", x, d) + f" ｜ 換手 {t:4.1f}x/年")
    P("【4】k × N 鄰近（每週＋門檻 0.2，上限 3）")
    for N in [40, 60, 90]:
        for k in [0.15, 0.2, 0.25, 0.3, 0.35]:
            x, t = simulate(r, rf, d, target_lev(r, rf, k, N, 3.0), "W", 0.2)
            P(rep(f"N{N} k{k}", x, d) + f" ｜ 拔靴 {boot_p(x)*100:3.0f}%")

open(os.path.join(HERE, "結果_研究2028_美股凱利實作.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
