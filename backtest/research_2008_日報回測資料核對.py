"""研究 2008（session D，稽核，接 2007）：日報資料（data/）與回測資料（backtest/ → strategy_v3）逐日核對
研究 2007：訊號序列差 0.2% 回檔就可能從 -33% 變 -36%～-52%，所以要知道兩邊資料實際差多少。
A 加權收盤：data/taiex_daily.csv（證交所，日報用）vs strategy_v3.PX（回測用）
B 融資÷指數：data/margin_ratio.csv（amount÷taiex，日報用）vs strategy_v3.RATIO；比例尺度可能不同，看「比值的比值」是否為常數、以及偏離／z 的差
C 主策略判斷：週五的 進場線上／出場線下／過熱 三個布林值，兩邊資料是否一致
"""
import csv
import math
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402


def iso(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def load(name):
    with open(os.path.join(ROOT, "data", name), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    L = ["研究 2008：日報資料（data/）vs 回測資料（strategy_v3）逐日核對"]
    idx = {d: i for i, d in enumerate(V.DAYS)}

    # A 收盤
    tx = {iso(r["date"]): float(r["close"]) for r in load("taiex_daily.csv")}
    diffs, miss_bt, big = [], [], []
    for d, c in sorted(tx.items()):
        i = idx.get(d)
        if i is None:
            miss_bt.append(d)
            continue
        e = V.PX[i] / c - 1
        diffs.append(e)
        if abs(e) > 0.0005:
            big.append((d, c, V.PX[i], e))
    miss_rep = [d for d in V.DAYS if d >= min(tx) and d <= max(tx) and d not in tx]
    ad = [abs(x) for x in diffs]
    L.append(f"\nA 加權收盤：重疊 {len(diffs)} 天（{min(tx)}～{max(tx)}）")
    L.append(f"  |差| 中位 {st.median(ad):.4%}、平均 {st.mean(ad):.4%}、最大 {max(ad):.4%}；>0.05% 的天數 {len(big)}")
    for d, c, p, e in big[:15]:
        L.append(f"    {d} 日報 {c:,.2f} 回測 {p:,.2f} 差 {e:+.3%}")
    L.append(f"  日報有、回測沒有：{len(miss_bt)} 天 {miss_bt[:8]}")
    L.append(f"  回測有、日報沒有：{len(miss_rep)} 天 {miss_rep[:8]}")

    # B 融資比率
    mr = load("margin_ratio.csv")
    rep_ratio = {iso(r["date"]): int(r["amount"]) / float(r["taiex"]) for r in mr if r["amount"] and r["taiex"]}
    pairs = [(d, rep_ratio[d], V.RATIO[idx[d]]) for d in sorted(rep_ratio) if d in idx and V.RATIO[idx[d]]]
    k = [a / b for _, a, b in pairs]
    km = st.median(k)
    rel = [x / km - 1 for x in k]
    arel = [abs(x) for x in rel]
    L.append(f"\nB 融資÷指數：重疊 {len(pairs)} 天（{pairs[0][0]}～{pairs[-1][0]}）；尺度比中位 {km:.6g}")
    L.append(f"  去尺度後 |差| 中位 {st.median(arel):.3%}、平均 {st.mean(arel):.3%}、95 分位 {sorted(arel)[int(.95 * len(arel))]:.3%}、最大 {max(arel):.3%}")
    worst = sorted(zip(arel, rel, [p[0] for p in pairs]), reverse=True)[:10]
    for a, r, d in worst:
        L.append(f"    {d} 差 {r:+.3%}")
    # 日報自算偏離／z（需 250 天）
    rd = sorted(rep_ratio)
    rv = [rep_ratio[d] for d in rd]
    ddev, dz = [], []
    flips_heat = []
    for j in range(249, len(rv)):
        w = rv[j - 249:j + 1]
        a = sum(w) / 250
        sd = math.sqrt(sum((v - a) ** 2 for v in w) / 250)
        dev, z = rv[j] / a - 1, (rv[j] - a) / sd
        i = idx.get(rd[j])
        if i is None or V.DEV[i] is None:
            continue
        ddev.append(dev - V.DEV[i])
        dz.append(z - V.Z[i])
        h_rep = dev > 0.175 or z > 2
        h_bt = V.hot_at(i)
        if h_rep != h_bt:
            flips_heat.append((rd[j], dev, z, V.DEV[i], V.Z[i]))
    if ddev:
        L.append(f"  偏離差（日報−回測）|中位| {st.median([abs(x) for x in ddev]):.3%}、最大 {max(abs(x) for x in ddev):.3%}；z 差 |中位| {st.median([abs(x) for x in dz]):.3f}、最大 {max(abs(x) for x in dz):.3f}（{len(ddev)} 天）")
        L.append(f"  過熱判斷不一致：{len(flips_heat)} 天")
        for d, a, b, c, e in flips_heat[:15]:
            L.append(f"    {d} 日報 偏離 {a:+.2%} z {b:.2f}｜回測 偏離 {c:+.2%} z {e:.2f}")

    # C 週五價格判斷（用日報收盤重算 MA，日報資料天數不足時以回測補前段）
    px_mix = list(V.PX)
    for d, c in tx.items():
        if d in idx:
            px_mix[idx[d]] = c
    def sma(xs, n, i):
        return sum(xs[i - n + 1:i + 1]) / n
    fe = fx = nwk = 0
    rows = []
    for d in sorted(tx):
        i = idx.get(d)
        if i is None or not V.WE[i]:
            continue
        nwk += 1
        e_rep = px_mix[i] > sma(px_mix, 60, i) * 1.01
        e_bt = V.PX[i] > V.M60[i] * 1.01
        x_rep = px_mix[i] < sma(px_mix, 80, i) * 0.975
        x_bt = V.PX[i] < V.M80[i] * 0.975
        fe += e_rep != e_bt
        fx += x_rep != x_bt
        if e_rep != e_bt or x_rep != x_bt:
            rows.append(d)
    L.append(f"\nC 週五價格判斷（{nwk} 個週五）：進場線不一致 {fe}、出場線不一致 {fx} {rows[:10]}")
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2008_日報回測資料核對.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
