"""D-001 日內順勢盤中盯盤（本機執行；GitHub 排程會延遲，不適合盤中）
用證交所即時加權（mis.twse.com.tw，延遲數秒）近似台指期方向；觸發時寫 research/outbox/ 並 push，由 tg-relay 轉 TG
用法：python -X utf8 backtest/live_d001_monitor.py [09:05 基準價]
  不給基準價時，程式在 09:05 自己記下當時的加權
⚠️ 規則以「台指期」價格判斷；這支用加權指數近似，開盤正逆價差在盤中收斂時會判斷錯（研究 815：11/30 台指期 10:30 -0.66% 應做空，加權只 -0.37% 未觸發）。期交所即時 API 從本機連不上，改用前請先確認。
規則同決策紀錄 D-001：10:30 比 09:05 漲跌 ≥0.5% 順勢，或 09:30～12:30 第一次 ±1% 順勢；一天最多 1 筆；觸發後通知停損價與 13:25～13:44 平倉
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=8))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_t00.tw&json=1&delay=0"


def quote():
    r = json.loads(urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read())
    m = r["msgArray"][0]
    return m["t"][:5], float(m["z"])


def push(name, text):
    p = os.path.join(ROOT, "research", "outbox", name)
    open(p, "w", encoding="utf-8").write(text)
    for cmd in (["git", "add", p], ["git", "commit", "-qm", f"D-001 盤中通知：{name}"]):
        subprocess.run(cmd, cwd=ROOT, check=False)
    for _ in range(5):
        if subprocess.run(["git", "pull", "-q", "--rebase", "--autostash"], cwd=ROOT).returncode == 0 and \
                subprocess.run(["git", "push", "-q"], cwd=ROOT).returncode == 0:
            break
        time.sleep(15)
    print(text, flush=True)


def main():
    day = datetime.now(TZ).strftime("%Y%m%d")
    base = float(sys.argv[1]) if len(sys.argv) > 1 else None
    checked_1030 = False
    while True:
        now = datetime.now(TZ).strftime("%H:%M")
        if now > "12:31":
            push(f"{day}-d001-none.md", f"⏱️ {day[4:6]}/{day[6:]} 日內順勢：到 12:30 都沒觸發，今天不用做（D-001）")
            return
        try:
            t, px = quote()
        except Exception as e:  # noqa: BLE001
            print(f"{now} 報價失敗：{e}", flush=True)
            time.sleep(60)
            continue
        if base is None:
            if t >= "09:05":
                base = px
                print(f"{t} 記下 09:05 基準 {base:,.2f}", flush=True)
            time.sleep(30)
            continue
        ch = px / base - 1
        sig = None
        if "09:30" <= t <= "12:30" and abs(ch) >= 0.01:
            sig = f"09:30～12:30 第一次 {ch:+.2%}"
        elif t >= "10:30" and not checked_1030:
            checked_1030 = True
            if abs(ch) >= 0.005:
                sig = f"10:30 比 09:05 {ch:+.2%}"
        print(f"{t} 加權 {px:,.2f}（{ch:+.2%}）", flush=True)
        if sig:
            side = "做多" if ch > 0 else "做空"
            stop = px * (1 - 0.0075) if ch > 0 else px * (1 + 0.0075)
            push(f"{day}-d001-signal.md",
                 f"🚨 日內順勢觸發（D-001）：{side}\n"
                 f"・{t} 加權 {px:,.0f}，{sig}（09:05 基準 {base:,.0f}）\n"
                 f"・現在用市價{side} 1 倍名目台指期（約每 196 萬 1 口小台／每 39 萬 1 口微台）\n"
                 f"・立刻掛停損：台指期進場價{'下' if ch > 0 else '上'}方 0.75%（加權約 {stop:,.0f}）\n"
                 f"・13:25～13:44 平倉、不留倉；停損出場後今天不再進\n"
                 f"（⚠️ 盯盤用加權指數近似，請用台指期報價確認方向；停損用台指期成交價算 0.75%，研究 815）")
            return
        time.sleep(60)


if __name__ == "__main__":
    main()
