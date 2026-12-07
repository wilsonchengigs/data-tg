"""台灣排定消息日曆（研究 2033，消息面）→ backtest/tw_events.csv

來源（公開、免帳密）
- 中央銀行理監事聯席會議決議新聞稿日期：https://www.cbc.gov.tw/tw/lp-357-1-{page}-20.html（會後約 16:00 公布＝台股收盤後）
- 公開資訊觀測站「法人說明會一覽」（mopsov ajax_t100sb02_1）：權值股財報法說會（摘要含「財務報告／業績／營運成果」），
  公司 2330 台積電、2317 鴻海、2454 聯發科、2308 台達電、2382 廣達；民國 99～115 年
慢速：每個請求間隔 5 秒；回應快取在 backtest/_events_cache/（中斷後重跑會跳過已抓的）；21:15～21:50 暫停（避開日報時段）
用法：python -X utf8 backtest/build_tw_events.py
"""
import csv
import datetime as dt
import html
import os
import re
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "_events_cache")
UA = {"User-Agent": "Mozilla/5.0"}
COS = {"2330": "台積電", "2317": "鴻海", "2454": "聯發科", "2308": "台達電", "2382": "廣達"}


def polite():
    while True:
        now = dt.datetime.now()
        if not (now.hour == 21 and 15 <= now.minute <= 50):
            break
        time.sleep(60)
    time.sleep(5)


def fetch(key, url, data=None):
    os.makedirs(CACHE, exist_ok=True)
    fn = os.path.join(CACHE, key + ".html")
    if os.path.exists(fn) and os.path.getsize(fn) > 1000:
        return open(fn, encoding="utf-8").read()
    for k in range(4):
        polite()
        try:
            body = urllib.parse.urlencode(data).encode() if data else None
            r = urllib.request.urlopen(urllib.request.Request(url, data=body, headers=UA), timeout=60).read().decode("utf-8", "replace")
            if len(r) > 1000:
                open(fn, "w", encoding="utf-8").write(r)
                return r
        except Exception as e:  # noqa: BLE001
            print("  重試", key, e)
            time.sleep(30 * (k + 1))
    return ""


def text(s):
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s))


def cbc():
    out = set()
    for page in range(1, 30):
        r = fetch(f"cbc_{page}", f"https://www.cbc.gov.tw/tw/lp-357-1-{page}-20.html")
        t = text(r)
        parts = re.split(r" \d{1,3} (\d{4}-\d{2}-\d{2}) ", " 0 " + t[t.find("回上一頁"):] if "回上一頁" in t else t)
        items = list(zip(parts[1::2], parts[2::2]))
        hits = [d for d, title in items if "決議" in title and "新聞稿" in title]
        out.update(hits)
        dates = [d for d, _ in items]
        print(f"央行第 {page} 頁：{len(items)} 筆，決議 {len(hits)}，最早 {min(dates) if dates else '-'}")
        if not items or (dates and min(dates) < "2009-06-01"):
            break
    return sorted(out)


def mops():
    """財報法說會判定：每份新簡報（檔名 {co}{yyyymmdd}M001.pdf）只取一場——
    非「受邀／邀請」的場次，或召開日＝簡報檔名日期；同一份簡報取最早一場"""
    rows = []
    for co in COS:
        best = {}
        for y in range(99, 116):
            r = fetch(f"mops_{co}_{y}", "https://mopsov.twse.com.tw/mops/web/ajax_t100sb02_1",
                      dict(encodeURIComponent=1, step=1, firstin=1, off=1, TYPEK="sii", year=str(y), month="all", co_id=co))
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", r, re.S):
                t = text(tr)
                m = re.search(rf"{co} \S+ (\d{{2,3}})/(\d{{2}})/(\d{{2}})(?: 至 \S+)? (\d{{2}}:\d{{2}})", t)
                pdf = re.search(rf"{co}(\d{{8}})M\d{{3}}\.pdf", t)
                if not m or not pdf:
                    continue
                d = dt.date(int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3)))
                own = "邀" not in t
                if not (own or d.strftime("%Y%m%d") == pdf.group(1)):
                    continue
                k = pdf.group(1)
                if k not in best or d.isoformat() < best[k][0]:
                    best[k] = (d.isoformat(), f"法說_{co}", m.group(4))
        rows += best.values()
        print(f"法說 {co}：{len(best)} 場")
    return sorted(set(rows))


def main():
    rows = [(d, "央行理監事會", "16:00") for d in cbc()]
    rows += mops()
    rows.sort()
    with open(os.path.join(HERE, "tw_events.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "event", "time"])
        w.writerows(rows)
    print(f"寫入 tw_events.csv {len(rows)} 筆")


if __name__ == "__main__":
    main()
