"""研究 2016b：半導體外資持股 13 週大減，在 v3「在場」時是否仍預示下跌（接 2016 的 A：Q1 之後 13 週 -1.15%）
門檻：13 週變化 ≤ 該週以前全部歷史的 10／20 分位（不偷看未來）；在場＝v3 曝險 >0；之後 4／13 週加權報酬
對照：同樣在場的其他週；差異用週標籤循環平移 500 次的 p（單尾：訊號週較差）
"""
import contextlib, importlib.util, io, os, random, statistics as st, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
def load(n, f):
    s = importlib.util.spec_from_file_location(n, os.path.join(HERE, f)); m = importlib.util.module_from_spec(s)
    with contextlib.redirect_stdout(io.StringIO()): s.loader.exec_module(m)
    return m
R = load("r2016", "research_2016_外資持股.py"); R2 = load("r2002", "research_2002_七參數鄰域平均部位.py")
V = R.V; EXP = R2.exposure(); idx = {d: i for i, d in enumerate(V.DAYS)}
c13 = R.chg(R.SEMI, 13)
L = ["研究 2016b：半導體外資持股 13 週大減 × v3 在場（2006～）"]
for q in (0.10, 0.20):
    pts = []
    for k, d in enumerate(R.WD):
        if c13[k] is None or d < "2006" or d not in idx: continue
        i = idx[d]
        if i + 65 >= V.N: continue
        hist = sorted(c for c in c13[:k + 1] if c is not None)
        if len(hist) < 52: continue
        sig = c13[k] <= hist[int(q * (len(hist) - 1))]
        pts.append((sig, EXP[i] > 0, V.PX[i + 20] / V.PX[i] - 1, V.PX[i + 65] / V.PX[i] - 1))
    for inn, lab in ((True, "在場"), (False, "空手")):
        sub = [p for p in pts if p[1] == inn]
        s1 = [p for p in sub if p[0]]; s0 = [p for p in sub if not p[0]]
        d4 = st.mean(p[2] for p in s1) - st.mean(p[2] for p in s0); d13 = st.mean(p[3] for p in s1) - st.mean(p[3] for p in s0)
        labels = [p[0] for p in sub]; rnd = random.Random(7); cnt = 0
        for _ in range(500):
            s = rnd.randint(20, len(sub) - 20); lab2 = labels[-s:] + labels[:-s]
            a = [p[3] for p, l in zip(sub, lab2) if l]; b = [p[3] for p, l in zip(sub, lab2) if not l]
            cnt += (st.mean(a) - st.mean(b)) <= d13
        L.append(f"  分位 ≤{q:.0%}｜{lab}：訊號 {len(s1)} 週 4 週 {st.mean(p[2] for p in s1):+.2%}、13 週 {st.mean(p[3] for p in s1):+.2%}｜其他 {len(s0)} 週 {st.mean(p[2] for p in s0):+.2%}、{st.mean(p[3] for p in s0):+.2%}｜13 週差 {d13:+.2%} 平移 p {(cnt + 1) / 501:.3f}")
out = "\n".join(L); print(out)
open(os.path.join(HERE, "結果_研究2016b_半導體外資賣超_在場.txt"), "w", encoding="utf-8").write(out + "\n")
