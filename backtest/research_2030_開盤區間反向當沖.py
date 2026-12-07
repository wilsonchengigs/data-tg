"""研究 2030：開盤區間破高做空／破低做多（反向當沖）vs 順向突破 vs 隨機（session D，使用者提問）

問題：開盤後先看 N 分鐘定出區間高低點；之後價格突破區間高點就做空、跌破低點就做多，
停損放在突破點外側，收盤前平倉——獲利機率高不高？

資料
- 主樣本：加權指數 1 分 K（backtest/taiex_1min/YYYY.csv.gz，2010-01～2026-11，約 4,100 天）當台指期日盤近似。
  加權 09:00～09:05 成分股陸續開盤、指數失真（研究 165／244），所以「開盤」用 09:05，區間＝09:05 起 N 分鐘
- 抽驗：台指期近月真實 1 分 K（backtest/tx_1min.csv，日盤，2026-10～12 約 38 天），區間從 08:45 起

規則（一天最多 1 筆，只看區間結束後第一次突破）
- 區間：N ∈ {5, 10, 15, 30, 60} 分鐘的最高／最低
- 訊號：區間結束後第一根「1 分 K 收盤 > 區間高」或「< 區間低」，在該根收盤價進場（延後版：下一根收盤進）
- 反向：破高做空、破低做多；停損＝突破那側再往外（區間高 + k×區間寬，或進場價 ±x%）
- 順向（對照）：破高做多、破低做空；停損 (a) 經典＝區間另一側 (b) 與反向同距離（公平比較）
- 隨機（對照）：(1) 同一分鐘、同停損距離、隨機方向 2,000 次 (2) 隨機時點（區間結束～12:30）＋隨機方向 500 次
- 停損用 1 分 K 高低觸價，跳空越過停損以該根開盤價成交；13:25 收盤平倉（台指期 13:45 收，保守；另看 13:30）

成本（來回）
- 期貨：3 點（手續費＋期交稅）＋ 滑價每邊 1 點＝5 點；停損出場再加 2 點滑價。點數以當時指數換算
- 股票／ETF 當沖：手續費 0.1425%×2 打 5 折＝0.1425% ＋ 當沖證交稅 0.15% ＋ 滑價 0.05%＝0.3425%（停損再加 0.05%）

用法：python -X utf8 backtest/research_2030_開盤區間反向當沖.py
"""
import csv
import gzip
import io
import os
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "taiex_1min")
WINDOWS = (5, 10, 15, 30, 60)
STOPS = (("區間寬×0.5", "R", 0.5), ("區間寬×1", "R", 1.0), ("0.3%", "P", 0.003), ("0.5%", "P", 0.005), ("無停損", "N", 0))
FUT_PTS, FUT_STOP_PTS = 5.0, 2.0
STK_COST, STK_STOP = 0.003425, 0.0005
SEGS = [("2010", "2015"), ("2015", "2020"), ("2020", "2024"), ("2024", "2027")]
rng = np.random.default_rng(2030)


def tmin(t):
    return int(t[:2]) * 60 + int(t[3:5])


def load_taiex():
    days = defaultdict(list)
    for fn in sorted(os.listdir(DIR)):
        if not fn.endswith(".csv.gz"):
            continue
        for r in csv.DictReader(io.TextIOWrapper(gzip.open(os.path.join(DIR, fn)), encoding="utf-8")):
            days[r["date"]].append((tmin(r["time"]), float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
    out = []
    for d in sorted(days):
        b = sorted(days[d])
        if len(b) < 200:
            continue
        a = np.array(b)
        if a[0, 0] > 9 * 60 + 5 or a[-1, 0] < 13 * 60 + 25:
            continue
        out.append((d, a))
    return out


def load_tx():
    days = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(HERE, "tx_1min.csv"), encoding="utf-8")):
        if r["session"] != "day":
            continue
        days[r["trade_day"]].append((tmin(r["ts"][11:16]), float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
    out = []
    for d in sorted(days):
        a = np.array(sorted(days[d]))
        if len(a) < 250:
            continue
        out.append((d, a))
    return out


def run_trade(a, i, side, stop, i_exit):
    """從第 i 根收盤進場，side ±1，stop 停損價（None＝無），在 i_exit 收盤出。回傳 (出場價, 是否停損)"""
    for j in range(i + 1, i_exit + 1):
        o, h, l = a[j, 1], a[j, 2], a[j, 3]
        if stop is not None:
            if side == 1 and l <= stop:
                return min(o, stop), True
            if side == -1 and h >= stop:
                return max(o, stop), True
    return a[i_exit, 4], False


def outcome(a, i, side, dist, i_exit):
    """同距離停損（dist 為價差，None＝無停損）"""
    e = a[i, 4]
    stop = None if dist is None else e - side * dist
    x, st = run_trade(a, i, side, stop, i_exit)
    return side * (x - e), st, e


def net(g_pts, e, stopped):
    """回傳 (毛 %, 期貨淨 %, 股票淨 %)"""
    g = g_pts / e
    fut = (g_pts - FUT_PTS - (FUT_STOP_PTS if stopped else 0)) / e
    stk = g - STK_COST - (STK_STOP if stopped else 0)
    return g, fut, stk


def scan(days, open_t, exit_t, N, stop_cfg, delay=0):
    """回傳每筆：dict(date, s=突破方向, fade/mom_sym/mom_classic 的 (毛,期,股,停損, 點), rand 兩方向表)"""
    nm, kind, k = stop_cfg
    res = []
    for d, a in days:
        t = a[:, 0]
        i0 = np.searchsorted(t, open_t)
        i1 = np.searchsorted(t, open_t + N)  # 區間＝[open_t, open_t+N)
        ix = np.searchsorted(t, exit_t, side="right") - 1
        if i1 >= ix or i0 >= i1:
            continue
        hi, lo = a[i0:i1, 2].max(), a[i0:i1, 3].min()
        R = hi - lo
        if R <= 0:
            continue
        sig = None
        for i in range(i1, ix):
            c = a[i, 4]
            if c > hi:
                sig = (i, 1)
                break
            if c < lo:
                sig = (i, -1)
                break
        if sig is None:
            continue
        i, s = sig
        i += delay
        if i >= ix:
            continue
        e = a[i, 4]
        # 反向停損距離：突破那側往外
        if kind == "R":
            lvl = hi + k * R if s == 1 else lo - k * R
            dist = (lvl - e) * s
            if dist <= 0:
                dist = k * R
        elif kind == "P":
            dist = e * k
        else:
            dist = None
        f = outcome(a, i, -s, dist, ix)
        m = outcome(a, i, s, dist, ix)
        # 經典順向：停損在區間另一側
        cs = lo if s == 1 else hi
        if (e - cs) * s <= 0:
            cs = None
        xc, stc = run_trade(a, i, s, cs, ix)
        mc = (s * (xc - e), stc, e)
        res.append(dict(date=d, s=s, i=i, ix=ix, i1=i1, dist=dist, R=R, fade=f, mom=m, momc=mc, a=a))
    return res


def stats(rows, key):
    pts = np.array([r[key][0] for r in rows])
    st = np.array([r[key][1] for r in rows])
    e = np.array([r[key][2] for r in rows])
    g = pts / e
    fut = (pts - FUT_PTS - FUT_STOP_PTS * st) / e
    stk = g - STK_COST - STK_STOP * st
    return dict(n=len(pts), g=g, fut=fut, stk=stk, pts=pts, st=st, e=e, dates=[r["date"] for r in rows])


def describe(S, which="fut"):
    v = S[which]
    w, l = v[v > 0], v[v <= 0]
    payoff = (w.mean() / -l.mean()) if len(w) and len(l) and l.mean() < 0 else float("nan")
    t = v.mean() / (v.std(ddof=1) / np.sqrt(len(v))) if len(v) > 2 else float("nan")
    return dict(n=len(v), win=np.mean(v > 0), payoff=payoff, mean=v.mean(), t=t,
                aw=w.mean() if len(w) else 0, al=l.mean() if len(l) else 0)


def fmt(S, label):
    out = []
    for which, nm in (("g", "毛"), ("fut", "期貨淨"), ("stk", "股票淨")):
        D = describe(S, which)
        out.append(f"{nm} 勝率 {D['win']:.1%} 賺賠比 {D['payoff']:.2f} 每筆 {D['mean']:+.3%} (t {D['t']:+.1f})")
    pts_net = np.mean(S["pts"] - FUT_PTS - FUT_STOP_PTS * S["st"])
    return f"  {label:10s} {S['n']:5d} 筆 停損率 {np.mean(S['st']):.0%}｜" + "｜".join(out) + f"｜期貨淨 {pts_net:+.1f} 點"


def rand_same_minute(rows, nsim=2000):
    """同分鐘同停損距離隨機方向：每筆兩個方向的期貨淨報酬已知，隨機挑一個"""
    fa = stats(rows, "fade")["fut"]
    mo = stats(rows, "mom")["fut"]
    pick = rng.integers(0, 2, size=(nsim, len(fa))).astype(bool)
    sims = np.where(pick, fa, mo).mean(axis=1)
    return sims


def rand_time(rows, nsim=500):
    """隨機時點（區間結束～12:30）＋隨機方向，同停損距離，期貨淨報酬平均"""
    sims = np.zeros(nsim)
    for k in range(nsim):
        tot = 0.0
        for r in rows:
            a, ix = r["a"], r["ix"]
            t = a[:, 0]
            hi_i = min(np.searchsorted(t, 12 * 60 + 30), ix - 1)
            if hi_i <= r["i1"]:
                hi_i = r["i1"] + 1
            i = int(rng.integers(r["i1"], hi_i))
            side = 1 if rng.random() < 0.5 else -1
            dist = None if r["dist"] is None else r["dist"] / a[r["i"], 4] * a[i, 4]
            g, st, e = outcome(a, i, side, dist, ix)
            tot += (g - FUT_PTS - FUT_STOP_PTS * st) / e
        sims[k] = tot / len(rows)
    return sims


def by_year(S, which="fut"):
    yrs = defaultdict(list)
    for d, v in zip(S["dates"], S[which]):
        yrs[d[:4]].append(v)
    return {y: (len(v), np.mean(v)) for y, v in sorted(yrs.items())}


def main():
    days = load_taiex()
    L = []
    P = L.append
    P(f"研究 2030：開盤區間破高做空／破低做多（反向當沖）vs 順向突破 vs 隨機")
    P(f"加權 1 分 K {days[0][0]}～{days[-1][0]}，{len(days)} 天；開盤用 09:05，區間＝09:05 起 N 分鐘；訊號那根收盤進；13:25 收盤出；一天最多 1 筆")
    P(f"成本：期貨 {FUT_PTS:.0f} 點/筆（停損再 +{FUT_STOP_PTS:.0f}）；股票當沖 {STK_COST:.4%}/筆（停損再 +{STK_STOP:.2%}）")
    P("賺賠比＝平均賺 ÷ 平均賠；期貨淨點數以當時加權點數計（2010 約 8 千點、2026 約 2.5～4.9 萬點）")
    P("")
    grid = {}
    P("━━ 1. 格點：反向（fade）／順向同距離停損（mom）／順向經典停損＝區間另一側（momC） ━━")
    for N in WINDOWS:
        for sc in STOPS:
            rows = scan(days, 9 * 60 + 5, 13 * 60 + 25, N, sc)
            grid[(N, sc[0])] = rows
            Sf, Sm, Sc = stats(rows, "fade"), stats(rows, "mom"), stats(rows, "momc")
            P(f"N={N:2d} 分｜停損 {sc[0]}")
            P(fmt(Sf, "反向"))
            P(fmt(Sm, "順向同距離"))
            if sc[0] == "區間寬×1":
                P(fmt(Sc, "順向經典"))
    P("")

    # 2. 摘要表（期貨淨）
    P("━━ 2. 摘要（期貨淨每筆 %／勝率），格點共 25 組 ━━")
    P(f"{'N':>4} {'停損':10s} {'筆數':>5} {'反向勝率':>8} {'反向賺賠比':>9} {'反向每筆':>9} {'順向每筆':>9} {'反向毛每筆':>10} {'反向股票淨':>10}")
    fade_means = []
    for (N, sn), rows in grid.items():
        Df, Dm = describe(stats(rows, "fade")), describe(stats(rows, "mom"))
        Dg, Ds = describe(stats(rows, "fade"), "g"), describe(stats(rows, "fade"), "stk")
        fade_means.append(((N, sn), Df["mean"], Df["t"]))
        P(f"{N:>4} {sn:10s} {Df['n']:5d} {Df['win']:8.1%} {Df['payoff']:9.2f} {Df['mean']:+9.3%} {Dm['mean']:+9.3%} {Dg['mean']:+10.3%} {Ds['mean']:+10.3%}")
    pos = sum(1 for _, m, _ in fade_means if m > 0)
    P(f"反向 25 組中期貨淨每筆為正：{pos} 組；毛（不扣成本）為正：{sum(1 for k in grid if describe(stats(grid[k], 'fade'), 'g')['mean'] > 0)} 組")
    best = max(fade_means, key=lambda x: x[1])
    P(f"反向最好一組：N={best[0][0]} 停損 {best[0][1]} 每筆 {best[1]:+.3%}（t {best[2]:+.1f}）")
    P("")

    # 3. 隨機對照（主規格 N=15、區間寬×1，加上最好一組）
    P("━━ 3. 隨機對照（期貨淨每筆） ━━")
    fam_sims = []
    for key in [(5, "區間寬×1"), (15, "區間寬×1"), (30, "區間寬×1"), best[0]]:
        rows = grid[key]
        f = describe(stats(rows, "fade"))["mean"]
        sims = rand_same_minute(rows)
        p_hi = (1 + np.sum(sims >= f)) / (1 + len(sims))
        rt = rand_time(rows, 300)
        p_rt = (1 + np.sum(rt >= f)) / (1 + len(rt))
        P(f"N={key[0]:2d} 停損 {key[1]}：反向 {f:+.3%}｜同分鐘隨機方向 中位 {np.median(sims):+.3%}（5～95% {np.percentile(sims, 5):+.3%}～{np.percentile(sims, 95):+.3%}）反向勝過隨機的單尾 p {p_hi:.3f}"
          f"｜隨機時點＋方向 中位 {np.median(rt):+.3%}，p {p_rt:.3f}")
    # 家族：25 組反向的最大值 vs 每次模擬 25 組隨機方向的最大值
    nsim = 1000
    mx = np.full(nsim, -1.0)
    for rows in grid.values():
        mx = np.maximum(mx, rand_same_minute(rows, nsim))
    P(f"家族檢定（25 組取最好）：反向最好 {best[1]:+.3%}；隨機方向 25 組最好值的中位 {np.median(mx):+.3%}，p {(1 + np.sum(mx >= best[1])) / (1 + nsim):.3f}")
    P("")

    # 4. 主規格穩健度：逐年、分段、延後進場、13:30 出
    P("━━ 4. 停損＝區間高（低）＋1×區間寬，N=5／15／30：逐年（期貨淨每筆） ━━")
    for key in [(5, "區間寬×1"), (15, "區間寬×1"), (30, "區間寬×1")]:
        Sf, Sm = stats(grid[key], "fade"), stats(grid[key], "mom")
        yf, ym = by_year(Sf), by_year(Sm)
        P(f"N={key[0]}：年份 反向／順向同距離")
        P("  " + "  ".join(f"{y} {yf[y][1]:+.2%}/{ym[y][1]:+.2%}" for y in yf))
        P(f"  反向為正的年份 {sum(1 for y in yf if yf[y][1] > 0)}/{len(yf)}；順向為正 {sum(1 for y in ym if ym[y][1] > 0)}/{len(ym)}")
        seg = []
        for a0, z in SEGS:
            v = [x for d, x in zip(Sf["dates"], Sf["fut"]) if a0 <= d < z]
            seg.append(f"{a0[2:]}–{str(int(z) - 1)[2:]} {np.mean(v):+.3%}（{len(v)}）")
        P("  反向分段：" + "  ".join(seg))
    P("")
    P("━━ 5. 執行細節敏感度（N=15、區間寬×1，期貨淨） ━━")
    sc = STOPS[1]
    for lab, kw in (("基準（訊號收盤進、13:25 出）", dict()), ("延後 1 分進", dict(delay=1)), ("延後 3 分進", dict(delay=3))):
        rows = scan(days, 9 * 60 + 5, 13 * 60 + 25, 15, sc, **kw)
        P(fmt(stats(rows, "fade"), "反向") + f"  ← {lab}")
    rows = scan(days, 9 * 60 + 5, 13 * 60 + 30, 15, sc)
    P(fmt(stats(rows, "fade"), "反向") + "  ← 13:30 出")
    rows = scan(days, 9 * 60, 13 * 60 + 25, 15, sc)
    P(fmt(stats(rows, "fade"), "反向") + "  ← 區間從 09:00 起（含指數失真段）")
    P("")

    # 6. 依突破方向拆
    P("━━ 6. 依突破方向拆（N=15、區間寬×1，期貨淨） ━━")
    rows = grid[(15, "區間寬×1")]
    for s, nm in ((1, "破高（反向＝做空）"), (-1, "破低（反向＝做多）")):
        sub = [r for r in rows if r["s"] == s]
        P(fmt(stats(sub, "fade"), "反向") + f"  ← {nm}")
        P(fmt(stats(sub, "mom"), "順向") + f"  ← {nm}")
    P("")

    # 7. 台指期真實 1 分 K 抽驗
    tx = load_tx()
    P(f"━━ 7. 台指期近月真實 1 分 K 抽驗：{tx[0][0]}～{tx[-1][0]}，{len(tx)} 天（區間從 08:45 起、13:40 出；樣本極小，只看方向） ━━")
    for N in (5, 15, 30):
        rows = scan(tx, 8 * 60 + 45, 13 * 60 + 40, N, STOPS[1])
        if rows:
            P(f"N={N}"); P(fmt(stats(rows, "fade"), "反向")); P(fmt(stats(rows, "mom"), "順向同距離")); P(fmt(stats(rows, "momc"), "順向經典"))
    txt = "\n".join(L)
    print(txt)
    open(os.path.join(HERE, "結果_研究2030_開盤區間反向當沖.txt"), "w", encoding="utf-8").write(txt + "\n")


if __name__ == "__main__":
    main()
