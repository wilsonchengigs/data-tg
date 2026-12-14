"""研究 2051（session D，接 2050）：用修正後的引擎重算研究 2048 的壓力測試
2048 的兩個簡化會扭曲「最痛的時候」：
  (1) allocate 把 P 開盤出、新 P 開盤進算成同時持有 → 連續 P 被誤擋／誤算成 3x（2050 已修）
  (2) 每筆損益記在出場日 → 持有中的浮虧不見、同一天出場的幾筆擠在一起（最差日 -15.5% 就是這樣來的）
這裡改用 2050 的 allocate(fix=True) 與逐日市價近似 overlay_mtm，配置、折扣、拔靴方法都同 2048
用法：python -X utf8 backtest/research_2051_壓力測試修正版.py
"""
import contextlib
import importlib.util
import io
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def load(name, fn):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fn))
    m = importlib.util.module_from_spec(spec)
    with contextlib.redirect_stdout(io.StringIO()):
        spec.loader.exec_module(m)
    return m


R50 = load("r2050", "research_2050_空手期貨上限.py")
R48 = load("r2048", "research_2048_壓力測試與過擬合折扣.py")
E = R50.E
ds = E.ds
FNS = R48.FNS
CONF = R48.CONF


def build(names, h, mtm=True, fix=True):
    tr = []
    for nm in names:
        tr += FNS[nm]()
    alloc, _, _ = R50.allocate(tr, fix=fix)
    alloc = R50.discount(alloc, h)
    return R50.overlay_mtm(alloc) if mtm else E.overlay(alloc)


def main():
    mr = E.main_returns(1.7)
    L = ["研究 2051：壓力測試修正版（2048 的方法，改用修正後 allocate＋逐日市價；1998-07～，主策略 1.7x，在場 D-002 0.9x）", ""]
    L.append("一、2048 原版 vs 修正版（全部（現行），h＝0）")
    for lab, mtm, fix in [("2048 原版（記在出場日、P 重疊）", False, False), ("只修 P 重疊（記在出場日）", False, True), ("修正版（逐日市價＋P 不重疊）", True, True)]:
        r = mr + build(list(FNS), 0.0, mtm, fix)
        s = R48.stress(r)
        a, m = R50.seg(r, "1998", "2099")
        L.append(f"  {lab:28s}：年化 {a:.1%}｜最大回檔 {s['mdd']:.1%}｜最差日 {s['day']:.1%}（{s['day_d']}）｜最差 5 日 {s['w5']:.1%}（{s['w5_d']} 起）｜最差 21 日 {s['w21']:.1%}（{s['w21_d']} 起）")
    L.append("")

    L.append("二、過度擬合折扣（修正版；年化／最大回檔）")
    L.append(f"{'配置':16s} {'h':>4s} {'全期':>15s} {'1998–2017':>15s} {'2018～':>15s} {'2020～':>15s}")
    series = {}
    for lab, names in CONF:
        for h in ((0.0,) if not names else (0.0, 0.5, 1.0)):
            r = mr + (build(names, h) if names else 0)
            series[(lab, h)] = r
            cells = [f"{a:6.1%}／{m:6.1%}" for a, m in (R50.seg(r, lo, hi) for _, lo, hi in R50.SEGS)]
            L.append(f"{lab:16s} {h:4.1f} " + "  ".join(cells))
    L.append("")

    L.append("三、最痛的時候（修正版）")
    for key in [("主策略", 0.0), ("三強 P＋V＋D", 0.0), ("全部（現行）", 0.0), ("全部（現行）", 0.5)]:
        s = R48.stress(series[key])
        L.append(f"  {key[0]}（h={key[1]}）：最大回檔 {s['mdd']:.1%}（谷底 {s['mdd_d']}）｜最差日 {s['day']:.1%}（{s['day_d']}）｜"
                 f"最差 5 日 {s['w5']:.1%}（{s['w5_d']} 起）｜最差 21 日 {s['w21']:.1%}（{s['w21_d']} 起）｜"
                 f"最差年 {s['yr']:.1%}（{s['yr_d']}）、虧損 {s['neg']}／{s['nyr']} 年｜最長沒創新高 {s['uw']:.1f} 年（{s['uw_d']}）")
    L.append("")

    L.append("四、區塊拔靴 20 年（63 日一塊、2,000 條；每列同一組抽樣）")
    L.append(f"{'配置':22s} {'回檔>30%':>8s} {'>40%':>6s} {'>50%':>6s} {'回檔中位':>8s} {'年化中位':>8s} {'年化 5%':>8s} {'前5年虧損':>9s}")
    for key in [("主策略", 0.0), ("三強 P＋V＋D", 0.0), ("全部（現行）", 0.0), ("全部（現行）", 0.5), ("全部（現行）", 1.0)]:
        mdd, cagr, five = R48.boot(series[key], np.random.default_rng(2051))
        L.append(f"{key[0] + f'（h={key[1]}）':22s} {np.mean(mdd < -0.3):8.0%} {np.mean(mdd < -0.4):6.0%} {np.mean(mdd < -0.5):6.0%} "
                 f"{np.median(mdd):8.1%} {np.median(cagr):8.1%} {np.percentile(cagr, 5):8.1%} {np.mean(five < 1):9.0%}")
    L.append("")

    L.append("五、換成金額（每 100 萬；全部（現行））")
    for h in (0.0, 0.5):
        s = R48.stress(series[("全部（現行）", h)])
        L.append(f"  h={h}：最差一天 {s['day'] * 100:.1f} 萬、最差 5 天 {s['w5'] * 100:.1f} 萬、最差一個月 {s['w21'] * 100:.1f} 萬、"
                 f"最差一年 {s['yr'] * 100:.1f} 萬、從高點最多跌掉 {s['mdd'] * 100:.1f} 萬")
    L.append("")
    L.append("限制：逐日市價用加權漲跌近似台指期；主策略 00631L 用模型價；D-001 日內順勢未納入")
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2051_壓力測試修正版.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
