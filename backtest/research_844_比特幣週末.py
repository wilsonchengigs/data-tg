"""研究 844（session B）：比特幣週末漲跌 → 週一台股
動機：週末（含連假）全球股市休市，比特幣是唯一 24 小時在交易的風險資產；它的週末漲跌有沒有預告週一台股？
資料：Yahoo BTC-USD 日線（2014-09～；日線收盤＝UTC 23:59＝台北隔天約 08:00，週一 08:45 開盤前已知）
事件日 M：與前一交易日 F 相隔 ≥3 個日曆天的台股交易日（週一、連假後）
訊號 B＝BTC（日期 M−1 那根收盤）÷（日期 F 那根收盤）−1：F 隔天 08:00 → M 當天 08:00，只含休市期間的資訊
目標（台指期近月，R139.load_tx）：
  跳空 G＝M 日盤開盤 ÷ 休市前最後價（2017-05 起＝M 的夜盤列收盤＝週六 05:00；之前＝F 日盤收盤）−1   （不能交易，看資訊有沒有被反映）
  盤中 I＝M 日盤收盤 ÷ M 日盤開盤 −1                                                          （08:00 看到訊號、08:45 進場可交易）
控制：同一事件日的 S&P 前一晚報酬（F 晚上美股，已在夜盤反映）
檢定：Spearman 與 OLS 斜率；把 B 在事件日之間環狀平移 5000 次；前段 2014-09～2019、後段 2020～
"""
import os, sys, json, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from research_139_日夜盤報酬拆解 import load_tx
from research_514_pattern_regime import yahoo

d = json.load(open(os.path.join(HERE, "BTC.json"), encoding="utf-8"))["chart"]["result"][0]
btc = {dt.datetime.utcfromtimestamp(t).strftime("%Y-%m-%d"): c for t, c in zip(d["timestamp"], d["indicators"]["quote"][0]["close"]) if c}
spx = yahoo("GSPC.json"); sk = np.array(sorted(spx))
dates, day, night, near = load_tx()
D = lambda s: dt.date.fromisoformat(s)
rows = []
for k in range(1, len(dates)):
    F, M = dates[k - 1], dates[k]
    if M < "2014-09-20": continue
    gap_days = (D(M) - D(F)).days
    if gap_days < 3: continue
    b0 = btc.get(F); b1 = btc.get((D(M) - dt.timedelta(days=1)).isoformat())
    m = near[M]; dm = day[M].get(m); df = day[F].get(m); nt = night.get(M, {}).get(m)
    if not (b0 and b1 and dm): continue
    base = nt[3] if (nt and M >= "2017-05-16") else (df[3] if df else None)
    if not base: continue
    j = np.searchsorted(sk, M) - 1; sp = spx[sk[j]] / spx[sk[j - 1]] - 1
    rows.append((M, gap_days, b1 / b0 - 1, dm[0] / base - 1, dm[3] / dm[0] - 1, sp))
M_ = np.array([r[0] for r in rows]); B = np.array([r[2] for r in rows]); G = np.array([r[3] for r in rows]); I = np.array([r[4] for r in rows]); SP = np.array([r[5] for r in rows])

def sp(x, y):
    rx = np.argsort(np.argsort(x)); ry = np.argsort(np.argsort(y)); return np.corrcoef(rx, ry)[0, 1]
def slope(x, y): return np.polyfit(x, y, 1)[0]
rng = np.random.default_rng(844); n = len(B); sh = rng.integers(5, n - 5, 5000)
out = [__doc__, f"事件日 {n} 個（{M_[0]}～{M_[-1]}）；BTC 週末報酬 平均 {B.mean()*100:+.2f}% 標準差 {B.std()*100:.2f}%"]
for nm, Y in (("跳空 G", G), ("盤中 I", I)):
    rho = sp(B, Y); sims = np.array([sp(np.roll(B, s), Y) for s in sh])
    p = (np.sum(np.abs(sims) >= abs(rho)) + 1) / 5001
    # 控制 S&P：殘差
    X = np.c_[np.ones(n), B, SP]; beta = np.linalg.lstsq(X, Y, rcond=None)[0]
    out.append(f"\n{nm}：Spearman {rho:+.3f}（平移雙尾 p {p:.4f}）；OLS 斜率 {slope(B, Y):+.4f}；控制 S&P 後 BTC 係數 {beta[1]:+.4f}、S&P 係數 {beta[2]:+.4f}")
    for lo, hi, nm2 in (("2014", "2020", "前段 2014-09～2019"), ("2020", "2100", "後段 2020～")):
        k = (M_ >= lo) & (M_ < hi)
        out.append(f"  {nm2}：{k.sum()} 個 Spearman {sp(B[k], Y[k]):+.3f} 斜率 {slope(B[k], Y[k]):+.4f}")
    q = np.quantile(B, [0.2, 0.4, 0.6, 0.8]); b = np.digitize(B, q)
    out.append("  BTC 五分位（低→高）：" + "  ".join(f"Q{j+1} BTC {B[b==j].mean()*100:+.1f}% → {Y[b==j].mean()*100:+.3f}%" for j in range(5)))
# 可交易規則：BTC 週末 ≤ -x 放空／≥ +x 做多 週一 08:45→13:45，扣 3 點（約 0.01%）
out.append("\n可交易版（週一開盤順 BTC 方向、收盤出，扣 0.02%）：")
for x in (0.03, 0.05, 0.08):
    s = np.where(B >= x, 1, np.where(B <= -x, -1, 0)); k = s != 0
    r = s[k] * I[k] - 0.0002
    t = r.mean() / (r.std(ddof=1) / np.sqrt(k.sum())) if k.sum() > 2 else np.nan
    out.append(f"  |BTC|≥{x:.0%}：{k.sum()} 次 每筆 {r.mean()*100:+.3f}% 勝率 {(r>0).mean():.0%} t {t:+.2f}；做多 {(s==1).sum()} 次 {(I[s==1]).mean()*100:+.3f}%、放空 {(s==-1).sum()} 次 {(-I[s==-1]).mean()*100:+.3f}%")
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究844_比特幣週末.txt"), "w", encoding="utf-8").write(txt); print(txt)
