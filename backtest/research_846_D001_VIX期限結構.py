"""研究 846（session B）：D-001 日內順勢 × 美國 VIX 期限結構（VIX÷VIX3M）
D-001 的波動條件現在用「美 VIX ≥18（或台指 VIX ≥20）」；期限結構（短天期相對 3 個月）能不能把條件分得更好？
基準：前一天主策略空手或加權 < 20 日線（不加 VIX 條件），2010～ 加權 1 分 K，trade() 同 D-001
TS＝前一個美股收盤 VIX÷VIX3M
檢定：只平移 TS 序列 2000 次；(a) VIX≥18 日內：TS≥0.95 vs <0.95；(b) VIX<18 日內：TS≥0.9 vs <0.9（能不能多抓到好日子）；家族 2 組、雙尾；看到交叉表後事後補 VIX≥18 內 TS≥0.9／1.0 兩組，家族擴大為 4 組
"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import research_522_intraday_trend_robust as M
from research_514_pattern_regime import yahoo
import research_138_金字塔加碼與分段停損 as S138
from research_531_intraday_by_main_state import trade
import strategy_v3 as V

days = M.load_idx(); ds = sorted(days); n = len(ds); dsa = np.array(ds)
vix = yahoo("VIX.json"); vk = np.array(sorted(vix))
vv = np.array([vix[vk[np.searchsorted(vk, d) - 1]] for d in ds])
dd = [str(x)[:10] for x in S138.DAYS]; st = dict(zip(dd, S138.ST)); keys = np.array(sorted(st))
sv = np.array([st[keys[np.searchsorted(keys, d) - 1]] for d in ds])
vd = np.array([str(x)[:10] for x in V.DAYS]); vpx = np.array(V.PX, float)
m20 = np.convolve(vpx, np.ones(20) / 20, "full")[:len(vpx)]; m20[:19] = np.nan
below = np.zeros(n, bool)
for i, d in enumerate(ds):
    j = np.searchsorted(vd, d) - 1
    below[i] = j >= 19 and vpx[j] < m20[j]
v3m = yahoo("VIX3M.json"); uk = np.array(sorted(set(vix) & set(v3m)))
ts = np.array([vix[uk[np.searchsorted(uk, d) - 1]] / v3m[uk[np.searchsorted(uk, d) - 1]] for d in ds])
cond = ((sv == 0) | below)

r = np.full(n, np.nan); sd = np.zeros(n)
for i, d in enumerate(ds):
    if cond[i]:
        t = trade(days[d])
        if t: sd[i], r[i] = t[0], t[1]
has = ~np.isnan(r)

hv = vv >= 18
feats = {
    "VIX≥18 內 TS≥0.95": (hv, lambda sh: np.roll(ts, sh) >= 0.95),
    "VIX<18 內 TS≥0.9": (~hv, lambda sh: np.roll(ts, sh) >= 0.9),
    "（事後補）VIX≥18 內 TS≥0.9": (hv, lambda sh: np.roll(ts, sh) >= 0.9),
    "（事後補）VIX≥18 內 TS≥1.0": (hv, lambda sh: np.roll(ts, sh) >= 1.0),
}
def stat(f, g): return r[has & g & f].mean() - r[has & g & ~f].mean()
out = [__doc__, f"狀態條件成立有進場：{has.sum()} 筆，每筆 {np.nanmean(r):+.3f}%"]
for nm, k in (("VIX≥18（現行）", hv), ("VIX<18", ~hv)):
    out.append(f"{nm}：{(has&k).sum()} 筆 每筆 {r[has&k].mean():+.3f}%")
out.append("VIX × TS 交叉（每筆／筆數）：")
for th in (0.85, 0.9, 0.95, 1.0):
    out.append(f"  TS≥{th}：VIX≥18 {r[has&hv&(ts>=th)].mean():+.3f}%/{(has&hv&(ts>=th)).sum()}  VIX<18 {r[has&~hv&(ts>=th)].mean():+.3f}%/{(has&~hv&(ts>=th)).sum()}｜TS<{th}：VIX≥18 {r[has&hv&(ts<th)].mean():+.3f}%/{(has&hv&(ts<th)).sum()}  VIX<18 {r[has&~hv&(ts<th)].mean():+.3f}%/{(has&~hv&(ts<th)).sum()}")
rng = np.random.default_rng(846); B = 2000; shifts = rng.integers(60, n - 60, B)
sims = np.zeros((B, len(feats))); obs = {}
for c, (k, (g, fn)) in enumerate(feats.items()):
    f = fn(0); o = stat(f, g)
    s = np.array([stat(fn(sh), g) for sh in shifts]); sims[:, c] = np.abs(s)
    p = (np.sum(np.abs(s) >= abs(o)) + 1) / (B + 1); obs[k] = p
    x = r[has & g & f]; pre = r[has & g & f & (dsa < "2018")]; post = r[has & g & f & (dsa >= "2018")]
    xo = r[has & g & ~f]
    out.append(f"{k}：{len(x)} 筆 每筆 {x.mean():+.3f}% 勝率 {(x>0).mean():.0%}（～2017 {pre.mean():+.3f}%/{len(pre)}、2018～ {post.mean():+.3f}%/{len(post)}）｜組外 {len(xo)} 筆 {xo.mean():+.3f}%｜差 {o:+.3f}% 雙尾 p={p:.3f}")
rank_p = np.array([[(np.sum(sims[:, c] >= sims[b, c]) + 1) / (B + 1) for c in range(sims.shape[1])] for b in range(B)]).min(1)
mo = min(obs.values()); out.append(f"家族最小 p={mo:.3f}，調整後 p={(np.sum(rank_p <= mo)+1)/(B+1):.3f}")
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究846_D001_VIX期限結構.txt"), "w", encoding="utf-8").write(txt); print(txt)
