"""研究 2033：台灣排定消息日曆 × 開盤區間突破（session D，接研究 2032；使用者授權缺資料直接抓）

新資料：backtest/tw_events.csv（build_tw_events.py）
- 央行理監事會決議（收盤後約 16:00 公布）→ 影響日＝下一個台股交易日
- 權值股財報法說會（台積電、鴻海、聯發科、台達電、廣達；公開資訊觀測站）：13:30 以後（或時間不明 00:00）召開 → 下一個交易日；盤中召開 → 當天
另併入研究 2032 的美國 FOMC／非農／CPI 當對照
問題：消息公布後的第一個交易日，開盤區間突破（順向／只空／反向）表現是否不同？當天波動是否較大？
檢定：只平移條件 200 次＋家族最小 p（沿用研究 2032 的 family_shift）
用法：python -X utf8 backtest/research_2033_台灣消息日曆突破.py
"""
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import research_2031_順向開盤區間突破參數 as R  # noqa: E402
import research_2032_消息面開盤區間突破 as Q  # noqa: E402


def main():
    rng = np.random.default_rng(2033)
    days = R.load_taiex()
    dates = np.array([d for d, _ in days])
    yrs = np.array([int(d[:4]) for d in dates])
    IS, OOS = yrs <= 2017, yrs >= 2018

    def next_day(d, same_day=False):
        j = np.searchsorted(dates, d, side="left" if same_day else "right")
        return j if j < len(dates) else None

    flags = {}
    rows = list(csv.DictReader(open(os.path.join(HERE, "tw_events.csv"), encoding="utf-8")))
    for r in rows:
        tm = r["time"]
        intraday = "09:00" <= tm < "13:30"
        j = next_day(r["date"], same_day=intraday)
        if j is None:
            continue
        key = "台積電法說後" if r["event"] == "法說_2330" else ("其他權值股法說後" if r["event"].startswith("法說") else "央行理監事會後")
        flags.setdefault(key, np.zeros(len(dates), bool))[j] = True
    flags["任一台灣排定消息後"] = np.any(list(flags.values()), axis=0)
    ev = {"FOMC": set(), "NFP": set(), "CPI": set()}
    for r in csv.DictReader(open(os.path.join(HERE, "us_events.csv"), encoding="utf-8")):
        if r["event"] in ev:
            ev[r["event"]].add(r["date"])
    us = np.zeros(len(dates), bool)
    for s in ev.values():
        for e in s:
            j = next_day(e)
            if j is not None:
                us[j] = True
    flags["美國數據後（FOMC／非農／CPI）"] = us
    flags["台灣或美國消息後"] = flags["任一台灣排定消息後"] | us

    # 當天波動與跳空：消息是否真的有影響
    closes = np.array([a[np.searchsorted(a[:, 0], 13 * 60 + 30, side="right") - 1, 4] for _, a in days])
    opens = np.array([a[np.searchsorted(a[:, 0], R.OPEN), 4] for _, a in days])
    rngp = np.array([(a[:, 2].max() - a[:, 3].min()) for _, a in days]) / opens
    gap = np.full(len(days), np.nan)
    gap[1:] = opens[1:] / closes[:-1] - 1

    L = []
    P = L.append
    P("研究 2033：台灣排定消息日曆 × 開盤區間突破")
    cnt = {}
    for r in rows:
        cnt[r["event"]] = cnt.get(r["event"], 0) + 1
    P(f"tw_events.csv：{len(rows)} 筆（" + "、".join(f"{k} {v}" for k, v in sorted(cnt.items())) + f"）；最早 {min(r['date'] for r in rows)}、最晚 {max(r['date'] for r in rows)}")
    P(f"加權 1 分 K {dates[0]}～{dates[-1]}，{len(days)} 天；成本 期貨 5 點（停損 +2）")
    P("")
    P("━━ 1. 消息後第一天：當天振幅與開盤跳空（相對所有日子） ━━")
    allr, allg = np.nanmean(rngp), np.nanmean(np.abs(gap))
    P(f"  所有日子：日內振幅平均 {allr:.2%}、|跳空| {allg:.2%}")
    for k, f in flags.items():
        P(f"  {k:24s} {f.sum():4d} 天：振幅 {np.mean(rngp[f]):.2%}（×{np.mean(rngp[f]) / allr:.2f}）、|跳空| {np.nanmean(np.abs(gap[f])):.2%}（×{np.nanmean(np.abs(gap[f])) / allg:.2f}）")
    P("")

    base = R.CFGS.index((2, 0, 0, 0, 2)) * 3
    rules = [("A 經典順向 N15 多空", *Q.rule_series(days, base)),
             ("B 順向 N15 只空", *Q.rule_series(days, base + 2)),
             ("C 反向 N15（研究 2030）", *Q.fade_series(days)),
             ("D 順向 N30 只空", *Q.rule_series(days, R.CFGS.index((3, 0, 0, 0, 2)) * 3 + 2))]
    summary = []
    for rn, v, side in rules:
        ok = ~np.isnan(v)
        P(f"━━ {rn}：全部 {ok.sum()} 筆、每筆 {v[ok].mean():+.3%} ━━")
        conds = list(flags.items())
        conds += [("台灣消息後且突破＝跳空方向", flags["任一台灣排定消息後"] & (np.sign(np.nan_to_num(gap)) == side) & (side != 0)),
                  ("台灣消息後且突破≠跳空方向", flags["任一台灣排定消息後"] & (np.sign(np.nan_to_num(gap)) == -side) & (side != 0))]
        obs, p, fam = Q.family_shift(v, conds, rng)
        for (n, c), o_, pp in zip(conds, obs, p):
            a = v[ok & c]
            ta = a.mean() / (a.std(ddof=1) / np.sqrt(len(a))) if len(a) > 2 else float("nan")
            inn, out = v[ok & c & IS], v[ok & c & OOS]
            P(f"  {n:26s} {len(a):4d} 筆 勝率 {np.mean(a > 0) if len(a) else 0:.1%} 每筆 {a.mean() if len(a) else 0:+.3%}（t {ta:+.1f}）｜比其他日 {o_:+.3%}｜p {pp:.3f}｜10–17 {inn.mean() if len(inn) else float('nan'):+.3%}（{len(inn)}）18–26 {out.mean() if len(out) else float('nan'):+.3%}（{len(out)}）")
        P(f"  家族（{len(conds)} 條件）最小 p {p.min():.3f} → 家族 p {fam:.3f}")
        summary.append((rn, p.min(), fam))
        P("")
    P("━━ 穩健度：台積電法說後第一天，順向多空在整個格點（研究 2031 的 432 組）的表現 ━━")
    f = flags["台積電法說後"]
    idx = np.where(f)[0]
    sub = [days[k] for k in idx]
    M, _ = R.build_matrix(sub)
    Mall = M[:, 0::3]  # 多空都做
    n = np.sum(~np.isnan(Mall), axis=0)
    mu = np.nanmean(Mall, axis=0)
    ok_ = n >= 30
    P(f"  多空都做 {ok_.sum()} 組：每筆為正 {np.mean(mu[ok_] > 0):.0%}、中位 {np.median(mu[ok_]):+.3%}、最差 {mu[ok_].min():+.3%}、最好 {mu[ok_].max():+.3%}")
    for ni, N in enumerate(R.NS):
        sel = [k for k, c in enumerate(R.CFGS) if c[0] == ni and ok_[k]]
        P(f"    N{N}：中位 {np.median(mu[sel]):+.3%}（為正 {np.mean(mu[sel] > 0):.0%}）")
    # 同一批組合在「其他日子」的中位，當對照
    base_col = R.CFGS.index((2, 0, 0, 0, 2))
    v = Mall[:, base_col]
    yy = yrs[idx]
    P("  基準 N15 逐年（每年約 4 次）：" + "  ".join(f"{y} {np.nanmean(v[yy == y]):+.2%}" for y in sorted(set(yy)) if np.any(~np.isnan(v[yy == y]))))
    P(f"  為正年份 {sum(1 for y in set(yy) if np.nanmean(v[yy == y]) > 0)}/{len(set(yy))}；點數（以當天 09:05 指數換算）平均 {np.nanmean(v * opens[idx]):+.0f} 點")
    # 隨機抽同樣多天（非事件）跑基準 N15，看 +0.199% 有多罕見
    vA = rules[0][1]
    okA = ~np.isnan(vA)
    pool = np.where(okA & ~f)[0]
    m0 = np.nanmean(vA[f & okA])
    sims = np.array([vA[rng.choice(pool, int(np.sum(f & okA)), replace=False)].mean() for _ in range(5000)])
    P(f"  隨機抽 {int(np.sum(f & okA))} 個非事件日：平均 {np.mean(sims):+.3%}，≥ {m0:+.3%} 的比例 {np.mean(sims >= m0):.4f}")
    P("  多重比較提醒：研究 2032＋2033 合計試了約 27 個消息條件 × 4 條規則；單看 p 0.005 × 27 ≈ 0.14")
    P("")
    P("━━ 總結 ━━")
    for rn, mp, fam in summary:
        P(f"  {rn}：最小 p {mp:.3f}、家族 p {fam:.3f}")
    txt = "\n".join(L)
    print(txt)
    open(os.path.join(HERE, "結果_研究2033_台灣消息日曆突破.txt"), "w", encoding="utf-8").write(txt + "\n")


if __name__ == "__main__":
    main()
