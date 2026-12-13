"""本機直接收發 @igs_tw_bot 的 Telegram 訊息（給本機 Claude /loop 用；訊息不進 GitHub）

用法：
  python tg_local.py poll            讀新訊息（只收 TG_CHAT_ID 聊天室），印出後標記已讀
  python tg_local.py send "內容"      回覆到 TG_CHAT_ID（也可從 stdin 讀）
  python tg_local.py chatid          列出最近傳訊給 bot 的聊天室 ID（不標記已讀；設定 TG_CHAT_ID 用）
  （fetch() 給 %USERPROFILE%\.tg-igs\tg_runner.py 用：Windows 工作排程「TG Claude Bridge」每分鐘收訊，有訊息才背景跑 claude -p）
  （macOS 備援：tg_runner_mac.py＋launchd，見該檔說明；兩台可同時開，fetch() 收到就立刻向 Telegram 確認已讀，另一台不會重複處理）

需要使用者環境變數 IGS_BOT_TOKEN、TG_CHAT_ID（Windows 會再從 HKCU\\Environment 讀，新設的變數不必重開程式；
macOS 會再從「鑰匙圈」讀：security add-generic-password -U -a "$USER" -s IGS_BOT_TOKEN -w，TG_CHAT_ID 同理）。
token 只放環境變數，不可寫進任何檔案或 commit。已讀位置與訊息紀錄存在 %USERPROFILE%\\.tg-igs\\（不在倉庫內）。
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

STATE_DIR = os.path.join(os.path.expanduser("~"), ".tg-igs")
STATE = os.path.join(STATE_DIR, "state.json")
LOG = os.path.join(STATE_DIR, "inbox.log")
TW = timezone(timedelta(hours=8))


def env(name):
    v = os.environ.get(name)
    if not v and sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                v = winreg.QueryValueEx(k, name)[0]
        except OSError:
            v = None
    if not v and sys.platform == "darwin":  # launchd 不吃 shell 的 export，token 放鑰匙圈（不落地成檔案）
        import subprocess
        r = subprocess.run(["security", "find-generic-password", "-a", os.environ.get("USER", ""), "-s", name, "-w"],
                           capture_output=True, text=True)
        v = r.stdout.strip() if r.returncode == 0 else None
    if not v:
        sys.exit(f"缺少環境變數 {name}")
    return str(v).strip()


def api(method, **params):
    body = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{env('IGS_BOT_TOKEN')}/{method}", data=body)
    try:
        return json.loads(urllib.request.urlopen(req, timeout=40).read())
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} 失敗：{e.code} {e.read()[:200]!r}")  # 409＝bot 有設 webhook 或別處同時在 getUpdates


def load_state():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def fetch():
    """讀新訊息並標記已讀，回傳 [(台灣時間, update_id, 文字)]"""
    chat = env("TG_CHAT_ID")
    bot = env("IGS_BOT_TOKEN").split(":")[0]
    state = load_state()
    offset = state.get(bot, 0)
    res = api("getUpdates", offset=offset + 1 if offset else 0, timeout=0, allowed_updates='["message"]')
    got = []
    for u in res.get("result", []):
        offset = max(offset, u["update_id"])
        msg = u.get("message") or {}
        if str(msg.get("chat", {}).get("id")) != chat:
            continue  # 不是使用者本人的聊天室，丟棄
        text = msg.get("text") or msg.get("caption") or ""
        extra = [k for k in ("photo", "document", "voice", "video", "sticker") if k in msg]
        if extra:
            text += f"\n（附件：{'、'.join(extra)}，本程式不下載）"
        if text.strip():
            got.append((datetime.fromtimestamp(msg.get("date", 0), TW), u["update_id"], text))
    if res.get("result"):
        # 立刻確認已讀（offset 大於 update_id 的 getUpdates 會讓 Telegram 丟掉舊訊息）；
        # 不然要等下一次輪詢才確認，Windows 與 Mac 兩台同時開時會各處理一次
        api("getUpdates", offset=offset + 1, timeout=0, limit=1, allowed_updates='["message"]')
    os.makedirs(STATE_DIR, exist_ok=True)
    state[bot] = offset
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f)
    with open(LOG, "a", encoding="utf-8") as f:
        for ts, uid, text in got:
            f.write(f"=== {ts:%Y-%m-%d %H:%M:%S} #{uid}\n{text}\n")
    return got


def poll():
    got = fetch()
    for ts, uid, text in got:
        print(f"=== {ts:%Y-%m-%d %H:%M:%S}（台灣）#{uid}\n{text}\n")
    print(f"新訊息 {len(got)} 則")


def send(text):
    chat = env("TG_CHAT_ID")
    for i in range(0, len(text), 4000):  # Telegram 單則上限 4096 字
        api("sendMessage", chat_id=chat, text=text[i:i + 4000])
    print("sent")


def chatid():
    seen = {}
    for u in api("getUpdates", timeout=0).get("result", []):
        c = (u.get("message") or {}).get("chat") or {}
        if c:
            seen[c["id"]] = c.get("username") or c.get("first_name") or c.get("title") or ""
    for cid, name in seen.items():
        print(cid, name)
    if not seen:
        print("沒有待讀訊息：先傳一句話給 bot 再跑一次")


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "poll":
        poll()
    elif cmd == "send":
        send(" ".join(sys.argv[2:]) if len(sys.argv) > 2 else sys.stdin.read())
    elif cmd == "chatid":
        chatid()
    else:
        sys.exit(__doc__)
