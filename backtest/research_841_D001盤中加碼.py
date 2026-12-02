"""研究 841（session B）：D-001 盤中順勢加碼——進場後浮盈達 X% 再加 1 口，值不值得
基準：同研究 839／840 近似上線版條件（空手或 <20 日線＋前晚美 VIX≥18），進出場同 D-001 trade()（09:05 記價、10:30 ±0.5% 或 09:30～12:30 第一次 ±1%、反向 0.75% 停損、13:25 平倉）
加碼：第 1 口停損前、12:30 前，浮盈第一次 ≥ X（0.5／0.75／1.0%）→ 加第 2 口
  A：加碼後兩口停損都移到第 1 口進場價（第 1 口保本、第 2 口最多虧 X）
  B：第 2 口自己反向 0.75% 停損、第 1 口維持原停損
成本：平倉 3 點、停損 5 點（同 trade()）
問題：加的那一口每筆期望值，是否比「一開始就做 2 口」的第 2 口（＝基準每筆）更好？
檢定：(1) 加碼口每筆 t；(2) 以年為單位，加碼口年合計 vs 同年基準口年合計（配對 t）；6 組（3 X × 2 停損）挑最好要打折
"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import research_522_intraday_trend_robust as M
from research_514_pattern_regime import yahoo
import research_138_金字塔加碼與分段停損 as S138
from research_531_intraday_by_main_state import CM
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


def run(a, X, mode):
    """回傳 (第1口報酬%, 第2口報酬% 或 None)"""
    o = M.at(a, 5); mins = a[:, 0].astype(int); cl = a[:, 1]; cand = []
    tr = M.at(a, 90) / o - 1
    if abs(tr) >= 0.005: cand.append((90, 1 if tr > 0 else -1))
    idx = np.nonzero((mins >= 30) & (mins <= 210) & (np.abs(cl / o - 1) >= 0.01))[0]
    if len(idx): cand.append((int(mins[idx[0]]), 1 if cl[idx[0]] > o else -1))
    if not cand: return None
    mm, s = min(cand); e = M.at(a, mm); lvl = e * (1 - s * 0.0075)
    after = (mins > mm) & (mins <= CM)
    hit = np.nonzero(after & (s * (cl - lvl) <= 0))[0]
    stop_i = hit[0] if len(hit) else None
    # 加碼點
    addc = np.nonzero(after & (mins <= 210) & (s * (cl / e - 1) >= X / 100))[0]
    add_i = addc[0] if len(addc) and (stop_i is None or addc[0] < stop_i) else None
    def close_r(entry, k_stop):
        if k_stop is not None: return (s * (cl[k_stop] / entry - 1) - 5 / entry) * 100
        return (s * (M.at(a, CM) / entry - 1) - 3 / entry) * 100
    if add_i is None:
        return close_r(e, stop_i), None
    e2 = cl[add_i]
    later = after & (mins > mins[add_i])
    if mode == "A":
        h = np.nonzero(later & (s * (cl - e) <= 0))[0]; k = h[0] if len(h) else None
        return close_r(e, k), close_r(e2, k)
    lvl2 = e2 * (1 - s * 0.0075)
    h2 = np.nonzero(later & (s * (cl - lvl2) <= 0))[0]; k2 = h2[0] if len(h2) else None
    return close_r(e, stop_i), close_r(e2, k2)


yrs = np.array([d[:4] for d in ds])
out = [__doc__]
base = {}
for i, d in enumerate(ds):
    if cond[i] and i >= 21:
        t = run(days[d], 99, "B")
        if t: base[i] = t[0]
b = np.array(list(base.values())); bi = np.array(list(base.keys()))
out.append(f"基準：{len(b)} 筆每筆 {b.mean():+.3f}%（勝率 {(b>0).mean():.0%}）；一開始就做 2 口＝第 2 口同為 {b.mean():+.3f}%")
uy = sorted(set(yrs[bi]))
for X in (0.5, 0.75, 1.0):
    for mode in ("A", "B"):
        r1, r2, yi = [], [], []
        for i in bi:
            t = run(days[ds[i]], X, mode); r1.append(t[0])
            if t[1] is not None: r2.append(t[1]); yi.append(yrs[i])
        r1 = np.array(r1); r2 = np.array(r2); yi = np.array(yi)
        tt = r2.mean() / (r2.std(ddof=1) / np.sqrt(len(r2)))
        # 年配對：加碼口年合計 vs 基準口年合計
        ya = np.array([r2[yi == y].sum() for y in uy]); yb = np.array([b[yrs[bi] == y].sum() for y in uy])
        dlt = ya - yb * 0  # 加碼口本身每年
        tot = np.array([r1[yrs[bi] == y].sum() for y in uy]) + ya
        pre = r2[yi < "2018"]; post = r2[yi >= "2018"]
        out.append(f"X {X}% {mode}：加碼 {len(r2)} 次（{len(r2)/len(b):.0%}），加碼口每筆 {r2.mean():+.3f}% 勝率 {(r2>0).mean():.0%} t {tt:+.2f}"
                   f"（～2017 {pre.mean():+.3f}/{len(pre)}、2018～ {post.mean():+.3f}/{len(post)}）｜第1口每筆 {r1.mean():+.3f}%"
                   f"｜每年合計：加碼版 {tot.mean():+.2f}% vs 基準 1 口 {yb.mean():+.2f}% vs 固定 2 口 {2*yb.mean():+.2f}%；加碼口年 t {ya.mean()/(ya.std(ddof=1)/np.sqrt(len(ya))):+.2f}、{(ya>0).sum()}/{len(ya)} 年正"
                   f"｜最差日 加碼版 {(r1 + 0).min():+.2f}")
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究841_D001盤中加碼.txt"), "w", encoding="utf-8").write(txt); print(txt)
