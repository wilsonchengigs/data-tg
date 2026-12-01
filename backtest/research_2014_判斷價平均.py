"""研究 2014（session D，新策略／穩健性，接 2007）：週五判斷用近 k 日平均收盤
2007：2002～ 有 69 個週五離進場線 ±0.3% 內，價格雜訊 0.2% 就讓回檔中位 -33%→-36.5%。
規則：週五進出場比較時，PX 換成近 k 日收盤平均（k 1＝現行、2、3、5）；均線、融資過熱不變。
1) 四段年化／回檔  2) 同樣的價格雜訊（σ 0.2%，100 次）下的分布：若平均版分布較窄、中位不差，代表比較穩
"""
import os
import random
import statistics as st
import sys
import contextlib
import importlib.util
import io

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
spec = importlib.util.spec_from_file_location("r2007", os.path.join(HERE, "research_2007_訊號資料雜訊.py"))
R = importlib.util.module_from_spec(spec)
with contextlib.redirect_stdout(io.StringIO()):
    spec.loader.exec_module(R)
V = R.V


def avg(px, k):
    if k == 1:
        return list(px)
    return [sum(px[max(0, i - k + 1):i + 1]) / (i - max(0, i - k + 1) + 1) for i in range(len(px))]


def run_k(k, px_raw):
    m60, m80 = R.sma(px_raw, 60), R.sma(px_raw, 80)
    R.setsig(avg(px_raw, k), m60, m80, R.DEV0, R.Z0)
    try:
        return R.evaluate()
    finally:
        R.setsig(R.PX0, R.M60_0, R.M80_0, R.DEV0, R.Z0)


def main():
    names = ["全期", "前段", "後段", "真實"]
    L = ["研究 2014：週五判斷用近 k 日平均收盤（均線、融資不變）"]
    base = run_k(1, R.PX0)
    for k in (1, 2, 3, 5):
        rs = run_k(k, R.PX0)
        w = all(rs[j][0] > base[j][0] for j in range(4))
        L.append(f"k={k}  " + " | ".join(f"{n} {c:.1%}/{m:.1%}" for n, (c, m) in zip(names, rs)) + (" ✅四段都勝" if w and k > 1 else ""))
    L.append("\n價格雜訊 σ0.2%（同一組 100 條雜訊路徑）：全期年化、回檔的 中位／5～95%")
    rng = random.Random(2014)
    paths = [[p * (1 + rng.gauss(0, 0.002)) for p in R.PX0] for _ in range(100)]
    for k in (1, 2, 3, 5):
        rs = [run_k(k, px) for px in paths]
        cs = sorted(r[0][0] for r in rs)
        ms = sorted(r[0][1] for r in rs)
        rr = sorted(r[3][0] for r in rs)
        L.append(f"k={k}  全期 中位 {st.median(cs):.1%}（{cs[4]:.1%}～{cs[94]:.1%}）｜回檔 中位 {st.median(ms):.1%}（{ms[4]:.1%}～{ms[94]:.1%}、最差 {ms[0]:.1%}）｜真實 中位 {st.median(rr):.1%}")
        print(L[-1], flush=True)
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2014_判斷價平均.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
