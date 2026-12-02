"""研究 851（session B）：美國初領失業金（FRED ICSA，1967～週資料）上升當主策略濾網
新資料：`backtest/fred_ICSA.csv`（https://fred.stlouisfed.org/graph/fredgraph.csv?id=ICSA）
警訊 W：4 週平均 ÷ 過去 52 週內 4 週平均最低值 − 1 ≥ k（k＝15／20／30%；勞動市場轉弱、衰退前兆，類似 Sahm 規則）
可用時間：週六結束的週、下週四美東 08:30 公布 → 台股用「週六 + 6 天（週五）」之後
濾網：A＝W 成立時不進場且在場也出場；B＝只擋進場（W 期間的新進場延到 W 解除且主策略仍在場）
引擎：研究 138 的 v3 每日狀態 ST（含融資過熱）＋bt 報酬（2x、隔天收盤成交、換手成本），2002～2026；三段＋現金
檢定：W 序列環狀平移 300 次（≥250 日），統計量＝年化差；6 組家族最小 p
"""
import os, sys, csv, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import research_138_金字塔加碼與分段停損 as S
bt = S.bt
D = [str(x)[:10] for x in S.DAYS]; N = len(D); ST = np.array(S.ST)
R1 = np.array(bt.R1); R2 = np.array(bt.R2); RC = bt.RC; COST = bt.COST

rows = [(r["observation_date"], float(r["ICSA"])) for r in csv.DictReader(open(os.path.join(HERE, "fred_ICSA.csv"), encoding="utf-8")) if r["ICSA"] not in ("", ".")]
wd = [dt.date.fromisoformat(a) for a, _ in rows]; wv = np.array([b for _, b in rows])
ma4 = np.convolve(wv, np.ones(4) / 4, "full")[:len(wv)]; ma4[:3] = np.nan
ratio = np.array([ma4[i] / np.nanmin(ma4[max(0, i - 51):i + 1]) - 1 if i >= 55 else np.nan for i in range(len(wv))])
avail = np.array([(x + dt.timedelta(days=6)).isoformat() for x in wd])
RAT = np.full(N, np.nan)
for i, d in enumerate(D):
    j = np.searchsorted(avail, d, side="right") - 1   # 該日收盤前已公布的最新一週
    if j >= 0: RAT[i] = ratio[j]


def sim(target, s, e):
    i0 = next(i for i, x in enumerate(D) if x >= s); i1 = max(i for i, x in enumerate(D) if x <= e)
    eq = peak = 1.0; mdd = 0.0; cur = 0.0; pend = None
    for i in range(i0, i1 + 1):
        if i > i0:
            eq *= 1 + (RC if cur <= 0 else (cur - 1) * R2[i] + (2 - cur) * R1[i])
        if pend is not None:
            eq *= 1 - COST * abs(pend - cur); cur, pend = pend, None
        peak = max(peak, eq); mdd = min(mdd, eq / peak - 1)
        t = target[i]
        if t != cur: pend = t
    return eq ** (1 / ((i1 - i0) / bt.TD)) - 1, mdd


def make(W, mode):
    tg = np.zeros(N)
    on = False
    for i in range(N):
        if mode == "A":
            tg[i] = 2.0 if (ST[i] == 1 and not W[i]) else 0.0
        else:
            if ST[i] == 0: on = False
            elif not on and not W[i]: on = True
            tg[i] = 2.0 if on else 0.0
    return tg


PER = [("2002-01-01", "2026-12-31"), ("2002-01-01", "2012-12-31"), ("2013-01-01", "2026-12-31")]
base = make(np.zeros(N, bool), "A")
out = [__doc__, "基準 v3（2x）：" + "｜".join(f"{s[:4]}～{e[:4]} {a*100:.1f}%／{m*100:.1f}%" for s, e in PER for a, m in [sim(base, s, e)])]
cur_ratio = RAT[-1]; out.append(f"目前（{D[-1]}）4 週均對 52 週低點 {cur_ratio*100:+.1f}%")
b0 = sim(base, *PER[0])[0]
rng = np.random.default_rng(851); shifts = rng.integers(250, N - 250, 300)
obs, sims = {}, []
for k in (0.15, 0.20, 0.30):
    W = np.nan_to_num(RAT, nan=0) >= k
    for mode in ("A", "B"):
        tg = make(W, mode); res = [sim(tg, s, e) for s, e in PER]
        o = res[0][0] - b0
        sh = np.array([sim(make(np.roll(W, x), mode), *PER[0])[0] - b0 for x in shifts]); sims.append(sh)
        p = (np.sum(sh >= o) + 1) / (len(sh) + 1); obs[(k, mode)] = p
        out.append(f"k {k:.0%} {mode}：W 成立 {W[(np.array(D) >= '2002')].mean():.0%} 的日子｜" + "｜".join(f"{s[:4]}～{e[:4]} {a*100:.1f}%／{m*100:.1f}%" for (s, e), (a, m) in zip(PER, res)) + f"｜全期差 {o*100:+.2f} 點 單尾 p {p:.3f}")
sims = np.array(sims).T
rank = np.array([[(np.sum(sims[:, c] >= sims[b, c]) + 1) / (len(sims) + 1) for c in range(sims.shape[1])] for b in range(len(sims))]).min(1)
mo = min(obs.values()); out.append(f"家族最小 p {mo:.3f}，調整後 {(np.sum(rank <= mo) + 1) / (len(rank) + 1):.3f}")
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究851_美國初領失業金.txt"), "w", encoding="utf-8").write(txt); print(txt)
