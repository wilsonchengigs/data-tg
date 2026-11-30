"""研究 2001（session D 稽核）：主策略 7 個參數「同時」隨機擾動
過去的鄰近檢查是一次動一兩個（研究 11、24、88）。這裡 7 個一起抖，看 v3 是不是剛好落在好的孤島上：
  進場 MA 60（45～75）、進場緩衝 1%（0～2%）、出場 MA 80（60～100）、出場緩衝 2.5%（1.25～3.75%）、
  過熱偏離 17.5%（13～22%）、過熱 z 2（1.5～2.5）、回補 12.5%（9～16%，且 < 過熱偏離）
抽 400 組（固定種子），每組跑全期 2002–2026、前段 2002–2012、後段 2013–2026、00631L 真實 2015-09～
輸出分位數、v3 的排名、通過驗收（三段勝大盤、回檔 < 50%）的比例
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

bt = V.bt
SMA = {}


def sma(n):
    if n not in SMA:
        SMA[n] = bt.get_sma(n)
    return SMA[n]


def run(start, end, real=False, ma_n=60, band_n=0.01, ma_x=80, band_x=0.025, th=0.175, zth=2.0, reentry=0.125):
    r1 = V.R1R if real else bt.R1
    r2 = V.R2R if real else bt.R2
    MN, MX = sma(ma_n), sma(ma_x)
    i0 = next(i for i, x in enumerate(V.DAYS) if x >= start)
    i1 = max(i for i, x in enumerate(V.DAYS) if x <= end)
    eq = peak = 1.0
    mdd, state, heat_out, cur, pend = 0.0, 0, False, 0.0, None
    for i in range(i0, i1 + 1):
        if i > i0:
            eq *= 1 + ((r2[i]) if cur == 2 else bt.RC)
        if pend is not None:
            eq *= 1 - bt.COST * abs(pend - cur)
            cur, pend = pend, None
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
        if i < 260:
            continue
        hot = V.hot_at(i, th, zth)
        if not V.WE[i]:
            if state == 1 and hot:
                state, heat_out = 0, True
                if cur != 0:
                    pend = 0.0
            continue
        p = V.PX[i]
        above = p >= MX[i] * (1 - band_x)
        if state == 0:
            if heat_out and not above:
                heat_out = False
            cooled = V.DEV[i] is None or (V.DEV[i] < reentry and V.Z[i] <= zth)
            if (p > MN[i] * (1 + band_n) and not hot) or (heat_out and cooled and above):
                state, heat_out = 1, False
        elif hot:
            state, heat_out = 0, True
        elif not above:
            state, heat_out = 0, False
        t = 2.0 if state else 0.0
        if t != cur:
            pend = t
    yrs = (i1 - i0) / bt.TD
    return eq ** (1 / yrs) - 1, mdd


PER = [("2002-01-01", "2026-12-31"), ("2002-01-01", "2012-12-31"), ("2013-01-01", "2026-12-31")]
REAL = ("2015-09-01", "2026-12-31")


def bh(start, end):
    i0 = next(i for i, x in enumerate(V.DAYS) if x >= start)
    i1 = max(i for i, x in enumerate(V.DAYS) if x <= end)
    eq = 1.0
    for i in range(i0 + 1, i1 + 1):
        eq *= 1 + bt.R1[i]
    return eq ** (bt.TD / (i1 - i0)) - 1


def evaluate(kw):
    rs = [run(a, b, **kw) for a, b in PER]
    rr = run(*REAL, real=True, **kw)
    return rs + [rr]


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def main():
    base = evaluate({})
    # 自我檢查：與 strategy_v3.run 一致
    ref = V.run(*PER[0])
    assert abs(ref[0] - base[0][0]) < 1e-9 and abs(ref[1] - base[0][1]) < 1e-9, (ref, base[0])
    bhs = [bh(a, b) for a, b in PER]
    print("大盤含息買進持有：" + " | ".join(f"{x:.1%}" for x in bhs))
    print("v3：" + " | ".join(f"{c:.1%}/{m:.1%}" for c, m in base))
    rnd = random.Random(2001)
    rows = []
    for _ in range(400):
        th = rnd.uniform(0.13, 0.22)
        kw = dict(ma_n=rnd.randint(45, 75), band_n=rnd.uniform(0, 0.02), ma_x=rnd.randint(60, 100),
                  band_x=rnd.uniform(0.0125, 0.0375), th=th, zth=rnd.uniform(1.5, 2.5),
                  reentry=min(rnd.uniform(0.09, 0.16), th - 0.01))
        rows.append((kw, evaluate(kw)))
    names = ["全期", "前段", "後段", "真實"]
    print(f"\n400 組 7 參數同時擾動（分位數 5%／25%／50%／75%／95%）")
    for k, nm in enumerate(names):
        cs = [r[1][k][0] for r in rows]
        ms = [r[1][k][1] for r in rows]
        rank = sum(c < base[k][0] for c in cs) / len(cs)
        print(f"  {nm} 年化 " + "／".join(f"{q(cs, p):.1%}" for p in (0.05, 0.25, 0.5, 0.75, 0.95))
              + f"｜回檔 " + "／".join(f"{q(ms, p):.1%}" for p in (0.05, 0.25, 0.5, 0.75, 0.95))
              + f"｜v3 年化勝過 {rank:.0%} 的組合")
    ok = [r for r in rows if all(r[1][k][0] > bhs[k] for k in range(3)) and all(r[1][k][1] > -0.5 for k in range(4))]
    print(f"\n通過驗收（三段年化 > 大盤、四段回檔 < 50%）：{len(ok)}／{len(rows)}（{len(ok) / len(rows):.0%}）")
    worst = min(rows, key=lambda r: r[1][0][1])
    print(f"最差回檔組：{ {k: round(v, 3) for k, v in worst[0].items()} } → 全期 {worst[1][0][0]:.1%}/{worst[1][0][1]:.1%}")
    # 哪個參數最敏感：與全期年化的等級相關
    print("\n各參數與全期年化的 Spearman 相關（越大越敏感）：")
    cs = [r[1][0][0] for r in rows]

    def ranks(v):
        o = sorted(range(len(v)), key=lambda i: v[i])
        rk = [0] * len(v)
        for j, i in enumerate(o):
            rk[i] = j
        return rk
    rc = ranks(cs)
    n = len(rows)
    for key in rows[0][0]:
        rv = ranks([r[0][key] for r in rows])
        d2 = sum((a - b) ** 2 for a, b in zip(rv, rc))
        print(f"  {key:8s} {1 - 6 * d2 / (n * (n * n - 1)):+.2f}")


if __name__ == "__main__":
    main()
