"""研究 847（session B）：主策略 × 美國 VIX 期限結構倒掛（VIX÷VIX3M > 1）
問題：(1) 主策略在場時第一次倒掛（急性恐慌）→ 之後加權 5／20／60 日、到出場為止；要不要提早出場？
     (2) 空手時第一次倒掛 → 之後 20／60 日；是不是底部訊號（可提早進場）？
事件：每一段在場（或空手）期間只取第一次 TS>1（獨立事件）；TS 取台股該日前最後一個美股收盤
對照：同狀態的所有日子（隨機抽與事件數相同的日子 5000 次，看事件平均在對照分布的位置）
2006-08～（VIX3M 起點）
"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import research_138_金字塔加碼與分段停損 as S
from research_514_pattern_regime import yahoo

PX = np.array(S.PX, float); ST = np.array(S.ST); D = np.array([str(x)[:10] for x in S.DAYS]); N = len(PX)
vix = yahoo("VIX.json"); v3m = yahoo("VIX3M.json"); uk = np.array(sorted(set(vix) & set(v3m)))
TS = np.full(N, np.nan); VX = np.full(N, np.nan)
for i, d in enumerate(D):
    j = np.searchsorted(uk, d) - 1
    if j >= 0 and d >= "2006-08-01": TS[i] = vix[uk[j]] / v3m[uk[j]]; VX[i] = vix[uk[j]]
fwd = lambda i, h: PX[min(i + h, N - 1)] / PX[i] - 1 if i + h < N else np.nan
rng = np.random.default_rng(847)
out = [__doc__]
for stv, nm in ((1, "在場"), (0, "空手")):
    ev = []; i = 1
    while i < N:
        if ST[i] == stv and not np.isnan(TS[i]):
            j = i
            while j + 1 < N and ST[j + 1] == stv: j += 1
            seg = [k for k in range(i, j + 1) if TS[k] > 1]
            if seg: ev.append((seg[0], j))
            i = j + 1
        else: i += 1
    pool = np.array([k for k in range(N) if ST[k] == stv and not np.isnan(TS[k]) and k + 60 < N])
    out.append(f"\n== {nm}：{len(ev)} 次第一次倒掛 ==")
    for k, j in ev:
        to_end = PX[min(j + 1, N - 1)] / PX[k] - 1
        out.append(f"  {D[k]} TS {TS[k]:.2f} VIX {VX[k]:.0f} → 5 日 {fwd(k,5)*100:+5.1f}% 20 日 {fwd(k,20)*100:+5.1f}% 60 日 {fwd(k,60)*100:+5.1f}%｜到段結束 {to_end*100:+5.1f}%（{j-k} 日）")
    ks = np.array([k for k, j in ev if k + 60 < N])
    for h in (5, 20, 60):
        e = np.array([fwd(k, h) for k in ks]); base = np.array([fwd(k, h) for k in pool])
        sims = np.array([base[rng.integers(0, len(pool), len(ks))].mean() for _ in range(5000)])
        pct = (sims < e.mean()).mean()
        out.append(f"  {h} 日：事件平均 {e.mean()*100:+.2f}%（中位 {np.median(e)*100:+.2f}%、正 {(e>0).mean():.0%}）vs 同狀態全部日 {base.mean()*100:+.2f}%；事件在對照分布的百分位 {pct:.0%}")
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究847_主策略_VIX期限結構.txt"), "w", encoding="utf-8").write(txt); print(txt)
