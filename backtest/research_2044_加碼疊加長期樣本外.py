"""研究 2044（session D，使用者 12/13 指定；起因：文章「大跌換正二」回測——近年樣本會誤判）：
現行全部加碼照現行倍數疊在主策略上，拉長到 1998～，看 1998–2017 樣本外、2018～、全期，與 2000–2002、2008 兩段崩跌

主策略：strategy_v3（1.7x＝85% 00631L 模型價；另報 2x）。1998-07～2001 沒有融資資料 → 該段主策略不含融資過熱濾網（DEV 缺值＝不過熱）
加碼（全部用台指期真實日／夜盤價，研究 175 的 trade()；年底／春節照研究 263 用加權收盤；每筆記在出場日＝研究 407 的簡化）：
  P 恐慌隔天做多：夜盤或 S&P 前一晚跌 ≥2%（夜盤 2017-05 起；之前只有 S&P）→ 當天開盤進、隔天開盤出；
    倍數 C2：前一天台指 VIX 近 3 日中位 <25 → 主策略在場 1x／空手 0；25～35 → 1x；≥35 → 1.5x；
    台指 VIX 缺（2001-12 前）改用加權 20 日實現波動 23%／36%
  D 台美背離：加權 20 日 − S&P 20 日 ≤ -10% → 隔天開盤 0.5x，抱到第 5 個交易日收盤；持有中不重複
  V 爆量收黑：主策略在場、成交金額 ≥20 日均 1.5 倍且收黑 → 隔天開盤 1x，抱 10 天，5% 停損，主策略出場一起平
  F 外資雙指標：主策略在場、未平倉 z 與交易淨額 z 都 >1.5、排除結算日 → 隔天開盤 0.5x 抱 5 天（**資料只有 2018-06～**，之前缺）
  年底：12 月最後交易日前 3 個交易日收盤進 0.5x，1 月第 5 個交易日收盤出
  春節不抱過年：封關日前 3 個交易日收盤進 0.5x，封關日收盤出
上限 D-002：進場當天主策略在場時，期貨合計名目 ≤0.9x（先到先做；同一天依 V、F、D、年底、春節、P 的順序分配）
未納入：D-001 日內順勢（需要 1 分 K，2010 前沒有）、獨立短線
用法：python3 backtest/research_2044_加碼疊加長期樣本外.py
"""
import contextlib
import csv
import datetime as dtm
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


R2003 = load("r2003", "research_2003_加碼規則同時擾動與成本.py")
R175, R205, R138 = R2003.R175, R2003.R205, R2003.R138
R141 = R175.R141
V = load("v3", "strategy_v3.py")
bt = V.bt
R175.COST = 3.0
dates, day, night, near = R2003.dates, R2003.day, R2003.night, R2003.near
ds = R2003.ds                      # 台指期有資料、且在 bt.DAYS 的交易日（1998-07～）
n = len(ds)
st = R2003.st                      # 主策略狀態（當天收盤判斷後；實際持有＝前一天的值）
bi = {d: k for k, d in enumerate(bt.DAYS)}
START = ds[0]
END = bt.DAYS[-1]

# ---- 主策略每日報酬（以 ds 為日曆；ds 與 bt.DAYS 在 1998-07 後相同的話直接對齊）----
_ib = [bi[d] for d in ds]


def main_returns(lev):
    _, _, e = V.run(START, END, lev=lev, curve=True)
    e = np.asarray(e)
    i0 = bi[START]
    full = np.r_[0.0, e[1:] / e[:-1] - 1]          # bt.DAYS[i0:]
    return np.array([full[i - i0] for i in _ib])


YRS = np.array([d[:4] for d in ds])
PX = np.array([bt.PX[i] for i in _ib])

# ---- 訊號 ----
PRET = {}                                         # P：d 開盤進、隔天開盤出（扣 3 點）的報酬
PSIG = np.zeros(n, bool)
kof = {d: k for k, d in enumerate(ds)}
for d, nr, u, pts, e in R2003.PROWS:
    if d in kof:
        PRET[kof[d]] = (pts - 3.0) / e
        PSIG[kof[d]] = (nr is not None and nr <= -0.02) or (u is not None and u <= -0.02)
GAP = R2003.GAP
VR = R2003.VRATIO
VSIG = VR >= 1.5
_fset = {t["d"] for t in R141.build() if t["fsig"]}
FSIG = np.array([d in _fset for d in ds])
F_START = min(_fset)

# 台指 VIX（前一天的近 3 日中位）與加權 20 日實現波動備援
_vx = {r["date"]: float(r["vix"]) for r in csv.DictReader(open(os.path.join(HERE, "vixtwn.csv")))}
VIX = np.array([_vx.get(d, np.nan) for d in ds])
_lr = np.r_[np.nan, np.log(PX[1:] / PX[:-1])]
RV = np.array([np.nanstd(_lr[k - 19:k + 1]) * np.sqrt(bt.TD) if k >= 20 else np.nan for k in range(n)])


def vix_level(k):
    """回傳 (等級 0=<25、1=25～35、2=≥35, 來源)；用 k 之前（前一天以前）的資料"""
    w = VIX[max(0, k - 3):k]
    w = w[~np.isnan(w)]
    if len(w):
        v = float(np.median(w))
        return (0 if v < 25 else 1 if v < 35 else 2), "VIX"
    r = RV[k - 1] if k >= 1 else np.nan
    if np.isnan(r):
        return 1, "none"
    return (0 if r < 0.23 else 1 if r < 0.36 else 2), "RV"


LEVEL = np.array([vix_level(k)[0] for k in range(n)])
LSRC = np.array([vix_level(k)[1] for k in range(n)])


def p_size(k, level=None):
    lv = LEVEL[k] if level is None else level
    instate = k >= 1 and st[k - 1] == 1
    return (1.0 if instate else 0.0) if lv == 0 else 1.0 if lv == 1 else 1.5


# 年底／春節錨點
def anchors():
    lun, ye = [], []
    for k in range(n - 1):
        a, b = dtm.date.fromisoformat(ds[k]), dtm.date.fromisoformat(ds[k + 1])
        if (b - a).days >= 6 and a.month in (1, 2):
            lun.append(k)
        if a.month == 12 and b.year > a.year:
            ye.append(k)
    return lun, ye


LUN, YE = anchors()


# ---- 交易清單：(名稱, 進場決策日 k, 進場 j, 出場 last, 目標倍數, 每 1x 報酬) ----
def tr_fut(j, k, last, stop):
    return R175.trade(day, night, ds, j, near[ds[k]], (last, "close"), stop)


def trades_D(sig=None, size=0.5, hold=5):
    sig = (GAP <= -0.10) if sig is None else sig
    out, k = [], 0
    while k < n - 2:
        if sig[k]:
            j = k + 1
            last = min(j + hold - 1, n - 1)
            out.append(("D", k, j, last, size, tr_fut(j, k, last, None)))
            k = last + 1
        else:
            k += 1
    return out


def trades_inpos(name, sig, size, hold, stop):
    out, k = [], 0
    while k < n - 2:
        if sig[k] and st[k] == 1:
            j = k + 1
            last = j
            for h in range(hold):
                last = min(j + h, n - 1)
                if st[last] == 0:
                    break
            out.append((name, k, j, last, size, tr_fut(j, k, last, stop)))
            k = last + 1
        else:
            k += 1
    return out


def trades_V(sig=None):
    return trades_inpos("V", VSIG if sig is None else sig, 1.0, 10, 0.05)


def trades_F(sig=None):
    return trades_inpos("F", FSIG if sig is None else sig, 0.5, 5, None)


def trades_P(sig=None, sizer=p_size):
    sig = PSIG if sig is None else sig
    out = []
    for k in np.where(sig)[0]:
        if k in PRET and k + 1 < n:
            out.append(("P", k - 1, k, k + 1, sizer(k), PRET[k]))  # 決策＝前一天收盤後；記在隔天
    return out


def trades_cal(name, ks, a_off, b_off, size=0.5):
    out = []
    for k in ks:
        a, b = k + a_off, k + b_off
        if a < 1 or b >= n:
            continue
        r = PX[b] / PX[a] - 1 - 2 * 3.0 / PX[a]
        out.append((name, a, a + 1, b, size, r))   # a 收盤進：持有期間 a+1..b
    return out


def trades_YE(ks=None):
    return trades_cal("年底", YE if ks is None else ks, -3, 5)


def trades_LUN(ks=None):
    return trades_cal("春節", LUN if ks is None else ks, -3, 0)


CAPLOG = []
ORDER = {"V": 0, "F": 1, "D": 2, "年底": 3, "春節": 4, "P": 5}


def allocate(trades, cap=0.9):
    """D-002：進場決策日主策略在場 → 期貨合計 ≤cap（先到先做）。回傳 [(名稱, j, last, 實際倍數, r)]"""
    expo = np.zeros(n + 2)
    out = []
    CAPLOG.clear()
    for nm, k, j, last, size, r in sorted(trades, key=lambda t: (t[2], ORDER[t[0]])):
        s = size
        if cap is not None and st[max(k, 0)] == 1:
            room = cap - expo[j:last + 1].max()
            s = max(0.0, min(size, room))
            if size > 0 and s < size - 1e-9:
                CAPLOG.append((nm, ds[j], size, s))
        if s > 0:
            expo[j:last + 1] += s
            out.append((nm, j, last, s, r))
    return out, expo[:n]


def overlay(alloc, names=None):
    add = np.zeros(n)
    for nm, j, last, s, r in alloc:
        if names is None or nm in names:
            add[last] += s * r
    return add


def all_trades():
    return trades_P() + trades_D() + trades_V() + trades_F() + trades_YE() + trades_LUN()


def seg_stats(r, lo, hi):
    m = (np.array(ds) >= lo) & (np.array(ds) < hi)
    x = np.cumprod(1 + r[m])
    ann = x[-1] ** (bt.TD / m.sum()) - 1
    mdd = (x / np.maximum.accumulate(x) - 1).min()
    return ann, mdd, x[-1] - 1, m


SEGS = [("全期 1998-07～", "1998", "2099"), ("1998–2017（樣本外）", "1998", "2018"), ("2018～（多數規則的發現期）", "2018", "2099"),
        ("2002～（研究 411 可比）", "2002", "2099")]
CRASH = [("2000–2002 科技泡沫", "2000-01-01", "2003-01-01"), ("2008 金融海嘯（2007-11～2009-03）", "2007-11-01", "2009-04-01"),
         ("2008 曆年", "2008-01-01", "2009-01-01")]


def main_():
    tr = all_trades()
    alloc, expo = allocate(tr)
    alloc_nocap, _ = allocate(tr, cap=None)
    L = ["研究 2044：現行加碼疊加的長期樣本外（1998-07～；台指期真實價；D-002 0.9x 上限）", ""]
    L.append(f"資料：台指期 {ds[0]}～{ds[-1]}；P 夜盤 2017-05 起（之前只用 S&P）；F 只有 {F_START} 起；台指 VIX 2001-12 起（之前 RV 備援 {np.sum(LSRC[np.where(PSIG)[0]] == 'RV')} 筆）")
    L.append("主策略 1998-07～2001 無融資資料 → 不含融資過熱濾網")
    cnt = {}
    for nm, j, last, s, r in alloc:
        cnt.setdefault(nm, []).append((s, r, ds[j]))
    L.append("各加碼筆數（上限後實際有做）：" + "、".join(f"{k} {len(v)} 筆（1998–2017 {sum(1 for x in v if x[2] < '2018')}）" for k, v in cnt.items()))
    L.append("")
    for lev in (1.7, 2.0):
        mr = main_returns(lev)
        full = mr + overlay(alloc)
        nocap = mr + overlay(alloc_nocap)
        L.append(f"=== 主策略 {lev}x ===")
        L.append(f"{'期間':28s} {'只有主策略':>18s} {'＋全部加碼(上限)':>18s} {'＋全部(不設上限)':>18s}  加碼增量")
        for lab, lo, hi in SEGS:
            a = seg_stats(mr, lo, hi)
            b = seg_stats(full, lo, hi)
            c = seg_stats(nocap, lo, hi)
            L.append(f"{lab:28s} {a[0]:7.1%}／{a[1]:6.1%}   {b[0]:7.1%}／{b[1]:6.1%}   {c[0]:7.1%}／{c[1]:6.1%}  {b[0] - a[0]:+.1%}")
        L.append("崩跌段（段內累積報酬／段內最大回檔；加碼損益＝各規則每筆×倍數加總，占資金）")
        for lab, lo, hi in CRASH:
            a = seg_stats(mr, lo, hi)
            b = seg_stats(full, lo, hi)
            m = a[3]
            per = []
            for nm in ORDER:
                x = overlay(alloc, {nm})[m]
                nz = int(np.sum(x != 0))
                if nz:
                    per.append(f"{nm} {x.sum():+.1%}（{nz} 筆）")
            L.append(f"  {lab}：主策略 {a[2]:+.1%}／{a[1]:.1%} → 全部 {b[2]:+.1%}／{b[1]:.1%}｜" + "、".join(per))
        # 逐規則增量（全期／樣本外／2018～）
        L.append("逐規則單獨加上去的年化增量（全期／1998–2017／2018～）")
        for nm in ORDER:
            x = mr + overlay(alloc, {nm})
            row = []
            for lab, lo, hi in SEGS[:3]:
                row.append(f"{seg_stats(x, lo, hi)[0] - seg_stats(mr, lo, hi)[0]:+.1%}")
            v = cnt.get(nm, [])
            rr = np.array([r for s, r, d in v])
            r1 = np.array([r for s, r, d in v if d < "2018"])
            r2 = np.array([r for s, r, d in v if d >= "2018"])
            def f(a):
                return f"{a.mean():+.2%}（{len(a)}）" if len(a) else "—"
            L.append(f"  {nm:4s} " + "／".join(row) + f"｜每筆(1x) 1998–2017 {f(r1)}、2018～ {f(r2)}")
        # 逐年
        yr = sorted(set(YRS))
        L.append("逐年（主策略 → 全部）：" + "  ".join(f"{y}:{np.prod(1 + mr[YRS == y]) - 1:+.0%}→{np.prod(1 + full[YRS == y]) - 1:+.0%}" for y in yr))
        # 最差滾動 5 日加碼合計
        ov = overlay(alloc)
        w5 = np.convolve(ov, np.ones(5), "valid")
        k5 = int(np.argmin(w5))
        L.append(f"加碼部分最差滾動 5 日合計 {w5[k5]:+.1%}（{ds[k5]}～{ds[k5 + 4]}）；最差單日（全部）{full.min():+.1%}（{ds[int(np.argmin(full))]}）")
        L.append("")
    allocate(tr)
    blk = [c for c in CAPLOG if c[3] == 0]
    shr = [c for c in CAPLOG if c[3] > 0]
    by = {}
    for c in CAPLOG:
        by[c[0]] = by.get(c[0], 0) + 1
    L.append(f"D-002 0.9x 上限（主策略在場時）：擋掉 {len(blk)} 筆、縮小 {len(shr)} 筆；依規則 " + "、".join(f"{k} {v}" for k, v in by.items()))
    L.append(f"P 因 C2（VIX<25 且主策略空手）倍數 0 不做：{sum(1 for t in tr if t[0] == 'P' and t[4] == 0)} 筆；P 1.5x（VIX≥35）{sum(1 for t in tr if t[0] == 'P' and t[4] == 1.5)} 筆")
    L.append("注意：加碼損益記在出場日（研究 407 的簡化），V 抱 10 天期間的盤中浮虧不會反映在回檔，回檔略為低估；最差單日為多筆同日出場合計")
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2044_加碼疊加長期樣本外.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main_()
