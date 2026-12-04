"""研究 2029：股債凱利組合（接研究 2027／2028）
期間：2002-07 起（IEF／TLT 上市）。股＝NDX（價格）或 S&P500 報酬指數；債＝IEF（7-10 年）或 TLT（20 年+）。
策略（每週調整、偏差門檻 0.2、成本 0.05%，持有期間部位隨市場漂移）：
  a. 研究 2028 冠軍：NDX 1/4 凱利波動目標 N60、上限 1，剩餘放國庫券
  b. 同 a，但剩餘放 IEF／TLT
  c. 兩資產凱利：w = k·Σ⁻¹μ（Σ＝過去 60 日共變異、μ＝至今擴張平均超額報酬，暖機 250 日前用 0.5/0.5），
     不放空、總曝險上限 1 或 1.5，剩餘國庫券；k＝0.25、0.5
  對照：股 1x、60/40（每週回到 60/40）
評估：全期、前段（～2014-06）、後段；63 日區塊拔靴 1000 次 P(回檔>50%)、P(回檔>30%)。
注意：2002～ 債券多頭為主（2022 例外），股債負相關不保證延續。
"""
import importlib.util
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("r2027", os.path.join(HERE, "research_2027_美股凱利槓桿.py"))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
TD = 252
COST = 0.0005
lines = []
rng = np.random.default_rng(2029)


def P(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    lines.append(s)


def rets(name):
    px = R.load(name)
    ds = sorted(px)
    return {ds[i]: px[ds[i]] / px[ds[i - 1]] - 1 for i in range(1, len(ds))}


base = {nm: {x[0]: (x[1], x[2]) for x in R.build(nm)} for nm in ["NDX", "SP500TR"]}
bond = {b: rets(b) for b in ["IEF", "TLT"]}
dates = sorted(set(base["NDX"]) & set(base["SP500TR"]) & set(bond["IEF"]) & set(bond["TLT"]))
dates = [d for d in dates if d >= "2002-08-01"]
D = np.array(dates)
rf = np.array([base["NDX"][d][1] for d in dates])
A = {"NDX": np.array([base["NDX"][d][0] for d in dates]), "SPX": np.array([base["SP500TR"][d][0] for d in dates]),
     "IEF": np.array([bond["IEF"][d] for d in dates]), "TLT": np.array([bond["TLT"][d] for d in dates])}
n = len(D)
import datetime
wk = np.array([datetime.date.fromisoformat(d).weekday() for d in dates])
reb_day = np.r_[True, wk[1:] < wk[:-1]]


def run(assets, W):
    """assets: list of names; W: (n, k) 目標權重（用 i 之前資訊）；剩餘（1-Σw）放國庫券，Σw>1 借款"""
    R_ = np.stack([A[a] for a in assets], axis=1)
    cur = W[0].copy()
    out = np.empty(n)
    for i in range(n):
        c = 0.0
        if reb_day[i] and np.abs(W[i] - cur).sum() > 0.2:
            c = np.abs(W[i] - cur).sum() * COST
            cur = W[i].copy()
        g = cur.sum()
        x = (cur * R_[i]).sum() + (1 - g) * rf[i]
        if g > 1:
            x -= (g - 1) * R.SPREAD / TD
        x -= c
        out[i] = x
        cur = cur * (1 + R_[i]) / (1 + x)
    return out


def cm(x):
    lw = np.cumsum(np.log1p(np.maximum(x, -0.999999)))
    return np.exp(lw[-1] / len(x) * TD) - 1, 1 - np.exp(lw - np.maximum.accumulate(lw)).min(), x.mean() / x.std() * np.sqrt(TD)


nb = n // 63 + 1
st = rng.integers(0, n - 63, size=(1000, nb))
BIDX = (st[:, :, None] + np.arange(63)).reshape(1000, -1)[:, :n]


def boot(x):
    lw = np.cumsum(np.log1p(np.maximum(x[BIDX], -0.999999)), axis=1)
    mdd = 1 - np.exp(lw - np.maximum.accumulate(lw, axis=1)).min(axis=1)
    return np.mean(mdd > 0.5), np.mean(mdd > 0.3)


def rep(name, x):
    seg = []
    for lab, m in [("全期", np.ones(n, bool)), ("前段", D <= "2014-06-30"), ("後段", D > "2014-06-30")]:
        c, dd, s = cm(x[m])
        seg.append(f"{lab} {c*100:5.1f}%/{dd*100:3.0f}%/S{s:.2f}")
    p50, p30 = boot(x)
    P(f"  {name:<30} " + " ｜ ".join(seg) + f" ｜ 拔靴 >50% {p50*100:3.0f}% >30% {p30*100:3.0f}%")


def vt(stock, k=0.25, N=60, cap=1.0):
    # 用研究 2027 的全期資料算 μ（含 2002 以前歷史，與 2028 一致）
    rows = R.build("NDX" if stock == "NDX" else "SP500TR")
    r = np.array([x[1] for x in rows]); rr = np.array([x[2] for x in rows]); dd = [x[0] for x in rows]
    cs = np.concatenate([[0], np.cumsum(r - rr)])
    L = {}
    for i in range(N, len(r)):
        var = r[i - N:i].var()
        mu = cs[i] / i
        L[dd[i]] = max(0, min(cap, k * mu / var))
    return np.array([L[d] for d in dates])


P(f"期間 {dates[0]} ～ {dates[-1]}（{n} 日）")
P(f"相關係數（日報酬）：NDX-IEF {np.corrcoef(A['NDX'], A['IEF'])[0,1]:.2f}  NDX-TLT {np.corrcoef(A['NDX'], A['TLT'])[0,1]:.2f}  SPX-IEF {np.corrcoef(A['SPX'], A['IEF'])[0,1]:.2f}")
P("（年化/最大回檔/Sharpe）")
for s in ["NDX", "SPX"]:
    P(f"\n=== 股＝{s} ===")
    rep(f"{s} 1x", run([s], np.ones((n, 1))))
    for b in ["IEF", "TLT"]:
        rep(f"60/40 {s}/{b}", run([s, b], np.tile([0.6, 0.4], (n, 1))))
    L = vt(s)
    rep("a 波動凱利 上限1 剩餘國庫券", run([s], L[:, None]))
    for b in ["IEF", "TLT"]:
        rep(f"b 波動凱利 上限1 剩餘{b}", run([s, b], np.stack([L, 1 - L], axis=1)))
    for b in ["IEF", "TLT"]:
        R2 = np.stack([A[s], A[b]], axis=1)
        ex = R2 - rf[:, None]
        cs = np.cumsum(ex, axis=0)
        for k in (0.25, 0.5):
            for cap in (1.0, 1.5):
                W = np.tile([0.5, 0.5], (n, 1))
                for i in range(250, n):
                    win = R2[i - 60:i]
                    S = np.cov(win.T)
                    mu = cs[i - 1] / i
                    try:
                        w = k * np.linalg.solve(S, mu)
                    except np.linalg.LinAlgError:
                        w = W[i - 1]
                    w = np.maximum(w, 0)
                    g = w.sum()
                    if g > cap:
                        w = w * cap / g
                    W[i] = w
                rep(f"c 凱利 {s}+{b} k{k} 上限{cap}", run([s, b], W))
                if k == 0.25 and cap == 1.0:
                    P(f"      （平均權重 股 {W[250:,0].mean():.2f} 債 {W[250:,1].mean():.2f}）")

open(os.path.join(HERE, "結果_研究2029_股債凱利組合.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
