"""研究 2041（session D）：研究 2034 台積電候選的「非消息」對照
問題：台積電消息日（月營收、財報）隔天順向突破 +0.14%／筆，是「消息」造成，還是只要台積電有事（注意力）就會？
對照組（都排除與月營收／財報同一天者）：
  EXD  台積電除息日（exright.csv，2330 息，排定、無新資訊）
  CONF 「受邀參加機構投資人說明會」公告後第一個交易日（軟消息）
  ROUT 例行公告（取得／處分、代子公司、背書保證…）後第一個交易日
  BOARD 董事會決議（非財報同日）
  NEWS 月營收＋財報（研究 2034 原組，參考）
規則 A：N15 收盤突破、停損另一側、13:25 出、扣 5 點（加權 1 分 K 2010～）
"""
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import research_2031_順向開盤區間突破參數 as R  # noqa: E402
import research_2034_權值股重訊突破 as P  # noqa: E402

CFG = (2, 0, 0, 0, 2)
OUT = []


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True)
    OUT.append(s)


def main():
    days = R.load_taiex()
    dates = np.array([d for d, _ in days])
    ra, trd = {}, {}
    for d, a in days:
        o = R.day_trades(a).get(CFG)
        if o:
            ra[d] = o[1]
        tt = a[:, 0]
        i5 = np.searchsorted(tt, R.OPEN)
        i25 = np.searchsorted(tt, 13 * 60 + 25, side='right') - 1
        trd[d] = abs(a[i25, 4] / a[i5, 4] - 1)

    def nextday(date, time):
        j = np.searchsorted(dates, date, side='right' if time >= '13:30' else 'left')
        return dates[j] if j < len(dates) else None

    G = {k: set() for k in ('NEWS', 'CONF', 'ROUT', 'BOARD', 'EXD')}
    for r in csv.DictReader(open(os.path.join(HERE, 'mops_material.csv'), encoding='utf-8')):
        if r['co'] != '2330':
            continue
        d = nextday(r['date'], r['time'][:5])
        if d is None:
            continue
        k = P.classify(r['subject'])
        if k in ('月營收', '獲利'):
            G['NEWS'].add(d)
        elif '機構投資人' in r['subject']:
            G['CONF'].add(d)
        elif k == '例行':
            G['ROUT'].add(d)
        elif k == '董事會':
            G['BOARD'].add(d)
    for r in csv.DictReader(open(os.path.join(HERE, 'exright.csv'), encoding='utf-8')):
        if r['code'] == '2330' and r['date'] in ra:
            G['EXD'].add(r['date'])
    for k in ('CONF', 'ROUT', 'BOARD', 'EXD'):
        G[k] -= G['NEWS']
    allv = np.array(list(ra.values()))
    log(f'研究 2041：加權 1 分 K {dates[0]}～{dates[-1]}；全部日規則 A {len(allv)} 筆 {allv.mean()*100:+.3f}%、'
        f'09:05→13:25 絕對值 {np.mean(list(trd.values()))*100:.3f}%')
    rng = np.random.default_rng(2041)
    for k, S in G.items():
        v = np.array([ra[d] for d in sorted(S) if d in ra])
        tr = np.array([trd[d] for d in S if d in trd])
        if len(v) < 5:
            log(f'{k}: {len(v)} 筆，太少')
            continue
        tt = v.mean() / (v.std(ddof=1) / np.sqrt(len(v)))
        # 隨機抽同樣筆數的日子 5,000 次
        sims = np.array([rng.choice(allv, len(v), replace=False).mean() for _ in range(5000)])
        p = (np.sum(sims >= v.mean()) + 1) / 5001
        h1 = np.array([ra[d] for d in S if d in ra and d < '2018'])
        h2 = np.array([ra[d] for d in S if d in ra and d >= '2018'])
        log(f'{k:5s}：{len(v):3d} 筆 每筆 {v.mean()*100:+.3f}%（t {tt:+.2f}，勝率 {(v>0).mean():.0%}，隨機抽樣單邊 p {p:.3f}）'
            f'｜盤中幅度 {tr.mean()*100:.3f}%｜2010～17 {h1.mean()*100 if len(h1) else float("nan"):+.3f}%（{len(h1)}）'
            f'、2018～ {h2.mean()*100 if len(h2) else float("nan"):+.3f}%（{len(h2)}）')
    open(os.path.join(HERE, '結果_研究2041_台積電非消息日對照.txt'), 'w', encoding='utf-8').write('\n'.join(OUT) + '\n')


if __name__ == '__main__':
    main()
