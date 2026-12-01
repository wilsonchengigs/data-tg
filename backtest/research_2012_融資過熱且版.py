"""研究 2012（session D，新策略，接 2011）：融資過熱「且」版
2011：現行過熱日多半是 張數偏離 與 融資股相對價 Q 偏離 同時 >0；任何一塊單獨都不行。
規則：過熱 ＝ 張數偏離 >a 且 Q 偏離 >b（250 日均，無 z）；回補 ＝ 不再過熱且在出場線上（與現行回補同一套流程）
A 取代現行：a 5／10／15% × b 0／2.5／5%（9 組家族）
B 聯集：現行 或 且版（同 9 組）
安慰劑：張數與 Q 用同一個位移一起循環平移 200 次（保留兩者關係、打斷與行情的對應）；家族檢定用 9 組最大全期年化
"""
import contextlib
import importlib.util
import io
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
spec = importlib.util.spec_from_file_location("r2011", os.path.join(HERE, "research_2011_融資過熱拆解.py"))
R = importlib.util.module_from_spec(spec)
with contextlib.redirect_stdout(io.StringIO()):
    spec.loader.exec_module(R)
V, N = R.V, R.N
HOT0, DEV0, Z0 = V.hot_at, V.DEV, V.Z
GRID = [(a, b) for a in (0.05, 0.10, 0.15) for b in (0.0, 0.025, 0.05)]


def mk(sd, qd, a, b, union):
    flag = [sd[i] is not None and qd[i] is not None and sd[i] > a and qd[i] > b for i in range(N)]
    if union:
        flag = [f or HOT0(i) for i, f in enumerate(flag)]
    return flag


def run_flag(flag, per=None, real=False):
    # 用假的 DEV／Z 讓「回補」＝不再過熱：過熱日 DEV=1，其他 0；reentry 0.5
    V.hot_at = lambda i, *a, **k: flag[i]
    V.DEV = [1.0 if f else 0.0 for f in flag]
    V.Z = [0.0] * N
    try:
        if per:
            return V.run(*per, real=real, reentry=0.5)
        rs = [V.run(a, b, reentry=0.5) for a, b in V.PER]
        rs.append(V.run(*V.REAL, real=True, reentry=0.5))
        return rs
    finally:
        V.hot_at, V.DEV, V.Z = HOT0, DEV0, Z0


def fmt(rs):
    return " | ".join(f"{c:.1%}/{m:.1%}" for c, m in rs)


def main():
    base = R.periods()
    # 自我檢查：用現行 hot 當 flag，回補規則不同（現行回補要偏離 <12.5%），列出來對照
    cur_flag = [HOT0(i) for i in range(N)]
    L = ["研究 2012：融資過熱「且」版（張數偏離 >a 且 Q 偏離 >b）；全期 | 前段 | 後段 | 真實",
         f"v3（現行）                {fmt(base)}",
         f"對照：現行過熱＋簡化回補  {fmt(run_flag(cur_flag))}", ""]
    rnd = random.Random(2012)
    shifts = [rnd.randint(250, N - 250) for _ in range(200)]
    for union in (False, True):
        L.append("B 聯集（現行 或 且版）" if union else "A 取代現行")
        best = -1
        for a, b in GRID:
            rs = run_flag(mk(R.SD, R.QD, a, b, union))
            best = max(best, rs[0][0])
            w = all(rs[j][0] > base[j][0] for j in range(4))
            nh = sum(mk(R.SD, R.QD, a, b, False)[i] for i in range(N) if V.DAYS[i] >= "2002")
            L.append(f"  a {a:4.0%} b {b:4.1%}  {fmt(rs)}｜且版過熱日 {nh}{' ✅四段都勝' if w else ''}")
        sims = []
        for s in shifts:
            sd, qd = R.SD[-s:] + R.SD[:-s], R.QD[-s:] + R.QD[:-s]
            sims.append(max(run_flag(mk(sd, qd, a, b, union), per=V.PER[0])[0] for a, b in GRID))
        sims.sort()
        p = (sum(x >= best for x in sims) + 1) / 201
        L.append(f"  家族（9 組最佳全期 {best:.1%}）平移最佳 中位 {sims[100]:.1%}、95% {sims[190]:.1%}｜家族 p {p:.3f}\n")
        print("\n".join(L[-12:]), flush=True)
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2012_融資過熱且版.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
