"""研究 2006（session D，新策略）：v3 時間停損
規則：價格進場（或過熱回補）後第 N 個週五收盤，若加權收盤 < 進場訊號日收盤 ×(1+g) → 出場（隔天收盤賣）；
出場後要「重新觸發」才進：加權收盤先跌回 MA60×1.01 以下過一次，之後再週五站上才算（避免隔週馬上買回）
網格：N ∈ {4, 8, 13} 週 × g ∈ {-3%, 0%, +3%}（9 組家族）
欄位：全期 2002– | 前段 –2012 | 後段 2013– | 00631L 真實 2015-09–；另列被時間停損出場的次數與「出場後到原規則出場」期間加權報酬（避開了什麼）
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

bt = V.bt
M60, M80 = bt.get_sma(60), bt.get_sma(80)


def run(start, end, real=False, N=None, g=0.0):
    r2 = V.R2R if real else bt.R2
    i0 = next(i for i, x in enumerate(V.DAYS) if x >= start)
    i1 = max(i for i, x in enumerate(V.DAYS) if x <= end)
    eq = peak = 1.0
    mdd, state, heat_out, cur, pend = 0.0, 0, False, 0.0, None
    entry_px = entry_wk = None
    wk = 0
    need_reset = False
    stops = 0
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
        p = V.PX[i]
        if need_reset and p <= M60[i] * 1.01:
            need_reset = False
        hot = V.hot_at(i)
        if not V.WE[i]:
            if state == 1 and hot:
                state, heat_out = 0, True
                if cur != 0:
                    pend = 0.0
            continue
        wk += 1
        above = p >= M80[i] * 0.975
        if state == 0:
            if heat_out and not above:
                heat_out = False
            cooled = V.DEV[i] is None or (V.DEV[i] < 0.125 and V.Z[i] <= 2.0)
            price_in = p > M60[i] * 1.01 and not hot and not need_reset
            if price_in or (heat_out and cooled and above):
                state, heat_out = 1, False
                entry_px, entry_wk = p, wk
        elif hot:
            state, heat_out = 0, True
        elif not above:
            state, heat_out = 0, False
        elif N and wk - entry_wk == N and p < entry_px * (1 + g):
            state, heat_out, need_reset = 0, False, True
            stops += 1
        t = 2.0 if state else 0.0
        if t != cur:
            pend = t
    yrs = (i1 - i0) / bt.TD
    return eq ** (1 / yrs) - 1, mdd, stops


PER = [("2002-01-01", "2026-12-31"), ("2002-01-01", "2012-12-31"), ("2013-01-01", "2026-12-31")]
REAL = ("2015-09-01", "2026-12-31")


def row(**kw):
    return [run(a, b, **kw) for a, b in PER] + [run(*REAL, real=True, **kw)]


def fmt(rs):
    return " | ".join(f"{c:.1%}/{m:.1%}" for c, m, _ in rs)


def main():
    base = row()
    ref = V.run(*PER[0])
    assert abs(ref[0] - base[0][0]) < 1e-9, (ref, base[0])
    L = ["研究 2006：v3 時間停損（全期 | 前段 | 後段 | 真實；年化/回檔）", f"v3（現行）          {fmt(base)}"]
    wins = 0
    for N in (4, 8, 13):
        for g in (-0.03, 0.0, 0.03):
            rs = row(N=N, g=g)
            w = all(rs[j][0] > base[j][0] for j in range(4))
            wins += w
            L.append(f"N {N:2d} 週 g {g:+.0%}      {fmt(rs)}｜停損 {rs[0][2]} 次{' ✅四段都勝' if w else ''}")
    L.append(f"\n9 組中四段年化都勝 v3：{wins} 組")
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2006_時間停損.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
