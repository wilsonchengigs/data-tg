"""研究 2043（session D，使用者提問）：早盤台指期「只賺幾十點」當沖有沒有勝算
做法：早盤進場，固定停利 TP 點／停損 SL 點，到時間沒碰到就平倉；同一分鐘同時碰到停利停損 → 算停損（保守）
點數換算：加權 1 分 K（2010～）用百分比，以目前台指約 48,000 點換算（30 點 ≈ 0.0625%），讓各年份可比
成本：來回 3 點（小台手續費＋期交稅＋1 點滑價）
進場規則（都只用當下已知資訊）：
  RND  隨機方向（多空平均＝沒有方向優勢時的期望）
  GF／GR  跳空順勢／逆勢：09:05 比前日收盤（加權）方向
  M10  09:01→09:10 動能順勢，09:10 進
  ORB  09:05～09:20 區間，之後第一次收盤突破順勢進
出場：TP 20／30／50／80 × SL 20／30／50／80，最晚 10:00（ORB 最晚 10:30）
分組：前一天台指 VIX ≥25（高波動）／<25
驗證：台指期真實 1 分 K（2026-10～12，約 40 天）08:45 起同規則，直接用點數
"""
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import research_2031_順向開盤區間突破參數 as R  # noqa: E402

LV = 48000.0
COST = 3.0
HALF = False
TPS = (20, 30, 50, 80)
SLS = (20, 30, 50, 80)
OUT = []


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True)
    OUT.append(s)


def run_trade(a, i, s, tp, sl, iend, pct):
    """a: 1 分 K (min, o, h, l, c)；第 i 根收盤進、方向 s；回傳淨點數（以 LV 換算或原始點數）"""
    e = a[i, 4]
    if pct:
        tpv, slv = e * tp / LV, e * sl / LV
    else:
        tpv, slv = tp, sl
    h, l = a[i + 1:iend + 1, 2], a[i + 1:iend + 1, 3]
    if s == 1:
        hit_sl, hit_tp = l <= e - slv, h >= e + tpv
    else:
        hit_sl, hit_tp = h >= e + slv, l <= e - tpv
    ks = int(np.argmax(hit_sl)) if hit_sl.any() else 10 ** 9
    kt = int(np.argmax(hit_tp)) if hit_tp.any() else 10 ** 9
    if ks == kt == 10 ** 9:
        g = s * (a[iend, 4] - e)
        g = g * LV / e if pct else g
    elif ks == kt and HALF:
        g = (tp - sl) / 2  # 同一分鐘兩邊都碰到：各半
    elif ks <= kt:
        g = -sl
    else:
        g = tp
    return g - COST


def signals(d, a, prev_close, t0, pct):
    """回傳 {rule: (i, s)}；t0＝當作開盤的分鐘"""
    t = a[:, 0]
    out = {}
    i5 = int(np.searchsorted(t, t0))
    if i5 >= len(a):
        return out
    out['RND+'] = (i5, 1)
    out['RND-'] = (i5, -1)
    if prev_close:
        g = a[i5, 4] - prev_close
        if g != 0:
            out['GF'] = (i5, 1 if g > 0 else -1)
            out['GR'] = (i5, -1 if g > 0 else 1)
    i1 = int(np.searchsorted(t, t0 - 4))
    i10 = int(np.searchsorted(t, t0 + 5))
    if i10 < len(a) and a[i10, 4] != a[i1, 4]:
        out['M10'] = (i10, 1 if a[i10, 4] > a[i1, 4] else -1)
    i20 = int(np.searchsorted(t, t0 + 15))
    if i20 < len(a):
        hi, lo = a[i5:i20, 2].max(), a[i5:i20, 3].min()
        iend = int(np.searchsorted(t, t0 + 85))
        for k in range(i20, min(iend, len(a))):
            if a[k, 4] > hi:
                out['ORB'] = (k, 1)
                break
            if a[k, 4] < lo:
                out['ORB'] = (k, -1)
                break
    return out


def evaluate(days, t0, tend, tend_orb, pct, vixhi):
    res = {}
    prev = None
    for d, a in days:
        t = a[:, 0]
        sig = signals(d, a, prev, t0, pct)
        prev = a[-1, 4]
        for rule, (i, s) in sig.items():
            iend = int(np.searchsorted(t, tend_orb if rule == 'ORB' else tend, side='right')) - 1
            if iend <= i:
                continue
            for tp in TPS:
                for sl in SLS:
                    res.setdefault((rule, tp, sl), []).append((d, run_trade(a, i, s, tp, sl, iend, pct), vixhi.get(d)))
    return res


def fmt(v):
    v = np.asarray(v)
    if len(v) < 5:
        return f'{len(v):4d} 筆'
    t = v.mean() / (v.std(ddof=1) / np.sqrt(len(v)))
    return f'{len(v):4d} 筆 {v.mean():+6.1f} 點 t {t:+5.2f} 勝率 {(v > 0).mean():4.0%}'


def main():
    global HALF
    vix = {}
    rows = list(csv.DictReader(open(os.path.join(HERE, 'vixtwn.csv'), encoding='utf-8')))
    for k in range(1, len(rows)):
        vix[rows[k]['date']] = float(rows[k - 1]['vix']) >= 25  # 前一天
    log(__doc__)
    days = R.load_taiex()
    log(f'加權 1 分 K：{days[0][0]}～{days[-1][0]}，{len(days)} 天')
    res = evaluate(days, 9 * 60 + 5, 10 * 60, 10 * 60 + 30, True, vix)
    log('\n== 加權近似（點數以 48,000 換算、扣 3 點）：規則 × 停利／停損 ==')
    best = {}
    for rule in ('RND', 'GF', 'GR', 'M10', 'ORB'):
        log(f'\n[{rule}]')
        for tp in TPS:
            cells = []
            for sl in SLS:
                if rule == 'RND':
                    v = [x[1] for x in res[('RND+', tp, sl)]] + [x[1] for x in res[('RND-', tp, sl)]]
                else:
                    v = [x[1] for x in res.get((rule, tp, sl), [])]
                m = np.mean(v)
                cells.append(f'SL{sl}: {m:+5.1f}（{np.mean(np.array(v) > 0):.0%}）')
                best[(rule, tp, sl)] = m
            log(f'  TP{tp:<3d} ' + '  '.join(cells))
    k = max((x for x in best if x[0] != 'RND'), key=lambda x: best[x])
    log(f'\n格點最佳（排除隨機）：{k} 每筆 {best[k]:+.1f} 點')
    rule, tp, sl = k
    v = res[k]
    log(f'  全期 {fmt([x[1] for x in v])}')
    log(f'  2010～17 {fmt([x[1] for x in v if x[0] < "2018"])}｜2018～ {fmt([x[1] for x in v if x[0] >= "2018"])}')
    log(f'  前晚 VIX≥25 {fmt([x[1] for x in v if x[2]])}｜<25 {fmt([x[1] for x in v if x[2] is False])}')
    log('\n各規則 TP30／SL30（「賺幾十點」最典型設定）依 VIX：')
    for rule in ('GF', 'GR', 'M10', 'ORB'):
        v = res.get((rule, 30, 30), [])
        log(f'  {rule:4s} VIX≥25 {fmt([x[1] for x in v if x[2]])}｜<25 {fmt([x[1] for x in v if x[2] is False])}')
    log('\n各規則 TP50／SL50 依年段：')
    for rule in ('GF', 'GR', 'M10', 'ORB'):
        v = res.get((rule, 50, 50), [])
        log(f'  {rule:4s} 2010～17 {fmt([x[1] for x in v if x[0] < "2018"])}｜2018～ {fmt([x[1] for x in v if x[0] >= "2018"])}')
    # 真實台指期
    tx = R.load_tx()
    rng_ = []
    for d, a in tx:
        t = a[:, 0]
        m = (t >= 8 * 60 + 45) & (t <= 9 * 60 + 40)
        rng_.append(np.median(a[m, 2] - a[m, 3]))
    log(f'\n台指期 08:45～09:40 每分鐘高低差中位數 {np.median(rng_):.0f} 點（停損 20～30 點常在同一分鐘內就被洗掉）')
    log(f'\n== 台指期真實 1 分 K：{tx[0][0]}～{tx[-1][0]}，{len(tx)} 天（08:45 當開盤，最晚 09:40／ORB 10:10，直接用點數、扣 3 點）==')
    for half in (False, True):
      HALF = half
      log(f'\n-- 同一分鐘同時碰到停利停損：{"各算一半" if half else "算停損（保守）"} --')
      res2 = evaluate(tx, 8 * 60 + 45, 9 * 60 + 40, 10 * 60 + 10, False, {})
      for rule in ('RND', 'GF', 'GR', 'M10', 'ORB'):
        cells = []
        for tp, sl in ((20, 20), (30, 30), (50, 50), (80, 80), (30, 80), (80, 30)):
            if rule == 'RND':
                v = [x[1] for x in res2[('RND+', tp, sl)]] + [x[1] for x in res2[('RND-', tp, sl)]]
            else:
                v = [x[1] for x in res2.get((rule, tp, sl), [])]
            cells.append(f'{tp}/{sl}: {np.mean(v):+6.1f}（{np.mean(np.array(v) > 0):.0%}，{len(v)}）')
        log(f'  {rule:4s} ' + '  '.join(cells))
    open(os.path.join(HERE, '結果_研究2043_早盤小賺點當沖.txt'), 'w', encoding='utf-8').write('\n'.join(OUT) + '\n')


if __name__ == '__main__':
    main()
