"""研究 843（session B）：D-001 日內順勢 × 前一天小台散戶多空比（2018-06～）
條件（近似上線版，同研究 839）：前一天主策略空手或加權 < 20 日線；且前晚美國 VIX ≥18；進出場同 D-001（研究 531 trade()）；2010～ 加權 1 分 K
散戶多空比（mtx_retail.csv，＝−法人淨未平倉÷全市場未平倉，前一天）；z＝對前 250 日均值與標準差
  逆散戶：進場方向與「散戶相對偏多（z>0）」相反；極端逆散戶：|z|>1 且方向相反；極端順散戶：|z|>1 且同向
檢定：只平移散戶多空序列（環狀 2000 次，≥60 天），基準條件與交易維持真實；統計量＝組內每筆 − 組外每筆，雙尾；家族＝3 組取最小 p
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

import csv
rr = {row["date"]: float(row["retail_ratio"]) for row in csv.DictReader(open(os.path.join(HERE, "mtx_retail.csv"), encoding="utf-8"))}
rk = np.array(sorted(rr)); rv = np.array([rr[k] for k in rk])
rz_s = np.array([(rv[i] - rv[i-250:i].mean()) / rv[i-250:i].std() if i >= 250 else np.nan for i in range(len(rv))])
pz = np.full(n, np.nan)
for i, d in enumerate(ds):
    j = np.searchsorted(rk, d) - 1
    if j >= 0 and d >= "2018-06-06": pz[i] = rz_s[j]
r = np.full(n, np.nan); sd = np.zeros(n)
for i, d in enumerate(ds):
    if cond[i] and not np.isnan(pz[i]):
        t = trade(days[d])
        if t: sd[i], r[i] = t[0], t[1]
has = ~np.isnan(r)

feats = {
    "逆散戶": lambda sh: -np.sign(np.roll(pz, sh)) == sd,
    "極端逆散戶(|z|>1)": lambda sh: (np.abs(np.roll(pz, sh)) > 1) & (-np.sign(np.roll(pz, sh)) == sd),
    "極端順散戶(|z|>1)": lambda sh: (np.abs(np.roll(pz, sh)) > 1) & (np.sign(np.roll(pz, sh)) == sd),
}
def stat(f): return r[has & f].mean() - r[has & ~f].mean()
out = [__doc__, f"基準：{has.sum()} 筆，每筆 {np.nanmean(r):+.3f}%，勝率 {(r[has]>0).mean():.0%}"]
rng = np.random.default_rng(843); B = 2000; shifts = rng.integers(60, n - 60, B)
sims = np.zeros((B, len(feats))); obs = {}
for c, (k, fn) in enumerate(feats.items()):
    f = fn(0); o = stat(f)
    s = np.array([stat(fn(sh)) for sh in shifts]); sims[:, c] = np.abs(s)
    p = (np.sum(np.abs(s) >= abs(o)) + 1) / (B + 1); obs[k] = p
    x = r[has & f]; pre = r[has & f & (dsa < "2022")]; post = r[has & f & (dsa >= "2022")]
    xo = r[has & ~f]
    out.append(f"{k}：{len(x)} 筆 每筆 {x.mean():+.3f}% 勝率 {(x>0).mean():.0%}（～2021 {pre.mean():+.3f}%/{len(pre)}、2022～ {post.mean():+.3f}%/{len(post)}）｜組外 {len(xo)} 筆 {xo.mean():+.3f}%｜差 {o:+.3f}% 雙尾 p={p:.3f}")
rank_p = np.array([[(np.sum(sims[:, c] >= sims[b, c]) + 1) / (B + 1) for c in range(sims.shape[1])] for b in range(B)]).min(1)
mo = min(obs.values()); out.append(f"家族最小 p={mo:.3f}，調整後 p={(np.sum(rank_p <= mo)+1)/(B+1):.3f}")
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究843_D001散戶多空.txt"), "w", encoding="utf-8").write(txt); print(txt)
