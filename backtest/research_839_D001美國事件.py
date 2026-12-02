"""研究 839（session B）：重驗研究 579「CPI 後日內順勢更強」——用接近上線版 D-001 的條件
條件（近似）：前一天主策略空手（S138.ST）或加權 < 20 日線；且前晚美國 VIX ≥18（台指 VIX 長歷史沒有，少了「台指 VIX≥20」那條路）
進出場同 D-001（研究 531 trade()）；2010～ 加權 1 分 K
事件日＝美國 CPI／非農／FOMC 公布日之後第一個台股交易日
檢定：事件旗標環狀平移 2000 次（≥60 天），統計量＝事件日每筆 − 非事件日每筆；家族＝3 類取最小 p，與平移下的最小 p 分布比
"""
import csv, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import research_522_intraday_trend_robust as M
from research_514_pattern_regime import yahoo
import research_138_金字塔加碼與分段停損 as S138
from research_531_intraday_by_main_state import trade

days = M.load_idx(); ds = sorted(days); n = len(ds)
vix = yahoo("VIX.json"); vk = np.array(sorted(vix))
vv = np.array([vix[vk[np.searchsorted(vk, d) - 1]] for d in ds])
dd = [str(x)[:10] for x in S138.DAYS]; st = dict(zip(dd, S138.ST)); keys = np.array(sorted(st))
px_close = dict(zip(dd, S138.PX)) if hasattr(S138, "PX") else None
sv = np.array([st[keys[np.searchsorted(keys, d) - 1]] for d in ds])
# 20 日線（前一天收盤）
import strategy_v3 as V
vd = [str(x)[:10] for x in V.DAYS]; vpx = np.array(V.PX, float)
m20 = np.convolve(vpx, np.ones(20) / 20, "full")[:len(vpx)]; m20[:19] = np.nan
vk2 = np.array(vd)
below = np.zeros(n, bool)
for i, d in enumerate(ds):
    j = np.searchsorted(vk2, d) - 1
    below[i] = j >= 19 and vpx[j] < m20[j]
cond = ((sv == 0) | below) & (vv >= 18)
r = np.full(n, np.nan)
for i, d in enumerate(ds):
    if cond[i]:
        t = trade(days[d])
        if t: r[i] = t[1]
has = ~np.isnan(r)
ev = {}
for row in csv.DictReader(open(os.path.join(HERE, "us_events.csv"), encoding="utf-8")):
    ev.setdefault(row["event"], []).append(row["date"])
dsa = np.array(ds); flags = {}
for k, lst in ev.items():
    f = np.zeros(n, bool)
    for d in lst:
        j = np.searchsorted(dsa, d, side="right")
        if j < n: f[j] = True
    flags[k] = f
out = [__doc__, f"條件成立且有進場：{has.sum()} 筆，每筆 {np.nanmean(r):+.3f}%"]
rng = np.random.default_rng(839); B = 2000
def stat(f): return r[has & f].mean() - r[has & ~f].mean()
obs_p, sims = {}, np.zeros((B, len(flags)))
shifts = rng.integers(60, n - 60, B)
for c, (k, f) in enumerate(flags.items()):
    o = stat(f); s = np.array([stat(np.roll(f, sh)) for sh in shifts]); sims[:, c] = s
    p = (np.sum(s >= o) + 1) / (B + 1); obs_p[k] = p
    x = r[has & f]; pre = r[has & f & (dsa < "2018")]; post = r[has & f & (dsa >= "2018")]
    out.append(f"{k}：{len(x)} 筆 每筆 {x.mean():+.3f}% 勝率 {(x>0).mean():.0%}（～2017 {pre.mean() if len(pre) else np.nan:+.3f}%/{len(pre)}、2018～ {post.mean() if len(post) else np.nan:+.3f}%/{len(post)}）差 {o:+.3f}% p={p:.3f}")
nf = ~np.any(np.array(list(flags.values())), axis=0)
x = r[has & nf]; out.append(f"無事件：{len(x)} 筆 每筆 {x.mean():+.3f}% 勝率 {(x>0).mean():.0%}")
# 家族：平移下每次的最小 p（用平移分布自己的排名）
rank_p = np.array([[(np.sum(sims[:, c] >= sims[b, c]) + 1) / (B + 1) for c in range(sims.shape[1])] for b in range(B)]).min(1)
mo = min(obs_p.values()); out.append(f"家族最小 p={mo:.3f}，調整後 p={(np.sum(rank_p <= mo)+1)/(B+1):.3f}")
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究839_D001美國事件.txt"), "w", encoding="utf-8").write(txt); print(txt)
