"""研究 2010（session D，新策略）：融資過熱改用／加上「融資張數」偏離
現行：融資金額÷加權 偏離 250 日均 > 17.5% 或 z > 2。金額÷指數 ≈ 張數 × 融資股平均價 ÷ 指數，混了「融資標的相對大盤漲跌」。
張數直接量「有多少人借錢買」，與價格無關。資料：backtest/short_margin_daily.csv（上市融資張數，2001～2026-11-25）
A 取代：過熱與回補全部改用張數的偏離／z（門檻 th 10／15／17.5／20／25%，z 2；回補 th−5%）
B 聯集：現行 或 張數過熱（th 同上，z 2）
安慰劑（只對 B）：張數序列循環平移（≥250 日）200 次，現行金額濾網維持真實
欄位：全期 2002– | 前段 –2012 | 後段 2013– | 真實 2015-09–
"""
import csv
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

N = V.N
sh = {}
with open(os.path.join(HERE, "short_margin_daily.csv"), encoding="utf-8") as f:
    for r in csv.DictReader(f):
        sh[r["date"]] = float(r["margin_shares"])
SH, last = [], None
for d in V.DAYS:
    last = sh.get(d, last)
    SH.append(last)
LAST_SH = max(sh)


def dev_z(x, n=250):
    dev, z = [None] * N, [None] * N
    for i in range(n - 1, N):
        w = x[i - n + 1:i + 1]
        if any(v is None for v in w):
            continue
        a = sum(w) / n
        sd = math.sqrt(sum((v - a) ** 2 for v in w) / n)
        dev[i] = x[i] / a - 1
        z[i] = (x[i] - a) / sd if sd else 0.0
    return dev, z


SDEV, SZ = dev_z(SH)
DEV0, Z0, HOT0 = V.DEV, V.Z, V.hot_at


def periods(**kw):
    rs = [V.run(a, b, **kw) for a, b in V.PER]
    rs.append(V.run(*V.REAL, real=True, **kw))
    return rs


def fmt(rs):
    return " | ".join(f"{c:.1%}/{m:.1%}" for c, m in rs)


def replace_run(th):
    V.DEV, V.Z = SDEV, SZ
    try:
        return periods(th=th, reentry=th - 0.05)
    finally:
        V.DEV, V.Z = DEV0, Z0


def union_run(th, sdev=SDEV, sz=SZ):
    def hot(i, t=0.175, zt=2.0):
        if HOT0(i, t, zt):
            return True
        return sdev[i] is not None and (sdev[i] > th or sz[i] > 2.0)
    V.hot_at = hot
    try:
        return periods()
    finally:
        V.hot_at = HOT0


def main():
    base = periods()
    L = ["研究 2010：融資張數過熱（全期 | 前段 | 後段 | 真實；年化/回檔）",
         f"張數資料到 {LAST_SH}；日期之後沿用最後一天",
         f"v3（現行，金額÷指數）       {fmt(base)}", "", "A 取代（張數偏離／z，回補 th−5%）"]
    for th in (0.10, 0.15, 0.175, 0.20, 0.25):
        rs = replace_run(th)
        w = all(rs[j][0] > base[j][0] for j in range(4))
        L.append(f"  th {th:5.1%}  {fmt(rs)}{' ✅四段都勝' if w else ''}")
    L.append("\nB 聯集（現行 或 張數過熱）＋ 安慰劑（張數平移 200 次，看全期年化）")
    rng = random.Random(2010)
    shifts = [rng.randint(250, N - 250) for _ in range(200)]
    for th in (0.10, 0.15, 0.175, 0.20, 0.25):
        rs = union_run(th)
        w = all(rs[j][0] > base[j][0] for j in range(4))
        sims = []
        for s in shifts:
            sd = SDEV[-s:] + SDEV[:-s]
            szz = SZ[-s:] + SZ[:-s]
            V.hot_at = lambda i, t=0.175, zt=2.0, sd=sd, szz=szz: HOT0(i, t, zt) or (sd[i] is not None and (sd[i] > th or szz[i] > 2.0))
            try:
                sims.append(V.run(*V.PER[0])[0])
            finally:
                V.hot_at = HOT0
        sims.sort()
        p = (sum(x >= rs[0][0] for x in sims) + 1) / (len(sims) + 1)
        L.append(f"  th {th:5.1%}  {fmt(rs)}{' ✅四段都勝' if w else ''}｜平移中位 {sims[100]:.1%} p {p:.3f}")
        print(L[-1], flush=True)
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2010_融資張數過熱.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
