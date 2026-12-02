"""研究 2024（session D，接 2023）：台美相關性去除年代趨勢後還有沒有預測力
研究 2023：C60 最高五分之一之後 60 日 +4.7%（全部 +2.5%），但 C60 長期上升、近年多頭，可能是年代混淆
這裡：R＝C60 − 過去 750 日（約 3 年）C60 平均（只用過去資料）
A R 五等分 → 之後 20／60 日報酬，分前段／後段，並減去同年平均（年內去趨勢）
C 年內排名相關：每年 C60 與之後 60 日報酬的 Spearman，逐年列出、算正的年數
"""
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("r2023", os.path.join(HERE, "research_2023_台美相關性.py"))
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)
V, N, DAYS, PX, C60 = M.V, M.N, M.DAYS, M.PX, M.C60

R = [None] * N
for i in range(N):
    w = [c for c in C60[max(0, i - 749):i + 1] if c is not None]
    if C60[i] is not None and len(w) >= 500:
        R[i] = C60[i] - sum(w) / len(w)


def rank(x):
    o = sorted(range(len(x)), key=lambda k: x[k])
    r = [0] * len(x)
    for j, k in enumerate(o):
        r[k] = j
    return r


def spear(a, b):
    ra, rb = rank(a), rank(b)
    n = len(a)
    ma, mb = (n - 1) / 2, (n - 1) / 2
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = sum((x - ma) ** 2 for x in ra)
    return num / den if den else 0.0


def main():
    L = ["研究 2024：台美相關去趨勢（R＝C60 − 過去 3 年平均）"]
    fr = [i for i in range(N) if V.WE[i] and DAYS[i] >= "2001" and i + 60 < N and R[i] is not None]
    yr_mean = {}
    for i in fr:
        yr_mean.setdefault(DAYS[i][:4], []).append(PX[i + 60] / PX[i] - 1)
    yr_mean = {y: st.mean(v) for y, v in yr_mean.items()}
    pts = sorted((R[i], PX[i + 20] / PX[i] - 1, PX[i + 60] / PX[i] - 1, DAYS[i], PX[i + 60] / PX[i] - 1 - yr_mean[DAYS[i][:4]]) for i in fr)
    k = len(pts) // 5
    L.append(f"\nA R 五等分（{len(pts)} 週五，2001～）→ 之後報酬；末欄＝60 日減同年平均（年內去趨勢）")
    for g in range(5):
        seg = pts[g * k:(g + 1) * k] if g < 4 else pts[4 * k:]
        a = [p[2] for p in seg if p[3] < "2013"]
        b = [p[2] for p in seg if p[3] >= "2013"]
        L.append(f"  Q{g + 1}（{seg[0][0]:+.2f}～{seg[-1][0]:+.2f}）20 日 {st.mean(p[1] for p in seg):+.2%}、60 日 {st.mean(p[2] for p in seg):+.2%}｜前段 {st.mean(a):+.2%}（{len(a)}）後段 {st.mean(b):+.2%}（{len(b)}）｜年內去趨勢 {st.mean(p[4] for p in seg):+.2%}")
    # C 逐年 Spearman（原始 C60）
    L.append("\nC 每年 C60 與之後 60 日報酬的 Spearman（週五）")
    cells, pos_n, tot = [], 0, 0
    for y in sorted(yr_mean):
        idx = [i for i in fr if DAYS[i][:4] == y]
        if len(idx) < 30:
            continue
        s = spear([C60[i] for i in idx], [PX[i + 60] / PX[i] - 1 for i in idx])
        cells.append(f"{y} {s:+.2f}")
        tot += 1
        pos_n += s > 0
    L.append("  " + "、".join(cells))
    L.append(f"  正的年數 {pos_n}/{tot}")
    i = N - 1
    L.append(f"\n目前（{DAYS[i]}）：C60 {C60[i]:.2f}、R {R[i]:+.2f}")
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2024_台美相關去趨勢.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
