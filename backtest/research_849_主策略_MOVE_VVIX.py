"""研究 849（session B）：主策略 × 美債波動 MOVE／VIX 的波動 VVIX 衝擊（接 847 的事件法）
事件：每一段在場（或空手）期間，第一次「指標水準 z（對前 250 日）> 2」；2007～
問題：債市恐慌（MOVE）或波動的波動（VVIX）衝擊時，在場要不要先出、空手是不是底部？
對照：同狀態隨機日 5000 次，事件平均在對照分布的百分位
"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import research_138_金字塔加碼與分段停損 as S
from research_514_pattern_regime import yahoo

PX = np.array(S.PX, float); ST = np.array(S.ST); D = np.array([str(x)[:10] for x in S.DAYS]); N = len(PX)


def zser(nm):
    v = yahoo(f"{nm}.json"); k = np.array(sorted(v)); x = np.array([v[q] for q in k])
    z = np.array([(x[i] - x[i - 250:i].mean()) / x[i - 250:i].std() if i >= 250 else np.nan for i in range(len(x))])
    o = np.full(N, np.nan)
    for i, d in enumerate(D):
        j = np.searchsorted(k, d) - 1
        if j >= 0 and d >= "2007-01-01": o[i] = z[j]
    return o


fwd = lambda i, h: PX[i + h] / PX[i] - 1 if i + h < N else np.nan
rng = np.random.default_rng(849)
out = [__doc__]
for ind in ("MOVE", "VVIX"):
    Z = zser(ind)
    for stv, nm in ((1, "在場"), (0, "空手")):
        ev = []; i = 1
        while i < N:
            if ST[i] == stv and not np.isnan(Z[i]):
                j = i
                while j + 1 < N and ST[j + 1] == stv: j += 1
                seg = [k for k in range(i, j + 1) if Z[k] > 2]
                if seg: ev.append(seg[0])
                i = j + 1
            else:
                i += 1
        pool = np.array([k for k in range(N) if ST[k] == stv and not np.isnan(Z[k]) and k + 60 < N])
        out.append(f"\n== {ind} z>2 × {nm}：{len(ev)} 次 ==")
        out.append("  " + "  ".join(f"{D[k]}({fwd(k,20)*100:+.0f}%)" for k in ev))
        ks = np.array([k for k in ev if k + 60 < N])
        for h in (5, 20, 60):
            e = np.array([fwd(k, h) for k in ks]); base = np.array([fwd(k, h) for k in pool])
            sims = np.array([base[rng.integers(0, len(pool), len(ks))].mean() for _ in range(5000)])
            out.append(f"  {h} 日：事件 {len(ks)} 次平均 {e.mean()*100:+.2f}%（中位 {np.median(e)*100:+.2f}%、正 {(e>0).mean():.0%}）vs 同狀態 {base.mean()*100:+.2f}%；百分位 {(sims < e.mean()).mean():.0%}")
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究849_主策略_MOVE_VVIX.txt"), "w", encoding="utf-8").write(txt); print(txt)
