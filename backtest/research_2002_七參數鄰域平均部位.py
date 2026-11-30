"""研究 2002（session D，接研究 2001）：七參數鄰域「平均部位」
2001 發現 v3 落在鄰域頂端（未來合理預期約鄰域中位）。研究 28 的參數平均是舊版（無融資濾網）、9 組。
這裡：從 2001 同樣的鄰域抽 K 組（含 v3），每天目標曝險＝K 組「在場比例」× 2x（其餘現金），只持有一檔 00631L（調整股數，不是 K 份部位）
比較：v3、鄰域中位（單組）、平均部位 K＝10／25／50；也看「抽到不同 K 組」的分散（20 次重抽）
成本：曝險變動 × 0.25%（與 bt 相同）；部位變動小於 0.1x 不調整（避免天天小額交易）
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("r2001", os.path.join(HERE, "research_2001_主策略七參數同時擾動.py"))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
V, bt = R.V, R.bt


def exposure(ma_n=60, band_n=0.01, ma_x=80, band_x=0.025, th=0.175, zth=2.0, reentry=0.125):
    """每天收盤後「生效中」的曝險（0 或 2），與 R.run 同一狀態機：訊號隔天收盤成交"""
    MN, MX = R.sma(ma_n), R.sma(ma_x)
    state, heat_out, cur, pend = 0, False, 0.0, None
    out = [0.0] * V.N
    for i in range(V.N):
        if pend is not None:
            cur, pend = pend, None
        out[i] = cur
        if i < 260:
            continue
        hot = V.hot_at(i, th, zth)
        if not V.WE[i]:
            if state == 1 and hot:
                state, heat_out = 0, True
                if cur != 0:
                    pend = 0.0
            continue
        p = V.PX[i]
        above = p >= MX[i] * (1 - band_x)
        if state == 0:
            if heat_out and not above:
                heat_out = False
            cooled = V.DEV[i] is None or (V.DEV[i] < reentry and V.Z[i] <= zth)
            if (p > MN[i] * (1 + band_n) and not hot) or (heat_out and cooled and above):
                state, heat_out = 1, False
        elif hot:
            state, heat_out = 0, True
        elif not above:
            state, heat_out = 0, False
        t = 2.0 if state else 0.0
        if t != cur:
            pend = t
    return out


def run_exp(exp, start, end, real=False, min_step=0.1):
    """exp[i]＝第 i 天收盤後持有的目標曝險（0～2）；i 天報酬用 i-1 天收盤後的持有"""
    r1 = V.R1R if real else bt.R1
    r2 = V.R2R if real else bt.R2
    i0 = next(i for i, x in enumerate(V.DAYS) if x >= start)
    i1 = max(i for i, x in enumerate(V.DAYS) if x <= end)
    eq = peak = 1.0
    mdd, cur, turn = 0.0, exp[i0], 0.0
    for i in range(i0 + 1, i1 + 1):
        w = cur / 2  # 2x 部位權重，其餘現金
        eq *= 1 + w * r2[i] + (1 - w) * bt.RC
        tgt = exp[i]
        if abs(tgt - cur) >= min_step or (tgt in (0.0, 2.0) and tgt != cur):
            eq *= 1 - bt.COST * abs(tgt - cur)
            turn += abs(tgt - cur)
            cur = tgt
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    yrs = (i1 - i0) / bt.TD
    return eq ** (1 / yrs) - 1, mdd, turn / yrs


def draw(rnd):
    th = rnd.uniform(0.13, 0.22)
    return dict(ma_n=rnd.randint(45, 75), band_n=rnd.uniform(0, 0.02), ma_x=rnd.randint(60, 100),
                band_x=rnd.uniform(0.0125, 0.0375), th=th, zth=rnd.uniform(1.5, 2.5),
                reentry=min(rnd.uniform(0.09, 0.16), th - 0.01))


def fmt(exp):
    rs = [run_exp(exp, a, b) for a, b in R.PER] + [run_exp(exp, *R.REAL, real=True)]
    return rs


def line(name, rs):
    return f"{name:14s}" + " | ".join(f"{c:.1%}/{m:.1%}" for c, m, _ in rs) + f" | 換手 {rs[0][2]:.1f}x/年"


def main():
    v3 = exposure()
    rv3 = fmt(v3)
    # 自我檢查：曝險版 v3 與 strategy_v3 引擎差在 min_step（0/2 跳動一定成交），應一致
    ref = V.run(*R.PER[0])
    print(f"自我檢查 v3 全期 引擎 {ref[0]:.2%}/{ref[1]:.2%} vs 曝險版 {rv3[0][0]:.2%}/{rv3[0][1]:.2%}")
    print("欄位：全期 2002– | 前段 –2012 | 後段 2013– | 00631L 真實 2015-09–（年化/最大回檔）")
    print(line("v3", rv3))
    rnd = random.Random(2002)
    pool = [draw(rnd) for _ in range(400)]
    exps = [exposure(**kw) for kw in pool]
    single = [fmt(e) for e in exps[:200]]
    med = [(sorted(s[k][0] for s in single)[100], sorted(s[k][1] for s in single)[100], 0) for k in range(4)]
    print(line("鄰域單組中位", med))
    for K in (10, 25, 50, 100):
        res = []
        for rep in range(20):
            pick = random.Random(rep * 1000 + K).sample(range(400), K - 1)
            avg = [(v3[i] + sum(exps[j][i] for j in pick)) / K for i in range(V.N)]
            res.append(fmt(avg))
        mid = [(sorted(r[k][0] for r in res)[10], sorted(r[k][1] for r in res)[10], sorted(r[k][2] for r in res)[10]) for k in range(4)]
        lo = [min(r[k][1] for r in res) for k in range(4)]
        print(line(f"平均 K={K}（中位）", mid) + "｜20 次重抽最差回檔 " + "／".join(f"{x:.1%}" for x in lo))


if __name__ == "__main__":
    main()
