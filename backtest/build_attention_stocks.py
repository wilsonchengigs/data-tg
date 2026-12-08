"""證交所「公布注意股」與「處置股」逐月下載 → attention_daily.csv（研究 2037）。

慢速（每次 4 秒）＋快取斷點續抓（backtest/_events_cache/attn/），避開 21:30 日報時段。
輸出欄位：date, notice（當日注意公告檔數）, punish（當日處置公告檔數）
用法：python -X utf8 build_attention_stocks.py [起始年]
"""
import json
import os
import sys
import time
from datetime import date

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, '_events_cache', 'attn')
os.makedirs(CACHE, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0'}


def month_end(y, m):
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return date.fromordinal(nxt.toordinal() - 1)


def fetch(kind, y, m):
    fn = os.path.join(CACHE, f'{kind}_{y}{m:02d}.json')
    today = date.today()
    current = (y, m) == (today.year, today.month)
    if os.path.exists(fn) and not current:
        return json.load(open(fn, encoding='utf-8'))
    sd, ed = date(y, m, 1), min(month_end(y, m), today)
    q = '&querytype=1' if kind == 'notice' else ''
    url = (f'https://www.twse.com.tw/rwd/zh/announcement/{kind}?response=json'
           f'&startDate={sd:%Y%m%d}&endDate={ed:%Y%m%d}{q}')
    for i in range(4):
        try:
            r = requests.get(url, headers=UA, timeout=40)
            j = r.json()
            if j.get('stat') == 'OK' or 'data' in j or '沒有' in str(j.get('stat')):
                json.dump(j, open(fn, 'w', encoding='utf-8'), ensure_ascii=False)
                time.sleep(4)
                return j
        except Exception as e:  # noqa: BLE001
            print('retry', kind, y, m, e, flush=True)
        time.sleep(20 * (i + 1))
    raise RuntimeError(f'{kind} {y}-{m} 失敗')


def roc(s):
    s = s.replace('.', '/').strip()
    a, b, c = s.split('/')
    return date(int(a) + 1911, int(b), int(c))


def main():
    y0 = int(sys.argv[1]) if len(sys.argv) > 1 else 2005
    today = date.today()
    rows = []
    for y in range(y0, today.year + 1):
        for m in range(1, 13):
            if (y, m) > (today.year, today.month):
                break
            for kind in ('notice', 'punish'):
                j = fetch(kind, y, m)
                f = j.get('fields') or []
                for d in j.get('data') or []:
                    try:
                        if kind == 'notice':
                            dt = roc(d[f.index('日期')])
                        else:
                            dt = roc(d[f.index('公布日期')])
                        rows.append((dt, kind, d[1] if kind == 'notice' else d[2]))
                    except Exception:  # noqa: BLE001
                        pass
            print(y, m, len(rows), flush=True)
    df = pd.DataFrame(rows, columns=['date', 'kind', 'code']).drop_duplicates()
    out = df.groupby(['date', 'kind']).size().unstack(fill_value=0).reset_index()
    out.to_csv(os.path.join(HERE, 'attention_daily.csv'), index=False)
    print('done', len(out))


if __name__ == '__main__':
    main()
