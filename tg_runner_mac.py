"""macOS 版 TG ↔ Claude 橋接（Windows 版是 %USERPROFILE%\\.tg-igs\\tg_runner.py＋工作排程「TG Claude Bridge」）

launchd 每 60 秒跑一次：
  1. 上一輪 claude 還在跑 → 直接結束（訊息留在 Telegram，下一輪再收）
  2. git pull；用 tg_local.fetch() 收新訊息（只收 TG_CHAT_ID，收到即確認已讀，Windows 那台不會重複處理）
  3. 有訊息 → 回「收到」→ 在倉庫目錄跑 claude -p --continue（接續上一輪對話）→ 把回覆傳回 TG

安裝（一次）：
  security add-generic-password -U -a "$USER" -s IGS_BOT_TOKEN -w     # 會提示輸入 token，不落地成檔案
  security add-generic-password -U -a "$USER" -s TG_CHAT_ID -w
  python3 tg_runner_mac.py install      # 寫 ~/Library/LaunchAgents/tw.igs.tg-bridge.plist 並載入
  python3 tg_runner_mac.py uninstall    # 停用
  python3 tg_runner_mac.py once         # 手動跑一輪（除錯用）
紀錄：~/.tg-igs/runner.log（launchd 輸出）、~/.tg-igs/inbox.log（收到的訊息）。Mac 睡眠時不會收訊。
"""
import os
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)
import tg_local  # noqa: E402

LOCK = os.path.join(tg_local.STATE_DIR, "runner.lock")
LABEL = "tw.igs.tg-bridge"
PLIST = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")
CLAUDE_TIMEOUT = 60 * 60
PROMPT_HEAD = (
    "以下是使用者從 Telegram（@igs_tw_bot）傳來的訊息。你在 data-tg 倉庫裡，照 CLAUDE.md 工作（繁體中文、"
    "改 report.py 策略規則要使用者同意、token 不可寫進檔案）。你的最終輸出會原封不動傳回 Telegram："
    "請用純文字、精簡、手機好讀；長結果寫進檔案並只回重點。\n\n"
)


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def locked():
    try:
        pid = int(open(LOCK).read().strip())
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


def run_claude(prompt):
    base = ["claude", "-p", "--permission-mode", "acceptEdits",
            "--allowedTools", "Bash", "Read", "Edit", "Write", "Grep", "Glob", "WebSearch", "WebFetch", "--"]
    for extra in (["--continue"], []):  # 沒有上一輪對話時 --continue 會失敗，改開新對話
        cmd = base[:2] + extra + base[2:] + [prompt]
        try:
            r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=CLAUDE_TIMEOUT)
        except subprocess.TimeoutExpired:
            return f"⚠️ Claude 超過 {CLAUDE_TIMEOUT // 60} 分鐘沒有完成，已中止。"
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
        log(f"claude {extra} 失敗 rc={r.returncode}: {r.stderr.strip()[:500]}")
    return f"⚠️ Claude 執行失敗（rc={r.returncode}）：{(r.stderr or r.stdout).strip()[:500]}"


def once():
    os.makedirs(tg_local.STATE_DIR, exist_ok=True)
    if locked():
        return
    with open(LOCK, "w") as f:
        f.write(str(os.getpid()))
    try:
        got = tg_local.fetch()
        if not got:
            return
        log(f"收到 {len(got)} 則")
        tg_local.send("🖥️ Mac 收到，處理中…")
        subprocess.run(["git", "pull", "-q", "--rebase", "--autostash"], cwd=REPO, capture_output=True, timeout=120)
        text = "\n\n".join(f"[{ts:%m-%d %H:%M}] {t}" for ts, _, t in got)
        reply = run_claude(PROMPT_HEAD + text)
        tg_local.send(reply)
        log("已回覆")
    finally:
        try:
            os.remove(LOCK)
        except OSError:
            pass


def install():
    os.makedirs(tg_local.STATE_DIR, exist_ok=True)
    out = os.path.join(tg_local.STATE_DIR, "runner.log")
    path = ":".join(dict.fromkeys([os.path.dirname(sys.executable), "/opt/homebrew/bin", "/usr/local/bin",
                                   "/usr/bin", "/bin", "/usr/sbin", "/sbin"]))
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key><array>
    <string>{sys.executable}</string><string>{os.path.abspath(__file__)}</string><string>once</string>
  </array>
  <key>WorkingDirectory</key><string>{REPO}</string>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>{path}</string></dict>
  <key>StartInterval</key><integer>60</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>{out}</string>
  <key>StandardErrorPath</key><string>{out}</string>
</dict></plist>
"""
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    with open(PLIST, "w") as f:
        f.write(plist)
    uid = os.getuid()
    subprocess.run(["launchctl", "bootout", f"gui/{uid}", PLIST], capture_output=True)
    r = subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", PLIST], capture_output=True, text=True)
    print("已安裝並啟動" if r.returncode == 0 else f"launchctl 失敗：{r.stderr}", PLIST)


def uninstall():
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", PLIST], capture_output=True)
    if os.path.exists(PLIST):
        os.remove(PLIST)
    print("已停用")


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"once": once, "install": install, "uninstall": uninstall}.get(cmd, lambda: sys.exit(__doc__))()
