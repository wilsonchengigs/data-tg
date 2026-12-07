"""研究 2035：台積電消息日趨勢效果的安慰劑檢定＋月營收好壞 × 突破方向（session D，接研究 2033／2034）

1. 日期平移安慰劑：把「台積電月營收公布後第一天」與「財報法說後第一天」整批往前／往後挪 k＝−5～+5 個交易日，
   同樣跑規則 A（經典順向 N15 多空、停損區間另一側、13:25 出）；若效果只出現在 k＝0，才是消息造成，不是月中日曆效應
2. 營收好壞（新資料 tsmc_revenue.csv，公開資訊觀測站月營收）：年增率、月增率、年增率加速（本月 − 上月年增率）
   → 突破方向與營收好壞同向／反向；開盤跳空是否已反映
3. 只用規則 A，不另挑參數；分 2010–17／2018–26
用法：python -X utf8 backtest/research_2035_台積電消息安慰劑與營收.py
"""
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import research_2031_順向開盤區間突破參數 as R  # noqa: E402
import research_2032_消息面開盤區間突破 as Q  # noqa: E402
from research_2034_權值股重訊突破 import classify  # noqa: E402


def main():
    rng = np.random.default_rng(2035)
    days = R.load_taiex()
    dates = np.array([d for d, _ in days])
    yrs = np.array([int(d[:4]) for d in dates])
    IS, OOS = yrs <= 2017, yrs >= 2018
    base = R.CFGS.index((2, 0, 0, 0, 2)) * 3
    v, side = Q.rule_series(days, base)
    ok = ~np.isnan(v)
    opens = np.array([a[np.searchsorted(a[:, 0], R.OPEN), 4] for _, a in days])
    closes = np.array([a[np.searchsorted(a[:, 0], 13 * 60 + 30, side="right") - 1, 4] for _, a in days])
    gap = np.full(len(days), np.nan)
    gap[1:] = opens[1:] / closes[:-1] - 1

    def eff_day(d, tm):
        j = np.searchsorted(dates, d, side="right" if (tm >= "13:30" or tm < "09:00") else "left")
        return j if j < len(dates) else None

    # 月營收公布：每個月第一則台積電「月營收」重訊 → 對應上個月營收
    rev_idx = {}
    for r in csv.DictReader(open(os.path.join(HERE, "mops_material.csv"), encoding="utf-8")):
        if r["co"] != "2330" or classify(r["subject"]) != "月營收":
            continue
        y, m = int(r["date"][:4]), int(r["date"][5:7])
        ym = f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
        j = eff_day(r["date"], r["time"][:5])
        if j is not None and ym not in rev_idx:
            rev_idx[ym] = j
    fs = []
    for r in csv.DictReader(open(os.path.join(HERE, "tw_events.csv"), encoding="utf-8")):
        if r["event"] == "法說_2330":
            j = eff_day(r["date"], r["time"])
            if j is not None:
                fs.append(j)
    rev_days = np.array(sorted(set(rev_idx.values())))
    fa_days = np.array(sorted(set(fs)))
    comb = np.array(sorted(set(rev_days) | set(fa_days)))

    L = []
    P = L.append
    P("研究 2035：台積電消息日趨勢效果——日期平移安慰劑＋月營收好壞")
    P(f"規則 A（N15 多空、停損另一側、13:25 出、期貨 5 點）全部 {ok.sum()} 筆、每筆 {v[ok].mean():+.3%}")
    P(f"台積電月營收公布後第一天 {len(rev_days)} 天、財報法說後 {len(fa_days)} 天、合併 {len(comb)} 天")
    P("")
    P("━━ 1. 日期平移安慰劑（整批挪 k 個交易日，規則 A 每筆） ━━")
    for lab, ds in (("月營收", rev_days), ("財報法說", fa_days), ("合併", comb)):
        line = []
        for k in range(-5, 6):
            jj = ds + k
            jj = jj[(jj >= 0) & (jj < len(dates))]
            x = v[jj][~np.isnan(v[jj])]
            line.append(f"{k:+d}:{x.mean():+.3%}")
        P(f"  {lab:6s} " + "  ".join(line))
    # k≠0 的 10 個平移當對照分布
    x0 = v[comb][~np.isnan(v[comb])].mean()
    others = []
    for k in list(range(-5, 0)) + list(range(1, 6)):
        jj = comb + k
        jj = jj[(jj >= 0) & (jj < len(dates))]
        others.append(v[jj][~np.isnan(v[jj])].mean())
    P(f"  合併 k=0 {x0:+.3%}；k≠0 十個平移平均 {np.mean(others):+.3%}、最大 {np.max(others):+.3%}")
    # 月中日曆效應：每月 8～14 日的非事件日
    dd = np.array([int(d[8:10]) for d in dates])
    cal = (dd >= 8) & (dd <= 14) & ~np.isin(np.arange(len(dates)), comb)
    P(f"  對照：每月 8～14 日、非台積電消息日 {np.sum(ok & cal)} 筆，每筆 {v[ok & cal].mean():+.3%}")
    P("")

    P("━━ 2. 月營收好壞 × 突破方向（只看月營收公布後第一天） ━━")
    rev = {}
    for r in csv.DictReader(open(os.path.join(HERE, "tsmc_revenue.csv"), encoding="utf-8")):
        rev[r["ym"]] = (float(r["rev"]), float(r["yoy_pct"]))
    yms = sorted(rev)
    meas = {"年增率>0": {}, "月增率>0": {}, "年增率加速（較上月）": {}, "年增率高於過去 12 月中位": {}}
    for i, ym in enumerate(yms):
        if ym not in rev_idx:
            continue
        j = rev_idx[ym]
        r0, y0 = rev[ym]
        meas["年增率>0"][j] = 1 if y0 > 0 else -1
        if i >= 1:
            meas["月增率>0"][j] = 1 if r0 > rev[yms[i - 1]][0] else -1
            meas["年增率加速（較上月）"][j] = 1 if y0 > rev[yms[i - 1]][1] else -1
        if i >= 12:
            meas["年增率高於過去 12 月中位"][j] = 1 if y0 > np.median([rev[yms[k]][1] for k in range(i - 12, i)]) else -1
    for nm, mp in meas.items():
        js = np.array(sorted(mp))
        sg = np.array([mp[j] for j in js])
        okj = ok[js]
        js, sg = js[okj], sg[okj]
        same = side[js] == sg
        gsame = np.sign(gap[js]) == sg
        a, b = v[js][same], v[js][~same]
        P(f"  {nm:22s} 好 {np.sum(sg > 0)}／壞 {np.sum(sg < 0)}｜突破與營收同向 {len(a)} 筆 {a.mean():+.3%}（勝率 {np.mean(a > 0):.0%}）｜反向 {len(b)} 筆 {b.mean():+.3%}（{np.mean(b > 0):.0%}）｜跳空與營收同向比例 {np.mean(gsame):.0%}")
        for lab, msk in (("10–17", IS[js]), ("18–26", OOS[js])):
            P(f"      {lab}：同向 {v[js][same & msk].mean():+.3%}（{np.sum(same & msk)}）反向 {v[js][~same & msk].mean():+.3%}（{np.sum(~same & msk)}）")
    # 置換：同向減反向的差，隨機打亂營收好壞標籤
    js = np.array(sorted(meas["年增率加速（較上月）"]))
    js = js[ok[js]]
    sg = np.array([meas["年增率加速（較上月）"][j] for j in js])
    d0 = v[js][side[js] == sg].mean() - v[js][side[js] != sg].mean()
    sims = []
    for _ in range(5000):
        s2 = rng.permutation(sg)
        sims.append(v[js][side[js] == s2].mean() - v[js][side[js] != s2].mean())
    P(f"  年增率加速：同向−反向 {d0:+.3%}，打亂好壞標籤 5,000 次雙尾 p {np.mean(np.abs(sims) >= abs(d0)):.3f}（4 個量測取最好時要再乘約 4）")
    P("")
    P("━━ 3. 月營收公布後第一天：方向一律做多／做空（不看突破），看是否只是方向偏誤 ━━")
    for lab, js in (("月營收", rev_days), ("財報法說", fa_days)):
        r = np.array([(closes[j] - opens[j] - R.FUT_PTS) / opens[j] for j in js])
        P(f"  {lab}：09:05 做多到 13:30 {r.mean():+.3%}；做空 {(-r - 2 * R.FUT_PTS / opens[js]).mean():+.3%}；|09:05→收盤| 平均 {np.mean(np.abs(closes[js] / opens[js] - 1)):.2%}（所有日子 {np.mean(np.abs(closes / opens - 1)):.2%}）")
    txt = "\n".join(L)
    print(txt)
    open(os.path.join(HERE, "結果_研究2035_台積電消息安慰劑與營收.txt"), "w", encoding="utf-8").write(txt + "\n")


if __name__ == "__main__":
    main()
