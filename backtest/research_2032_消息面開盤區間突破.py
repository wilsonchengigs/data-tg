"""研究 2032：消息／事件面 × 開盤區間突破（session D，接研究 2030／2031，使用者追問「或是消息面嗎」）

只用倉庫既有、開盤前（09:05 前）已知的事件／消息代理變數，套在兩條事前固定的突破規則上：
- 規則 A（經典順向，研究 2030 基準）：N15／收盤破／停損區間另一側／13:25 出／多空都做
- 規則 B（研究 2031 walk-forward 多數年份選到的）：同上但只做空（破低才空）
- 規則 C（反向，研究 2030）：N15 破高空、破低多，停損區間高（低）外 1×區間寬
條件（每個都是開盤前已知）
1. 前一晚美股：S&P500、費半 漲跌 ≥ +1%／≤ −1%／|漲跌| ≥1%；突破方向與前晚 S&P 同向／反向
2. 恐慌程度：前一晚美國 VIX ≥20；前一交易日台指 VIX ≥20（vixtwn.csv）
3. 美國數據公布後的第一個台股交易日：FOMC（美東 14:00＝台灣凌晨）、非農、CPI（美東 08:30＝台灣晚上）（us_events.csv）
4. 台指期結算日（每月第三個週三）
5. 外資台指期淨未平倉（tx_inst_oi.csv，2018-06～）前一日變化前／後 1/3；變化方向與突破同向
6. 前一日台指選擇權 P/C 未平倉比（pcratio_daily.csv）前／後 1/3
檢定：只平移條件序列 200 次（規則交易維持真實）；家族＝所有條件的最小 p 值法；最好幾個看 2010–17／2018–26
成本：期貨 5 點／筆（停損出場 +2）
用法：python -X utf8 backtest/research_2032_消息面開盤區間突破.py
"""
import csv
import datetime as dt
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import research_2031_順向開盤區間突破參數 as R  # noqa: E402


def yahoo(name):
    d = json.load(open(os.path.join(HERE, name), encoding="utf-8"))
    off = d["meta"].get("gmtoffset", 0)
    q = d["indicators"]["quote"][0]
    return {dt.datetime.utcfromtimestamp(t + off).strftime("%Y-%m-%d"): c for t, c in zip(d["timestamp"], q["close"]) if c is not None}


def prev_us(series, dates):
    """每個台股日期：前一晚（美國日期 < 台灣日期）收盤報酬與收盤值"""
    ks = np.array(sorted(series))
    vals = np.array([series[k] for k in ks])
    ret, lvl = np.full(len(dates), np.nan), np.full(len(dates), np.nan)
    for i, d in enumerate(dates):
        j = np.searchsorted(ks, d) - 1
        if j >= 1:
            ret[i] = vals[j] / vals[j - 1] - 1
            lvl[i] = vals[j]
    return ret, lvl


def csv_dict(fn, key, val, filt=None):
    out = {}
    for r in csv.DictReader(open(os.path.join(HERE, fn), encoding="utf-8")):
        if filt and not filt(r):
            continue
        try:
            out[r[key]] = float(r[val])
        except ValueError:
            pass
    return out


def prev_tw(series, dates):
    """前一個台股交易日（日期 < 當天）的值"""
    ks = np.array(sorted(series))
    vals = np.array([series[k] for k in ks])
    out = np.full(len(dates), np.nan)
    for i, d in enumerate(dates):
        j = np.searchsorted(ks, d) - 1
        if j >= 0:
            out[i] = vals[j]
    return out, ks, vals


def rule_series(days, cfg_col):
    """回傳 (每日淨報酬 nan＝沒交易, 方向 ±1/0)"""
    v = np.full(len(days), np.nan)
    side = np.zeros(len(days))
    c = R.CFGS[cfg_col // 3]
    sm = cfg_col % 3
    for k, (d, a) in enumerate(days):
        r = R.day_trades(a).get(c)
        if r is None:
            continue
        s, net, _ = r
        if sm == 1 and s != 1 or sm == 2 and s != -1:
            continue
        v[k], side[k] = net, s
    return v, side


def fade_series(days):
    """研究 2030 反向主規格：N15，破高空、破低多，停損＝區間高（低）外 1×區間寬，13:25 出"""
    v = np.full(len(days), np.nan)
    side = np.zeros(len(days))
    for k, (d, a) in enumerate(days):
        t = a[:, 0]
        i0, i1 = np.searchsorted(t, R.OPEN), np.searchsorted(t, R.OPEN + 15)
        ix = np.searchsorted(t, 13 * 60 + 25, side="right") - 1
        hi, lo = a[i0:i1, 2].max(), a[i0:i1, 3].min()
        Rw = hi - lo
        if Rw <= 0:
            continue
        cl = a[i1:ix, 4]
        up, dn = cl > hi, cl < lo
        ku = int(np.argmax(up)) if up.any() else 10 ** 9
        kd = int(np.argmax(dn)) if dn.any() else 10 ** 9
        if ku == kd == 10 ** 9:
            continue
        s = 1 if ku < kd else -1
        i = i1 + min(ku, kd)
        e = a[i, 4]
        lvl = hi + Rw if s == 1 else lo - Rw
        dist = (lvl - e) * s
        if dist <= 0:
            dist = Rw
        r = R.sim(a, i, -s, e + s * dist, None, ix)
        if r is None:
            continue
        pts, st = r
        v[k] = (pts - R.FUT_PTS - (R.EXTRA if st else 0)) / e
        side[k] = -s
    return v, side


def family_shift(v, conds, rng, nshift=200):
    ok = ~np.isnan(v)
    T = len(v)

    def stat(c):
        a, b = v[ok & c], v[ok & ~c]
        if len(a) < 5 or len(b) < 5:
            return 0.0
        return a.mean() - b.mean()
    obs = np.array([stat(c) for _, c in conds])
    sims = np.zeros((nshift, len(conds)))
    for k in range(nshift):
        sh = int(rng.integers(60, T - 60))
        sims[k] = [stat(np.roll(c, sh)) for _, c in conds]
    p = (1 + np.sum(np.abs(sims) >= np.abs(obs), axis=0)) / (1 + nshift)
    # 家族：每次模擬的最小 p
    ranks = np.array([[(1 + np.sum(np.abs(sims[:, j]) >= abs(sims[k, j]))) / (1 + nshift) for j in range(len(conds))] for k in range(nshift)])
    minp_sims = ranks.min(axis=1)
    fam = (1 + np.sum(minp_sims <= p.min())) / (1 + nshift)
    return obs, p, fam


def main():
    rng = np.random.default_rng(2032)
    days = R.load_taiex()
    dates = [d for d, _ in days]
    yrs = np.array([int(d[:4]) for d in dates])
    IS, OOS = yrs <= 2017, yrs >= 2018

    spx_r, _ = prev_us(yahoo("GSPC.json"), dates)
    sox_r, _ = prev_us(yahoo("SOX.json"), dates)
    _, vix_l = prev_us(yahoo("VIX.json"), dates)
    twvix, _, _ = prev_tw(csv_dict("vixtwn.csv", "date", "vix"), dates)
    # 美國事件：事件日（美國日期）之後第一個台股交易日
    ev = {"FOMC": set(), "NFP": set(), "CPI": set()}
    for r in csv.DictReader(open(os.path.join(HERE, "us_events.csv"), encoding="utf-8")):
        if r["event"] in ev:
            ev[r["event"]].add(r["date"])
    dn = np.array(dates)
    ev_flag = {}
    for k, s in ev.items():
        f = np.zeros(len(dates), bool)
        for e in s:
            j = np.searchsorted(dn, e, side="right")  # 第一個 > 事件日 的台股日
            if j < len(dates):
                f[j] = True
        ev_flag[k] = f
    # 結算日：每月第三個週三（若休市則不算）
    settle = np.array([(lambda x: x.weekday() == 2 and 15 <= x.day <= 21)(dt.date.fromisoformat(d)) for d in dates])
    # 外資期貨淨未平倉
    net = {}
    for r in csv.DictReader(open(os.path.join(HERE, "tx_inst_oi.csv"), encoding="utf-8")):
        if r["investor"] == "外資":
            net[r["date"]] = float(r["long_oi"]) - float(r["short_oi"])
    nk = np.array(sorted(net))
    nv = np.array([net[k] for k in nk])
    dnet = np.full(len(dates), np.nan)
    for i, d in enumerate(dates):
        j = np.searchsorted(nk, d) - 1
        if j >= 1:
            dnet[i] = nv[j] - nv[j - 1]
    pc, _, _ = prev_tw(csv_dict("pcratio_daily.csv", "date", "oi_ratio"), dates)

    rules = []
    base = R.CFGS.index((2, 0, 0, 0, 2)) * 3
    rules.append(("A 經典順向 N15 多空", *rule_series(days, base)))
    rules.append(("B 順向 N15 只空", *rule_series(days, base + 2)))
    rules.append(("C 反向 N15（研究 2030）", *fade_series(days)))

    L = []
    P = L.append
    P("研究 2032：消息／事件面 × 開盤區間突破（條件都是開盤前已知；只平移條件 200 次＋家族最小 p）")
    P(f"加權 1 分 K {dates[0]}～{dates[-1]}，{len(days)} 天；成本 期貨 5 點（停損 +2）")
    P("")
    P("事件日數：" + "、".join(f"{k} 隔天 {v.sum()} 天" for k, v in ev_flag.items()) + f"、結算日 {settle.sum()} 天、外資期貨未平倉有值 {np.sum(~np.isnan(dnet))} 天（2018-06～）")
    P("")
    summary = []
    for rn, v, side in rules:
        ok = ~np.isnan(v)
        tt = v[ok].mean() / (v[ok].std(ddof=1) / np.sqrt(ok.sum()))
        P(f"━━ {rn}：全部 {ok.sum()} 筆、勝率 {np.mean(v[ok] > 0):.1%}、每筆 {v[ok].mean():+.3%}（t {tt:+.1f}） ━━")

        def terc(x, lo=True):
            q = np.nanpercentile(x, [33.3, 66.7])
            return (~np.isnan(x)) & ((x <= q[0]) if lo else (x >= q[1]))
        conds = [
            ("前晚 S&P ≥+1%", spx_r >= 0.01), ("前晚 S&P ≤−1%", spx_r <= -0.01), ("前晚 |S&P| ≥1%", np.abs(np.nan_to_num(spx_r)) >= 0.01),
            ("突破方向＝前晚 S&P 方向", (np.sign(np.nan_to_num(spx_r)) == side) & (side != 0)),
            ("前晚費半 ≥+1.5%", sox_r >= 0.015), ("前晚費半 ≤−1.5%", sox_r <= -0.015),
            ("突破方向＝前晚費半方向", (np.sign(np.nan_to_num(sox_r)) == side) & (side != 0)),
            ("前晚美國 VIX ≥20", vix_l >= 20), ("前日台指 VIX ≥20", twvix >= 20),
            ("FOMC 後第一天", ev_flag["FOMC"]), ("非農後第一天", ev_flag["NFP"]), ("CPI 後第一天", ev_flag["CPI"]),
            ("任一美國數據後", ev_flag["FOMC"] | ev_flag["NFP"] | ev_flag["CPI"]),
            ("結算日", settle),
            ("外資期貨淨單前日大增（前 1/3）", terc(dnet, lo=False)), ("外資期貨淨單前日大減（後 1/3）", terc(dnet)),
            ("突破方向＝外資前日加碼方向", (np.sign(np.nan_to_num(dnet)) == side) & (side != 0) & ~np.isnan(dnet)),
            ("P/C 未平倉比 高 1/3", terc(pc, lo=False)), ("P/C 未平倉比 低 1/3", terc(pc)),
        ]
        conds = [(n, np.asarray(c, bool)) for n, c in conds]
        obs, p, fam = family_shift(v, conds, rng)
        for (n, c), o_, pp in zip(conds, obs, p):
            a = v[ok & c]
            ta = a.mean() / (a.std(ddof=1) / np.sqrt(len(a))) if len(a) > 2 else float("nan")
            P(f"  {n:26s} {len(a):5d} 筆 勝率 {np.mean(a > 0) if len(a) else 0:.1%} 每筆 {a.mean() if len(a) else 0:+.3%}（t {ta:+.1f}）｜比條件外 {o_:+.3%}｜平移 p {pp:.3f}")
        P(f"  家族（{len(conds)} 條件）最小 p {p.min():.3f} → 家族 p {fam:.3f}")
        P("  p 最小 3 個的樣本內／外（只在條件成立時做）：")
        for j in np.argsort(p)[:3]:
            n, c = conds[j]
            P(f"    {n}：10–17 {np.nanmean(v[ok & c & IS]) if np.any(ok & c & IS) else float('nan'):+.3%}（{np.sum(ok & c & IS)}）｜18–26 {np.nanmean(v[ok & c & OOS]):+.3%}（{np.sum(ok & c & OOS)}）")
        summary.append((rn, p.min(), fam))
        P("")
    P("━━ 補充：規則 A 只做「突破方向與前晚 S&P 相反」的那半（A 家族唯一顯著的條件的反面） ━━")
    _, v, side = rules[0]
    ok = ~np.isnan(v)
    c = ok & (np.sign(np.nan_to_num(spx_r)) == -side) & (side != 0)
    pts = []
    for k in np.where(c)[0]:
        a = days[k][1]
        pts.append(v[k] * a[np.searchsorted(a[:, 0], R.OPEN), 4])
    x = v[c]
    P(f"  {c.sum()} 筆、勝率 {np.mean(x > 0):.1%}、每筆 {x.mean():+.3%}（t {x.mean() / (x.std(ddof=1) / np.sqrt(len(x))):+.1f}）、約 {np.mean(pts):+.1f} 點／筆")
    for lab, rows in (("10–17", IS), ("18–26", OOS)):
        P(f"  {lab}：{np.mean(v[c & rows]):+.3%}（{np.sum(c & rows)} 筆）")
    yy = sorted(set(yrs[c]))
    P(f"  為正年份 {sum(1 for y in yy if np.mean(v[c & (yrs == y)]) > 0)}/{len(yy)}；若滑價每邊再多 2 點（共 9 點）每筆約 {np.mean(pts) - 4:+.1f} 點")
    P("")
    P("━━ 總結 ━━")
    for rn, mp, fam in summary:
        P(f"  {rn}：最小 p {mp:.3f}、家族 p {fam:.3f}")
    txt = "\n".join(L)
    print(txt)
    open(os.path.join(HERE, "結果_研究2032_消息面開盤區間突破.txt"), "w", encoding="utf-8").write(txt + "\n")


if __name__ == "__main__":
    main()
