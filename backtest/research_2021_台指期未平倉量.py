"""研究 2021（session D，新指標）：台指期全市場未平倉量（OI）
資料：backtest/tx_daily.csv（期交所台指期日行情，各月份 oi 加總，1998-07～）
OI 長期成長（百口 → 十萬口），看相對值：
  dev＝OI ÷ 250 日平均 − 1；z＝(OI − 平均) ÷ 250 日標準差；ch20＝OI 20 日變化率
A 事件研究（週五收盤起算，1999～）：
  A1 OI 偏離五等分 → 之後 20／60 日加權報酬
  A2 價格 20 日方向 × OI 20 日方向 四象限（價漲量增／價漲量減／價跌量增／價跌量減）
B v3 濾網（與現行融資過熱聯集：OI 條件成立 → 出場且不進場，每天檢查）：
  B1 OI 擁擠：dev > th（20／35／50%）
  B2 價漲量減（軋空）：加權 20 日漲 >0 且 OI 20 日變化 < −th（10／20／30%）
  家族：每類 3 組取最佳，OI 序列循環平移 100 次（平移 OI 衍生的 dev／ch 序列，價格／融資維持真實）
四段：全期 2002～ | 前段 2002～2012 | 後段 2013～ | 真實 2015-09～
"""
import collections
import csv
import math
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

N, DAYS, PX = V.N, V.DAYS, V.PX
tot = collections.defaultdict(int)
for r in csv.DictReader(open(os.path.join(HERE, "tx_daily.csv"), encoding="utf-8")):
    try:
        tot[r["date"]] += int(r["oi"])
    except ValueError:
        pass
# 對齊交易日；缺值沿用前一天
OI, last = [None] * N, None
for i, d in enumerate(DAYS):
    if tot.get(d):
        last = tot[d]
    OI[i] = last
FIRST = next(i for i in range(N) if OI[i])


def build(oi):
    dev, z, ch = [None] * N, [None] * N, [None] * N
    for i in range(N):
        if i >= 20 and oi[i] and oi[i - 20]:
            ch[i] = oi[i] / oi[i - 20] - 1
        if i - 249 < FIRST or not oi[i]:
            continue
        w = oi[i - 249:i + 1]
        a = sum(w) / 250
        sd = math.sqrt(sum((v - a) ** 2 for v in w) / 250)
        dev[i], z[i] = oi[i] / a - 1, ((oi[i] - a) / sd if sd else 0.0)
    return dev, z, ch


DEV, Z, CH = build(OI)
PER = [("2002-01-01", "2026-12-31"), ("2002-01-01", "2012-12-31"), ("2013-01-01", "2026-12-31")]
HOT0 = V.hot_at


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
    return " | ".join(f"{r[0]:.1%}/{r[1]:.1%}" for r in rs)


def f_crowd(dev, z, ch, th):
    return [dev[i] is not None and dev[i] > th for i in range(N)]


def f_squeeze(dev, z, ch, th):
    return [ch[i] is not None and i >= 20 and PX[i] > PX[i - 20] and ch[i] < -th for i in range(N)]


def shift(x, s):  # 平移衍生序列（避免原始 OI 長期成長在接縫處造成假偏離）
    f = next(i for i in range(N) if x[i] is not None)
    seg = x[f:]
    s %= len(seg)
    return x[:f] + seg[-s:] + seg[:-s]


def main():
    L = ["研究 2021：台指期全市場未平倉量（tx_daily.csv 各月份 oi 加總）",
         f"資料 {DAYS[FIRST]}～{DAYS[-1]}；OI {OI[FIRST]:,} → {OI[-1]:,} 口（最高 {max(o for o in OI if o):,}）"]
    fridays = [i for i in range(N) if V.WE[i] and DAYS[i] >= "1999-07" and i + 60 < N and DEV[i] is not None]
    # A1
    pts = sorted((DEV[i], PX[i + 20] / PX[i] - 1, PX[i + 60] / PX[i] - 1) for i in fridays)
    q = len(pts) // 5
    L.append(f"\nA1 OI 偏離 250 日均 五等分 → 之後加權報酬（{len(pts)} 個週五，1999-07～）")
    allm = (st.mean(p[1] for p in pts), st.mean(p[2] for p in pts))
    L.append(f"  全部：20 日 {allm[0]:+.2%}、60 日 {allm[1]:+.2%}")
    for g in range(5):
        seg = pts[g * q:(g + 1) * q] if g < 4 else pts[4 * q:]
        L.append(f"  Q{g + 1}（{seg[0][0]:+.0%}～{seg[-1][0]:+.0%}）20 日 {st.mean(p[1] for p in seg):+.2%}、60 日 {st.mean(p[2] for p in seg):+.2%}")
    # A2
    L.append("\nA2 價格 20 日 × OI 20 日 方向 → 之後加權報酬（同上週五）；另分前段（～2012）／後段")
    quad = collections.defaultdict(list)
    for i in fridays:
        if CH[i] is None:
            continue
        k = ("價漲" if PX[i] > PX[i - 20] else "價跌") + ("量增" if CH[i] > 0 else "量減")
        quad[k].append((DAYS[i], PX[i + 20] / PX[i] - 1, PX[i + 60] / PX[i] - 1, V.WE[i]))
    for k in ("價漲量增", "價漲量減", "價跌量增", "價跌量減"):
        v = quad[k]
        a = [x for x in v if x[0] < "2013"]
        b = [x for x in v if x[0] >= "2013"]
        L.append(f"  {k}（{len(v)} 週）20 日 {st.mean(x[1] for x in v):+.2%}、60 日 {st.mean(x[2] for x in v):+.2%}"
                 f"｜前段 60 日 {st.mean(x[2] for x in a):+.2%}（{len(a)}）｜後段 60 日 {st.mean(x[2] for x in b):+.2%}（{len(b)}）")
    # 目前
    i = N - 1
    L.append(f"\n目前（{DAYS[i]}）：OI {OI[i]:,}、偏離 {DEV[i]:+.1%}、z {Z[i]:+.2f}、20 日變化 {CH[i]:+.1%}、加權 20 日 {PX[i] / PX[i - 20] - 1:+.1%}")
    # B
    base = periods()
    L.append("\nB v3 濾網（現行融資過熱 或 OI 條件 → 出場且不進場）｜全期 | 前段 | 後段 | 真實 2015-09～")
    L.append(f"  v3（現行）                         {fmt(base)}")
    print("\n".join(L), flush=True)
    rnd = random.Random(2021)
    shifts = [rnd.randint(250, N - FIRST - 250) for _ in range(100)]
    for name, fn, ths in (("B1 OI 擁擠 dev>", f_crowd, (0.20, 0.35, 0.50)), ("B2 價漲量減 ch20<-", f_squeeze, (0.10, 0.20, 0.30))):
        best = -1
        for th in ths:
            fl = fn(DEV, Z, CH, th)
            rs = periods(fl)
            best = max(best, rs[0][0])
            w = all(rs[j][0] > base[j][0] for j in range(4))
            nd = sum(fl[FIRST:])
            L.append(f"  {name}{th:4.0%}（{nd:4d} 天成立） {fmt(rs)}{' ✅四段都勝' if w else ''}")
            print(L[-1], flush=True)
        sims = []
        for s in shifts:
            d2, z2, c2 = shift(DEV, s), shift(Z, s), shift(CH, s)
            sims.append(max(periods(fn(d2, z2, c2, th))[0][0] for th in ths))
        sims.sort()
        p = (sum(x >= best for x in sims) + 1) / (len(sims) + 1)
        L.append(f"    家族（3 組最佳全期 {best:.1%}）平移最佳中位 {sims[len(sims) // 2]:.1%}｜p {p:.3f}")
        print(L[-1], flush=True)
    out = "\n".join(L)
    with open(os.path.join(HERE, "結果_研究2021_台指期未平倉量.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
