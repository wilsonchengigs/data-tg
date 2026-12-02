"""研究 838（session B）：空手、在進場線下、5 日急彈 ≥k → 隔天開盤放空 5 日（用收盤近似）
事件間隔 ≥5 日（持有期不重疊，研究 717）；k 8／10／12%；h 3／5／10
對照：同條件日子（空手、在進場線下）隨機抽同樣筆數 3000 次；家族最小 p 值（9 組取最小，與隨機的最小 p 比）
另看前段（～2012）／後段（2013～）與扣極端 1 筆
"""
import os, random, statistics as st, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import importlib.util
spec = importlib.util.spec_from_file_location("r837", os.path.join(HERE, "research_837_空手急彈.py"))
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
N, DAYS, PX, M60, STATE = R.N, R.DAYS, R.PX, R.M60, R.STATE
pool = [i for i in range(265, N - 11) if STATE[i] == 0 and PX[i] <= M60[i] * 1.01]
def short(i, h): return -(PX[i + h] / PX[i] - 1) - 0.0006
def events(k, h):
    ev, last = [], -99
    for i in pool:
        if PX[i] / PX[i - 5] - 1 >= k and i - last >= h:
            ev.append(i); last = i
    return ev
res = {}
for k in (0.08, 0.10, 0.12):
    for h in (3, 5, 10):
        ev = events(k, h); xs = [short(i, h) for i in ev]
        res[(k, h)] = (ev, xs)
random.seed(838)
def pval(xs, h, B=3000):
    base = [short(i, h) for i in pool]; m = st.mean(xs)
    return sum(st.mean(random.sample(base, len(xs))) >= m for _ in range(B)) / B
for (k, h), (ev, xs) in res.items():
    a = [x for i, x in zip(ev, xs) if DAYS[i] < "2013"]; b = [x for i, x in zip(ev, xs) if DAYS[i] >= "2013"]
    trim = sorted(xs)[:-1]
    print(f"k={k:.0%} h={h}: {len(xs)} 筆 平均 {st.mean(xs):+.2%} 中位 {st.median(xs):+.2%} 勝 {sum(x>0 for x in xs)}/{len(xs)} | 前段 {st.mean(a) if a else 0:+.2%}({len(a)}) 後段 {st.mean(b) if b else 0:+.2%}({len(b)}) | 扣最好一筆 {st.mean(trim):+.2%} | p={pval(xs,h):.3f}")
# 家族：每組 p 取最小，與「隨機事件集」的最小 p 分布比
obs = min(pval(xs, h, 1000) for (k, h), (ev, xs) in res.items())
sims = []
for t in range(200):
    ps = []
    for (k, h), (ev, xs) in res.items():
        fake = random.sample([short(i, h) for i in pool], len(xs))
        base = [short(i, h) for i in pool]; m = st.mean(fake)
        ps.append(sum(st.mean(random.sample(base, len(xs))) >= m for _ in range(200)) / 200)
    sims.append(min(ps))
print(f"家族最小 p={obs:.3f}，調整後 p={sum(s<=obs for s in sims)/len(sims):.3f}")
ev, xs = res[(0.10, 5)]
for i, x in zip(ev, xs): print("  ", DAYS[i], f"{x:+.1%}")
