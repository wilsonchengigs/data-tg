"""研究 2046（session D，使用者 12/13 指定；接 2044）：每個加碼規則的「擇時」價值——對照同平均名目曝險、不擇時
文章的方法：跌深換正二要贏的不是 0050，而是「同樣風險的固定槓桿」（60/40 每月再平衡）。這裡對每個加碼做兩種對照：
  (a) 環狀平移：只平移被檢驗規則的觸發序列（P／D／V／F 的訊號、年底／春節的錨點），主策略狀態、VIX 分級、D-002 上限都照真實規則，200 次；
      統計量＝主策略 1.7x＋該規則 的全期年化增量；p＝平移結果 ≥ 實際 的比例。合計＝六個規則各自獨立平移
  (b) 固定比例（文章的 60/40 對照）：把該規則的時間平均名目曝險 f，改成每天固定持有 f 倍台指（加權價格報酬，不含逆價差，略保守）；
      (b2) 同狀態版：只在規則可能持有的狀態固定持有（V／F 只在主策略在場時，以在場日平均曝險）
配置＝研究 2044（主策略 1.7x，1998-07～，台指期真實價）；擇時超額＝實際 − 對照
用法：python3 backtest/research_2046_加碼固定曝險對照.py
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
ds, n, PX, st = R.ds, R.n, R.PX, R.st
TD = R.bt.TD
mr = R.main_returns(1.7)
rix = np.r_[0.0, PX[1:] / PX[:-1] - 1]
inpos = np.r_[0, st[:-1]] == 1          # 當天實際持有主策略
YR = np.array(ds)
M1 = YR < "2018"
M2 = YR >= "2018"


def ann(r, m=None):
    x = r if m is None else r[m]
    e = np.cumprod(1 + x)
    return e[-1] ** (TD / len(x)) - 1


def mdd(r):
    e = np.cumprod(1 + r)
    return (e / np.maximum.accumulate(e) - 1).min()


A0 = (ann(mr), ann(mr, M1), ann(mr, M2))


def build(name, s=0):
    if name == "P":
        return R.trades_P(np.roll(R.PSIG, s))
    if name == "D":
        return R.trades_D(np.roll(R.GAP <= -0.10, s))
    if name == "V":
        return R.trades_V(np.roll(R.VSIG, s))
    if name == "F":
        return R.trades_F(np.roll(R.FSIG, s))
    if name == "年底":
        return R.trades_YE([(k + s) % n for k in R.YE])
    return R.trades_LUN([(k + s) % n for k in R.LUN])


NAMES = ["P", "D", "V", "F", "年底", "春節"]


def evalt(trs):
    al, expo = R.allocate(trs)
    r = mr + R.overlay(al)
    return (ann(r) - A0[0], ann(r, M1) - A0[1], ann(r, M2) - A0[2]), expo, r


rng = np.random.default_rng(2046)
NS = 200
L = ["研究 2046：加碼規則的擇時價值——對照同平均曝險、不擇時（主策略 1.7x，1998-07～，D-002 上限）", ""]
L.append(f"主策略 1.7x：全期 {A0[0]:.1%}、1998–2017 {A0[1]:.1%}、2018～ {A0[2]:.1%}")
L.append(f"{'規則':6s} {'平均曝險':>8s} {'實際增量 全期/前/後':>24s} {'平移中位 全期':>12s} {'p(全期)':>8s} {'p(1998–2017)':>12s} "
         f"{'固定比例增量':>12s} {'同狀態固定':>10s} {'擇時超額(vs固定)':>14s}")
rows = {}
for nm in NAMES + ["合計"]:
    trs = sum((build(x) for x in NAMES), []) if nm == "合計" else build(nm)
    inc, expo, r = evalt(trs)
    f = expo.mean()
    fin = expo[inpos].mean() if nm in ("V", "F") else f
    null = []
    for _ in range(NS):
        if nm == "合計":
            t = sum((build(x, int(rng.integers(60, n - 60))) for x in NAMES), [])
        else:
            t = build(nm, int(rng.integers(60, n - 60)))
        null.append(evalt(t)[0])
    null = np.array(null)
    p_all = np.mean(null[:, 0] >= inc[0])
    p_1 = np.mean(null[:, 1] >= inc[1])
    fx = mr + f * rix
    fx_inc = ann(fx) - A0[0]
    fs = mr + np.where(inpos, fin, 0.0) * rix if nm in ("V", "F") else fx
    fs_inc = ann(fs) - A0[0]
    rows[nm] = (inc, f, null, fx, fs, r)
    L.append(f"{nm:6s} {f:8.3f}x {inc[0]:+7.1%}/{inc[1]:+6.1%}/{inc[2]:+6.1%}   {np.median(null[:, 0]):+10.1%}   {p_all:8.3f} {p_1:12.3f}   "
             f"{fx_inc:+10.1%}   {fs_inc:+9.1%}   {inc[0] - max(fx_inc, fs_inc):+12.1%}")
L.append("")
L.append("回檔比較（全期最大回檔）：")
for nm, (inc, f, null, fx, fs, r) in rows.items():
    L.append(f"  {nm:4s} 實際 {mdd(r):.1%}｜固定 {f:.2f}x {mdd(fx):.1%}｜同狀態固定 {mdd(fs):.1%}｜主策略 {mdd(mr):.1%}")
# 合計的平移分布
nl = rows["合計"][2]
L.append(f"\n合計：平移 {NS} 次增量分位 5/50/95%＝{np.quantile(nl[:, 0], 0.05):+.1%}/{np.median(nl[:, 0]):+.1%}/{np.quantile(nl[:, 0], 0.95):+.1%}（實際 {rows['合計'][0][0]:+.1%}）")
L.append(f"合計 1998–2017：平移中位 {np.median(nl[:, 1]):+.1%}（實際 {rows['合計'][0][1]:+.1%}）；2018～ 平移中位 {np.median(nl[:, 2]):+.1%}（實際 {rows['合計'][0][2]:+.1%}）")
L.append("家族最小 p（6 規則取最小，Bonferroni×6）：" + "、".join(f"{nm} {min(1.0, 6 * np.mean(rows[nm][2][:, 0] >= rows[nm][0][0])):.3f}" for nm in NAMES))
out = "\n".join(L)
print(out)
with open(os.path.join(HERE, "結果_研究2046_加碼固定曝險對照.txt"), "w", encoding="utf-8") as fh:
    fh.write(out + "\n")
