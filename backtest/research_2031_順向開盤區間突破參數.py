"""研究 2031：順向開盤區間突破（ORB）參數優化，防過度擬合（session D，接研究 2030，使用者追問）

資料：加權 1 分 K 2010～2026（近似台指期日盤；開盤用 09:05）；台指期真實 1 分 K 37 天只做方向抽驗
參數格點（432 組 × 方向 3 種＝1,296 欄）
- 區間 N：5／10／15／30／45／60 分（09:05 起）
- 進場確認：收盤破區間就進／延後 1 分收盤進／收盤需超過區間 0.2×寬度才進
- 初始停損：區間另一側／區間中點／進場價反向 0.5×區間寬／無
- 移動停利：無／從進場後最佳收盤回落 1×區間寬就出
- 出場時間：11:00／12:30／13:25
- 方向：多空都做／只做多（破高）／只做空（破低）
濾網（技術面，套在選出的規則上）：前一日漲跌、開盤跳空、區間寬 ÷ ATR20、加權相對 MA20
成本：期貨 5 點／筆（停損或移動停利出場再 +2 點滑價）
防過度擬合
1. 樣本內 2010～2017 挑、樣本外 2018～2026 驗
2. 逐年 walk-forward：每年只用之前的年份挑最好一組（依每筆期望 或 t 值，樣本內至少 300 筆）
3. 全格點最好一組的 White reality check（以日為單位、20 日區塊拔靴 1,000 次、去平均後取最大）
4. 濾網用環狀平移（只平移條件序列）200 次＋家族最小 p 值法
用法：python -X utf8 backtest/research_2031_順向開盤區間突破參數.py
"""
import csv
import gzip
import io
import itertools
import os
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "taiex_1min")
FUT_PTS, EXTRA = 5.0, 2.0
OPEN = 9 * 60 + 5
NS = (5, 10, 15, 30, 45, 60)
CONFIRMS = ("收盤破", "延後1分", "破0.2寬")
STOPS = ("另一側", "中點", "0.5寬", "無")
TRAILS = ("無", "回落1寬")
EXITS = ((11 * 60, "11:00"), (12 * 60 + 30, "12:30"), (13 * 60 + 25, "13:25"))
SIDES = ("多空", "只多", "只空")
CFGS = list(itertools.product(range(len(NS)), range(len(CONFIRMS)), range(len(STOPS)), range(len(TRAILS)), range(len(EXITS))))


def tmin(t):
    return int(t[:2]) * 60 + int(t[3:5])


def load_taiex():
    days = defaultdict(list)
    for fn in sorted(os.listdir(DIR)):
        if fn.endswith(".csv.gz"):
            for r in csv.DictReader(io.TextIOWrapper(gzip.open(os.path.join(DIR, fn)), encoding="utf-8")):
                days[r["date"]].append((tmin(r["time"]), float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
    out = []
    for d in sorted(days):
        a = np.array(sorted(days[d]))
        if len(a) < 200 or a[0, 0] > OPEN or a[-1, 0] < 13 * 60 + 25:
            continue
        out.append((d, a))
    return out


def load_tx():
    days = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(HERE, "tx_1min.csv"), encoding="utf-8")):
        if r["session"] == "day":
            days[r["trade_day"]].append((tmin(r["ts"][11:16]), float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
    return [(d, np.array(sorted(v))) for d, v in sorted(days.items()) if len(v) >= 250]


def sim(a, i, s, stop, trail, ix):
    """第 i 根收盤進場，方向 s；stop 初始停損價（None 無）；trail 回落距離（None 無）；ix 收盤出。回傳 (點數, 是否被停)"""
    e = a[i, 4]
    if ix <= i:
        return None
    o, h, l, c = a[i + 1:ix + 1, 1], a[i + 1:ix + 1, 2], a[i + 1:ix + 1, 3], a[i + 1:ix + 1, 4]
    n = len(c)
    if s == 1:
        lev = np.full(n, -np.inf if stop is None else stop)
        if trail is not None:
            best = np.maximum.accumulate(np.concatenate(([e], c[:-1])))
            lev = np.maximum(lev, best - trail)
        hit = l <= lev
    else:
        lev = np.full(n, np.inf if stop is None else stop)
        if trail is not None:
            best = np.minimum.accumulate(np.concatenate(([e], c[:-1])))
            lev = np.minimum(lev, best + trail)
        hit = h >= lev
    if hit.any():
        j = int(np.argmax(hit))
        x = min(o[j], lev[j]) if s == 1 else max(o[j], lev[j])
        return s * (x - e), True
    return s * (c[-1] - e), False


def day_trades(a, open_t=OPEN, exits=EXITS):
    """回傳 {cfg: (s, net_pct)}，cfg 為 CFGS 的元素"""
    t = a[:, 0]
    out = {}
    ixs = [np.searchsorted(t, x, side="right") - 1 for x, _ in exits]
    i0 = np.searchsorted(t, open_t)
    for ni, N in enumerate(NS):
        i1 = np.searchsorted(t, open_t + N)
        if i1 >= ixs[0] or i1 <= i0:
            continue
        hi, lo = a[i0:i1, 2].max(), a[i0:i1, 3].min()
        R = hi - lo
        if R <= 0:
            continue
        cl = a[i1:ixs[0], 4]
        for ci in range(len(CONFIRMS)):
            buf = 0.2 * R if ci == 2 else 0.0
            up, dn = cl > hi + buf, cl < lo - buf
            k_up = int(np.argmax(up)) if up.any() else 10 ** 9
            k_dn = int(np.argmax(dn)) if dn.any() else 10 ** 9
            if k_up == k_dn == 10 ** 9:
                continue
            s = 1 if k_up < k_dn else -1
            i = i1 + min(k_up, k_dn) + (1 if ci == 1 else 0)
            e = a[i, 4]
            for si, sn in enumerate(STOPS):
                if sn == "另一側":
                    stop = lo if s == 1 else hi
                elif sn == "中點":
                    stop = (hi + lo) / 2
                elif sn == "0.5寬":
                    stop = e - s * 0.5 * R
                else:
                    stop = None
                if stop is not None and (e - stop) * s <= 0:
                    stop = e - s * 0.5 * R
                for ti in range(len(TRAILS)):
                    trail = R if ti == 1 else None
                    for xi, ix in enumerate(ixs):
                        r = sim(a, i, s, stop, trail, ix)
                        if r is None:
                            continue
                        pts, st = r
                        out[(ni, ci, si, ti, xi)] = (s, (pts - FUT_PTS - (EXTRA if st else 0)) / e, pts - FUT_PTS - (EXTRA if st else 0))
    return out


def build_matrix(days):
    D = len(days)
    M = np.full((D, len(CFGS) * 3), np.nan)
    PTS = np.full((D, len(CFGS)), np.nan)
    col = {c: k for k, c in enumerate(CFGS)}
    for di, (d, a) in enumerate(days):
        for c, (s, v, p) in day_trades(a).items():
            k = col[c]
            M[di, k * 3] = v
            M[di, k * 3 + (1 if s == 1 else 2)] = v
            PTS[di, k] = p
    return M, PTS


def name(j):
    c = CFGS[j // 3]
    return f"N{NS[c[0]]}/{CONFIRMS[c[1]]}/停損{STOPS[c[2]]}/移動{TRAILS[c[3]]}/{EXITS[c[4]][1]}出/{SIDES[j % 3]}"


def colstats(M, rows):
    X = M[rows]
    n = np.sum(~np.isnan(X), axis=0)
    mean = np.nanmean(X, axis=0)
    sd = np.nanstd(X, axis=0, ddof=1)
    t = mean / (sd / np.sqrt(np.maximum(n, 1)))
    win = np.nanmean(np.where(np.isnan(X), np.nan, X > 0), axis=0)
    return n, mean, t, win


def line(M, rows, j, lab=""):
    v = M[rows, j]
    v = v[~np.isnan(v)]
    if len(v) < 2:
        return f"  {lab} 樣本不足"
    w, l = v[v > 0], v[v <= 0]
    pay = w.mean() / -l.mean() if len(w) and len(l) else float("nan")
    t = v.mean() / (v.std(ddof=1) / np.sqrt(len(v)))
    return f"  {lab}{len(v):5d} 筆 勝率 {np.mean(v > 0):.1%} 賺賠比 {pay:.2f} 每筆 {v.mean():+.3%} t {t:+.1f}"


def reality_check(M, rows, nboot=1000, block=20, rng=None):
    """White RC：每欄的日報酬（沒交易＝0）；統計量＝max 平均；區塊拔靴去平均"""
    X = np.nan_to_num(M[rows])
    T = len(X)
    mu = X.mean(axis=0)
    stat = mu.max()
    mx = np.empty(nboot)
    nb = int(np.ceil(T / block))
    for b in range(nboot):
        st = rng.integers(0, T, nb)
        idx = (st[:, None] + np.arange(block)[None, :]).ravel()[:T] % T
        mx[b] = (X[idx].mean(axis=0) - mu).max()
    return stat, (1 + np.sum(mx >= stat)) / (1 + nboot), int(mu.argmax())


def daily_features(days):
    """前一日漲跌、跳空、區間寬(15 分)÷ATR20、相對 MA20；都只用當天 09:20 以前或前一天資料"""
    closes = np.array([a[np.searchsorted(a[:, 0], 13 * 60 + 30, side="right") - 1, 4] for _, a in days])
    rngs = np.array([a[:, 2].max() - a[:, 3].min() for _, a in days])
    F = defaultdict(lambda: np.full(len(days), np.nan))
    for k, (d, a) in enumerate(days):
        if k < 21:
            continue
        o = a[np.searchsorted(a[:, 0], OPEN), 4]
        i0, i1 = np.searchsorted(a[:, 0], OPEN), np.searchsorted(a[:, 0], OPEN + 15)
        R15 = a[i0:i1, 2].max() - a[i0:i1, 3].min()
        atr = rngs[k - 20:k].mean()
        F["前一日漲跌%"][k] = closes[k - 1] / closes[k - 2] - 1
        F["跳空%"][k] = o / closes[k - 1] - 1
        F["區間15寬÷ATR20"][k] = R15 / atr
        F["前收÷MA20-1"][k] = closes[k - 1] / closes[k - 21:k - 1].mean() - 1
    return F


def shift_test(v, cond, rng, nshift=200):
    """v：基準規則每日淨報酬（nan＝沒交易）；cond：布林條件序列；只平移條件。回傳 (條件下每筆, 條件外每筆, 筆數, 雙尾 p)"""
    ok = ~np.isnan(v)
    def stat(c):
        a, b = v[ok & c], v[ok & ~c]
        return (a.mean() if len(a) else 0) - (b.mean() if len(b) else 0)
    s0 = stat(cond)
    T = len(v)
    sims = np.array([stat(np.roll(cond, int(rng.integers(60, T - 60)))) for _ in range(nshift)])
    p = (1 + np.sum(np.abs(sims) >= abs(s0))) / (1 + nshift)
    return v[ok & cond].mean(), v[ok & ~cond].mean(), int(np.sum(ok & cond)), p, sims


def main():
    rng = np.random.default_rng(2031)
    days = load_taiex()
    dates = np.array([d for d, _ in days])
    yrs = np.array([int(d[:4]) for d in dates])
    M, PTS = build_matrix(days)
    L = []
    P = L.append
    P("研究 2031：順向開盤區間突破（ORB）參數優化，防過度擬合")
    P(f"加權 1 分 K {dates[0]}～{dates[-1]}，{len(days)} 天；{len(CFGS)} 組 × 3 方向＝{M.shape[1]} 欄；期貨成本 5 點（停損／移動停利出場 +2）")
    P("")
    allr = np.arange(len(days))
    IS, OOS = yrs <= 2017, yrs >= 2018
    n, mean, t, win = colstats(M, allr)
    base = CFGS.index((2, 0, 0, 0, 2)) * 3
    P("━━ 1. 基準：研究 2030 的經典順向（N15／收盤破／停損另一側／13:25 出／多空都做） ━━")
    P(line(M, allr, base, "全期 ") + "｜" + line(M, np.where(IS)[0], base, "10–17 ").strip() + "｜" + line(M, np.where(OOS)[0], base, "18–26 ").strip())
    P("")
    P("━━ 2. 全格點分布（全期每筆期貨淨，至少 300 筆） ━━")
    ok = n >= 300
    P(f"欄數 {ok.sum()}：每筆為正 {np.sum(mean[ok] > 0)} 欄（{np.mean(mean[ok] > 0):.0%}）；中位 {np.median(mean[ok]):+.3%}；最好 {mean[ok].max():+.3%}；t>2 的 {np.sum(t[ok] > 2)} 欄、t>3 的 {np.sum(t[ok] > 3)} 欄")
    P("各參數的平均（所有其他參數平均掉，全期每筆淨）：")
    cfgarr = np.array([CFGS[j // 3] for j in range(M.shape[1])])
    sidearr = np.arange(M.shape[1]) % 3
    for lab, k, names in (("區間 N", 0, NS), ("確認", 1, CONFIRMS), ("停損", 2, STOPS), ("移動停利", 3, TRAILS), ("出場", 4, [x[1] for x in EXITS])):
        P(f"  {lab}：" + "  ".join(f"{nm} {np.mean(mean[ok & (cfgarr[:, k] == v)]):+.3%}" for v, nm in enumerate(names)))
    P("  方向：" + "  ".join(f"{nm} {np.mean(mean[ok & (sidearr == v)]):+.3%}" for v, nm in enumerate(SIDES)))
    P("全期前 10 名（事後挑，會高估）：")
    order = np.argsort(-np.where(ok, mean, -9))
    for j in order[:10]:
        P(f"  {name(j):55s}" + line(M, allr, j).strip())
    P("")

    P("━━ 3. 樣本內 2010–2017 挑 → 樣本外 2018–2026 ━━")
    ni, mi, ti_, _ = colstats(M, np.where(IS)[0])
    no, mo, to, _ = colstats(M, np.where(OOS)[0])
    okis = ni >= 300
    for crit, sc in (("每筆期望", mi), ("t 值", ti_)):
        oi = np.argsort(-np.where(okis, sc, -9))[:10]
        P(f"依樣本內{crit}挑前 10：樣本內平均 {np.mean(mi[oi]):+.3%} → 樣本外平均 {np.nanmean(mo[oi]):+.3%}（樣本外為正 {np.sum(mo[oi] > 0)}/10）")
        for j in oi[:5]:
            P(f"  {name(j):55s} 內 {mi[j]:+.3%}（{ni[j]}）→ 外 {mo[j]:+.3%}（{no[j]}，t {to[j]:+.1f}）")
    rk = np.corrcoef(np.argsort(np.argsort(mi[okis])), np.argsort(np.argsort(np.nan_to_num(mo[okis]))))[0, 1]
    P(f"樣本內 vs 樣本外每筆期望的排名相關（Spearman）{rk:+.2f}；全部欄樣本外平均 {np.nanmean(mo[okis]):+.3%}、為正 {np.mean(mo[okis] > 0):.0%}")
    P("")

    P("━━ 4. 逐年 walk-forward（每年只用之前年份挑 1 組，2013 起） ━━")
    wf_out = {}
    for crit in ("每筆期望", "t 值"):
        seq, picks = [], []
        for Y in range(2013, 2027):
            past = np.where(yrs < Y)[0]
            npst, mp, tp, _ = colstats(M, past)
            sc = np.where(npst >= 300, mp if crit == "每筆期望" else tp, -9)
            j = int(np.argmax(sc))
            cur = np.where(yrs == Y)[0]
            v = M[cur, j]
            seq.append(v[~np.isnan(v)])
            picks.append((Y, j, np.nanmean(v), np.sum(~np.isnan(v))))
        allv = np.concatenate(seq)
        tt = allv.mean() / (allv.std(ddof=1) / np.sqrt(len(allv)))
        wf_out[crit] = allv
        P(f"挑法：樣本內{crit}最大 → 樣本外 {len(allv)} 筆、勝率 {np.mean(allv > 0):.1%}、每筆 {allv.mean():+.3%}、t {tt:+.1f}；為正年份 {sum(1 for p in picks if p[2] > 0)}/{len(picks)}")
        for Y, j, m_, c_ in picks:
            P(f"  {Y} 選 {name(j):55s} 當年 {m_:+.3%}（{c_} 筆）")
    bwf = M[yrs >= 2013, base]
    bwf = bwf[~np.isnan(bwf)]
    P(f"對照：基準經典順向同期 2013～ {len(bwf)} 筆、每筆 {bwf.mean():+.3%}")
    P("")

    P("━━ 5. 全格點 White reality check（全期，最好一欄是否只是挑出來的運氣） ━━")
    stat, p, j = reality_check(M, allr, rng=rng)
    P(f"最好一欄 {name(j)}：日平均 {stat:+.4%}（每筆 {mean[j]:+.3%}）→ RC p {p:.3f}")
    stat2, p2, j2 = reality_check(M, np.where(OOS)[0], rng=rng)
    P(f"只看 2018～：最好 {name(j2)} 日平均 {stat2:+.4%} → RC p {p2:.3f}")
    P("")

    P("━━ 6. 技術濾網（套在基準經典順向；只平移條件 200 次；家族＝最小 p） ━━")
    F = daily_features(days)
    v = M[:, base]
    conds = []
    for fn, f in F.items():
        valid = ~np.isnan(f)
        q = np.nanpercentile(f, [33.3, 66.7])
        conds += [(f"{fn} 低 1/3", valid & (f <= q[0])), (f"{fn} 高 1/3", valid & (f >= q[1]))]
        if fn in ("前一日漲跌%", "跳空%", "前收÷MA20-1"):
            conds += [(f"{fn} 與突破同向", None), (f"{fn} 與突破反向", None)]
    side = np.where(~np.isnan(M[:, base + 1]), 1, np.where(~np.isnan(M[:, base + 2]), -1, 0))
    res, allsims = [], []
    for nm, c in conds:
        if c is None:
            fn = nm.split(" ")[0]
            f = np.nan_to_num(F[fn])
            c = (np.sign(f) == side) if "同向" in nm else (np.sign(f) == -side)
            c = c & (side != 0)
        a_, b_, cnt, pp, sims = shift_test(v, c, rng)
        res.append((nm, a_, b_, cnt, pp))
        allsims.append(sims)
    minp = min(r[4] for r in res)
    # 家族：每次平移取各條件 |差| 的最大
    for nm, a_, b_, cnt, pp in res:
        P(f"  {nm:24s} 條件內 {cnt:5d} 筆 每筆 {a_:+.3%}｜條件外 {b_:+.3%}｜平移 p {pp:.3f}")
    P(f"  最小 p {minp:.3f}；{len(res)} 個條件 Bonferroni ≈ {min(1, minp * len(res)):.2f}")
    # 條件在樣本內外是否一致
    P("  前 3 個（依 p）樣本內／外：")
    for nm, a_, b_, cnt, pp in sorted(res, key=lambda r: r[4])[:3]:
        c = dict(conds).get(nm)
        if c is None:
            fn = nm.split(" ")[0]
            f = np.nan_to_num(F[fn])
            c = ((np.sign(f) == side) if "同向" in nm else (np.sign(f) == -side)) & (side != 0)
        ok_ = ~np.isnan(v)
        P(f"    {nm}：10–17 {np.mean(v[ok_ & c & IS]):+.3%}（{np.sum(ok_ & c & IS)}）｜18–26 {np.mean(v[ok_ & c & OOS]):+.3%}（{np.sum(ok_ & c & OOS)}）")
    P("")

    P("━━ 7. 「只空」是突破訊號，還是只是日盤本來偏空？（同成本 5 點，13:25 出、無停損） ━━")
    for N in (15, 30):
        always, same_day_end, brk = [], [], []
        jcol = CFGS.index((NS.index(N), 0, 3, 0, 2)) * 3 + 2  # 收盤破／無停損／13:25／只空
        for k, (d, a) in enumerate(days):
            t = a[:, 0]
            ie = np.searchsorted(t, OPEN + N) - 1
            ix = np.searchsorted(t, 13 * 60 + 25, side="right") - 1
            r = -(a[ix, 4] - a[ie, 4]) - FUT_PTS
            always.append(r / a[ie, 4])
            if not np.isnan(M[k, jcol]):
                same_day_end.append(r / a[ie, 4])
                brk.append(M[k, jcol])
        always, same_day_end, brk = map(np.array, (always, same_day_end, brk))
        P(f"  N{N}：每天區間結束就做空 {always.mean():+.3%}（{len(always)} 天）｜（事後知道會破低、不可交易的參考）破低那些天在區間結束就空 {same_day_end.mean():+.3%}｜等破低才空 {brk.mean():+.3%}（{len(brk)} 筆）")
        for lab, rows in (("10–17", IS), ("18–26", OOS)):
            P(f"     {lab}：每天空 {np.mean(np.array(always)[rows]):+.3%}")
    P("")

    P("━━ 8. 台指期真實 1 分 K 37 天抽驗（08:45 起算；樣本極小） ━━")
    tx = load_tx()
    exits_tx = ((11 * 60, "11:00"), (12 * 60 + 30, "12:30"), (13 * 60 + 40, "13:40"))
    pick_cols = [base] + [int(order[0])]
    for j in pick_cols:
        c = CFGS[j // 3]
        vals = []
        for d, a in tx:
            r = day_trades(a, open_t=8 * 60 + 45, exits=exits_tx).get(c)
            if r and (j % 3 == 0 or (j % 3 == 1 and r[0] == 1) or (j % 3 == 2 and r[0] == -1)):
                vals.append(r[1])
        vals = np.array(vals)
        if len(vals):
            P(f"  {name(j):55s} {len(vals)} 筆 勝率 {np.mean(vals > 0):.0%} 每筆 {vals.mean():+.3%}")
    txt = "\n".join(L)
    print(txt)
    open(os.path.join(HERE, "結果_研究2031_順向開盤區間突破參數.txt"), "w", encoding="utf-8").write(txt + "\n")


if __name__ == "__main__":
    main()
