"""研究 2019（session D，新資料）：槓桿／反向 ETF 成交熱度當情緒指標
資料：backtest/lev_etf_daily.csv（證交所 STOCK_DAY：00631L 正2、00632R 反1 每日成交金額，2014-10～）＋ turnover_daily.csv（大盤成交金額）
指標（每日，20 日合計）：
  L 熱度＝00631L 成交 ÷ 大盤成交；R 熱度＝00632R ÷ 大盤；LR＝ln(00631L 成交 ÷ 00632R 成交)
  熱度都看「相對前 250 日平均的偏離」（LR 看差值），去掉長期成長
A 事件研究（每週五取樣，2016～）：五等分 → 之後 20／65 個交易日加權報酬
B v3 濾網（與現行融資過熱聯集）：L 熱度偏離 >th → 出場且不進場（散戶追槓桿＝過熱），th 50／100／150%；LR 偏離 >0.5／1.0／1.5 同樣
  四段：2016～ | 2016～2020 | 2021～ | 真實 2016～；序列循環平移 200 次（家族最大值）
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
lev = {r["date"]: r for r in csv.DictReader(open(os.path.join(HERE, "lev_etf_daily.csv"), encoding="utf-8"))}
mkt = {r["date"]: float(r["amount"]) for r in csv.DictReader(open(os.path.join(HERE, "turnover_daily.csv"), encoding="utf-8"))}


def daily(key):
    out = []
    for d in DAYS:
        r = lev.get(d)
        v = r[key] if r else ""
        out.append(float(v) if v not in ("", None) else None)
    return out


LA, RA = daily("l_amt"), daily("r_amt")
MA = [mkt.get(d) for d in DAYS]


def roll_sum(x, n=20):
    out = [None] * N
    for i in range(n - 1, N):
        w = [v for v in x[i - n + 1:i + 1] if v is not None]
        if len(w) >= n * 0.8:  # 個別缺值（停牌、資料缺）容忍 20%，按比例補
            out[i] = sum(w) * n / len(w)
    return out


L20, R20, M20 = roll_sum(LA), roll_sum(RA), roll_sum(MA)
LH = [a / m if a is not None and m else None for a, m in zip(L20, M20)]
RH = [a / m if a is not None and m else None for a, m in zip(R20, M20)]
LR = [math.log(a / b) if a and b else None for a, b in zip(L20, R20)]


def dev(x, n=250, diff=False):
    out = [None] * N
    for i in range(n, N):
        w = [v for v in x[i - n:i] if v is not None]
        if x[i] is None or len(w) < n * 0.8:
            continue
        a = sum(w) / len(w)
        out[i] = (x[i] - a) if diff else (x[i] / a - 1)
    return out


DL, DR, DLR = dev(LH), dev(RH), dev(LR, diff=True)
HOT0 = V.hot_at
PER = [("2016-01-01", "2026-12-31"), ("2016-01-01", "2020-12-31"), ("2021-01-01", "2026-12-31")]


def periods(flag=None):
    if flag is not None:
        V.hot_at = lambda i, *a, **k: HOT0(i, *a, **k) or flag[i]
    try:
        rs = [V.run(a, b) for a, b in PER]
        rs.append(V.run("2016-01-01", "2026-12-31", real=True))
        return rs
    finally:
        V.hot_at = HOT0


def fmt(rs):
    return " | ".join(f"{c:.1%}/{m:.1%}" for c, m in rs)


def weekly_flag(x, th):
    """週五判斷、下週生效（與週資料研究一致）"""
    out, cur = [False] * N, False
    for i in range(N):
        out[i] = cur
        if V.WE[i]:
            cur = x[i] is not None and x[i] > th
    return out


def main():
    first = min(d for d in lev)
    L = ["研究 2019：槓桿／反向 ETF 成交熱度（00631L、00632R）", f"資料 {first}～{max(lev)}"]
    i_last = max(i for i in range(N) if LH[i] is not None)
    L.append(f"最新（{DAYS[i_last]}）：正2 占大盤成交 {LH[i_last]:.2%}（偏離 {DL[i_last]:+.0%}）、反1 {RH[i_last]:.2%}（偏離 {DR[i_last]:+.0%}）、正反比 {math.exp(LR[i_last]):.1f} 倍（ln 偏離 {DLR[i_last]:+.2f}）")
    L.append("\nA 五等分 → 之後 20／65 個交易日加權報酬（每週五，2016～）")
    for name, x in (("正2 熱度偏離", DL), ("反1 熱度偏離", DR), ("正反比偏離", DLR)):
        pts = [(x[i], V.PX[i + 20] / V.PX[i] - 1, V.PX[i + 65] / V.PX[i] - 1)
               for i in range(N - 65) if V.WE[i] and DAYS[i] >= "2016" and x[i] is not None]
        pts.sort()
        q = len(pts) // 5
        cells = []
        for g in range(5):
            seg = pts[g * q:(g + 1) * q] if g < 4 else pts[4 * q:]
            cells.append(f"Q{g + 1}（{seg[0][0]:+.2f}～{seg[-1][0]:+.2f}）20 日 {st.mean(p[1] for p in seg):+.2%}、65 日 {st.mean(p[2] for p in seg):+.2%}")
        L.append(f"  {name}（{len(pts)} 週）：\n    " + "\n    ".join(cells))
    base = periods()
    L.append("\nB v3 濾網（現行融資過熱 或 指標過高 → 出場且不進場）｜2016～ | 2016～2020 | 2021～ | 真實 2016～")
    L.append(f"  v3（現行）              {fmt(base)}")
    rnd = random.Random(2019)
    shifts = [rnd.randint(250, N - 250) for _ in range(200)]
    for name, x, ths in (("正2 熱度", DL, (0.5, 1.0, 1.5)), ("正反比", DLR, (0.5, 1.0, 1.5))):
        best = -1
        for th in ths:
            fl = weekly_flag(x, th)
            rs = periods(fl)
            best = max(best, rs[0][0])
            nwk = sum(1 for i in range(N) if V.WE[i] and DAYS[i] >= "2016" and x[i] is not None and x[i] > th)
            w = all(rs[j][0] > base[j][0] for j in range(4))
            L.append(f"  {name} >{th}（{nwk:3d} 週）{fmt(rs)}{' ✅四段都勝' if w else ''}")
        sims = []
        for s in shifts:
            x2 = x[-s:] + x[:-s]
            sims.append(max(periods(weekly_flag(x2, th))[0][0] for th in ths))
        sims.sort()
        p = (sum(v >= best for v in sims) + 1) / 201
        L.append(f"    家族（最佳 2016～ {best:.1%}）平移最佳中位 {sims[100]:.1%}｜p {p:.3f}")
        print("\n".join(L[-5:]), flush=True)
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2019_槓桿ETF熱度.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
