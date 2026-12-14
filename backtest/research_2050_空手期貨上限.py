"""研究 2050（session D，接 2048 待決候選）：主策略空手時，期貨加碼合計名目要不要設上限
起因：研究 2048 最差單日 -15.5% 在 2026-11-23（主策略空手時 P 1.5x＋D 0.5x 同天出場）；D-002 只限在場時 ≤0.9x，空手沒有上限
做法：沿用研究 2044 引擎（1998-07～，台指期真實價，主策略 1.7x，在場 D-002 0.9x）
  空手上限 cap_flat：不設／2.5／2.0／1.5／1.0x；進場決策日主策略空手時，期貨合計名目 ≤ cap_flat（先到先做，同日順序 V、F、D、年底、春節、P）
  逐日市價近似：2044 把每筆損益記在出場日，同時持有的虧損會擠在一天、也會漏掉持有中的浮虧。
    這裡把每筆攤到持有期間：每天記「倍數 × 加權當天漲跌」，最後一天補上與實際成交報酬的差額 → 同時持有的部位會在同一天一起虧
  另做過度擬合折扣 h＝0.5（每筆扣掉該規則平均的一半）與區塊拔靴（63 日一塊、20 年、1,000 條）
判斷：屬風險類修改（決策紀錄第 7 條）——看歷史最壞情況少虧多少、代價（年化少多少）是否明確且小
用法：python -X utf8 backtest/research_2050_空手期貨上限.py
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
ds, n, st, PX, TD = E.ds, E.n, E.st, E.PX, E.bt.TD
DSA = np.array(ds)
IR = np.r_[0.0, PX[1:] / PX[:-1] - 1]          # 加權每日漲跌（逐日市價近似用）
CAPS = [None, 2.0, 1.5, 1.0, 0.9]


def occ_end(nm, last):
    """持有到哪一天收盤：P 在 last 當天開盤就出場，不佔 last 這天（2044 的 allocate 把它算進去，連續 P 會被誤當成同時持有）"""
    return last - 1 if nm == "P" else last


def allocate(trades, cap_in=0.9, cap_flat=None, fix=True):
    """回傳 (配置清單, 每日名目曝險, 被縮小或擋掉的紀錄)；決策日在場用 cap_in、空手用 cap_flat；fix=False 重現 2044 的算法"""
    expo = np.zeros(n + 2)
    out, log = [], []
    for nm, k, j, last, size, r in sorted(trades, key=lambda t: (t[2], E.ORDER[t[0]])):
        cap = cap_in if st[max(k, 0)] == 1 else cap_flat
        e = occ_end(nm, last) if fix else last
        s = size
        if cap is not None:
            s = max(0.0, min(size, cap - expo[j:e + 1].max()))
            if size > 0 and s < size - 1e-9:
                log.append((nm, ds[j], size, s, int(st[max(k, 0)])))
        if s > 0:
            expo[j:e + 1] += s
            out.append((nm, j, last, s, r))
    return out, expo[:n], log


OPEN_ENTRY = {"P", "D", "V", "F"}             # 用 trade() 開盤進場的規則；年底／春節是收盤進


def intraday(j):
    """台指期近月日盤 開→收 漲跌；缺資料就用加權收盤對收盤"""
    d = ds[j]
    o = E.day.get(d, {}).get(E.near.get(d))
    return o[3] / o[0] - 1 if o and o[0] > 0 else IR[j]


def overlay_mtm(alloc):
    """每筆攤到持有期間：每天 倍數×加權漲跌，最後一天補差額，總和＝倍數×實際報酬"""
    add = np.zeros(n)
    for nm, j, last, s, r in alloc:
        e = occ_end(nm, last)                   # P 在 last 開盤就出，last 當天的收盤漲跌不屬於它（只補隔夜差額）
        path = IR[j:e + 1].copy()
        if nm in OPEN_ENTRY:
            path[0] = intraday(j)               # 開盤才進場：第一天只算開盤到收盤，前一晚的跳空不屬於它
        add[j:e + 1] += s * path
        add[last] += s * (r - path.sum())
    return add


def discount(alloc, h):
    if h == 0:
        return alloc
    means = {}
    for nm, j, last, s, r in alloc:
        means.setdefault(nm, []).append(r)
    means = {k: float(np.mean(v)) for k, v in means.items()}
    return [(nm, j, last, s, r - h * means[nm]) for nm, j, last, s, r in alloc]


def seg(r, lo, hi):
    m = (DSA >= lo) & (DSA < hi)
    x = np.cumprod(1 + r[m])
    return x[-1] ** (TD / m.sum()) - 1, (x / np.maximum.accumulate(x) - 1).min()


def worst(r, w):
    s = np.convolve(np.log1p(r), np.ones(w), "valid")
    k = int(np.argmin(s))
    return np.expm1(s[k]), ds[k]


def boot(r, rng, paths=1000, length=5040, blk=63):
    nb = length // blk
    starts = rng.integers(0, len(r) - blk, size=(paths, nb))
    idx = (starts[:, :, None] + np.arange(blk)[None, None, :]).reshape(paths, -1)
    eq = np.cumprod(1 + r[idx], axis=1)
    mdd = (eq / np.maximum.accumulate(eq, axis=1) - 1).min(axis=1)
    return mdd, eq[:, -1] ** (TD / length) - 1


SEGS = [("全期", "1998", "2099"), ("1998–2017", "1998", "2018"), ("2018～", "2018", "2099"), ("2020～", "2020", "2099")]


def main():
    mr = E.main_returns(1.7)
    tr = E.all_trades()
    flat = np.r_[False, st[:-1] == 0]          # 當天實際持有狀態＝前一天收盤判斷
    L = ["研究 2050：主策略空手時期貨加碼合計上限（1998-07～，台指期真實價，主策略 1.7x，在場 D-002 0.9x；逐日市價近似）", ""]

    # 引擎修正：P 開盤出、新 P 同時開盤進，不算同時持有
    L.append("〇、引擎修正（P 連續觸發不算重疊）對 2044／2048 基準的影響（空手不設上限、在場 0.9x）")
    for fx in (False, True):
        al, ex, lg = allocate(tr, cap_flat=None, fix=fx)
        r_exit = mr + E.overlay(al)
        a, m = seg(r_exit, "1998", "2099")
        nin = [x for x in lg if x[4] == 1]
        L.append(f"  {'2044 原算法' if not fx else '修正後    '}：記在出場日 {a:.1%}／{m:.1%}；在場上限縮小／擋掉 "
                 f"{sum(1 for x in nin if x[3] > 0)}／{sum(1 for x in nin if x[3] == 0)} 筆（P {sum(1 for x in nin if x[0] == 'P')}）")
    L.append("")
    # 現況：不設上限時空手期間的曝險分布
    a0, e0, _ = allocate(tr, cap_flat=None)
    ef = e0[flat]
    L.append(f"一、現況（空手不設上限）：空手 {flat.sum()} 天（{flat.mean():.0%}），其中有期貨部位 {np.sum(ef > 0)} 天；"
             f"名目 >1x {np.sum(ef > 1)} 天、>1.5x {np.sum(ef > 1.5)} 天、>2x {np.sum(ef > 2)} 天、最大 {ef.max():.1f}x（{ds[int(np.argmax(np.where(flat, e0, 0)))]}）")
    top = np.argsort(-np.where(flat, e0, 0))[:5]
    L.append("  空手時名目最高的日子：" + "、".join(f"{ds[k]} {e0[k]:.1f}x（加權 {IR[k]:+.1%}）" for k in sorted(top)))
    L.append("")

    L.append("二、各上限（年化／最大回檔；逐日市價近似）")
    L.append(f"{'空手上限':8s} " + " ".join(f"{lab:>16s}" for lab, _, _ in SEGS) + f" {'最差日':>14s} {'最差5日':>16s} {'縮小/擋掉':>9s}")
    res = {}
    for cap in CAPS:
        al, ex, lg = allocate(tr, cap_flat=cap)
        for h in (0.0, 0.5):
            r = mr + overlay_mtm(discount(al, h))
            res[(cap, h)] = (r, al, ex, lg)
        r = res[(cap, 0.0)][0]
        cells = [f"{a:6.1%}／{m:6.1%}" for a, m in (seg(r, lo, hi) for _, lo, hi in SEGS)]
        d1, d1d = worst(r, 1)
        d5, d5d = worst(r, 5)
        nf = [x for x in lg if x[4] == 0]
        lab = "不設" if cap is None else f"{cap:.1f}x"
        L.append(f"{lab:8s} " + " ".join(f"{c:>16s}" for c in cells) +
                 f" {d1:6.1%}({d1d[2:]}) {d5:6.1%}({d5d[2:]}) {sum(1 for x in nf if x[3] > 0)}/{sum(1 for x in nf if x[3] == 0)}")
    r_main = mr
    L.append(f"{'只主策略':8s} " + " ".join(f"{a:6.1%}／{m:6.1%}".rjust(16) for a, m in (seg(r_main, lo, hi) for _, lo, hi in SEGS)) +
             f" {worst(r_main, 1)[0]:6.1%}")
    L.append("（對照 2044／2048 記在出場日的版本：全期 38.4%／-31.4%、最差日 -15.5%）")
    L.append("")

    L.append("三、過度擬合折扣 h＝0.5（優勢只剩一半）時")
    for cap in CAPS:
        r = res[(cap, 0.5)][0]
        cells = [f"{a:6.1%}／{m:6.1%}" for a, m in (seg(r, lo, hi) for _, lo, hi in SEGS)]
        lab = "不設" if cap is None else f"{cap:.1f}x"
        L.append(f"{lab:8s} " + " ".join(f"{c:>16s}" for c in cells) + f"  最差日 {worst(r, 1)[0]:6.1%}  最差 5 日 {worst(r, 5)[0]:6.1%}")
    L.append("")

    L.append("四、上限擋到哪些規則（空手時，縮小＋擋掉筆數；h＝0 下這些筆原本的平均每筆報酬）")
    for cap in CAPS[1:]:
        lg = [x for x in res[(cap, 0.0)][3] if x[4] == 0]
        by = {}
        for nm, d, size, s, _ in lg:
            by.setdefault(nm, []).append((d, size, s))
        base = {(nm, ds[j]): r for nm, j, last, s, r in a0}
        parts = []
        for nm, v in by.items():
            rr = [base.get((nm, d)) for d, _, _ in v if base.get((nm, d)) is not None]
            lost = sum((size - s) * base.get((nm, d), 0) for d, size, s in v)
            parts.append(f"{nm} {len(v)} 筆（每筆 {np.mean(rr):+.2%}，少掉的部分合計 {lost:+.1%}）")
        L.append(f"  {cap:.1f}x：" + ("、".join(parts) if parts else "沒有擋到"))
    L.append("")

    L.append("五、歷史最壞情況（第 7 條）：空手時『當天名目 × 加權跌幅』最差的 5 天（逐日市價，不含出場日補差額）")
    for cap in (None, 1.5, 1.0, 0.9):
        ex = res[(cap, 0.0)][2]
        hit = np.where(flat, ex * IR, 0)
        k5 = np.argsort(hit)[:5]
        lab = "不設" if cap is None else f"{cap:.1f}x"
        L.append(f"  {lab}：" + "、".join(f"{ds[k]} {ex[k]:.1f}x×{IR[k]:+.1%}={hit[k]:+.1%}" for k in sorted(k5, key=lambda k: hit[k])))
    L.append("")

    L.append("五之二、保證金（同 D-002 算法：維持保證金約名目 7%）：空手時若只有 15% 放期貨帳戶、其餘 85% 在銀行或證券交割戶")
    for cap in (2.0, 1.5, 1.0, 0.9):
        left = 0.15 - cap * 0.062
        L.append(f"  名目 {cap:.1f}x 遇 2026-11-20 的 -6.2%：期貨帳戶剩 {left:.1%}（維持保證金約 {cap * 0.07:.1%}）→ {'撐得住' if left >= cap * 0.07 else '會被追繳'}")
    L.append("")
    L.append("六、區塊拔靴 20 年（63 日一塊、1,000 條；h＝0／h＝0.5）")
    L.append(f"{'空手上限':8s} {'h':>4s} {'回檔>40%':>8s} {'>50%':>6s} {'回檔中位':>8s} {'年化中位':>8s} {'年化5%':>7s}")
    for cap in CAPS:
        for h in (0.0, 0.5):
            mdd, cagr = boot(res[(cap, h)][0], np.random.default_rng(2050))   # 每列同一組抽樣，方便比較
            lab = "不設" if cap is None else f"{cap:.1f}x"
            L.append(f"{lab:8s} {h:4.1f} {np.mean(mdd < -0.4):8.0%} {np.mean(mdd < -0.5):6.0%} {np.median(mdd):8.1%} {np.median(cagr):8.1%} {np.percentile(cagr, 5):7.1%}")
    L.append("")
    L.append("限制：逐日市價用加權漲跌近似台指期（夜盤、正逆價差未計）；P 開盤進隔天開盤出，攤在兩天的方式是近似；"
             "D-001 日內順勢與獨立短線未納入（空手時另有 D-001 1x 當沖，不留倉，不影響隔夜名目）；保證金假設空手時現金都可當天轉入期貨帳戶")
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2050_空手期貨上限.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
