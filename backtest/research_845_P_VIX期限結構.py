"""研究 845（session B）：P 恐慌隔天做多 × 美國 VIX 期限結構（VIX ÷ VIX3M）
新資料：Yahoo ^VIX3M（2006-07～）存 `backtest/VIX3M.json`（另存 VIX9D、VVIX、SKEW、MOVE 供後續題目）
TS＝前一個美股收盤的 VIX ÷ VIX3M；> 1＝倒掛（短天期恐慌高於 3 個月＝急性恐慌），< 0.9＝平靜正斜率
P 逐筆：研究 148 build()（夜盤或 S&P 跌 ≥2% → 當天 08:45 進、隔天 08:45 出，1 倍、扣 3 點）
問題：P 是不是在「倒掛」（急性恐慌）時才強？VIX 高但沒倒掛（慢性高波動）時呢？能不能補充 C2（只看 VIX 水準）？
檢定：TS 序列在所有交易日上環狀平移 5000 次（只動 TS，P 訊號與報酬維持真實）；統計量 (a) 倒掛組 − 非倒掛組每筆 (b) Spearman(TS, r)；
     另在 VIX 同水準（<25／25～35／≥35，C2 分級）內比倒掛與否
"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import importlib.util
from research_514_pattern_regime import yahoo
spec = importlib.util.spec_from_file_location("r148", os.path.join(HERE, "research_148_恐慌連續觸發.py")); R148 = importlib.util.module_from_spec(spec); spec.loader.exec_module(R148)

vix = yahoo("VIX.json"); v3m = yahoo("VIX3M.json")
uk = np.array(sorted(set(vix) & set(v3m)))
rows = [x for x in R148.build() if x["d"] >= "2006-08-01"]
n = len(rows); ds = np.array([x["d"] for x in rows])
TS = np.full(n, np.nan); VX = np.full(n, np.nan)
for i, d in enumerate(ds):
    j = np.searchsorted(uk, d) - 1
    if j >= 0: TS[i] = vix[uk[j]] / v3m[uk[j]]; VX[i] = vix[uk[j]]
sig = np.array([x["sig"] for x in rows]) & ~np.isnan(TS); r = np.array([x["r"] for x in rows]) * 100

def sp(x, y):
    rx = np.argsort(np.argsort(x)); ry = np.argsort(np.argsort(y)); return np.corrcoef(rx, ry)[0, 1]
def stats(T):
    t = T[sig]; y = r[sig]; inv = t > 1
    return (y[inv].mean() - y[~inv].mean()) if inv.any() and (~inv).any() else np.nan, sp(t, y)
o_diff, o_rho = stats(TS)
rng = np.random.default_rng(845); B = 5000; sh = rng.integers(60, n - 60, B)
sims = np.array([stats(np.roll(TS, s)) for s in sh])
p_diff = (np.sum(np.abs(sims[:, 0]) >= abs(o_diff)) + 1) / (B + 1)
p_rho = (np.sum(np.abs(sims[:, 1]) >= abs(o_rho)) + 1) / (B + 1)
y = r[sig]; t = TS[sig]; v = VX[sig]; dd = ds[sig]
out = [__doc__, f"P 訊號 {sig.sum()} 筆（{dd[0]}～{dd[-1]}），每筆 {y.mean():+.3f}% 勝率 {(y>0).mean():.0%}；TS 中位 {np.median(t):.3f}，倒掛 {(t>1).sum()} 筆"]
out.append(f"倒掛 − 非倒掛 每筆差 {o_diff:+.3f}%（雙尾 p {p_diff:.4f}）；Spearman(TS, r) {o_rho:+.3f}（雙尾 p {p_rho:.4f}）")
for lo, hi, nm in ((0, 0.9, "TS<0.9 平靜"), (0.9, 1.0, "0.9～1.0"), (1.0, 1.1, "1.0～1.1 輕微倒掛"), (1.1, 9, "≥1.1 深度倒掛")):
    k = (t >= lo) & (t < hi)
    if k.sum(): out.append(f"  {nm}：{k.sum()} 筆 每筆 {y[k].mean():+.3f}% 中位 {np.median(y[k]):+.3f}% 勝率 {(y[k]>0).mean():.0%}（VIX 平均 {v[k].mean():.1f}）")
out.append("VIX 同級內比較（C2 分級；這裡用美國 VIX 近似台指 VIX）：")
for lo, hi, nm in ((0, 25, "VIX<25"), (25, 35, "25～35"), (35, 999, "≥35")):
    k = (v >= lo) & (v < hi)
    a = k & (t > 1); b = k & (t <= 1)
    out.append(f"  {nm}：倒掛 {a.sum()} 筆 {y[a].mean() if a.any() else np.nan:+.3f}%｜未倒掛 {b.sum()} 筆 {y[b].mean() if b.any() else np.nan:+.3f}%")
for lo, hi, nm in (("2006", "2016", "前段 2006～2015"), ("2016", "2100", "後段 2016～")):
    k = (dd >= lo) & (dd < hi); a = k & (t > 1); b = k & (t <= 1)
    out.append(f"{nm}：倒掛 {a.sum()} 筆 {y[a].mean():+.3f}%｜未倒掛 {b.sum()} 筆 {y[b].mean():+.3f}%｜Spearman {sp(t[k], y[k]):+.3f}")
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究845_P_VIX期限結構.txt"), "w", encoding="utf-8").write(txt); print(txt)
