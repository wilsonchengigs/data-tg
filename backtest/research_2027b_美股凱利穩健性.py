"""研究 2027b：美股凱利槓桿候選的穩健性
1. 成本模型校驗：模擬 2 倍（每日再平衡＋借款加碼 0.5%＋費用 0.9%）對照實際 SSO（2x S&P500）、QLD（2x NDX）
2. 區塊拔靴法：63 日區塊、2000 次、每次長度＝全期，看年化中位數、5% 分位、回檔 > 50% 機率
3. 波動目標平移安慰劑：把槓桿序列環狀平移（≥ 1 年），保留平均槓桿與分布、破壞與報酬的時間對齊；
   家族檢定＝同一平移套用全部 9 組參數，取最小 p 值的分布（研究 129／130 作法）
"""
import importlib.util
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("r2027", os.path.join(HERE, "research_2027_美股凱利槓桿.py"))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
TD = 252
rng = np.random.default_rng(2027)
lines = []


def P(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    lines.append(s)


def lev_ret_vec(L, r, rf):
    L = np.asarray(L, float)
    up = L * r - (L - 1) * (rf + R.SPREAD / TD) - R.FEE / TD
    dn = L * r + (1 - L) * rf
    return np.where(L > 1, up, dn)


def cagr_mdd(x):
    x = np.asarray(x)
    if (x <= -1).any():
        return -1.0, 1.0
    lw = np.cumsum(np.log1p(x))
    mdd = 1 - np.exp(lw - np.maximum.accumulate(lw)).min()
    return math.exp(lw[-1] / len(x) * TD) - 1, mdd


def sharpe(x):
    x = np.asarray(x)
    return x.mean() / x.std() * math.sqrt(TD)


def vt_lev(rows, k, N, cap=3.0, ma_filter=False):
    r = np.array([x[1] for x in rows]); rf = np.array([x[2] for x in rows])
    ex = r - rf
    L = np.ones(len(r))
    cs = np.concatenate([[0], np.cumsum(ex)])
    for i in range(len(r)):
        if i >= N:
            w = r[i - N:i]
            var = w.var()
            mu = cs[i] / i if i > 250 else 0.0002
            L[i] = max(0.0, min(cap, k * mu / var)) if var > 0 else 0
        if ma_filter and (rows[i][4] is None or rows[i][3] < rows[i][4]):
            L[i] = 0
    return L


# ---------- 1. 成本校驗 ----------
P("【1】成本模型校驗（模擬 2 倍 vs 實際 ETF，調整後收盤）")
for idx, etf in [("SP500TR", "SSO"), ("NDX", "QLD")]:
    rows = R.build(idx)
    e = R.load(etf)
    ed = sorted(e)
    common = [x for x in rows if x[0] in e and x[0] > ed[0]]
    if not common:
        continue
    d = [x[0] for x in common]
    sim = lev_ret_vec(np.full(len(common), 2.0), np.array([x[1] for x in common]), np.array([x[2] for x in common]))
    pos = {dd: i for i, dd in enumerate(ed)}
    real = []
    for x in common:
        i = pos[x[0]]
        real.append(e[ed[i]] / e[ed[i - 1]] - 1)
    real = np.array(real)
    cs, ms = cagr_mdd(sim); cr, mr = cagr_mdd(real)
    corr = np.corrcoef(sim, real)[0, 1]
    P(f"  {etf}（{d[0]}～{d[-1]}）：模擬 年化 {cs*100:.2f}% 回檔 {ms*100:.1f}% ｜ 實際 年化 {cr*100:.2f}% 回檔 {mr*100:.1f}% ｜ 日報酬相關 {corr:.3f}")
    if idx == "NDX":
        P("    （NDX 價格指數不含息，模擬少約 1.5%/年股息×2，差距要扣掉這部分）")

# ---------- 候選策略 ----------
data = {n: R.build(n) for n in ["SP500TR", "NDX"]}
cands = {}
for n in ["SP500TR", "NDX"]:
    rows = data[n]
    r = np.array([x[1] for x in rows]); rf = np.array([x[2] for x in rows])
    on = np.array([x[4] is not None and x[3] >= x[4] for x in rows])
    cands[f"{n} 買進持有 1x"] = lev_ret_vec(np.ones(len(r)), r, rf)
    cands[f"{n} 200日線 1x"] = lev_ret_vec(np.where(on, 1.0, 0.0), r, rf)
    cands[f"{n} 200日線 2x"] = lev_ret_vec(np.where(on, 2.0, 0.0), r, rf)
    for N, k in [(60, 0.5), (120, 0.5), (20, 0.25), (60, 0.25)]:
        cands[f"{n} 波動凱利 N{N} k{k}"] = lev_ret_vec(vt_lev(rows, k, N), r, rf)
    cands[f"{n} 200日線+波動凱利 N60 k0.5"] = lev_ret_vec(vt_lev(rows, 0.5, 60, ma_filter=True), r, rf)

# ---------- 2. 拔靴法 ----------
B, BL = 2000, 63
P(f"\n【2】區塊拔靴法（{BL} 日區塊、{B} 次；同一組抽樣套用所有策略）")
boot_idx = {}
for name, x in cands.items():
    n = len(x)
    if n not in boot_idx:
        nb = n // BL + 1
        starts = rng.integers(0, n - BL, size=(B, nb))
        boot_idx[n] = (starts[:, :, None] + np.arange(BL)[None, None, :]).reshape(B, -1)[:, :n]
    sx = x[boot_idx[n]]
    lw = np.cumsum(np.log1p(np.maximum(sx, -0.999999)), axis=1)
    cg = np.exp(lw[:, -1] / n * TD) - 1
    mdd = 1 - np.exp(lw - np.maximum.accumulate(lw, axis=1)).min(axis=1)
    c0, m0 = cagr_mdd(x)
    P(f"  {name:<28} 實際 {c0*100:5.1f}%/{m0*100:4.0f}% ｜ 拔靴 年化中位 {np.median(cg)*100:5.1f}% 5%分位 {np.percentile(cg,5)*100:5.1f}% ｜ 回檔中位 {np.median(mdd)*100:4.0f}% P(回檔>50%)={np.mean(mdd>0.5)*100:4.0f}%")

# ---------- 3. 平移安慰劑 ----------
P("\n【3】波動目標平移安慰劑（槓桿序列環狀平移 252～n-252 日，500 次；比 Sharpe）")
grid = [(N, k) for N in (20, 60, 120) for k in (1.0, 0.5, 0.25)]
S = 500
for nm in ["SP500TR", "NDX"]:
    rows = data[nm]
    n = len(rows)
    shifts = np.random.default_rng(130).integers(252, n - 252, size=S)
    r = np.array([x[1] for x in rows]); rf = np.array([x[2] for x in rows])
    act, plc = [], []
    for N, k in grid:
        L = vt_lev(rows, k, N)
        act.append(sharpe(lev_ret_vec(L, r, rf)))
        plc.append([sharpe(lev_ret_vec(np.roll(L, s), r, rf)) for s in shifts])
    act = np.array(act); plc = np.array(plc)  # (9, S)
    p_each = (plc >= act[:, None]).mean(axis=1)
    # 家族：每次平移的「最小 p」對照實際最小 p
    ranks = np.array([[(plc[g] >= plc[g, j]).mean() for j in range(S)] for g in range(len(grid))])
    minp_null = ranks.min(axis=0)
    fam = (minp_null <= p_each.min()).mean()
    P(f"  {nm}：")
    for (N, k), a, p, pm in zip(grid, act, p_each, plc.mean(axis=1)):
        P(f"    N={N:<3} k={k:<4} Sharpe {a:.2f}（平移平均 {pm:.2f}） p={p:.3f}")
    P(f"    家族調整 p（最小 p 法）={fam:.3f}" + ("（< 1/500）" if fam == 0 else ""))

open(os.path.join(HERE, "結果_研究2027b_美股凱利穩健性.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
