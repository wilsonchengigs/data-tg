"""研究 850（session B）：美國選擇權到期（每月第三個週五；3／6／9／12 月＝四巫日）前後的台股
美股文獻：到期週偏強、到期後一週偏弱（避險部位 vanna／charm 解除）。台股有沒有跟著？
窗口（加權收盤，台股交易日）：
  到期週：到期週五之前最後一個台股收盤往前 5 個交易日 → 該收盤（≈台股週一～週五）
  到期後一週：上一個收盤 → 再 5 個交易日
對照：所有其他 5 日窗口（不重疊的週，用日曆週：週五收盤 → 下週五收盤）
同時看 S&P500 本身（同樣窗口，美國日曆）確認效果在美國是否存在
檢定：週標籤序列環狀平移 5000 次（平移量非 4、5 的倍數以外都用；保留「每月第幾週」以外的結構），統計量＝標籤週平均 − 其他週平均；4 組家族
1998～2026（S&P 1998～）
"""
import os, sys, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import strategy_v3 as V
from research_514_pattern_regime import yahoo

def third_fri(y, m):
    d = dt.date(y, m, 15)
    return d + dt.timedelta(days=(4 - d.weekday()) % 7)

def weekly(dates, px, start="1998-01-01"):
    """日曆週（以週五為週末）最後一個收盤；回傳 (週五日期 list, 週報酬 array)"""
    wk = {}
    for d, p in zip(dates, px):
        if d < start: continue
        x = dt.date.fromisoformat(d); fri = x + dt.timedelta(days=(4 - x.weekday()) % 7)
        wk[fri] = p
    k = sorted(wk); v = np.array([wk[q] for q in k])
    return k[1:], v[1:] / v[:-1] - 1

out = [__doc__]
tw_d = [str(x)[:10] for x in V.DAYS]; tw_p = list(V.PX)
spx = yahoo("GSPC.json"); sp_d = sorted(spx); sp_p = [spx[d] for d in sp_d]
rng = np.random.default_rng(850)
allres = {}
for mk, (dd, pp) in (("台股加權", (tw_d, tw_p)), ("S&P500", (sp_d, sp_p))):
    W, R = weekly(dd, pp); W = np.array(W); n = len(W)
    opex = set(third_fri(y, m) for y in range(1998, 2027) for m in range(1, 13))
    quad = set(third_fri(y, m) for y in range(1998, 2027) for m in (3, 6, 9, 12))
    is_ox = np.array([w in opex for w in W]); is_q = np.array([w in quad for w in W])
    labels = {"月到期週": is_ox & ~is_q, "月到期後一週": np.r_[False, (is_ox & ~is_q)[:-1]],
              "四巫週": is_q, "四巫後一週": np.r_[False, is_q[:-1]]}
    out.append(f"\n== {mk}：{n} 週（{W[0]}～{W[-1]}），每週平均 {R.mean()*100:+.3f}% ==")
    shifts = [s for s in rng.integers(1, n - 1, 20000) if s % 4 and s % 5 and s % 13][:5000]
    ps = {}; sims = []
    for nm, L in labels.items():
        o = R[L].mean() - R[~L].mean()
        s = np.array([R[np.roll(L, k)].mean() - R[~np.roll(L, k)].mean() for k in shifts]); sims.append(np.abs(s))
        p = (np.sum(np.abs(s) >= abs(o)) + 1) / (len(s) + 1); ps[nm] = p
        pre = L & (W < dt.date(2013, 1, 1)); post = L & (W >= dt.date(2013, 1, 1))
        out.append(f"  {nm}：{L.sum()} 週 平均 {R[L].mean()*100:+.3f}%（正 {(R[L]>0).mean():.0%}）vs 其他 {R[~L].mean()*100:+.3f}%｜差 {o*100:+.3f}% 雙尾 p {p:.3f}｜～2012 {R[pre].mean()*100:+.3f}%、2013～ {R[post].mean()*100:+.3f}%")
    sims = np.array(sims).T
    rank = np.array([[(np.sum(sims[:, c] >= sims[b, c]) + 1) / (len(sims) + 1) for c in range(4)] for b in range(len(sims))]).min(1)
    mo = min(ps.values()); out.append(f"  家族最小 p {mo:.3f}，調整後 {(np.sum(rank <= mo) + 1) / (len(rank) + 1):.3f}")
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究850_美國選擇權到期週.txt"), "w", encoding="utf-8").write(txt); print(txt)
