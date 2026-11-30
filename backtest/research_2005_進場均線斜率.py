"""研究 2005（session D，新策略）：v3 價格進場加「均線斜率向上」確認
理由：研究 829／830 虧損年多是主策略進場後被洗；均線還在下彎時的突破較可能是反彈。
規則：週五原本會因 PX > MA60×1.01 進場時，另外要求 MA_s 今天 ≥ k 個交易日前（斜率 ≥ 0）；過熱回補不受影響；出場不變
網格：MA_s ∈ {60, 80, 120} × k ∈ {5, 10, 20}（9 組，家族）
對照（安慰劑）：被濾掉的進場數相同，改成「隨機略過同樣比例的價格進場」300 次 → 看斜率濾網是否勝過隨機略過
欄位：全期 2002– | 前段 –2012 | 後段 2013– | 00631L 真實 2015-09–
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

bt = V.bt
M60, M80 = bt.get_sma(60), bt.get_sma(80)


def run(start, end, real=False, ma_s=None, k=10, skip=None):
    """skip：set(i) 隨機略過的價格進場日（安慰劑）；回傳 (年化, 回檔, 被濾掉的價格進場次數, 價格進場次數)"""
    r2 = V.R2R if real else bt.R2
    MS = bt.get_sma(ma_s) if ma_s else None
    i0 = next(i for i, x in enumerate(V.DAYS) if x >= start)
    i1 = max(i for i, x in enumerate(V.DAYS) if x <= end)
    eq = peak = 1.0
    mdd, state, heat_out, cur, pend = 0.0, 0, False, 0.0, None
    blocked = entries = 0
    for i in range(i0, i1 + 1):
        if i > i0:
            eq *= 1 + (r2[i] if cur == 2 else bt.RC)
        if pend is not None:
            eq *= 1 - bt.COST * abs(pend - cur)
            cur, pend = pend, None
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
        if i < 260:
            continue
        hot = V.hot_at(i)
        if not V.WE[i]:
            if state == 1 and hot:
                state, heat_out = 0, True
                if cur != 0:
                    pend = 0.0
            continue
        p = V.PX[i]
        above = p >= M80[i] * 0.975
        if state == 0:
            if heat_out and not above:
                heat_out = False
            cooled = V.DEV[i] is None or (V.DEV[i] < 0.125 and V.Z[i] <= 2.0)
            price_in = p > M60[i] * 1.01 and not hot
            reent = heat_out and cooled and above
            if price_in and not reent:
                entries += 1
                ok = True
                if MS is not None and MS[i - k] is not None and MS[i] < MS[i - k]:
                    ok = False
                if skip is not None and i in skip:
                    ok = False
                if not ok:
                    blocked += 1
                    price_in = False
            if price_in or reent:
                state, heat_out = 1, False
        elif hot:
            state, heat_out = 0, True
        elif not above:
            state, heat_out = 0, False
        t = 2.0 if state else 0.0
        if t != cur:
            pend = t
    yrs = (i1 - i0) / bt.TD
    return eq ** (1 / yrs) - 1, mdd, blocked, entries


PER = [("2002-01-01", "2026-12-31"), ("2002-01-01", "2012-12-31"), ("2013-01-01", "2026-12-31")]
REAL = ("2015-09-01", "2026-12-31")


def row(**kw):
    rs = [run(a, b, **kw) for a, b in PER] + [run(*REAL, real=True, **kw)]
    return rs


def fmt(rs):
    return " | ".join(f"{c:.1%}/{m:.1%}" for c, m, _, _ in rs)


def main():
    base = row()
    ref = V.run(*PER[0])
    assert abs(ref[0] - base[0][0]) < 1e-9, (ref, base[0])
    L = ["研究 2005：v3 進場加均線斜率確認（全期 | 前段 | 後段 | 真實；年化/回檔）", f"v3（現行）       {fmt(base)}"]
    fam = []
    for ma in (60, 80, 120):
        for k in (5, 10, 20):
            rs = row(ma_s=ma, k=k)
            fam.append(((ma, k), rs))
            L.append(f"MA{ma:<3d} 斜率 {k:2d} 日  {fmt(rs)}｜擋掉 {rs[0][2]}/{rs[0][3]} 次價格進場")
    # 安慰劑：每組依擋掉比例隨機略過價格進場（全期），比全期年化
    L.append("\n安慰劑（隨機略過同樣比例的價格進場 300 次；p＝隨機版全期年化 ≥ 斜率版的比例）：")
    wins = 0
    pmin = 1.0
    for (ma, k), rs in fam:
        frac = rs[0][2] / max(1, rs[0][3])
        better = []
        for rep in range(300):
            rnd = random.Random(rep * 97 + ma * 7 + k)
            skip = {i for i in range(V.N) if V.WE[i] and rnd.random() < frac}
            better.append(run(*PER[0], skip=skip)[0] >= rs[0][0])
        p = sum(better) / len(better)
        pmin = min(pmin, p)
        wins += all(rs[j][0] > base[j][0] for j in range(4))
        L.append(f"  MA{ma} {k} 日：擋 {frac:.0%}、p {p:.2f}")
    L.append(f"\n9 組中四段年化都勝 v3：{wins} 組；最小 p {pmin:.2f}（9 組家族，最小 p 需 < 0.0057 才過 Bonferroni）")
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2005_進場均線斜率.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
