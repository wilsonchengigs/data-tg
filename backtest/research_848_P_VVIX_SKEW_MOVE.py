"""研究 848（session B）：P 恐慌隔天做多 × 其他美國風險指標（VVIX、SKEW、MOVE）
新資料（研究 845 下載）：^VVIX（VIX 的波動，2007～）、^SKEW（尾部風險定價，1990～）、^MOVE（美債波動，2002～）
每個指標兩種讀法：水準 z（對前 250 日）與 當天變化（前一美股日 ÷ 再前一日 −1）；P 觸發日依「> 中位數」分兩組
機制假說：MOVE 高＝利率引起的賣壓（研究 676：殖利率升的大跌日 P 較弱）；VVIX 高＝恐慌情緒極端 → 反彈大；SKEW 高＝市場已先買保護
P 逐筆：研究 148 build()，2007-03～（三個指標都有資料）
檢定：只平移指標序列 5000 次，統計量＝高組 − 低組每筆；6 組家族最小 p；雙尾
"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import importlib.util
from research_514_pattern_regime import yahoo
spec = importlib.util.spec_from_file_location("r148", os.path.join(HERE, "research_148_恐慌連續觸發.py")); R148 = importlib.util.module_from_spec(spec); spec.loader.exec_module(R148)

rows = [x for x in R148.build() if x["d"] >= "2007-03-01"]
n = len(rows); ds = np.array([x["d"] for x in rows]); r = np.array([x["r"] for x in rows]) * 100
sig0 = np.array([x["sig"] for x in rows])
feats = {}
for nm in ("VVIX", "SKEW", "MOVE"):
    s = yahoo(f"{nm}.json"); k = np.array(sorted(s)); v = np.array([s[x] for x in k])
    z = np.array([(v[i] - v[i-250:i].mean()) / v[i-250:i].std() if i >= 250 else np.nan for i in range(len(v))])
    ch = np.r_[np.nan, v[1:] / v[:-1] - 1]
    lz = np.full(n, np.nan); lc = np.full(n, np.nan)
    for i, d in enumerate(ds):
        j = np.searchsorted(k, d) - 1
        if j >= 1: lz[i] = z[j]; lc[i] = ch[j]
    feats[f"{nm} 水準 z"] = lz; feats[f"{nm} 當天變化"] = lc
ok = sig0.copy()
for f in feats.values(): ok &= ~np.isnan(f)
def stat(f):
    g = sig0 & ~np.isnan(f); x = f[g]; y = r[g]; m = np.median(x); hi = x > m
    return y[hi].mean() - y[~hi].mean()
rng = np.random.default_rng(848); B = 5000; sh = rng.integers(60, n - 60, B)
out = [__doc__, f"P 訊號（三指標都有值）{ok.sum()} 筆，每筆 {r[ok].mean():+.3f}%"]
sims = np.zeros((B, len(feats))); ps = {}
for c, (nm, f) in enumerate(feats.items()):
    o = stat(f); s = np.array([stat(np.roll(f, x)) for x in sh]); sims[:, c] = np.abs(s)
    p = (np.sum(np.abs(s) >= abs(o)) + 1) / (B + 1); ps[nm] = p
    x = f[ok]; y = r[ok]; m = np.median(x); hi = x > m; dd = ds[ok]
    pre = lambda g: y[g & (dd < "2017")].mean(); post = lambda g: y[g & (dd >= "2017")].mean()
    out.append(f"{nm}（中位 {m:+.3f}）：高 {hi.sum()} 筆 {y[hi].mean():+.3f}%｜低 {(~hi).sum()} 筆 {y[~hi].mean():+.3f}%｜差 {o:+.3f}% 雙尾 p {p:.4f}｜～2016 高 {pre(hi):+.3f} 低 {pre(~hi):+.3f}；2017～ 高 {post(hi):+.3f} 低 {post(~hi):+.3f}")
rank = np.array([[(np.sum(sims[:, c] >= sims[b, c]) + 1) / (B + 1) for c in range(sims.shape[1])] for b in range(B)]).min(1)
mo = min(ps.values()); out.append(f"家族最小 p {mo:.4f}，調整後 p {(np.sum(rank <= mo) + 1) / (B + 1):.4f}")
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究848_P_VVIX_SKEW_MOVE.txt"), "w", encoding="utf-8").write(txt); print(txt)
