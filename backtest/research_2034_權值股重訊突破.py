"""研究 2034：權值股重大訊息 × 開盤區間突破（session D，接研究 2033 台積電法說觀察）

新資料：backtest/mops_material.csv（build_mops_material.py；公開資訊觀測站重大訊息，含發言時間）
分類（依主旨關鍵字）：月營收（營收報告／營業收入）、獲利（每股盈餘／財務報告／財報）、董事會（董事會）、
法說預告（法人說明會）、例行（代子公司、取得或處分、固定收益證券、背書保證、資金貸與——不計）、其他
影響日：發言時間 ≥ 13:30 → 下一交易日；< 09:00 → 當天；盤中 → 當天（另列）
問題：研究 2033 的「台積電消息日是趨勢日」是否延伸到月營收、董事會等更常見的消息？其他權值股呢？
規則：A 經典順向 N15 多空、B 只空 N15、C 反向 N15（研究 2030）、D 順向 N30 多空
檢定：只平移條件 200 次＋家族最小 p；兩段 2010–17／2018–26；台積電月營收另跑 432 組格點
用法：python -X utf8 backtest/research_2034_權值股重訊突破.py
"""
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import research_2031_順向開盤區間突破參數 as R  # noqa: E402
import research_2032_消息面開盤區間突破 as Q  # noqa: E402

ROUTINE = ("代子公司", "取得或處分", "固定收益證券", "背書保證", "資金貸與", "取得使用權資產", "處分有價證券", "取得有價證券")


def classify(s):
    if any(k in s for k in ROUTINE):
        return "例行"
    if "營收" in s or "營業收入" in s:
        return "月營收"
    if "每股盈餘" in s or "財務報告" in s or "財報" in s:
        return "獲利"
    if "法人說明會" in s:
        return "法說預告"
    if "董事會" in s:
        return "董事會"
    return "其他"


def main():
    rng = np.random.default_rng(2034)
    days = R.load_taiex()
    dates = np.array([d for d, _ in days])
    yrs = np.array([int(d[:4]) for d in dates])
    IS, OOS = yrs <= 2017, yrs >= 2018
    rows = list(csv.DictReader(open(os.path.join(HERE, "mops_material.csv"), encoding="utf-8")))
    cnt = {}
    flags = {}
    for r in rows:
        k = classify(r["subject"])
        cnt[(r["co"], k)] = cnt.get((r["co"], k), 0) + 1
        if k == "例行":
            continue
        tm = r["time"][:5]
        if tm >= "13:30":
            j = np.searchsorted(dates, r["date"], side="right")
        else:
            j = np.searchsorted(dates, r["date"], side="left")
        if j >= len(dates):
            continue
        who = "台積電" if r["co"] == "2330" else "其他4家"
        key = f"{who} {k}後" + ("（盤中發布）" if "09:00" <= tm < "13:30" else "")
        flags.setdefault(key, np.zeros(len(dates), bool))[j] = True
    flags = dict(sorted(flags.items()))
    tsmc_any = np.any([v for k, v in flags.items() if k.startswith("台積電") and "預告" not in k], axis=0)
    flags["台積電任一非例行重訊後"] = tsmc_any

    closes = np.array([a[np.searchsorted(a[:, 0], 13 * 60 + 30, side="right") - 1, 4] for _, a in days])
    opens = np.array([a[np.searchsorted(a[:, 0], R.OPEN), 4] for _, a in days])
    rngp = np.array([(a[:, 2].max() - a[:, 3].min()) for _, a in days]) / opens
    gap = np.full(len(days), np.nan)
    gap[1:] = opens[1:] / closes[:-1] - 1

    L = []
    P = L.append
    P("研究 2034：權值股重大訊息 × 開盤區間突破")
    P(f"mops_material.csv：{len(rows)} 則，{min(r['date'] for r in rows)}～{max(r['date'] for r in rows)}")
    P("分類筆數：" + "、".join(f"{co}{k} {v}" for (co, k), v in sorted(cnt.items())))
    P(f"加權 1 分 K {dates[0]}～{dates[-1]}，{len(days)} 天；成本 期貨 5 點（停損 +2）")
    P("")
    P("━━ 1. 消息後第一天的振幅與跳空（相對所有日子） ━━")
    allr, allg = np.nanmean(rngp), np.nanmean(np.abs(gap))
    for k, f in flags.items():
        if f.sum() >= 15:
            P(f"  {k:26s} {f.sum():4d} 天：振幅 ×{np.mean(rngp[f]) / allr:.2f}、|跳空| ×{np.nanmean(np.abs(gap[f])) / allg:.2f}")
    P("")
    base = R.CFGS.index((2, 0, 0, 0, 2)) * 3
    rules = [("A 經典順向 N15 多空", *Q.rule_series(days, base)),
             ("B 順向 N15 只空", *Q.rule_series(days, base + 2)),
             ("C 反向 N15（研究 2030）", *Q.fade_series(days)),
             ("D 順向 N30 多空", *Q.rule_series(days, R.CFGS.index((3, 0, 0, 0, 2)) * 3))]
    conds = [(k, f) for k, f in flags.items() if f.sum() >= 30]
    summary = []
    for rn, v, side in rules:
        ok = ~np.isnan(v)
        P(f"━━ {rn}：全部 {ok.sum()} 筆、每筆 {v[ok].mean():+.3%} ━━")
        obs, p, fam = Q.family_shift(v, conds, rng)
        for (n, c), o_, pp in zip(conds, obs, p):
            a = v[ok & c]
            ta = a.mean() / (a.std(ddof=1) / np.sqrt(len(a))) if len(a) > 2 else float("nan")
            inn, out = v[ok & c & IS], v[ok & c & OOS]
            P(f"  {n:26s} {len(a):4d} 筆 勝率 {np.mean(a > 0):.1%} 每筆 {a.mean():+.3%}（t {ta:+.1f}）｜比其他日 {o_:+.3%}｜p {pp:.3f}｜10–17 {inn.mean() if len(inn) else float('nan'):+.3%}（{len(inn)}）18–26 {out.mean() if len(out) else float('nan'):+.3%}（{len(out)}）")
        P(f"  家族（{len(conds)} 條件）最小 p {p.min():.3f} → 家族 p {fam:.3f}")
        summary.append((rn, p.min(), fam))
        P("")

    key = "台積電 月營收後"
    if key in flags:
        f = flags[key]
        idx = np.where(f)[0]
        M, _ = R.build_matrix([days[k] for k in idx])
        Mall = M[:, 0::3]
        n = np.sum(~np.isnan(Mall), axis=0)
        mu = np.nanmean(Mall, axis=0)
        okc = n >= 30
        P(f"━━ 台積電月營收後第一天：432 組順向多空格點 ━━")
        P(f"  每筆為正 {np.mean(mu[okc] > 0):.0%}、中位 {np.median(mu[okc]):+.3%}（其他日子全格點中位約 -0.017%，研究 2031）")
        for ni, N in enumerate(R.NS):
            sel = [k for k, c in enumerate(R.CFGS) if c[0] == ni and okc[k]]
            P(f"    N{N}：中位 {np.median(mu[sel]):+.3%}（為正 {np.mean(mu[sel] > 0):.0%}）")
        P("")
    P("━━ 合併候選：台積電月營收後 ∪ 台積電財報法說後（研究 2033 tw_events），A 經典順向 N15 多空 ━━")
    tw = np.zeros(len(dates), bool)
    for r in csv.DictReader(open(os.path.join(HERE, "tw_events.csv"), encoding="utf-8")):
        if r["event"] == "法說_2330":
            j = np.searchsorted(dates, r["date"], side="right" if r["time"] >= "13:30" or r["time"] < "09:00" else "left")
            if j < len(dates):
                tw[j] = True
    comb = flags.get("台積電 月營收後", np.zeros(len(dates), bool)) | tw
    v = rules[0][1]
    ok = ~np.isnan(v)
    x = v[ok & comb]
    pts = (v * opens)[ok & comb]
    P(f"  {len(x)} 筆（約 {len(x) / 17:.0f} 筆／年）勝率 {np.mean(x > 0):.1%} 每筆 {x.mean():+.3%}（t {x.mean() / (x.std(ddof=1) / np.sqrt(len(x))):+.1f}）平均 {pts.mean():+.0f} 點｜10–17 {np.mean(v[ok & comb & IS]):+.3%}｜18–26 {np.mean(v[ok & comb & OOS]):+.3%}")
    yy = yrs[ok & comb]
    ym = {y: x[yy == y].mean() for y in sorted(set(yy))}
    P("  逐年：" + "  ".join(f"{y} {m:+.2%}" for y, m in ym.items()) + f"｜為正 {sum(m > 0 for m in ym.values())}/{len(ym)}")
    cum = np.cumsum(pts)
    P(f"  1 口小台累積 {cum[-1]:+.0f} 點（×50 元＝{cum[-1] * 50:+,.0f} 元）、最大回檔 {np.min(cum - np.maximum.accumulate(cum)):.0f} 點；最差單筆 {pts.min():+.0f} 點")
    pool = np.where(ok & ~comb)[0]
    sims = np.array([v[rng.choice(pool, len(x), replace=False)].mean() for _ in range(5000)])
    P(f"  隨機抽 {len(x)} 個非事件日平均 ≥ {x.mean():+.3%} 的機率 {np.mean(sims >= x.mean()):.4f}")
    P("")
    P("━━ 總結 ━━")
    for rn, mp, fam in summary:
        P(f"  {rn}：最小 p {mp:.3f}、家族 p {fam:.3f}")
    txt = "\n".join(L)
    print(txt)
    open(os.path.join(HERE, "結果_研究2034_權值股重訊突破.txt"), "w", encoding="utf-8").write(txt + "\n")


if __name__ == "__main__":
    main()
