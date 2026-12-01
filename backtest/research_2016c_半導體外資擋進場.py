"""研究 2016c：只擋「進場」——v3 空手時，若半導體外資持股 13 週變化 ≤ 歷史 q 分位（只用當週以前資料），週五價格進場與過熱回補都延後
出場規則不變。q 5／10／15／20／25%（5 組家族）；四段 2006～ | 2006～2012 | 2013～ | 真實；變化序列循環平移 200 次（家族最大值）
"""
import contextlib, importlib.util, io, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
s = importlib.util.spec_from_file_location("r2016", os.path.join(HERE, "research_2016_外資持股.py")); R = importlib.util.module_from_spec(s)
with contextlib.redirect_stdout(io.StringIO()): s.loader.exec_module(R)
V = R.V; bt = V.bt; M60, M80 = V.M60, V.M80
c13 = R.chg(R.SEMI, 13)
def block_flags(c, q):
    wf = []
    for k in range(len(c)):
        hist = sorted(x for x in c[:k + 1] if x is not None)
        wf.append(c[k] is not None and len(hist) >= 52 and c[k] <= hist[int(q * (len(hist) - 1))])
    return R.to_daily(wf)
def run(start, end, real=False, block=None):
    r2 = V.R2R if real else bt.R2
    i0 = next(i for i, x in enumerate(V.DAYS) if x >= start); i1 = max(i for i, x in enumerate(V.DAYS) if x <= end)
    eq = peak = 1.0; mdd, state, heat_out, cur, pend = 0.0, 0, False, 0.0, None
    for i in range(i0, i1 + 1):
        if i > i0: eq *= 1 + (r2[i] if cur == 2 else bt.RC)
        if pend is not None: eq *= 1 - bt.COST * abs(pend - cur); cur, pend = pend, None
        peak = max(peak, eq); mdd = min(mdd, eq / peak - 1)
        if i < 260: continue
        hot = V.hot_at(i)
        if not V.WE[i]:
            if state == 1 and hot:
                state, heat_out = 0, True
                if cur != 0: pend = 0.0
            continue
        p = V.PX[i]; above = p >= M80[i] * 0.975
        if state == 0:
            if heat_out and not above: heat_out = False
            cooled = V.DEV[i] is None or (V.DEV[i] < 0.125 and V.Z[i] <= 2.0)
            if ((p > M60[i] * 1.01 and not hot) or (heat_out and cooled and above)) and not (block and block[i]):
                state, heat_out = 1, False
        elif hot: state, heat_out = 0, True
        elif not above: state, heat_out = 0, False
        t = 2.0 if state else 0.0
        if t != cur: pend = t
    yrs = (i1 - i0) / bt.TD
    return eq ** (1 / yrs) - 1, mdd
def periods(block=None):
    rs = [run(a, b, block=block) for a, b in R.PER]; rs.append(run(*V.REAL, real=True, block=block)); return rs
base = periods(); ref = V.run(*R.PER[0]); assert abs(ref[0] - base[0][0]) < 1e-9
L = ["研究 2016c：半導體外資持股 13 週大減時只擋進場（出場不變）｜2006～ | 2006～2012 | 2013～ | 真實", f"  v3（現行）  {R.fmt(base)}"]
Q = (0.05, 0.10, 0.15, 0.20, 0.25); best = -1
for q in Q:
    rs = periods(block_flags(c13, q)); best = max(best, rs[0][0]); w = all(rs[j][0] > base[j][0] for j in range(4))
    L.append(f"  q {q:4.0%}    {R.fmt(rs)}{' ✅四段都勝' if w else ''}")
rnd = random.Random(20163); sims = []
for _ in range(200):
    sh = rnd.randint(52, len(c13) - 52); c2 = c13[-sh:] + c13[:-sh]
    sims.append(max(periods(block_flags(c2, q))[0][0] for q in Q))
sims.sort(); p = (sum(v >= best for v in sims) + 1) / 201
L.append(f"  家族（5 組最佳 2006～ {best:.1%}）平移最佳中位 {sims[100]:.1%}、95% {sims[190]:.1%}｜p {p:.3f}")
hist = sorted(x for x in c13 if x is not None)
cur = c13[-1]; pct = sum(x <= cur for x in hist) / len(hist)
L.append(f"\n目前（{R.WD[-1]}）半導體外資持股 {R.SEMI[-1]:.2f}%，13 週變化 {cur:+.2f} 百分點（歷史第 {pct:.0%} 分位）；全市場 {R.ALL[-1]:.2f}%（13 週 {R.chg(R.ALL, 13)[-1]:+.2f}）")
out = "\n".join(L); print(out)
open(os.path.join(HERE, "結果_研究2016c_半導體外資擋進場.txt"), "w", encoding="utf-8").write(out + "\n")
