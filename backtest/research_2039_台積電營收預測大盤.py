"""研究 2039（session D）：台積電月營收年增率／加速度能不能預測大盤
資料：tsmc_revenue.csv（2013-01～）；公布時點取 mops_material.csv 的「營收報告」發言時間（≥13:30 算下一交易日），
     找不到就用次月 10 日；以公布後第一個收盤進場（訊號當時已知）
訊號（每月一個）：
  Y1  當月年增率
  Y3  近 3 個月年增率平均
  ACC Y3 − 3 個月前的 Y3（加速度）
  REL Y1 − 近 12 個月 Y1 中位數
結果：加權（strategy_v3 的 PX）公布後 1 個月（到下次公布）、3 個月報酬
檢定：Spearman 相關；訊號序列環狀平移 2,000 次（保留自相關）；4 訊號 × 2 期最小 p × 8；分 2013～2019、2020～ 兩段
"""
import bisect
import csv
import os
import sys
from datetime import date, timedelta

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

DAYS, PX = V.DAYS, V.PX
rng = np.random.default_rng(2039)
OUT = []


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s)
    OUT.append(s)


def pub_dates():
    pub = {}
    for r in csv.DictReader(open(os.path.join(HERE, 'mops_material.csv'), encoding='utf-8')):
        if r['co'] != '2330' or '營收報告' not in r['subject']:
            continue
        subj = r['subject']
        try:
            y = int(subj.split('台積公司')[1].split('年')[0])
            m = int(subj.split('年')[1].split('月')[0])
        except Exception:  # noqa: BLE001
            continue
        d = r['date']
        if r['time'] >= '13:30':
            k = bisect.bisect_right(DAYS, d)
        else:
            k = bisect.bisect_left(DAYS, d)
        key = f'{y}-{m:02d}'
        if key not in pub and k < len(DAYS):
            pub[key] = k
    return pub


def rank(x):
    return np.argsort(np.argsort(x)).astype(float)


def spear(a, b):
    return float(np.corrcoef(rank(a), rank(b))[0, 1])


def main():
    rows = list(csv.DictReader(open(os.path.join(HERE, 'tsmc_revenue.csv'), encoding='utf-8')))
    ym = [r['ym'] for r in rows]
    y1 = np.array([float(r['yoy_pct']) for r in rows])
    pub = pub_dates()
    ent = []
    nfb = 0
    for i, k in enumerate(ym):
        if k in pub:
            ent.append(pub[k])
        else:
            y, m = map(int, k.split('-'))
            d = date(y + (m == 12), m % 12 + 1, 10).isoformat()
            ent.append(bisect.bisect_right(DAYS, d))
            nfb += 1
    y3 = np.array([np.nan if i < 2 else y1[i - 2:i + 1].mean() for i in range(len(y1))])
    acc = np.array([np.nan if i < 5 else y3[i] - y3[i - 3] for i in range(len(y1))])
    rel = np.array([np.nan if i < 11 else y1[i] - np.median(y1[i - 11:i + 1]) for i in range(len(y1))])
    sig = {'Y1': y1, 'Y3': y3, 'ACC': acc, 'REL': rel}
    r1 = np.array([PX[ent[i + 1]] / PX[ent[i]] - 1 if i + 1 < len(ent) and ent[i + 1] < len(PX) else np.nan for i in range(len(ent))])
    r3 = np.array([PX[ent[i + 3]] / PX[ent[i]] - 1 if i + 3 < len(ent) and ent[i + 3] < len(PX) else np.nan for i in range(len(ent))])
    log(f'研究 2039：台積電月營收 {ym[0]}～{ym[-1]}（{len(ym)} 月），公布日用重訊 {len(ym)-nfb} 月、次月 10 日替代 {nfb} 月')
    log(f'目前：{ym[-1]} 年增 {y1[-1]:+.1f}%、Y3 {y3[-1]:+.1f}%、ACC {acc[-1]:+.1f}、REL {rel[-1]:+.1f}')
    ps = []
    for sname, s in sig.items():
        for rname, r in (('1 月', r1), ('3 月', r3)):
            ok = ~np.isnan(s) & ~np.isnan(r)
            a, b = s[ok], r[ok]
            rho = spear(a, b)
            sims = np.array([spear(np.roll(a, rng.integers(6, len(a) - 6)), b) for _ in range(2000)])
            p = (np.sum(np.abs(sims) >= abs(rho)) + 1) / 2001
            ps.append(p)
            q = np.quantile(a, [0.2, 0.8])
            lo, hi = b[a <= q[0]].mean(), b[a >= q[1]].mean()
            idx = np.nonzero(ok)[0]
            h1 = idx[np.array([ym[i] < '2020' for i in idx])]
            h2 = idx[np.array([ym[i] >= '2020' for i in idx])]
            rh1 = spear(s[h1], r[h1]) if len(h1) > 10 else np.nan
            rh2 = spear(s[h2], r[h2]) if len(h2) > 10 else np.nan
            log(f'{sname:4s} → {rname}：rho {rho:+.3f}（平移 p {p:.3f}）｜最低 20% {lo:+.2%}、最高 20% {hi:+.2%}、全部 {b.mean():+.2%}'
                f'｜2013～19 rho {rh1:+.2f}、2020～ rho {rh2:+.2f}（n {len(a)}）')
    log(f'家族 p（最小 p × {len(ps)}）= {min(1, min(ps) * len(ps)):.3f}')
    # 年增率轉負（景氣下行）時大盤
    ok = ~np.isnan(r1)
    for th in (0, 10, 20):
        m = (y3 < th) & ok
        log(f'Y3 < {th}%：{m.sum()} 月，之後 1 月 {r1[m].mean():+.2%}；其他 {r1[~(y3 < th) & ok].mean():+.2%}')
    open(os.path.join(HERE, '結果_研究2039_台積電營收預測大盤.txt'), 'w', encoding='utf-8').write('\n'.join(OUT) + '\n')


if __name__ == '__main__':
    main()
