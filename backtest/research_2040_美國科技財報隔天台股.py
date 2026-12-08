"""研究 2040（session D）：美國科技股財報（SEC 8-K Item 2.02）隔天台股
事件日：美國公布日之後的第一個台股交易日（財報多在美股收盤後，台灣隔天早上反應）
公司：NVDA、AAPL、AMD、MU、AVGO（us_earnings.csv）；加權 1 分 K 2010～
量測：
  GAP  ＝ 09:05 ÷ 前一天 13:30 − 1 的絕對值
  TRD  ＝ 09:05→13:25 絕對值（日內走多少）
  A    ＝ 研究 2033 規則：N15 開盤區間收盤突破、停損另一側、13:25 出、扣 5 點（每筆 %）
對照：非事件日；日期整批平移 k＝−5～+5 交易日（安慰劑）；年份兩段
"""
import bisect
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import research_2031_順向開盤區間突破參數 as R  # noqa: E402

CFG = (2, 0, 0, 0, 2)  # N15、收盤破、停損另一側、不移動、13:25
OUT = []


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True)
    OUT.append(s)


def t(x):
    x = np.asarray(x)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan


def main():
    days = R.load_taiex()
    D = [d for d, _ in days]
    gap, trd, ra = {}, {}, {}
    prev = None
    for d, a in days:
        tt = a[:, 0]
        i5 = np.searchsorted(tt, R.OPEN)
        i25 = np.searchsorted(tt, 13 * 60 + 25, side='right') - 1
        p5, p25 = a[i5, 4], a[i25, 4]
        if prev is not None:
            gap[d] = abs(p5 / prev - 1)
        trd[d] = abs(p25 / p5 - 1)
        o = R.day_trades(a).get(CFG)
        if o:
            ra[d] = o[1]
        prev = a[-1, 4]
    ev = {}
    for r in csv.DictReader(open(os.path.join(HERE, 'us_earnings.csv'), encoding='utf-8')):
        k = bisect.bisect_right(D, r['filing_date'])
        if k < len(D):
            ev.setdefault(D[k], set()).add(r['co'])
    log(f'研究 2040：加權 1 分 K {D[0]}～{D[-1]}（{len(D)} 天）；財報隔天台股事件日 {len(ev)} 天')
    groups = {'全部五家': set(ev)}
    for co in ('NVDA', 'AAPL', 'AMD', 'MU', 'AVGO'):
        groups[co] = {d for d, s in ev.items() if co in s}
    allA = np.array(list(ra.values()))
    log(f'全部日：GAP {np.mean(list(gap.values()))*100:.3f}%  TRD {np.mean(list(trd.values()))*100:.3f}%  規則 A {len(allA)} 筆 {allA.mean()*100:+.3f}%')
    for g, S in groups.items():
        e = [d for d in D if d in S]
        ne = [d for d in D if d not in ev]
        ga = np.array([gap[d] for d in e if d in gap]); gn = np.array([gap[d] for d in ne if d in gap])
        ta = np.array([trd[d] for d in e]); tn = np.array([trd[d] for d in ne])
        aa = np.array([ra[d] for d in e if d in ra])
        an = np.array([ra[d] for d in ne if d in ra])
        h1 = np.array([ra[d] for d in e if d in ra and d < '2018'])
        h2 = np.array([ra[d] for d in e if d in ra and d >= '2018'])
        log(f'\n== {g}：{len(e)} 天 ==')
        log(f'  GAP {ga.mean()*100:.3f}% vs 非事件 {gn.mean()*100:.3f}%（比 {ga.mean()/gn.mean():.2f}）；'
            f'TRD {ta.mean()*100:.3f}% vs {tn.mean()*100:.3f}%（比 {ta.mean()/tn.mean():.2f}）')
        log(f'  規則 A：{len(aa)} 筆 每筆 {aa.mean()*100:+.3f}%（t {t(aa):+.2f}，勝率 {(aa>0).mean():.0%}）'
            f'；非事件 {an.mean()*100:+.3f}%；2010～17 {h1.mean()*100:+.3f}%（{len(h1)}）、2018～ {h2.mean()*100:+.3f}%（{len(h2)}）')
        # 平移安慰劑
        idx = sorted(D.index(d) for d in e)
        sh = []
        for k in range(-5, 6):
            v = [ra[D[i + k]] for i in idx if 0 <= i + k < len(D) and D[i + k] in ra]
            sh.append((k, np.mean(v) if v else np.nan, np.mean([trd[D[i + k]] for i in idx if 0 <= i + k < len(D)])))
        log('  平移 k：' + '  '.join(f'{k:+d}:{m*100:+.3f}%/{tr*100:.2f}' for k, m, tr in sh) + '（規則 A 每筆／TRD）')
    open(os.path.join(HERE, '結果_研究2040_美國科技財報隔天台股.txt'), 'w', encoding='utf-8').write('\n'.join(OUT) + '\n')


if __name__ == '__main__':
    main()
