"""研究 2027：用凱利公式找美股最佳槓桿（使用者 12/03 指定）

資料：^SP500TR（S&P500 報酬指數，含息，1988 起）、^NDX（那斯達克 100 價格指數，1985 起，不含息）、
     ^IRX（13 週美國國庫券殖利率，當無風險利率／借款利率）。
槓桿模擬：每日再平衡（同 SSO／QLD 的做法）
    r_L = L*r - (L-1)*(rf + 借款加碼) - 費用（L>1 才收）
    借款加碼 0.5%/年、L>1 時管理費 0.9%/年（≈ 槓桿 ETF 內扣）；L<1 的剩餘部位放國庫券。
凱利：f* = argmax E[log(1 + rf + f*(r - rf))]（對每日報酬做格點搜尋），
     並與連續近似 f ≈ (μ - rf)/σ² 對照。
策略：
  A. 買進持有，固定槓桿 L
  B. 200 日線濾網：收盤在 200 日線上 → 槓桿 L，否則國庫券
  C. 波動目標動態凱利：L_t = k * μ̂ / σ̂_t²（σ̂ 用過去 N 日實現波動、μ̂ 用至今為止的擴張平均超額報酬，
     不偷看未來），k＝凱利比例（1、1/2、1/4），上限 3 倍
  D. B＋C 合併
驗收：全期／前段（~2007-06）／後段、最大回檔 < 50%、鄰近參數。拔靴法與逐步前進放在 2027b。
"""
import json
import math
import os
import sys
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
NY = timezone(timedelta(hours=-5))
SPREAD = 0.005
FEE = 0.009
TD = 252


def load(name):
    r = json.load(open(os.path.join(HERE, name + ".json")))
    q = r["indicators"]["quote"][0]
    adj = r["indicators"].get("adjclose", [{}])[0].get("adjclose") or q["close"]
    out = {}
    for t, c, a in zip(r["timestamp"], q["close"], adj):
        if c is None or a is None or c <= 0:
            continue
        out[datetime.fromtimestamp(t, NY).strftime("%Y-%m-%d")] = a
    return out


def build(idx_name, start="1988-01-04"):
    px = load(idx_name)
    irx = load("IRX")
    dates = sorted(d for d in px if d >= start)
    # 200 日線需要前面的資料：用全部價格算
    all_d = sorted(px)
    pos = {d: i for i, d in enumerate(all_d)}
    closes = [px[d] for d in all_d]
    last_rf = 0.05
    rows = []
    for i in range(1, len(dates)):
        d0, d1 = dates[i - 1], dates[i]
        r = px[d1] / px[d0] - 1
        y = irx.get(d0)
        if y is not None and 0 <= y < 25:
            last_rf = y / 100
        rf = last_rf / TD
        j = pos[d0]
        ma = sum(closes[j - 199:j + 1]) / 200 if j >= 199 else None
        rows.append((d1, r, rf, px[d0], ma))
    return rows


def lev_ret(L, r, rf):
    if L <= 1:
        return L * r + (1 - L) * rf
    return L * r - (L - 1) * (rf + SPREAD / TD) - FEE / TD


def stats(rets, dates):
    w, peak, mdd, logs = 1.0, 1.0, 0.0, 0.0
    for x in rets:
        if x <= -1:
            return dict(cagr=-1.0, mdd=1.0, sharpe=0.0, ruin=True)
        w *= 1 + x
        logs += math.log1p(x)
        peak = max(peak, w)
        mdd = max(mdd, 1 - w / peak)
    yrs = len(rets) / TD
    cagr = math.exp(logs / yrs) - 1
    m = sum(rets) / len(rets)
    sd = math.sqrt(sum((x - m) ** 2 for x in rets) / len(rets))
    return dict(cagr=cagr, mdd=mdd, sharpe=(m / sd * math.sqrt(TD)) if sd else 0, ruin=False)


def kelly_grid(r_list, rf_list, lo=0.0, hi=6.0, step=0.05):
    best, bestL = -1e9, 0
    curve = []
    L = lo
    while L <= hi + 1e-9:
        s = 0.0
        ok = True
        for r, rf in zip(r_list, rf_list):
            x = lev_ret(L, r, rf)
            if x <= -1:
                ok = False
                break
            s += math.log1p(x)
        g = s / len(r_list) * TD if ok else -9
        curve.append((round(L, 2), g))
        if g > best:
            best, bestL = g, L
        L += step
    return round(bestL, 2), best, curve


def kelly_cont(r_list, rf_list):
    ex = [r - rf for r, rf in zip(r_list, rf_list)]
    m = sum(ex) / len(ex)
    v = sum((x - m) ** 2 for x in ex) / len(ex)
    return m / v


def fmt(s):
    if s.get("ruin"):
        return "  破產"
    return f"年化 {s['cagr']*100:6.2f}%  最大回檔 {s['mdd']*100:5.1f}%  Sharpe {s['sharpe']:.2f}"


def periods(rows):
    mid = "2007-06-30"
    return {"全期": rows, "前段": [x for x in rows if x[0] <= mid], "後段": [x for x in rows if x[0] > mid]}


def strat_static(rows, L, ma_filter=False):
    out = []
    for d, r, rf, p0, ma in rows:
        if ma_filter and (ma is None or p0 < ma):
            out.append(rf)
        else:
            out.append(lev_ret(L, r, rf))
    return out


def strat_voltarget(rows, k, N=60, cap=3.0, ma_filter=False, mu_fixed=None):
    out, levs = [], []
    hist = []
    ex_sum, ex_n = 0.0, 0
    for i, (d, r, rf, p0, ma) in enumerate(rows):
        if len(hist) >= N:
            win = hist[-N:]
            m = sum(win) / N
            var = sum((x - m) ** 2 for x in win) / N
            mu = mu_fixed / TD if mu_fixed is not None else (ex_sum / ex_n if ex_n > 250 else 0.0002)
            L = max(0.0, min(cap, k * mu / var)) if var > 0 else 0
        else:
            L = 1.0
        if ma_filter and (ma is None or p0 < ma):
            L = 0.0
        levs.append(L)
        out.append(lev_ret(L, r, rf))
        hist.append(r)
        ex_sum += r - rf
        ex_n += 1
    return out, sum(levs) / len(levs)


def main():
    lines = []
    P = lambda *a: (print(*a), lines.append(" ".join(str(x) for x in a)))
    for name in ["SP500TR", "NDX"]:
        rows = build(name)
        P(f"\n==================== {name}（{rows[0][0]} ~ {rows[-1][0]}，{len(rows)} 日）====================")
        if name == "NDX":
            P("（NDX 是價格指數、不含股息，約少 0.7～1%/年）")

        P("\n【1】凱利最佳槓桿（買進持有，每日再平衡，含借款加碼與費用）")
        for pn, pr in periods(rows).items():
            rl = [x[1] for x in pr]; rfl = [x[2] for x in pr]
            Lg, g, _ = kelly_grid(rl, rfl)
            Lc = kelly_cont(rl, rfl)
            P(f"  {pn}：格點凱利 L*={Lg:.2f}（對數成長 {g*100:.2f}%/年）；連續近似 (μ-rf)/σ²={Lc:.2f}")

        P("\n【2】A. 買進持有，固定槓桿")
        for L in [0.5, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0]:
            seg = []
            for pn, pr in periods(rows).items():
                s = stats(strat_static(pr, L), [x[0] for x in pr])
                seg.append(f"{pn} {fmt(s)}")
            P(f"  L={L:<4} " + " ｜ ".join(seg))

        P("\n【3】B. 200 日線濾網＋固定槓桿")
        for L in [1.0, 1.5, 2.0, 2.5, 3.0]:
            seg = []
            for pn, pr in periods(rows).items():
                s = stats(strat_static(pr, L, True), None)
                seg.append(f"{pn} {fmt(s)}")
            P(f"  L={L:<4} " + " ｜ ".join(seg))
        rl = [x for x in strat_static(rows, 1.0, True)]
        # 200 日線在場時段的凱利
        on = [(x[1], x[2]) for x in rows if x[4] is not None and x[3] >= x[4]]
        Lg, g, _ = kelly_grid([a for a, b in on], [b for a, b in on])
        P(f"  200 日線上方時段的凱利 L*={Lg:.2f}（在場比例 {len(on)/len(rows)*100:.0f}%）")

        P("\n【4】C. 波動目標動態凱利 L_t = k·μ̂/σ̂²（上限 3 倍，μ̂ 擴張平均不偷看）")
        for N in [20, 60, 120]:
            for k in [1.0, 0.5, 0.25]:
                seg = []
                avgL = 0
                for pn, pr in periods(rows).items():
                    o, aL = strat_voltarget(rows, k, N)  # 全期跑完再切段，避免前段暖機重算
                    idx = {x[0]: i for i, x in enumerate(rows)}
                    sub = [o[idx[x[0]]] for x in pr]
                    s = stats(sub, None)
                    if pn == "全期":
                        avgL = aL
                    seg.append(f"{pn} {fmt(s)}")
                P(f"  N={N:<3} k={k:<4} 平均槓桿 {avgL:.2f} ｜ " + " ｜ ".join(seg))

        P("\n【5】D. 200 日線＋波動目標動態凱利")
        for N in [20, 60]:
            for k in [1.0, 0.5, 0.25]:
                o, aL = strat_voltarget(rows, k, N, ma_filter=True)
                idx = {x[0]: i for i, x in enumerate(rows)}
                seg = []
                for pn, pr in periods(rows).items():
                    s = stats([o[idx[x[0]]] for x in pr], None)
                    seg.append(f"{pn} {fmt(s)}")
                P(f"  N={N:<3} k={k:<4} 平均槓桿 {aL:.2f} ｜ " + " ｜ ".join(seg))

    open(os.path.join(HERE, "結果_研究2027_美股凱利槓桿.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
