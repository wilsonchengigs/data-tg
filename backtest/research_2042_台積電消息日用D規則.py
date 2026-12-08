"""研究 2042（session D）：台積電消息日改用 D-001 日內順勢的進場方式
D 規則（research_531.trade）：10:30 比 09:05 ≥±0.5% 或 09:30～12:30 第一次 ±1% 順勢、反向 0.75% 停損、13:25 出、3／5 點
比較：NEWS（月營收／財報隔天，研究 2041 定義）vs 全部日；不加主策略／VIX 門檻；同時列出 D-001 條件格內外
"""
import csv, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import research_522_intraday_trend_robust as M
from research_531_intraday_by_main_state import trade
import research_2034_權值股重訊突破 as P

OUT = []
def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); OUT.append(s)

days = M.load_idx(); ds = np.array(sorted(days))
news = set()
for r in csv.DictReader(open(os.path.join(HERE, 'mops_material.csv'), encoding='utf-8')):
    if r['co'] == '2330' and P.classify(r['subject']) in ('月營收', '獲利'):
        j = np.searchsorted(ds, r['date'], side='right' if r['time'][:5] >= '13:30' else 'left')
        if j < len(ds): news.add(ds[j])
res = {d: trade(days[d]) for d in ds}
rng = np.random.default_rng(2042)
allv = np.array([v[1] for v in res.values() if v])
log(f'研究 2042：加權 1 分 K {ds[0]}～{ds[-1]}；D 規則全部日 {len(allv)} 筆（觸發率 {len(allv)/len(ds):.0%}）每筆 {allv.mean():+.3f}%')
for name, S in (('NEWS', news), ('非消息日', set(ds) - news)):
    v = np.array([res[d][1] for d in sorted(S) if res.get(d)])
    n_all = len([d for d in S if d in res])
    t = v.mean() / (v.std(ddof=1) / np.sqrt(len(v)))
    h1 = np.array([res[d][1] for d in S if res.get(d) and d < '2018']); h2 = np.array([res[d][1] for d in S if res.get(d) and d >= '2018'])
    line = f'{name}：{n_all} 天觸發 {len(v)} 筆（{len(v)/n_all:.0%}）每筆 {v.mean():+.3f}%（t {t:+.2f}、勝率 {(v>0).mean():.0%}）｜2010～17 {h1.mean():+.3f}%（{len(h1)}）、2018～ {h2.mean():+.3f}%（{len(h2)}）'
    if name == 'NEWS':
        sims = np.array([rng.choice(allv, len(v), replace=False).mean() for _ in range(5000)])
        line += f'｜隨機抽樣單邊 p {(np.sum(sims >= v.mean()) + 1) / 5001:.3f}'
    log(line)
# 平移
idx = sorted(np.searchsorted(ds, d) for d in news)
log('平移 k：' + '  '.join(f'{k:+d}:{np.mean([res[ds[i+k]][1] for i in idx if 0 <= i+k < len(ds) and res.get(ds[i+k])]):+.3f}%' for k in range(-5, 6)))
# 逐年
yrs = sorted({d[:4] for d in news})
log('逐年：' + '  '.join(f"{y}:{np.mean([res[d][1] for d in news if d.startswith(y) and res.get(d)] or [np.nan]):+.2f}" for y in yrs))
open(os.path.join(HERE, '結果_研究2042_台積電消息日用D規則.txt'), 'w', encoding='utf-8').write('\n'.join(OUT) + '\n')

# 與 D-001 條件格（主策略空手＋前晚美國 VIX ≥18，研究 531 近似）的重疊
from research_514_pattern_regime import yahoo
import research_138_金字塔加碼與分段停損 as S138
vix = yahoo('VIX.json'); vk = np.array(sorted(vix))
vhi = {d: vix[vk[np.searchsorted(vk, d) - 1]] >= 18 for d in ds}
dd = [str(x)[:10] for x in S138.DAYS]; st = dict(zip(dd, S138.ST)); keys = np.array(sorted(st))
def sp(d):
    i = np.searchsorted(keys, d) - 1
    return st[keys[i]] if i >= 0 else None
log('\n依 D-001 條件格（空手＋VIX≥18）分組：')
for lab, f in (('條件格內', lambda d: sp(d) == 0 and vhi[d]), ('條件格外', lambda d: not (sp(d) == 0 and vhi[d])),
               ('條件格外・主策略在場', lambda d: sp(d) == 1), ('條件格外・空手低 VIX', lambda d: sp(d) == 0 and not vhi[d])):
    for nm, S in (('NEWS', news), ('非消息', set(ds) - news)):
        v = np.array([res[d][1] for d in S if res.get(d) and f(d)])
        if len(v) >= 3:
            log(f'  {lab} {nm}：{len(v)} 筆 每筆 {v.mean():+.3f}%（t {v.mean()/(v.std(ddof=1)/np.sqrt(len(v))):+.2f}、勝率 {(v>0).mean():.0%}）'
                f'｜前 {np.mean([res[d][1] for d in S if res.get(d) and f(d) and d < "2018"] or [np.nan]):+.3f} 後 {np.mean([res[d][1] for d in S if res.get(d) and f(d) and d >= "2018"] or [np.nan]):+.3f}')
open(os.path.join(HERE, '結果_研究2042_台積電消息日用D規則.txt'), 'w', encoding='utf-8').write('\n'.join(OUT) + '\n')
