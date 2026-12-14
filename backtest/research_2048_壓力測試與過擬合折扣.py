"""研究 2048（session D，使用者 12/14 指定）：壓力測試＋過度擬合折扣
問題：(1) 現行配置歷史上最痛的時候有多痛（日／週／月／年、最長多久沒創新高）？
     (2) 研究已做兩千多題，加碼的優勢很可能被高估。若真實優勢只剩一半、或根本是零，結果變怎樣？
     (3) 20 年長度的未來路徑，回檔超過 40%／50% 的機率？
做法：沿用研究 2044 引擎（1998-07～，台指期真實價，主策略 1.7x，D-002 0.9x 上限）
  配置：主策略／三強（P＋V＋D）／全部
  折扣：每一筆加碼報酬減掉「該規則全期每筆平均 × h」，h＝0（原樣）、0.5（優勢剩一半）、1（優勢歸零，只剩雜訊與成本）
       ——只扣平均、保留每筆的波動，所以折扣後的回檔仍反映加碼帶來的額外風險
  區塊拔靴：以 63 個交易日為一塊，從 1998-07～ 的每日報酬重抽 20 年（5,040 天）2,000 條路徑
限制：加碼損益記在出場日（研究 407 的簡化），V 抱 10 天中的浮虧不進回檔 → 回檔略低估；D-001 日內順勢未納入
用法：python -X utf8 backtest/research_2048_壓力測試與過擬合折扣.py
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
ds, n, TD = E.ds, E.n, E.bt.TD
DSA = np.array(ds)
FNS = {"P": E.trades_P, "V": E.trades_V, "D": E.trades_D, "年底": E.trades_YE, "春節": E.trades_LUN, "F": E.trades_F}
CONF = [("主策略", []), ("三強 P＋V＋D", ["P", "V", "D"]), ("全部（現行）", list(FNS))]


def build(names, h):
    tr = []
    for nm in names:
        tr += FNS[nm]()
    alloc, _ = E.allocate(tr)
    means = {}
    for nm, j, last, s, r in alloc:
        means.setdefault(nm, []).append(r)
    means = {k: float(np.mean(v)) for k, v in means.items()}
    adj = [(nm, j, last, s, r - h * means[nm]) for nm, j, last, s, r in alloc]
    return E.overlay(adj)


def stress(r):
    eq = np.cumprod(1 + r)
    dd = eq / np.maximum.accumulate(eq) - 1
    # 最長不創新高（交易日）
    peak = np.maximum.accumulate(eq)
    longest, cur, start, best = 0, 0, 0, (0, 0)
    for k in range(len(eq)):
        if eq[k] < peak[k] - 1e-12:
            if cur == 0:
                start = k
            cur += 1
            if cur > longest:
                longest, best = cur, (start, k)
        else:
            cur = 0
    w5 = np.convolve(np.log1p(r), np.ones(5), "valid")
    w21 = np.convolve(np.log1p(r), np.ones(21), "valid")
    yrs = sorted(set(E.YRS))
    yr = np.array([np.prod(1 + r[E.YRS == y]) - 1 for y in yrs])
    return {
        "mdd": dd.min(), "mdd_d": ds[int(np.argmin(dd))],
        "day": r.min(), "day_d": ds[int(np.argmin(r))],
        "w5": np.expm1(w5.min()), "w5_d": ds[int(np.argmin(w5))],
        "w21": np.expm1(w21.min()), "w21_d": ds[int(np.argmin(w21))],
        "yr": yr.min(), "yr_d": yrs[int(np.argmin(yr))], "neg": int((yr < 0).sum()), "nyr": len(yr),
        "uw": longest / TD, "uw_d": f"{ds[best[0]]}～{ds[best[1]]}",
    }


def boot(r, rng, paths=2000, length=5040, blk=63):
    nb = length // blk
    starts = rng.integers(0, len(r) - blk, size=(paths, nb))
    idx = (starts[:, :, None] + np.arange(blk)[None, None, :]).reshape(paths, -1)
    x = r[idx]
    eq = np.cumprod(1 + x, axis=1)
    mdd = (eq / np.maximum.accumulate(eq, axis=1) - 1).min(axis=1)
    cagr = eq[:, -1] ** (TD / length) - 1
    # 任 5 年（1260 天）期末虧損的機率：每條路徑取第一個 5 年
    five = eq[:, 1259]
    return mdd, cagr, five


def main():
    rng = np.random.default_rng(2048)
    mr = E.main_returns(1.7)
    L = ["研究 2048：壓力測試＋過度擬合折扣（1998-07～，台指期真實價，主策略 1.7x＝85% 00631L，D-002 0.9x 上限）", ""]
    L.append("一、過度擬合折扣：加碼每筆扣掉「該規則平均 × h」（年化／最大回檔）")
    L.append(f"{'配置':16s} {'h':>4s} {'全期':>15s} {'1998–2017':>15s} {'2018～':>15s}")
    series = {}
    for lab, names in CONF:
        for h in ((0.0,) if not names else (0.0, 0.5, 1.0)):
            r = mr + (build(names, h) if names else 0)
            series[(lab, h)] = r
            cells = []
            for _, lo, hi in E.SEGS[:3]:
                a, m, _, _ = E.seg_stats(r, lo, hi)
                cells.append(f"{a:6.1%}／{m:6.1%}")
            L.append(f"{lab:16s} {h:4.1f} " + "  ".join(cells))
    L.append("（h＝0.5：優勢只剩一半；h＝1：加碼完全沒有優勢、只剩波動與成本）")
    L.append("")
    L.append("二、歷史最痛的時候（h＝0；log 累計後換回報酬）")
    for key in [("主策略", 0.0), ("三強 P＋V＋D", 0.0), ("全部（現行）", 0.0), ("全部（現行）", 0.5)]:
        s = stress(series[key])
        L.append(f"  {key[0]}（h={key[1]}）：最大回檔 {s['mdd']:.1%}（谷底 {s['mdd_d']}）｜最差日 {s['day']:.1%}（{s['day_d']}）｜"
                 f"最差 5 日 {s['w5']:.1%}（{s['w5_d']} 起）｜最差 21 日 {s['w21']:.1%}（{s['w21_d']} 起）｜"
                 f"最差年 {s['yr']:.1%}（{s['yr_d']}）、虧損 {s['neg']}／{s['nyr']} 年｜最長沒創新高 {s['uw']:.1f} 年（{s['uw_d']}）")
    L.append("")
    L.append("三、區塊拔靴 20 年路徑（63 日一塊，2,000 條）")
    L.append(f"{'配置':22s} {'回檔>30%':>8s} {'>40%':>6s} {'>50%':>6s} {'回檔中位':>8s} {'年化中位':>8s} {'年化 5%':>8s} {'前5年虧損':>9s}")
    for key in [("主策略", 0.0), ("三強 P＋V＋D", 0.0), ("全部（現行）", 0.0), ("全部（現行）", 0.5), ("全部（現行）", 1.0)]:
        mdd, cagr, five = boot(series[key], rng)
        L.append(f"{key[0] + f'（h={key[1]}）':22s} {np.mean(mdd < -0.3):8.0%} {np.mean(mdd < -0.4):6.0%} {np.mean(mdd < -0.5):6.0%} "
                 f"{np.median(mdd):8.1%} {np.median(cagr):8.1%} {np.percentile(cagr, 5):8.1%} {np.mean(five < 1):9.0%}")
    L.append("")
    L.append("四、換成金額（每 100 萬資金；全部（現行），h＝0 與 h＝0.5）")
    for h in (0.0, 0.5):
        s = stress(series[("全部（現行）", h)])
        L.append(f"  h={h}：最差一天 {s['day'] * 100:.1f} 萬、最差 5 天 {s['w5'] * 100:.1f} 萬、最差一個月 {s['w21'] * 100:.1f} 萬、"
                 f"最差一年 {s['yr'] * 100:.1f} 萬、從高點最多跌掉 {s['mdd'] * 100:.1f} 萬")
    L.append("  （期貨保證金：主策略在場時加碼上限 0.9x、15% 現金放期貨帳戶，最差單日 -7% 時剩 8.7%，見 D-002）")
    L.append("")
    L.append("限制：加碼損益記在出場日，V 抱 10 天中的浮虧不進回檔，回檔略低估；拔靴假設 1998～2026 的行情型態會重現；D-001 未納入")
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2048_壓力測試與過擬合折扣.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
