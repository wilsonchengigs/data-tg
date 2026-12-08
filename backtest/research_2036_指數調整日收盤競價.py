"""研究 2036：指數調整日收盤集合競價（13:24→13:30）與隔夜反轉。

事件：
  MSCI：2／5／8／11 月最後交易日（MSCI 季度調整收盤生效）
  FTSE：3／6／9／12 月第 3 個週五（遇休市取之前最後交易日；FTSE All-World 與臺灣 50 同日收盤生效）
對照：
  MSCI → 其他月份最後交易日（控制月底）
  FTSE → 其他月份第 3 個週五（控制週五／結算週）
量測（加權 1 分 K，2010～）：
  AUC  = 13:30 收盤 ÷ 13:24 − 1（收盤集合競價變動）
  |AUC|
  ON   = 隔天 09:05 ÷ 13:30 − 1（隔夜反轉；台指期 13:45 才收，可在競價結果出來後進場）
  NXT  = 隔天 13:30 ÷ 當天 13:30 − 1
  COND = 競價跌 ≤ -0.3% 時買、隔天 09:05 出（反轉交易）
期貨（tx_daily_ohlc 1998～）：事件日近月日盤收盤 → 隔天日盤開盤
檢定：事件 vs 對照標籤置換 5,000 次；4 窗格取最小 p × 4（Bonferroni 家族）
"""
import glob
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
rng = np.random.default_rng(2036)
OUT = []


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s)
    OUT.append(s)


def load_1min():
    fs = sorted(glob.glob(os.path.join(HERE, 'taiex_1min', '*.csv.gz')))
    d = pd.concat([pd.read_csv(f) for f in fs], ignore_index=True)
    d = d[d['time'].isin(['09:05', '13:24', '13:30'])]
    w = d.pivot_table(index='date', columns='time', values='close', aggfunc='last')
    w.index = pd.to_datetime(w.index)
    w = w.dropna().sort_index()
    w.columns = ['p0905', 'p1324', 'p1330']
    return w


def events(days):
    days = pd.DatetimeIndex(np.asarray(days))
    s = pd.Series(days, index=days)
    ym = s.dt.to_period('M')
    last = s.groupby(ym).max()
    msci, me_ctrl = [], []
    lastper = ym.iloc[-1]  # 資料最後一個月不完整，不算月底
    for per, dt in last.items():
        if per == lastper:
            continue
        (msci if per.month in (2, 5, 8, 11) else me_ctrl).append(dt)
    ftse, tf_ctrl = [], []
    for per in ym.unique():
        first = pd.Timestamp(per.year, per.month, 1)
        fri = first + pd.Timedelta(days=(4 - first.weekday()) % 7) + pd.Timedelta(days=14)
        cand = s[(s <= fri) & (ym == per)]
        if len(cand) == 0:
            continue
        dt = cand.max()
        (ftse if per.month in (3, 6, 9, 12) else tf_ctrl).append(dt)
    return set(msci), set(me_ctrl), set(ftse), set(tf_ctrl)


def perm_p(a, b, n=5000):
    a, b = np.asarray(a), np.asarray(b)
    obs = a.mean() - b.mean()
    pool = np.concatenate([a, b])
    k = len(a)
    cnt = 0
    for _ in range(n):
        rng.shuffle(pool)
        if abs(pool[:k].mean() - pool[k:].mean()) >= abs(obs) - 1e-15:
            cnt += 1
    return obs, (cnt + 1) / (n + 1)


def tstat(x):
    x = np.asarray(x)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan


def compare(name, df, ev, ctrl):
    E = df[df.index.isin(ev)]
    C = df[df.index.isin(ctrl)]
    log(f'\n== {name}：事件 {len(E)} 次、對照 {len(C)} 次 ==')
    ps = []
    for col in ['AUC', 'ABSAUC', 'ON', 'NXT']:
        obs, p = perm_p(E[col].values, C[col].values)
        ps.append(p)
        log(f'{col:7s} 事件 {E[col].mean()*1e4:+7.1f} bp（t {tstat(E[col]):+.2f}）'
            f' 對照 {C[col].mean()*1e4:+7.1f} bp  差 {obs*1e4:+6.1f} bp  p {p:.3f}')
    log(f'家族 p（最小 p×4）= {min(1, min(ps)*4):.3f}')
    for lo, hi in [(2010, 2017), (2018, 2026)]:
        e = E[(E.index.year >= lo) & (E.index.year <= hi)]
        c = C[(C.index.year >= lo) & (C.index.year <= hi)]
        log(f'  {lo}～{hi}：AUC 事件 {e.AUC.mean()*1e4:+.1f} / 對照 {c.AUC.mean()*1e4:+.1f} bp；'
            f'ON 事件 {e.ON.mean()*1e4:+.1f} / 對照 {c.ON.mean()*1e4:+.1f} bp（n {len(e)}）')
    # 競價大跌後反轉
    for th in [-0.002, -0.003, -0.005]:
        e = E[E.AUC <= th]
        c = df[(df.AUC <= th) & ~df.index.isin(ev)]
        if len(e) >= 3:
            log(f'  競價 ≤{th*100:.1f}% 買到隔天 09:05：事件 {len(e)} 筆 {e.ON.mean()*1e4:+.1f} bp'
                f'（勝率 {(e.ON>0).mean():.0%}），其他日 {len(c)} 筆 {c.ON.mean()*1e4:+.1f} bp')
    for th in [0.002, 0.003]:
        e = E[E.AUC >= th]
        if len(e) >= 3:
            log(f'  競價 ≥+{th*100:.1f}%：事件 {len(e)} 筆 ON {e.ON.mean()*1e4:+.1f} bp')
    return E


def futures_check(ev_m, ev_f, ctrl_m, ctrl_f):
    f = pd.read_csv(os.path.join(HERE, 'tx_daily_ohlc.csv'))
    f = f[(f.session == 'day')]
    for c in ['open', 'close', 'volume']:
        f[c] = pd.to_numeric(f[c], errors='coerce')
    f = f.dropna(subset=['open', 'close'])
    f = f.sort_values(['date', 'volume']).groupby('date').tail(1)  # 近月＝量最大
    f['date'] = pd.to_datetime(f['date'])
    f = f.set_index('date').sort_index()
    same = f['month'].shift(-1) == f['month']
    f['ON'] = np.where(same, f['open'].shift(-1) / f['close'] - 1, np.nan)
    f = f.dropna(subset=['ON'])
    days = f.index
    m, mc, ft, tc = events(pd.Series(days))
    log('\n== 台指期日線（1998～）：事件日收盤 → 隔天開盤 ==')
    for name, ev, ct in [('MSCI', m, mc), ('FTSE', ft, tc)]:
        E = f[f.index.isin(ev)].ON
        C = f[f.index.isin(ct)].ON
        obs, p = perm_p(E.values, C.values)
        log(f'{name}：事件 {len(E)} 次 {E.mean()*1e4:+.1f} bp（t {tstat(E):+.2f}，勝率 {(E>0).mean():.0%}）'
            f'，對照 {len(C)} 次 {C.mean()*1e4:+.1f} bp，差 p {p:.3f}')
        for lo, hi in [(1998, 2009), (2010, 2017), (2018, 2026)]:
            e = E[(E.index.year >= lo) & (E.index.year <= hi)]
            log(f'   {lo}～{hi}：{len(e)} 次 {e.mean()*1e4:+.1f} bp')


def main():
    w = load_1min()
    w['AUC'] = w.p1330 / w.p1324 - 1
    w['ABSAUC'] = w.AUC.abs()
    w['ON'] = w.p0905.shift(-1) / w.p1330 - 1
    w['NXT'] = w.p1330.shift(-1) / w.p1330 - 1
    w = w.dropna()
    log(f'加權 1 分 K：{w.index[0].date()}～{w.index[-1].date()}，{len(w)} 天')
    log(f'全部日 AUC {w.AUC.mean()*1e4:+.1f} bp、|AUC| {w.ABSAUC.mean()*1e4:.1f} bp、ON {w.ON.mean()*1e4:+.1f} bp')
    m, mc, ft, tc = events(pd.Series(w.index))
    compare('MSCI 調整日 vs 其他月底', w, m, mc)
    compare('FTSE／台灣50 調整日 vs 其他月第 3 個週五', w, ft, tc)
    E = compare('兩者合併 vs 兩種對照合併', w, m | ft, mc | tc)
    log('\n逐筆（合併事件，近 12 次）：')
    for d, r in E.tail(12).iterrows():
        log(f'  {d.date()}  AUC {r.AUC*100:+.2f}%  ON {r.ON*100:+.2f}%  NXT {r.NXT*100:+.2f}%')
    futures_check(m, ft, mc, tc)
    out = os.path.join(HERE, '結果_研究2036_指數調整日收盤競價.txt')
    open(out, 'w', encoding='utf-8').write('\n'.join(OUT) + '\n')


if __name__ == '__main__':
    sys.exit(main())
