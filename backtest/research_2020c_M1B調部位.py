"""研究 2020c：M1B 加速度調部位（不改進出場）
dy＝M1B 年增率 3 個月變化（延後 2 個月使用）；高／低＝當時以前（≥60 個月）歷史的上／下三分位（不偷看未來）
C1 v3 空手且 dy 高 → 持 1x（0050）；C2 v3 在場且 dy 低 → 降為 1x；C3 兩者都做
曝險用研究 2002 的 run_exp（2x 部位比例＋現金；換手 0.25%/單位）；四段 2002～ | 2002～2012 | 2013～ | 真實
安慰劑：DY 月序列循環平移 200 次，家族（3 組）最大全期年化
"""
import bisect, contextlib, importlib.util, io, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
def load(n, f):
    s = importlib.util.spec_from_file_location(n, os.path.join(HERE, f)); m = importlib.util.module_from_spec(s)
    with contextlib.redirect_stdout(io.StringIO()): s.loader.exec_module(m)
    return m
R = load("r2020", "research_2020_M1B.py"); R2 = load("r2002", "research_2002_七參數鄰域平均部位.py")
V = R.V; N = V.N; D = V.DAYS; EXP = R2.exposure()
def terciles(ser):
    keys = sorted(ser); hi, lo = {}, {}
    for k_i, k in enumerate(keys):
        h = sorted(ser[x] for x in keys[:k_i + 1])
        if len(h) >= 60:
            lo[k] = ser[k] <= h[len(h) // 3]; hi[k] = ser[k] >= h[2 * len(h) // 3]
    return hi, lo
def build(ser, mode):
    hi, lo = terciles(ser); out = []
    for i, d in enumerate(D):
        e = EXP[i]; m = R.shift_month(d[:4] + d[5:7], -2)
        if mode in (1, 3) and e == 0 and hi.get(m): e = 1.0
        if mode in (2, 3) and e > 0 and lo.get(m): e = 1.0
        out.append(e)
    return out
def periods(exp):
    return [R2.run_exp(exp, a, b)[:2] for a, b in V.PER] + [R2.run_exp(exp, *V.REAL, real=True)[:2]]
fmt = lambda rs: " | ".join(f"{c:.1%}/{m:.1%}" for c, m in rs)
base = periods(EXP)
L = ["研究 2020c：M1B 加速度調部位（2002～ | 2002～2012 | 2013～ | 真實）", f"  v3（現行）         {fmt(base)}"]
names = {1: "C1 空手＋加速→1x", 2: "C2 在場＋減速→1x", 3: "C3 兩者"}
best = -1
for mode in (1, 2, 3):
    rs = periods(build(R.DY, mode)); best = max(best, rs[0][0])
    L.append(f"  {names[mode]:14s} {fmt(rs)}{' ✅四段都勝' if all(rs[j][0] > base[j][0] for j in range(4)) else ''}")
keys = sorted(R.DY); vals = [R.DY[k] for k in keys]; rnd = random.Random(20203); sims = []
for _ in range(200):
    s = rnd.randint(24, len(vals) - 24); sh = dict(zip(keys, vals[-s:] + vals[:-s]))
    sims.append(max(periods(build(sh, m))[0][0] for m in (1, 2, 3)))
sims.sort(); p = (sum(v >= best for v in sims) + 1) / 201
L.append(f"  家族（最佳 2002～ {best:.1%}）平移最佳中位 {sims[100]:.1%}、95% {sims[190]:.1%}｜p {p:.3f}")
hi, lo = terciles(R.DY); last = max(hi)
L.append(f"\n目前可用（{R.shift_month(last, 2)} 起）：{last} dy {R.DY[last]:+.1%}，{'上三分位（加速）' if hi[last] else '下三分位（減速）' if lo[last] else '中間'}")
out = "\n".join(L); print(out)
open(os.path.join(HERE, "結果_研究2020c_M1B調部位.txt"), "w", encoding="utf-8").write(out + "\n")
