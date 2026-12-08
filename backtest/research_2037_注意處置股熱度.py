"""研究 2037（session D，新資料）：注意股／處置股家數當散戶投機熱度
資料：backtest/attention_daily.csv（build_attention_stocks.py，證交所「公布注意股」querytype=1、「處置股」公告，2005～）
週指標：每週五往前 5 個交易日的注意公告檔次（notice）、處置公告檔次（punish）；52 週偏離／z
  ※ 注意／處置的條款多次修改（例如加入借券、當沖款），用 52 週偏離與 z 降低制度跳動的影響
A 事件研究：偏離五等分 → 之後 4／13 週加權報酬（2006～）
B v3 濾網（與現行融資過熱聯集）：偏離 >th 或 z>2 → 出場且不進場，th 50／100／150%；環狀平移 200 次家族檢定
C 反向：注意股極冷（偏離 < -th）是否代表市場冷清、適合進場（只看 A 的最冷組）
  四段：2006～ | 2006～2015 | 2016～ | 真實 2015-09～
"""
import csv
import math
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

N, DAYS = V.N, V.DAYS
raw = {r["date"]: (int(r.get("notice") or 0), int(r.get("punish") or 0))
       for r in csv.DictReader(open(os.path.join(HERE, "attention_daily.csv"), encoding="utf-8"))}
START = "2005-01-03"
# 週五（或該週最後交易日）序列
WD, NOT, PUN = [], [], []
for i, d in enumerate(DAYS):
    if d < START:
        continue
    last_of_week = V.WE[i]
    if not last_of_week:
        continue
    win = DAYS[max(0, i - 4):i + 1]
    WD.append(d)
    NOT.append(sum(raw.get(x, (0, 0))[0] for x in win))
    PUN.append(sum(raw.get(x, (0, 0))[1] for x in win))


def dz(x, n=52):
    dev, z = [None] * len(x), [None] * len(x)
    for i in range(n - 1, len(x)):
        w = x[i - n + 1:i + 1]
        a = sum(w) / n
        sd = math.sqrt(sum((v - a) ** 2 for v in w) / n)
        if a <= 0:
            continue
        dev[i], z[i] = x[i] / a - 1, ((x[i] - a) / sd if sd else 0.0)
    return dev, z


def to_daily(wflag):
    out, j = [False] * N, -1
    for i, d in enumerate(DAYS):
        while j + 1 < len(WD) and WD[j + 1] <= d:
            j += 1
        out[i] = wflag[j] if j >= 0 else False
    return out


HOT0 = V.hot_at
PER = [("2006-01-01", "2026-12-31"), ("2006-01-01", "2015-12-31"), ("2016-01-01", "2026-12-31")]


def periods(flag=None):
    if flag is not None:
        V.hot_at = lambda i, *a, **k: HOT0(i, *a, **k) or flag[i]
    try:
        rs = [V.run(a, b) for a, b in PER]
        rs.append(V.run(*V.REAL, real=True))
        return rs
    finally:
        V.hot_at = HOT0


def fmt(rs):
    return " | ".join(f"{c:.1%}/{m:.1%}" for c, m in rs)


THS = (0.5, 1.0, 1.5)


def flag_of(dev, z, th):
    return to_daily([dev[k] is not None and (dev[k] > th or z[k] > 2.0) for k in range(len(dev))])


def main():
    L = ["研究 2037：注意股／處置股家數（證交所公告）",
         f"週資料 {WD[0]}～{WD[-1]}，{len(WD)} 週；注意 週均 {st.mean(NOT):.1f} 檔次（最高 {max(NOT)} @ {WD[NOT.index(max(NOT))]}）、"
         f"處置 週均 {st.mean(PUN):.2f}（最高 {max(PUN)} @ {WD[PUN.index(max(PUN))]}）"]
    for y in range(2005, 2027):
        ks = [k for k, d in enumerate(WD) if d.startswith(str(y))]
        if ks:
            L.append(f"  {y}：注意 {st.mean(NOT[k] for k in ks):6.1f}／週  處置 {st.mean(PUN[k] for k in ks):5.2f}／週")
    series = {"注意股": dz(NOT), "處置股": dz(PUN), "注意＋處置×5": dz([a + 5 * b for a, b in zip(NOT, PUN)])}
    idx = {d: i for i, d in enumerate(DAYS)}
    L.append("\nA 偏離五等分 → 之後加權報酬（2006～；週五收盤起算，重疊樣本只當線索）")
    allpts = []
    for k, d in enumerate(WD):
        i = idx[d]
        if d >= "2006" and i + 65 < N:
            allpts.append((V.PX[i + 20] / V.PX[i] - 1, V.PX[i + 65] / V.PX[i] - 1))
    L.append(f"  全部週 4 週 {st.mean(p[0] for p in allpts):+.2%}、13 週 {st.mean(p[1] for p in allpts):+.2%}")
    for name, (dev, _) in series.items():
        pts = []
        for k, d in enumerate(WD):
            if dev[k] is None or d < "2006":
                continue
            i = idx[d]
            if i + 65 >= N:
                continue
            pts.append((dev[k], V.PX[i + 20] / V.PX[i] - 1, V.PX[i + 65] / V.PX[i] - 1, d))
        pts.sort()
        q = len(pts) // 5
        cells = []
        for g in range(5):
            seg = pts[g * q:(g + 1) * q] if g < 4 else pts[4 * q:]
            h1 = [p for p in seg if p[3] < "2016"]
            h2 = [p for p in seg if p[3] >= "2016"]
            cells.append(f"Q{g + 1}（偏離 {seg[0][0]:+.0%}～{seg[-1][0]:+.0%}）4 週 {st.mean(p[1] for p in seg):+.2%}、"
                         f"13 週 {st.mean(p[2] for p in seg):+.2%}（前段 {st.mean(p[2] for p in h1) if h1 else float('nan'):+.2%}"
                         f"／後段 {st.mean(p[2] for p in h2) if h2 else float('nan'):+.2%}）")
        L.append(f"  {name}（{len(pts)} 週）：\n    " + "\n    ".join(cells))
    print("\n".join(L), flush=True)
    base = periods()
    L.append("\nB v3 濾網（現行融資過熱 或 注意股過熱 → 出場且不進場）｜2006～ | 2006～2015 | 2016～ | 真實 2015-09～")
    L.append(f"  v3（現行）                 {fmt(base)}")
    rnd = random.Random(2037)
    shifts = [rnd.randint(52, len(WD) - 52) for _ in range(200)]
    for name, (dev, z) in series.items():
        best = -1
        for th in THS:
            fl = flag_of(dev, z, th)
            rs = periods(fl)
            best = max(best, rs[0][0])
            nwk = sum(1 for k in range(len(dev)) if dev[k] is not None and (dev[k] > th or z[k] > 2.0))
            w = all(rs[j][0] > base[j][0] for j in range(4))
            L.append(f"  {name} th {th:4.0%}（{nwk:3d} 週過高） {fmt(rs)}{' ✅四段都勝' if w else ''}")
        sims = []
        for s in shifts:
            d2, z2 = dev[-s:] + dev[:-s], z[-s:] + z[:-s]
            sims.append(max(periods(flag_of(d2, z2, th))[0][0] for th in THS))
        sims.sort()
        p = (sum(x >= best for x in sims) + 1) / 201
        L.append(f"    家族（3 組最佳 2006～ {best:.1%}）平移最佳中位 {sims[100]:.1%}｜p {p:.3f}")
        print("\n".join(L[-5:]), flush=True)
    out = "\n".join(L)
    with open(os.path.join(HERE, "結果_研究2037_注意處置股熱度.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
