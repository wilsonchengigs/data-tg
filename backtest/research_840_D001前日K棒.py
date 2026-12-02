"""研究 840（session B）：D-001 日內順勢 × 前一天 K 棒型態
條件（近似上線版，同研究 839）：前一天主策略空手或加權 < 20 日線；且前晚美國 VIX ≥18；進出場同 D-001（研究 531 trade()）；2010～ 加權 1 分 K
前一天型態（由前一天 1 分 K 算）：
  窄幅：前日振幅 ÷ 前 20 日平均振幅 < 0.7；寬幅：> 1.4
  收高：前日收盤位置 (收−低)/(高−低) > 0.8；收低：< 0.2
  同向：當天進場方向 = 前一天漲跌方向
檢定：只平移「前一天型態」序列（環狀 2000 次，≥60 天），基準條件與交易維持真實；統計量＝組內每筆 − 組外每筆，雙尾；家族＝5 組取最小 p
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
cond = ((sv == 0) | below) & (vv >= 18)

hi = np.array([days[d][:, 1].max() for d in ds]); lo = np.array([days[d][:, 1].min() for d in ds])
cl = np.array([days[d][-1, 1] for d in ds])
rng_ = (hi - lo) / cl
avg20 = np.array([rng_[max(0, i - 20):i].mean() if i >= 20 else np.nan for i in range(n)])
nr = rng_ / avg20                       # 當天振幅相對前 20 日
clv = (cl - lo) / np.maximum(hi - lo, 1e-9)
ret = np.r_[np.nan, cl[1:] / cl[:-1] - 1]
# 前一天的特徵（位移 1）
p_nr = np.r_[np.nan, nr[:-1]]; p_clv = np.r_[np.nan, clv[:-1]]; p_sgn = np.r_[0, np.sign(ret[:-1])]

r = np.full(n, np.nan); sd = np.zeros(n)
for i, d in enumerate(ds):
    if cond[i] and i >= 21:
        t = trade(days[d])
        if t: sd[i], r[i] = t[0], t[1]
has = ~np.isnan(r)

feats = {
    "窄幅(<0.7)": lambda sh: np.roll(p_nr, sh) < 0.7,
    "寬幅(>1.4)": lambda sh: np.roll(p_nr, sh) > 1.4,
    "收高(>0.8)": lambda sh: np.roll(p_clv, sh) > 0.8,
    "收低(<0.2)": lambda sh: np.roll(p_clv, sh) < 0.2,
    "與前日同向": lambda sh: np.roll(p_sgn, sh) == sd,
}
def stat(f): return r[has & f].mean() - r[has & ~f].mean()
out = [__doc__, f"基準：{has.sum()} 筆，每筆 {np.nanmean(r):+.3f}%，勝率 {(r[has]>0).mean():.0%}"]
rng = np.random.default_rng(840); B = 2000; shifts = rng.integers(60, n - 60, B)
sims = np.zeros((B, len(feats))); obs = {}
for c, (k, fn) in enumerate(feats.items()):
    f = fn(0); o = stat(f)
    s = np.array([stat(fn(sh)) for sh in shifts]); sims[:, c] = np.abs(s)
    p = (np.sum(np.abs(s) >= abs(o)) + 1) / (B + 1); obs[k] = p
    x = r[has & f]; pre = r[has & f & (dsa < "2018")]; post = r[has & f & (dsa >= "2018")]
    xo = r[has & ~f]
    out.append(f"{k}：{len(x)} 筆 每筆 {x.mean():+.3f}% 勝率 {(x>0).mean():.0%}（～2017 {pre.mean():+.3f}%/{len(pre)}、2018～ {post.mean():+.3f}%/{len(post)}）｜組外 {len(xo)} 筆 {xo.mean():+.3f}%｜差 {o:+.3f}% 雙尾 p={p:.3f}")
rank_p = np.array([[(np.sum(sims[:, c] >= sims[b, c]) + 1) / (B + 1) for c in range(sims.shape[1])] for b in range(B)]).min(1)
mo = min(obs.values()); out.append(f"家族最小 p={mo:.3f}，調整後 p={(np.sum(rank_p <= mo)+1)/(B+1):.3f}")
# 前日振幅五分位（描述）
q = np.nanquantile(p_nr[has], [0.2, 0.4, 0.6, 0.8]); b = np.digitize(p_nr, q)
out.append("前日相對振幅五分位：" + "  ".join(f"Q{k+1} {r[has&(b==k)].mean():+.3f}%/{(has&(b==k)).sum()}" for k in range(5)))
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究840_D001前日K棒.txt"), "w", encoding="utf-8").write(txt); print(txt)
