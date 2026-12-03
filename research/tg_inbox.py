"""把 Telegram bot 收到的新訊息存進 research/inbox/（給 GitHub Actions tg-inbox 用；本機 Claude 定期 git pull 讀取並回覆到 research/outbox/）

- 只收 TG_CHAT_ID 這個聊天室的訊息（其他人傳給 bot 的一律丟棄，避免陌生人下指令）
- 讀到的最後 update_id 存在 research/inbox/.offset，下次從下一則開始
- 每則存成 research/inbox/YYYYMMDD-HHMMSS-<update_id>.md；收到後回覆一句「已收到」
需要環境變數 TG_BOT_TOKEN、TG_CHAT_ID。用法：python -X utf8 research/tg_inbox.py
"""
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
INBOX = os.path.join(HERE, "inbox")
OFFSET = os.path.join(INBOX, ".offset")
TW = timezone(timedelta(hours=8))


def api(token, method, **params):
    body = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}", data=body)
    return json.loads(urllib.request.urlopen(req, timeout=30).read())


def main():
    token, chat = os.environ["TG_BOT_TOKEN"], str(os.environ["TG_CHAT_ID"]).strip()
    os.makedirs(INBOX, exist_ok=True)
    offset = int(open(OFFSET).read().strip()) if os.path.exists(OFFSET) else 0
    try:
        res = api(token, "getUpdates", offset=offset + 1 if offset else 0, timeout=0, allowed_updates='["message"]')
    except urllib.error.HTTPError as e:
        print("getUpdates 失敗：", e.code, e.read()[:200])  # 409＝bot 有設 webhook
        return
    got = 0
    for u in res.get("result", []):
        offset = max(offset, u["update_id"])
        msg = u.get("message") or {}
        if str(msg.get("chat", {}).get("id")) != chat:
            continue  # 不是使用者本人的聊天室
        text = msg.get("text") or msg.get("caption") or ""
        if not text.strip():
            continue
        ts = datetime.fromtimestamp(msg.get("date", 0), TW)
        fn = os.path.join(INBOX, f"{ts:%Y%m%d-%H%M%S}-{u['update_id']}.md")
        with open(fn, "w", encoding="utf-8") as f:
            f.write(f"時間：{ts:%Y-%m-%d %H:%M:%S}（台灣）\n\n{text}\n")
        got += 1
    with open(OFFSET, "w") as f:
        f.write(str(offset))
    if got:
        api(token, "sendMessage", chat_id=chat, text=f"📥 已收到 {got} 則，本機 Claude 會在下次檢查（約 10～30 分鐘內）回覆")
    print("新訊息", got, "則；offset", offset)


if __name__ == "__main__":
    main()
