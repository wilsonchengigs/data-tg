"""研究 2020b：M1B 年增率 3 個月變化（dy）的預測力是否只是指數動能的代理？
1) dy（可用值）與加權過去 63／126 日報酬的相關
2) 雙重排序：先依過去 126 日加權報酬分 3 組，組內再依 dy 分高／低 → 之後 3 個月報酬差
3) v3 狀態分組：在場月份 vs 空手月份，dy 高／低三分之一的之後 3 個月報酬
（月初取樣、1998～；重疊樣本，數字只看方向與大小）
"""
import contextlib, importlib.util, io, os, statistics as st, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
def load(n, f):
    s = importlib.util.spec_from_file_location(n, os.path.join(HERE, f)); m = importlib.util.module_from_spec(s)
    with contextlib.redirect_stdout(io.StringIO()): s.loader.exec_module(m)
    return m
R = load("r2020", "research_2020_M1B.py"); R2 = load("r2002", "research_2002_七參數鄰域平均部位.py")
V = R.V; EXP = R2.exposure(); N = V.N; D = V.DAYS
firsts = [i for i in range(127, N) if D[i][:7] != D[i - 1][:7] and D[i] >= "1998" and i + 63 < N]
rows = []
for i in firsts:
    dy = R.avail(R.DY, D[i])
    if dy is None: continue
    rows.append(dict(dy=dy, p63=V.PX[i] / V.PX[i - 63] - 1, p126=V.PX[i] / V.PX[i - 126] - 1, f63=V.PX[i + 63] / V.PX[i] - 1, inn=EXP[i] > 0))
def corr(a, b):
    ma, mb = st.mean(a), st.mean(b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
L = [f"研究 2020b：M1B 加速度是不是指數動能（{len(rows)} 個月，1998～）",
     f"1) 相關：dy × 過去 63 日報酬 {corr([r['dy'] for r in rows], [r['p63'] for r in rows]):+.2f}、× 過去 126 日 {corr([r['dy'] for r in rows], [r['p126'] for r in rows]):+.2f}、× 之後 63 日 {corr([r['dy'] for r in rows], [r['f63'] for r in rows]):+.2f}；過去 126 日 × 之後 63 日 {corr([r['p126'] for r in rows], [r['f63'] for r in rows]):+.2f}"]
L.append("2) 先依過去 126 日報酬分三組，組內 dy 高半 vs 低半 → 之後 3 個月")
srt = sorted(rows, key=lambda r: r["p126"]); k = len(srt) // 3
for g, lab in enumerate(("過去弱", "過去中", "過去強")):
    grp = sorted(srt[g * k:(g + 1) * k] if g < 2 else srt[2 * k:], key=lambda r: r["dy"]); h = len(grp) // 2
    lo, hi = grp[:h], grp[h:]
    L.append(f"  {lab}（{len(grp)} 月）：dy 低 {st.mean(r['f63'] for r in lo):+.2%}｜dy 高 {st.mean(r['f63'] for r in hi):+.2%}｜差 {st.mean(r['f63'] for r in hi) - st.mean(r['f63'] for r in lo):+.2%}")
L.append("3) v3 狀態 × dy 三分位 → 之後 3 個月")
for inn, lab in ((True, "在場"), (False, "空手")):
    grp = sorted([r for r in rows if r["inn"] == inn], key=lambda r: r["dy"]); t = len(grp) // 3
    L.append(f"  {lab}（{len(grp)} 月）：dy 低 {st.mean(r['f63'] for r in grp[:t]):+.2%}｜中 {st.mean(r['f63'] for r in grp[t:2 * t]):+.2%}｜高 {st.mean(r['f63'] for r in grp[2 * t:]):+.2%}")
out = "\n".join(L); print(out)
open(os.path.join(HERE, "結果_研究2020b_M1B加速度拆解.txt"), "w", encoding="utf-8").write(out + "\n")
