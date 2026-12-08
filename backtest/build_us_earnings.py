"""SEC EDGAR 8-K（Item 2.02 Results of Operations）→ us_earnings.csv（研究 2040）
公司：NVDA、AAPL、AMD、MU、AVGO；欄位 co, filing_date, accepted_utc
EDGAR 要求 User-Agent，用通用名稱；每次請求間隔 1 秒
"""
import csv
import os
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {'User-Agent': 'research-script contact@example.com'}
COS = {'NVDA': '0001045810', 'AAPL': '0000320193', 'AMD': '0000002488', 'MU': '0000723125', 'AVGO': '0001730168'}


def blocks(cik):
    j = requests.get(f'https://data.sec.gov/submissions/CIK{cik}.json', headers=UA, timeout=30).json()
    time.sleep(1)
    yield j['filings']['recent']
    for f in j['filings'].get('files', []):
        yield requests.get(f'https://data.sec.gov/submissions/{f["name"]}', headers=UA, timeout=30).json()
        time.sleep(1)


def main():
    rows = set()
    for co, cik in COS.items():
        for b in blocks(cik):
            for d, frm, it, acc in zip(b['filingDate'], b['form'], b['items'], b['acceptanceDateTime']):
                if frm in ('8-K', '8-K/A') and '2.02' in (it or ''):
                    rows.add((co, d, acc[:19]))
        print(co, sum(1 for r in rows if r[0] == co), flush=True)
    with open(os.path.join(HERE, 'us_earnings.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['co', 'filing_date', 'accepted_utc'])
        w.writerows(sorted(rows, key=lambda r: (r[1], r[0])))


if __name__ == '__main__':
    main()
