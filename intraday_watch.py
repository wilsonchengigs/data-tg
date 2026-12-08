"""日內順勢（D-001）盤中提醒：本機 Windows 排程 08:55 啟動，盤中盯台指期近月即時價，該進場／停損／平倉時用 @igs_tw_bot 發 TG

流程（規則同 report.py 的 D-001 段落）：
  08:55 判斷今天條件（主策略空手或加權 < MA20，且台指 VIX ≥20 或前晚美國 VIX ≥18）→ 發一則「今天做不做」
  09:05 記下台指期近月價（基準）
  09:30～12:30 第一次比基準漲跌 ≥1%，或 10:30 比基準漲跌 ≥0.5% → 發「進場」（方向、參考價、停損價）
  進場後跌破／漲破反向 0.75% → 發「停損」；13:25 → 發「平倉」；12:30 還沒觸發 → 發「今天不進場」
即時價：期交所 MIS getQuoteList（台指期各月份取成交量最大者；約 5～15 秒延遲）；抓不到連續 5 分鐘會通知
TG：用日報 bot 發——本機有 TG_BOT_TOKEN 就直接發，沒有就 gh 觸發 .github/workflows/tg-send.yml 由 Secrets 代發；都失敗改用 @igs_tw_bot（IGS_BOT_TOKEN＋TG_CHAT_ID）；token 不寫進檔案。
排程：Windows「TG Intraday Watch」每個平日 08:55（休市程式自己跳過；09:15 後才啟動會通知自己看盤）。log 在 %USERPROFILE%\\.tg-igs\\intraday_watch.log
用法：pythonw intraday_watch.py [--dry]（--dry 只印不發）
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TW = timezone(timedelta(hours=8))
DRY = "--dry" in sys.argv
LOG = os.path.join(os.path.expanduser("~"), ".tg-igs", "intraday_watch.log")
POLL = 20  # 秒


def now():
    return datetime.now(TW)


def log(msg):
    line = f"{now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def env_opt(name):
    """環境變數（Windows 再從 HKCU\\Environment 讀）；沒有回 None"""
    v = os.environ.get(name)
    if not v and sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                v = winreg.QueryValueEx(k, name)[0]
        except OSError:
            v = None
    return str(v).strip() if v else None


def tg(text):
    """優先用日報 bot（TG_BOT_TOKEN，chat 用 STOCK_CHAT_ID 或 TG_CHAT_ID）；沒有或失敗才用 @igs_tw_bot"""
    log("TG: " + text.replace("\n", " ｜ "))
    if DRY:
        return
    import urllib.parse
    if not env_opt("TG_BOT_TOKEN"):
        # 本機沒有日報 bot token：觸發 GitHub「日報 bot 代發訊息」（手動觸發不靠排程，約 20～40 秒送達）
        import subprocess
        gh = r"C:\Program Files\GitHub CLI\gh.exe"
        try:
            r = subprocess.run([gh, "workflow", "run", "tg-send.yml", "-R", "wilsonchengigs/data-tg", "-f", f"text={text}"],
                               capture_output=True, text=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode == 0:
                return
            log(f"gh 觸發失敗：{r.stderr.strip()[:200]}")
        except Exception as e:  # noqa: BLE001
            log(f"gh 觸發失敗：{e}")
    bots = []
    tok, chat = env_opt("TG_BOT_TOKEN"), env_opt("STOCK_CHAT_ID") or env_opt("TG_CHAT_ID")
    if tok and chat:
        bots.append(("日報 bot", tok, chat))
    tok2, chat2 = env_opt("IGS_BOT_TOKEN"), env_opt("TG_CHAT_ID")
    if tok2 and chat2:
        bots.append(("igs bot", tok2, chat2))
    for name, tk, ch in bots:
        for i in range(3):
            try:
                body = urllib.parse.urlencode({"chat_id": ch, "text": text}).encode()
                urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{tk}/sendMessage", data=body), timeout=30).read()
                return
            except Exception as e:  # noqa: BLE001
                log(f"TG（{name}）發送失敗 {i + 1}：{type(e).__name__}")
                time.sleep(10)
    log("TG 全部發送失敗")


def tx_price():
    """台指期近月（成交量最大的月份）最新成交價"""
    body = json.dumps({"MarketType": "0", "SymbolType": "F", "KindID": "1", "CID": "TXF", "ExpireMonth": "",
                       "RowSize": "全部", "PageNo": "", "SortColumn": "", "AscDesc": "A"}).encode()
    req = urllib.request.Request("https://mis.taifex.com.tw/futures/api/getQuoteList", data=body,
                                 headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"})
    q = json.loads(urllib.request.urlopen(req, timeout=15).read())["RtData"]["QuoteList"]
    q = [x for x in q if x["SymbolID"].endswith("-F") and float(x["CLastPrice"] or 0) > 0]
    best = max(q, key=lambda x: float(x["CTotalVolume"] or 0))
    return float(best["CLastPrice"]), best["DispCName"]


def wait_until(hh, mm):
    while now() < now().replace(hour=hh, minute=mm, second=0, microsecond=0):
        time.sleep(5)


def condition(date):
    """(是否做, 說明)；沿用 report.py 的 D-001 判斷"""
    import report as R
    closes = [x for x in R.taiex_daily(date) if x[0] < date]
    main_on = R.strategy_state(closes, R.heat_series(R.load_margin_ratio()))[0]
    ok, why = R.intraday_cond(closes, main_on)
    if not ok:
        return False, "主策略在場且加權在 20 日線上", main_on
    hit, vdesc = R.intraday_tw_vol(date)
    if hit:
        return True, f"{why}＋{vdesc}", main_on
    us = R.vix_us_last(date)
    if us and us[1] >= R.INTRA_US_VIX:
        return True, f"{why}＋美國 VIX {us[1]:.1f}", main_on
    return False, f"{why}，但{vdesc}、美國 VIX {us[1] if us else '抓不到'} 都未達門檻", main_on


def main():
    import report as R
    d = now().date()
    date = d.strftime("%Y%m%d")
    if not R.is_trading_day(d):
        log("今天休市")
        return
    try:
        ok, why, main_on = condition(date)
    except Exception as e:  # noqa: BLE001
        ok, why, main_on = True, f"條件判斷失敗（{e}），先照成立盯盤，請自行確認", False
    if not ok:
        tg(f"⏱️ 日內順勢 {d.month}/{d.day}：今天不做（{why}）")
        return
    size = "（主策略在場：若已持有 P／V 多單，日內多單只做 0.5 倍）" if main_on else ""
    tg(f"⏱️ 日內順勢 {d.month}/{d.day}：今天條件成立（{why}）。09:05 記基準，09:30 後漲跌 ≥1% 或 10:30 漲跌 ≥0.5% 會再通知進場{size}")
    if now() > now().replace(hour=9, minute=15, second=0, microsecond=0):
        tg("⚠️ 日內順勢：提醒程式啟動太晚（電腦晚開機？），抓不到 09:05 基準價，今天請自己看盤")
        return
    wait_until(9, 5)
    base = None
    for _ in range(30):
        try:
            base, name = tx_price()
            break
        except Exception as e:  # noqa: BLE001
            log(f"抓價失敗：{e}")
            time.sleep(10)
    if base is None:
        tg("⚠️ 日內順勢：09:05 抓不到台指期報價，今天請自己看盤（基準＝09:05 台指期價）")
        return
    log(f"09:05 基準 {name} {base:.0f}")
    pos = None  # (方向, 進場價, 停損價)
    checked_1030 = False
    fails = 0
    while True:
        t = now()
        hm = t.hour * 60 + t.minute
        if hm >= 13 * 60 + 25:
            if pos:
                p = tx_price()[0]
                pts = pos[0] * (p - pos[1])
                tg(f"🔔 日內順勢：13:25 平倉（{'多' if pos[0] > 0 else '空'}單，現價約 {p:,.0f}，約 {pts:+,.0f} 點）——13:44 前出完")
            return
        try:
            p = tx_price()[0]
            fails = 0
        except Exception as e:  # noqa: BLE001
            fails += 1
            log(f"抓價失敗 {fails}：{e}")
            if fails == 15:
                tg("⚠️ 日內順勢：台指期報價已約 5 分鐘抓不到，請自己看盤")
            time.sleep(POLL)
            continue
        r = p / base - 1
        if pos is None:
            sig = None
            if 9 * 60 + 30 <= hm <= 12 * 60 + 30 and abs(r) >= 0.01:
                sig = "09:30～12:30 第一次漲跌 ≥1%"
            elif hm >= 10 * 60 + 30 and not checked_1030:
                checked_1030 = True
                if abs(r) >= 0.005:
                    sig = "10:30 比 09:05 漲跌 ≥0.5%"
            if sig:
                s = 1 if r > 0 else -1
                stop = p * (1 - s * 0.0075)
                pos = (s, p, stop)
                tg(f"🎯 日內順勢 進場：{'做多' if s > 0 else '做空'}（{sig}：09:05 {base:,.0f} → 現在 {p:,.0f}，{r:+.2%}）\n"
                   f"立刻掛停損 {stop:,.0f}（反向 0.75%）；13:25～13:44 平倉；一天只做這 1 筆")
            elif hm > 12 * 60 + 30:
                tg(f"⏱️ 日內順勢：12:30 前沒有觸發（現在 {p:,.0f}，比 09:05 {r:+.2%}），今天不進場")
                return
        else:
            s, e, stop = pos
            if s * (p - stop) <= 0:
                tg(f"🛑 日內順勢 停損：{'多' if s > 0 else '空'}單 {e:,.0f} → {p:,.0f}（約 {s * (p - e):+,.0f} 點），今天不再進場")
                return
        time.sleep(POLL)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        log(f"程式錯誤：{e}")
        tg(f"⚠️ 日內順勢盤中提醒程式出錯：{e}；今天請自己看盤")
