"""研究 2017（session D，接 2016b）：半導體外資持股 13 週大減（≤ 當時以前歷史 q 分位）時，做多加碼 P（恐慌隔天做多 1x）、D（台美背離 0.5x）的每筆表現
2016b：v3 空手＋半導體外資大減 → 之後 13 週加權偏弱（p 0.01）。問題：這時候 P／D 該不該減量？
做法：研究 2003 的 P／D 每筆損益（台指期真實價、成本每邊 3 點），依「訊號日前一天 v3 狀態」×「最近一個週五的半導體旗標」分組；
旗標週序列循環平移 500 次 → 「旗標組每筆平均 − 其他」的 p（單尾：旗標組較差）
（日內順勢 D-001 沒有在這套框架內，不含）
"""
import bisect, contextlib, importlib.util, io, os, random, statistics as st, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
def load(n, f):
    s = importlib.util.spec_from_file_location(n, os.path.join(HERE, f)); m = importlib.util.module_from_spec(s)
    with contextlib.redirect_stdout(io.StringIO()): s.loader.exec_module(m)
    return m
R3 = load("r2003", "research_2003_加碼規則同時擾動與成本.py")
R16 = load("r2016", "research_2016_外資持股.py")
D = R3.D; c13 = R16.chg(R16.SEMI, 13)
bi = {d: k for k, d in enumerate(R3.R138.DAYS)}
def wflags(c, q):
    out = []
    for k in range(len(c)):
        h = sorted(x for x in c[:k + 1] if x is not None)
        out.append(c[k] is not None and len(h) >= 52 and c[k] <= h[int(q * (len(h) - 1))])
    return out
def trades(arr, lag):
    res = []
    for k in np.nonzero(arr)[0]:
        sd = D[k - lag]  # 訊號日（P：結果記在出場日＝訊號日隔天；D：記在第 5 天收盤）
        i = bi.get(sd)
        if i is None or i < 1: continue
        res.append((sd, float(arr[k]), R3.R138.ST[i - 1]))
    return res
def flag_at(wf, d):
    j = bisect.bisect_left(R16.WD, d) - 1  # 訊號日之前最近的週資料
    return j >= 0 and wf[j]
L = ["研究 2017：半導體外資持股大減時，P／D 做多加碼每筆表現（台指期真實價）"]
for name, arr, lag in (("P 恐慌做多 1x", R3.p_add(), 1), ("D 台美背離 0.5x", R3.d_add(), 5)):
    tr = [t for t in trades(arr, lag) if t[0] >= "2006"]
    for q in (0.10, 0.20):
        wf = wflags(c13, q)
        for state, lab in ((0, "v3 空手"), (1, "v3 在場"), (None, "全部")):
            sub = [t for t in tr if state is None or t[2] == state]
            a = [t[1] for t in sub if flag_at(wf, t[0])]; b = [t[1] for t in sub if not flag_at(wf, t[0])]
            if len(a) < 3 or len(b) < 3:
                L.append(f"  {name} q{q:.0%} {lab}：旗標 {len(a)} 筆、其他 {len(b)} 筆（太少）"); continue
            diff = st.mean(a) - st.mean(b); rnd = random.Random(17); cnt = 0
            for _ in range(500):
                s = rnd.randint(52, len(wf) - 52); w2 = wf[-s:] + wf[:-s]
                a2 = [t[1] for t in sub if flag_at(w2, t[0])]; b2 = [t[1] for t in sub if not flag_at(w2, t[0])]
                if a2 and b2: cnt += (st.mean(a2) - st.mean(b2)) <= diff
            L.append(f"  {name} q{q:.0%} {lab}：旗標 {len(a)} 筆 每筆 {st.mean(a):+.2%} 勝率 {sum(x > 0 for x in a) / len(a):.0%}｜其他 {len(b)} 筆 {st.mean(b):+.2%} 勝率 {sum(x > 0 for x in b) / len(b):.0%}｜差 {diff:+.2%} p {(cnt + 1) / 501:.3f}")
    print("\n".join(L[-6:]), flush=True)
out = "\n".join(L); print(out)
open(os.path.join(HERE, "結果_研究2017_外資大減時加碼.txt"), "w", encoding="utf-8").write(out + "\n")
