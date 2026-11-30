"""研究 2003（session D 稽核，接 2001）：加碼規則 P／D／V 參數同時擾動（挑選偏誤）＋成本敏感度
配置沿用研究 407／411：主策略 v3 1.7x（固定不動）＋P 1x＋D 0.5x＋V 1x（P 固定 1 倍，不含 C2 分級）
擾動（300 組，同時抖）：
  P 夜盤門檻 1.5～2.5%、S&P 門檻 1.5～2.5%
  D 背離門檻 -8～-12%、抱 4～6 天
  V 量倍數 1.3～1.7、抱 8～12 天、停損 3～7%
看「加碼帶來的年化增量」（全部 − 主策略）分布、現行參數排名、三段（2002–2012／2013～／2020～）
成本：研究 148 的 P 每筆只扣 3 點（來回），V／D 用 trade() 扣 2×3＝6 點；這裡另跑統一 6 點、10 點（每邊 5 點＝微台實際滑價上限）
"""
import contextlib
import io
import os
import random
import sys
from datetime import datetime, timedelta

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
with contextlib.redirect_stdout(io.StringIO()):
    import research_407_實際配置長歷史 as R  # noqa: E402
R175, R205, R148 = R.R175, R.R205, R.R148
R139, R138, bt = R175.R139, R175.R138, R175.bt
dates, day, night, near = R.dates, R.day, R.night, R.near
D, idx, main, yrs = R.D, R.idx, R.main, R.yrs
ds = R.ds
n = len(ds)
bi = {d: k for k, d in enumerate(R138.DAYS)}
st = np.array([R138.ST[bi[d]] for d in ds])
US = R148.R144.us("GSPC.json")

# P 的原始資料：每個交易日的夜盤報酬 nr、前一個美股日報酬 u、隔天開盤出的點數
PROWS = []
for k in range(1, len(dates) - 1):
    d, pd_, d1 = dates[k], dates[k - 1], dates[k + 1]
    m = near[pd_]
    b, b1 = day[d].get(m), day[d1].get(m)
    if not (b and b1):
        continue
    nb = night[d].get(m)
    nr = (nb[3] / nb[0] - 1) if nb and nb[4] >= 1000 else None
    u = None
    for back in range(1, 5):
        kk = (datetime.fromisoformat(d) - timedelta(days=back)).strftime("%Y-%m-%d")
        if kk in US:
            u = US[kk]
            break
    PROWS.append((d, nr, u, b1[0] - b[0], b[0]))

# V 的訊號強度：成交金額 ÷ 20 日均，且收黑
VRATIO = np.zeros(n)
for k, d in enumerate(ds):
    i = bi[d]
    amts = [R139.AMT.get(R138.DAYS[j]) for j in range(i - 20, i)]
    amts = [a for a in amts if a]
    a0 = R139.AMT.get(d)
    if a0 and len(amts) >= 16 and bt.PX[i] < bt.PX[i - 1]:
        VRATIO[k] = a0 / (sum(amts) / len(amts))
GAP = np.array([R205.GAP.get(d, np.nan) for d in ds])


def p_add(nth=0.02, uth=0.02, cost_rt=3.0):
    out = np.zeros(len(D))
    for d, nr, u, pts, e in PROWS:
        if (nr is not None and nr <= -nth) or (u is not None and u <= -uth):
            if d in idx and idx[d] + 1 < len(D):
                out[idx[d] + 1] += (pts - cost_rt) / e
    return out


def with_cost(side):
    R175.COST = side  # trade() 讀模組常數
    return side


def d_add(gth=-0.10, hold=5):
    out = np.zeros(len(D))
    k = 0
    while k < n - 2:
        if GAP[k] <= gth:
            j = k + 1
            last = min(j + hold - 1, n - 1)
            r = R175.trade(day, night, ds, j, near[ds[k]], (last, "close"), None)
            if ds[last] in idx:
                out[idx[ds[last]]] += 0.5 * r
            k = last + 1
        else:
            k += 1
    return out


def v_add(kv=1.5, hold=10, stop=0.05):
    out = np.zeros(len(D))
    k = 0
    while k < n - 2:
        if VRATIO[k] >= kv and st[k] == 1:
            j = k + 1
            last = j
            for h in range(hold):
                last = min(j + h, n - 1)
                if st[last] == 0:
                    break
            r = R175.trade(day, night, ds, j, near[ds[k]], (last, "close"), stop)
            if ds[last] in idx:
                out[idx[ds[last]]] += 1.0 * r
            k = last + 1
        else:
            k += 1
    return out


def stats(r):
    eq = np.cumprod(1 + r)
    cg = eq[-1] ** (bt.TD / len(r)) - 1
    mdd = (eq / np.maximum.accumulate(eq) - 1).min()
    seg = []
    for lo, hi in (("2002", "2013"), ("2013", "2099"), ("2020", "2099")):
        m = (yrs >= lo) & (yrs < hi)
        x = np.cumprod(1 + r[m])
        seg.append(x[-1] ** (bt.TD / m.sum()) - 1)
    return cg, mdd, seg


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def main_():
    L = []
    m0 = stats(main)
    with_cost(3.0)
    base_r = main + p_add() + d_add() + v_add()
    b = stats(base_r)
    L.append(f"主策略 1.7x：{m0[0]:.1%}／{m0[1]:.1%}｜前 {m0[2][0]:.1%} 後 {m0[2][1]:.1%} 2020～ {m0[2][2]:.1%}")
    L.append(f"現行 P+D+V：{b[0]:.1%}／{b[1]:.1%}｜前 {b[2][0]:.1%} 後 {b[2][1]:.1%} 2020～ {b[2][2]:.1%}（研究 411：35.2%／-28.5%）")
    inc0 = [b[0] - m0[0]] + [b[2][k] - m0[2][k] for k in range(3)]
    L.append("現行增量：全期 " + "／".join(f"{x:+.1%}" for x in inc0) + "（全期／前段／後段／2020～）")

    # 成本敏感度
    L.append("\n成本敏感度（P、D、V 全部統一）：")
    for side, lab in ((3.0, "每邊 3 點（V/D 現行；P 現行只扣來回 3 點）"), (5.0, "每邊 5 點"), (10.0, "每邊 10 點")):
        with_cost(side)
        r = main + p_add(cost_rt=2 * side) + d_add() + v_add()
        s = stats(r)
        L.append(f"  {lab:28s} {s[0]:.1%}／{s[1]:.1%}｜增量 {s[0] - m0[0]:+.1%}｜2020～ {s[2][2]:.1%}")
    with_cost(3.0)

    # 同時擾動
    rnd = random.Random(2003)
    incs, mdds, rows = [], [], []
    for _ in range(300):
        kw = dict(nth=rnd.uniform(0.015, 0.025), uth=rnd.uniform(0.015, 0.025), gth=rnd.uniform(-0.12, -0.08),
                  dh=rnd.randint(4, 6), kv=rnd.uniform(1.3, 1.7), vh=rnd.randint(8, 12), stop=rnd.uniform(0.03, 0.07))
        r = main + p_add(kw["nth"], kw["uth"]) + d_add(kw["gth"], kw["dh"]) + v_add(kw["kv"], kw["vh"], kw["stop"])
        s = stats(r)
        inc = [s[0] - m0[0]] + [s[2][k] - m0[2][k] for k in range(3)]
        incs.append(inc)
        mdds.append(s[1])
        rows.append((kw, inc))
    L.append("\n300 組同時擾動，加碼增量（分位 5／25／50／75／95%）與現行排名：")
    for k, nm in enumerate(("全期", "前段 2002–2012", "後段 2013～", "2020～")):
        xs = [x[k] for x in incs]
        L.append(f"  {nm:14s} " + "／".join(f"{q(xs, p):+.1%}" for p in (0.05, 0.25, 0.5, 0.75, 0.95))
                 + f"｜現行 {inc0[k]:+.1%} 勝過 {np.mean([x < inc0[k] for x in xs]):.0%}")
    L.append(f"  回檔：" + "／".join(f"{q(mdds, p):.1%}" for p in (0.05, 0.25, 0.5, 0.75, 0.95)) + f"｜現行 {b[1]:.1%}")
    L.append(f"  增量 > 0 的比例：全期 {np.mean([x[0] > 0 for x in incs]):.0%}、2020～ {np.mean([x[3] > 0 for x in incs]):.0%}")
    out = "研究 2003：加碼規則 P／D／V 同時擾動＋成本敏感度（主策略 v3 1.7x 固定）\n\n" + "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2003_加碼規則同時擾動與成本.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main_()
