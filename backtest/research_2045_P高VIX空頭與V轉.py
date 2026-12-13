"""研究 2045（session D，使用者 12/13 指定；接 2044）：P 在高 VIX（台指 VIX ≥35，或 RV 備援 ≥36%）時用 1.5x，好處是否只來自 V 型反轉
文章的對照：2008 跌深後繼續跌 45%（換正二 -58%） vs 2020 只再跌 6%（+56%）。這裡把每次高 VIX 的 P 觸發，事後分成「持續型空頭」與「V 轉」，
比較 1x 與 1.5x（增量＝0.5×報酬）在兩組的每筆、合計、最差叢集。分類是**事後**的（只用來拆解，不能拿來交易）。

分類（事先定好，三組鄰近）：
  A(W, th)：觸發後 W 個交易日內，加權最低收盤比觸發前一天收盤再跌 ≥th → 持續型空頭；否則 V 轉。W 40／60／120 × th 5／10／15%
  B(N)：觸發當天距 250 日高 ≤ -20%（熊市中），且 N 個月（N×21 交易日）後仍 ≤ -20% → 熊市持續；觸發時熊市但 N 月後回到 -20% 內 → 熊市 V 轉；
        觸發時不在熊市 → 非熊市。N 3／6
組合層級：研究 2044 完整配置（主策略 1.7x＋全部加碼、D-002 上限），P 用 C2 vs「≥35 也只 1x」（C2'）
用法：python3 backtest/research_2045_P高VIX空頭與V轉.py
"""
import contextlib
import importlib.util
import io
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
spec = importlib.util.spec_from_file_location("r2044", os.path.join(HERE, "research_2044_加碼疊加長期樣本外.py"))
R = importlib.util.module_from_spec(spec)
with contextlib.redirect_stdout(io.StringIO()):
    spec.loader.exec_module(R)
ds, n, PX, LEVEL = R.ds, R.n, R.PX, R.LEVEL
H250 = np.array([PX[max(0, k - 249):k + 1].max() for k in range(n)])
DD = PX / H250 - 1

Ptr = R.trades_P()
HI = [t for t in Ptr if LEVEL[t[2]] == 2]       # 高 VIX：C2 給 1.5x 的那些
ks = np.array([t[2] for t in HI])
rs = np.array([t[5] for t in HI])


def cls_A(W, th):
    out = []
    for k in ks:
        lo = PX[k + 1:min(n, k + 1 + W)].min() if k + 1 < n else PX[k]
        out.append("空頭" if lo <= PX[k - 1] * (1 - th) else "V轉")
    return np.array(out)


def cls_B(N):
    out = []
    for k in ks:
        if DD[k - 1] > -0.20:
            out.append("非熊市")
        else:
            k2 = min(n - 1, k + N * 21)
            out.append("熊市持續" if DD[k2] <= -0.20 else "熊市V轉")
    return np.array(out)


def clusters(idx):
    """叢集＝觸發間隔 ≤5 個交易日；回傳每叢集 (起日, 筆數, 1x 合計)"""
    out = []
    order = np.argsort(ks[idx]) if len(idx) else []
    kk, rr = ks[idx][order], rs[idx][order]
    cur = None
    for k, r in zip(kk, rr):
        if cur and k - cur[3] <= 5:
            cur[1] += 1
            cur[2] += r
            cur[3] = k
        else:
            if cur:
                out.append(cur)
            cur = [ds[k], 1, r, k]
        pass
    if cur:
        out.append(cur)
    return out


def row(lab, m):
    x = rs[m]
    if not len(x):
        return f"  {lab:10s}   0 筆"
    cl = clusters(np.where(m)[0])
    worst = min(cl, key=lambda c: c[2])
    return (f"  {lab:10s} {len(x):3d} 筆 每筆 {x.mean():+.2%} 勝率 {np.mean(x > 0):3.0%} 合計(1x) {x.sum():+6.1%} "
            f"1.5x 增量 {0.5 * x.sum():+6.1%}｜最差單筆 {x.min():+.1%}｜最差叢集 {worst[0]} {worst[1]} 筆 1x {worst[2]:+.1%} → 1.5x {1.5 * worst[2]:+.1%}")


L = ["研究 2045：P 高 VIX（≥35／RV≥36%）1.5x 的好處來自哪裡——持續型空頭 vs V 轉（事後分類）", ""]
L.append(f"高 VIX 的 P 觸發 {len(HI)} 筆（全部 P {len(Ptr)} 筆）；年份分布：" +
         "、".join(f"{y} {c}" for y, c in zip(*np.unique([ds[k][:4] for k in ks], return_counts=True))))
L.append(f"全部高 VIX：每筆 {rs.mean():+.2%}、合計(1x) {rs.sum():+.1%}、1.5x 增量 {0.5 * rs.sum():+.1%}")
L.append("\n== 分類 A：觸發後 W 日內再跌 ≥th ＝持續型空頭 ==")
summ = []
for W in (40, 60, 120):
    for th in (0.05, 0.10, 0.15):
        c = cls_A(W, th)
        L.append(f"W {W}、th {th:.0%}：")
        for g in ("空頭", "V轉"):
            L.append(row(g, c == g))
        summ.append((W, th, rs[c == "空頭"].sum(), rs[c == "V轉"].sum(), rs[c == "空頭"].mean() if (c == "空頭").any() else np.nan))
L.append("\n== 分類 B：熊市（距 250 日高 ≤ -20%）N 月後是否仍在熊市 ==")
for N in (3, 6):
    c = cls_B(N)
    L.append(f"N {N} 個月：")
    for g in ("熊市持續", "熊市V轉", "非熊市"):
        L.append(row(g, c == g))
L.append("\n摘要（分類 A 九組）：持續型空頭組 1x 合計／每筆 vs V 轉組 1x 合計")
for W, th, a, b, m in summ:
    L.append(f"  W {W:3d} th {th:.0%}：空頭 {a:+6.1%}（每筆 {m:+.2%}）｜V轉 {b:+6.1%}")
for W, th in ((60, 0.10), (60, 0.15), (120, 0.10)):
    c = cls_A(W, th)
    x = np.sort(rs[c == "空頭"])[::-1]
    y = np.sort(rs[c == "V轉"])[::-1]
    L.append(f"  穩健性 W {W} th {th:.0%}：空頭組扣最好 1 筆 {x[1:].sum():+.1%}、扣最好 2 筆 {x[2:].sum():+.1%}（最好 {x[0]:+.1%}、{x[1]:+.1%}）｜V轉組扣最好 2 筆 {y[2:].sum():+.1%}")
L.append(f"  空頭組合計為正的組數：{sum(1 for x in summ if x[2] > 0)}／9")

# 持續型空頭的代表段落逐筆
L.append("\n2000–2001、2008-09～2008-12 高 VIX P 逐筆（1x 報酬）：")
for lo, hi in (("2000-01-01", "2002-01-01"), ("2008-09-01", "2009-01-01"), ("2020-03-01", "2020-05-01")):
    m = (np.array([ds[k] for k in ks]) >= lo) & (np.array([ds[k] for k in ks]) < hi)
    L.append(f"  {lo[:7]}～{hi[:7]}：{m.sum()} 筆、合計 {rs[m].sum():+.1%}、每筆 {rs[m].mean() if m.any() else 0:+.2%}；" +
             " ".join(f"{ds[k][5:]}:{r:+.1%}" for k, r in zip(ks[m], rs[m])))

# 組合層級：C2 vs C2'（≥35 也 1x）
def sizer_c2p(k):
    s = R.p_size(k)
    return min(s, 1.0)


L.append("\n== 組合層級（研究 2044 配置，主策略 1.7x，D-002 上限）==")
mr = R.main_returns(1.7)
base_other = R.trades_D() + R.trades_V() + R.trades_F() + R.trades_YE() + R.trades_LUN()
for lab, P in (("C2（現行，≥35 1.5x）", R.trades_P()), ("C2'（≥35 也 1x）", R.trades_P(sizer=sizer_c2p))):
    al, _ = R.allocate(base_other + P)
    r = mr + R.overlay(al)
    segs = []
    for sl, lo, hi in R.SEGS[:3] + [("2000–2002", "2000", "2003"), ("2008", "2008", "2009")]:
        a = R.seg_stats(r, lo, hi)
        segs.append(f"{sl.split('（')[0]} {a[0]:.1%}／{a[1]:.1%}")
    L.append(f"  {lab:22s} " + "｜".join(segs))
out = "\n".join(L)
print(out)
with open(os.path.join(HERE, "結果_研究2045_P高VIX空頭與V轉.txt"), "w", encoding="utf-8") as f:
    f.write(out + "\n")
