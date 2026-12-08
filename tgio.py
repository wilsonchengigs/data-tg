"""日報的底層工具：HTTP 退避重試、證交所 JSON 抓取、data/ CSV 快取讀寫、Telegram 發送（只用標準函式庫）
report.py 與 backtest/ 腳本都從這裡取用（report 仍會重新匯出同名函式，舊的 report.xxx 用法照舊）"""
import csv
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# 2026-11-30 21:30 日報失敗「HTTP Error 307」：證交所先設 cookie 再 307 轉回原網址，urllib 預設不帶 cookie 會一直被轉到放棄。
# 全域裝上 cookie 處理（urllib.request.urlopen 都會走這個 opener，backtest/ 腳本也受惠）
urllib.request.install_opener(urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())))

UA = {"User-Agent": "Mozilla/5.0 (data-tg report)"}
RETRY_HTTP = (307, 308, 429)  # 轉址迴圈（多半是證交所防爬／維護）與限流：等一下再試
_JSON_MEMO = {}  # 同一次執行裡同一個網址只抓一次（例如當月 FMTQIK 成交量與指數都要用）
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def urlopen_retry(req, tries: int = 3, retry_post: bool = False):
    """urlopen（逾時 30 秒）＋退避重試：307／308／429／5xx／連線錯誤等 2、4 秒再試，其他 HTTP 錯誤（404 等）直接丟。
    POST（Telegram）預設只在 HTTP 錯誤碼時重試——連線逾時時訊息可能已送出，重試會重複"""
    for k in range(tries):
        try:
            return urllib.request.urlopen(req, timeout=30)
        except urllib.error.HTTPError as e:
            if k == tries - 1 or not (e.code in RETRY_HTTP or e.code >= 500):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if k == tries - 1 or (req.data is not None and not retry_post):
                raise
        time.sleep(2 ** (k + 1))


def fetch(req, tries: int = 4, timeout: int = 60) -> bytes:
    """查詢用（GET 或查詢型 POST，重送不會有副作用）：連線＋讀取一起重試。
    2026-12-03 補送 12/02 日報兩次都「The read operation timed out」：urlopen_retry 只包住連線，
    連上後 res.read() 逾時直接失敗。這裡把讀取也包進去，等 5、10、15 秒再試，逾時拉長到 60 秒。
    Telegram 發送不要用這個（逾時時訊息可能已送出），照舊用 urlopen_retry"""
    for k in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as res:
                return res.read()
        except urllib.error.HTTPError as e:
            if k == tries - 1 or not (e.code in RETRY_HTTP or e.code >= 500):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            if k == tries - 1:
                raise
        time.sleep(5 * (k + 1))


def get_json(url: str) -> dict:
    if url in _JSON_MEMO:
        return _JSON_MEMO[url]
    req = urllib.request.Request(url, headers=UA)
    data = json.loads(fetch(req).decode("utf-8"))
    time.sleep(2)  # 證交所對短時間大量請求會擋，間隔一下
    if data.get("stat") == "OK":
        _JSON_MEMO[url] = data
    return data


def load_csv(name: str) -> dict:
    """data/{name}：第一欄日期 YYYYMMDD → 其餘欄位（字串）"""
    path = os.path.join(DATA_DIR, name)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8", newline="") as f:
        lines = [r for r in csv.reader(f) if r][1:]
    return {r[0]: r[1:] for r in lines}


def save_csv(name: str, header: str, rows: dict):
    with open(os.path.join(DATA_DIR, name), "w", encoding="utf-8", newline="") as f:
        f.write(header + "\n")
        for d in sorted(rows):
            f.write(",".join([d] + [str(x) for x in rows[d]]) + "\n")


def num(s) -> float:
    s = str(s).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return 0.0


def tables_of(data: dict) -> list:
    """新版回傳 tables:[{fields,data}]；舊版是 fields/data 或 fields1/data1…，統一成 list"""
    if isinstance(data.get("tables"), list):
        return data["tables"]
    out = []
    if "fields" in data:
        out.append({"fields": data["fields"], "data": data.get("data", [])})
    for i in range(1, 20):
        if f"fields{i}" in data:
            out.append({"fields": data[f"fields{i}"], "data": data.get(f"data{i}", [])})
    return out


TG_LIMIT = 4096  # Telegram 單則訊息上限（字元）


def split_message(text: str, limit: int = TG_LIMIT) -> list:
    """超過上限時依行切成多則（不切斷一行；單行就超過才硬切）"""
    parts, cur = [], ""
    for line in text.split("\n"):
        while len(line) > limit:
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(line[:limit])
            line = line[limit:]
        if cur and len(cur) + 1 + len(line) > limit:
            parts.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        parts.append(cur)
    return parts or [""]


def _send_with(token: str, chat: str, text: str):
    for part in split_message(text):
        body = urllib.parse.urlencode({"chat_id": chat, "text": part}).encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=body)
        with urlopen_retry(req) as res:
            res.read()


def send(text: str):
    """2026-12-08 使用者要求「一定要收到、可以多寄不可少寄」：日報 bot 送失敗就改用 @igs_tw_bot（IGS_BOT_TOKEN）再送一次"""
    token, chat = os.environ["TG_BOT_TOKEN"], os.environ["TG_CHAT_ID"]
    backup = os.environ.get("IGS_BOT_TOKEN")
    try:
        _send_with(token, chat, text)
    except Exception as e:  # noqa: BLE001
        if not backup or backup == token:
            raise
        print(f"日報 bot 傳送失敗（{e}），改用備援 bot", file=sys.stderr)
        _send_with(backup, chat, f"（日報 bot 傳送失敗，改由備援 bot 代送）\n{text}")
