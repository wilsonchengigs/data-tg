"""研究 2047（session D，使用者 12/14 指定「實盤追蹤、簡化、壓力測試都做」）：規則簡化
問題：加碼規則越來越多，執行負擔與過度擬合風險都在增加。只留證據最強的幾條，會少多少？
做法：沿用研究 2044 引擎（1998-07～，台指期真實價，主策略 1.7x＝85% 00631L，D-002 0.9x 上限）
  逐步加入：主策略 → ＋P → ＋V → ＋D（三條逐年 t ≥3，研究 740）→ ＋年底＋春節 → ＋F（全部）
  另看「拿掉某一條」的損失（leave-one-out）
  每個配置報 全期／1998–2017（樣本外）／2018～ 的年化與最大回檔，以及平均每年要下單的次數（進場＋出場各算一次）
未納入：D-001 日內順勢（需要 1 分 K，2010 前沒有）；再平衡提醒（不是加碼）
用法：python -X utf8 backtest/research_2047_規則簡化.py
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


E = load("r2044", "research_2044_加碼疊加長期樣本外.py")
ds, n = E.ds, E.n
YEARS = (len(ds) / E.bt.TD)

ALL = {"P": E.trades_P, "V": E.trades_V, "D": E.trades_D, "年底": E.trades_YE, "春節": E.trades_LUN, "F": E.trades_F}


def run(names, mr):
    tr = []
    for nm in names:
        tr += ALL[nm]()
    alloc, _ = E.allocate(tr)
    r = mr + E.overlay(alloc)
    nt = len(alloc)
    return r, nt


def row(lab, r, nt, base=None):
    cells = []
    for _, lo, hi in E.SEGS[:3]:
        a, m, _, _ = E.seg_stats(r, lo, hi)
        cells.append(f"{a:6.1%}／{m:6.1%}")
    s = f"{lab:24s} " + "   ".join(cells) + f"   {nt / YEARS * 2:5.1f}"
    if base is not None:
        s += f"   {E.seg_stats(r, '1998', '2099')[0] - base:+.1%}"
    return s


def main():
    mr = E.main_returns(1.7)
    # 主策略本身每年動作：進出場次數
    st = E.st
    flips = int(np.sum(np.abs(np.diff(st)) > 0))
    L = ["研究 2047：規則簡化——只留證據最強的加碼會少多少（1998-07～，台指期真實價，主策略 1.7x，D-002 0.9x 上限）", ""]
    L.append(f"主策略本身平均每年進出 {flips / YEARS:.1f} 次（不含融資過熱每日檢查）")
    L.append("")
    L.append(f"{'配置':24s} {'全期 年化／回檔':>17s}   {'1998–2017':>15s}   {'2018～':>15s}   每年下單   全期增量")
    steps = [("主策略", []), ("＋P", ["P"]), ("＋P＋V", ["P", "V"]), ("＋P＋V＋D（三強）", ["P", "V", "D"]),
             ("＋年底＋春節", ["P", "V", "D", "年底", "春節"]), ("＋F（全部，現行）", ["P", "V", "D", "年底", "春節", "F"])]
    base = E.seg_stats(mr, "1998", "2099")[0]
    res = {}
    for lab, names in steps:
        r, nt = run(names, mr) if names else (mr, 0)
        res[lab] = r
        L.append(row(lab, r, nt, base))
    L.append("")
    full_names = ["P", "V", "D", "年底", "春節", "F"]
    rf, ntf = run(full_names, mr)
    af = {k: E.seg_stats(rf, lo, hi) for k, lo, hi in [("全", "1998", "2099"), ("前", "1998", "2018"), ("後", "2018", "2099")]}
    L.append("拿掉一條（相對全部；負數＝拿掉會少賺；回檔變化）")
    for nm in full_names:
        r, nt = run([x for x in full_names if x != nm], mr)
        out = []
        for k, lo, hi in [("全", "1998", "2099"), ("前", "1998", "2018"), ("後", "2018", "2099")]:
            a = E.seg_stats(r, lo, hi)
            out.append(f"{k} {a[0] - af[k][0]:+.1%}（回檔 {a[1] - af[k][1]:+.1%}）")
        L.append(f"  拿掉 {nm:4s} " + "、".join(out) + f"｜每年少下單 {(ntf - nt) / YEARS * 2:.1f} 次")
    L.append("")
    # 三強 vs 全部 逐年差
    r3 = res["＋P＋V＋D（三強）"]
    yrs = sorted(set(E.YRS))
    d = [np.prod(1 + rf[E.YRS == y]) - np.prod(1 + r3[E.YRS == y]) for y in yrs]
    d = np.array(d)
    L.append(f"全部 − 三強 逐年差：平均 {d.mean():+.1%}、正 {int((d > 0).sum())}／負 {int((d < 0).sum())} 年、t {d.mean() / (d.std(ddof=1) / np.sqrt(len(d))):.1f}；"
             f"最差年 {d.min():+.1%}（{yrs[int(np.argmin(d))]}）")
    L.append("註：年化數字是指數＋台指期回測，含研究過程的挑選偏誤，實際預期要打折（見研究 2048 的折扣情境）")
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2047_規則簡化.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
