"""研究 2049（session D，使用者 12/14 指定）：實盤追蹤——各規則上線後實際觸發與損益對帳
期間：2026-11-24（V、融資過熱上線）～ 資料最後一天；P 11/25 起（11/26 起 1x、11/27 起 C2）、D 11/26 起、D-001 11/30 起
資料：加權收盤 data/taiex_daily.csv；台指期真實 1 分 K backtest/tx_1min.csv（日盤＋夜盤，近月）；S&P500 即時向 Yahoo 抓（不寫檔）；
     台指 VIX backtest/vixtwn.csv；融資 data/margin_ratio.csv
做法（照現行規則重算，不依賴日報當時的輸出）：
  主策略：週五收盤 > MA60×1.01 → 下一交易日收盤進；週五收盤 < MA80×0.975 → 出；融資過熱（融資÷指數 高於 250 日平均 17.5% 或 z>2）→ 出且不進
  P：夜盤（前一天 13:45 → 當天 05:00 最後一筆）跌 ≥2% 或 S&P 前一晚跌 ≥2% → 當天 08:45 開盤進、下一交易日 08:45 開盤出；倍數 C2
  D：加權 20 日報酬 − S&P 20 日報酬（台股該日前最後一個美股收盤）≤ -10% → 隔天開盤 0.5x，第 5 個交易日收盤出；持有中不重複
  V：主策略在場才做 → 檢查主策略狀態即可
  D-001：引用 backtest/health_d001.py 的結果
成本：每筆來回 3 點
用法：python -X utf8 backtest/research_2049_實盤追蹤.py
"""
import csv
import datetime as dtm
import json
import os
import subprocess
import sys
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
START = "2026-11-24"
COST = 3.0


def taiex():
    rows = list(csv.reader(open(os.path.join(ROOT, "data", "taiex_daily.csv"), encoding="utf-8")))
    out = []
    for r in rows:
        if r and r[0].isdigit():
            d = f"{r[0][:4]}-{r[0][4:6]}-{r[0][6:]}"
            out.append((d, float(r[1])))
    return out


def tx1():
    day, night = {}, {}
    for r in csv.DictReader(open(os.path.join(HERE, "tx_1min.csv"), encoding="utf-8")):
        tgt = day if r["session"] == "day" else night
        tgt.setdefault(r["trade_day"], []).append((r["ts"], float(r["open"]), float(r["close"])))
    for t in (day, night):
        for k in t:
            t[k].sort()
    return day, night


def spx():
    u = "https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC?range=6mo&interval=1d"
    d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read())
    res = d["chart"]["result"][0]
    out = {}
    for t, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]):
        if c is not None:
            out[dtm.datetime.utcfromtimestamp(t).date().isoformat()] = float(c)
    return dict(sorted(out.items()))


def main():
    L = ["研究 2049：實盤追蹤——上線後實際觸發與損益（照現行規則重算；台指期真實 1 分 K；每筆扣 3 點）", ""]
    tx = taiex()
    D = [d for d, _ in tx]
    C = np.array([c for _, c in tx])
    ix = {d: k for k, d in enumerate(D)}
    day, night = tx1()
    sp = spx()
    spd = list(sp)
    vix = {r["date"]: float(r["vix"]) for r in csv.DictReader(open(os.path.join(HERE, "vixtwn.csv")))}
    last = D[-1]
    L.append(f"資料：加權到 {last}；台指期 1 分 K 到 {max(day)}；S&P 到 {spd[-1]}；台指 VIX 到 {max(vix)}")
    L.append("")

    # ---- 主策略 ----
    ma60 = np.array([C[max(0, k - 59):k + 1].mean() for k in range(len(C))])
    ma80 = np.array([C[max(0, k - 79):k + 1].mean() for k in range(len(C))])
    mr = list(csv.reader(open(os.path.join(ROOT, "data", "margin_ratio.csv"), encoding="utf-8")))
    mrat = {}
    for r in mr:
        if r and r[0].isdigit():
            mrat[f"{r[0][:4]}-{r[0][4:6]}-{r[0][6:]}"] = float(r[1]) / float(r[2])
    md = sorted(mrat)
    mv = np.array([mrat[d] for d in md])

    def overheat(d):
        k = int(np.searchsorted(md, d, side="right")) - 1
        if k < 250:
            return None
        w = mv[k - 250:k]
        dev = mv[k] / w.mean() - 1
        z = (mv[k] - w.mean()) / w.std()
        return dev > 0.175 or z > 2, dev, z

    L.append("一、主策略（週五判斷）")
    k0 = ix[START] - 10
    for k in range(k0, len(D)):
        d = D[k]
        if dtm.date.fromisoformat(d).weekday() == 4 or k == len(D) - 1:
            oh = overheat(d)
            ohs = "—" if oh is None else f"融資偏離 {oh[1]:+.1%}／z {oh[2]:.1f}{'（過熱）' if oh[0] else ''}"
            L.append(f"  {d}{'（最後一天，非週五）' if dtm.date.fromisoformat(d).weekday() != 4 else ''}：收 {C[k]:,.0f}｜進場線 MA60×1.01 {ma60[k] * 1.01:,.0f}｜出場線 MA80×0.975 {ma80[k] * 0.975:,.0f}｜{ohs}｜"
                     + ("站上進場線" if C[k] > ma60[k] * 1.01 else "低於進場線"))
    L.append("")

    # ---- P ----
    def prev_td(d):
        k = ix.get(d)
        return D[k - 1] if k else None

    def sp_prev_night(d):
        # 台股 d 開盤前最後一個美股收盤的日報酬
        j = int(np.searchsorted(spd, d)) - 1
        if j < 1:
            return None
        return sp[spd[j]] / sp[spd[j - 1]] - 1, spd[j]

    def c2(d, instate):
        ks = sorted(x for x in vix if x < d)[-3:]
        v = float(np.median([vix[x] for x in ks])) if ks else None
        if v is None:
            return 1.0, None
        return ((1.0 if instate else 0.0) if v < 25 else 1.0 if v < 35 else 1.5), v

    L.append("二、P 恐慌隔天做多（夜盤或 S&P 前一晚跌 ≥2%）")
    pt = []
    tdays = sorted(day)
    for d in tdays:
        if d < "2026-11-25":
            continue
        pd_ = prev_td(d)
        nr = None
        if pd_ in day and d in night and night[d]:
            nr = night[d][-1][2] / day[pd_][-1][2] - 1
        u = sp_prev_night(d)
        trig = (nr is not None and nr <= -0.02) or (u is not None and u[0] <= -0.02)
        if not trig:
            continue
        k = tdays.index(d)
        if k + 1 >= len(tdays):
            L.append(f"  {d}：觸發（夜盤 {nr:+.1%}、S&P {u[0]:+.1%}），出場日資料還沒有")
            continue
        size, v = c2(d, False)
        ent = day[d][0][1]
        ex = day[tdays[k + 1]][0][1]
        r = (ex - ent - COST) / ent
        pt.append((d, size, r))
        L.append(f"  {d}：夜盤 {nr:+.1%}、S&P（{u[1]}）{u[0]:+.1%}｜VIX 中位 {v}→ 倍數 {size}｜{ent:,.0f}→{ex:,.0f} 每 1x {r:+.2%}、實際 {size * r:+.2%}")
    if pt:
        L.append(f"  合計（實際倍數）{sum(s * r for _, s, r in pt):+.2%}，{len(pt)} 筆，勝 {sum(1 for _, s, r in pt if r > 0)}")
    L.append("")

    # ---- D ----
    L.append("三、D 台美背離（加權 20 日 − S&P 20 日 ≤ -10%）")
    dt_ = []
    k = ix["2026-11-26"] - 1
    while k < len(D) - 1:
        d = D[k]
        j = int(np.searchsorted(spd, d)) - 1
        if j >= 20 and k >= 20:
            gap = (C[k] / C[k - 20] - 1) - (sp[spd[j]] / sp[spd[j - 20]] - 1)
            if gap <= -0.10:
                e = D[k + 1]
                xk = min(k + 5, len(D) - 1)
                x = D[xk]
                if e in day and x in day:
                    ent, exv = day[e][0][1], day[x][-1][2]
                    r = (exv - ent - COST) / ent
                    done = xk == k + 5
                    dt_.append((e, r, done))
                    L.append(f"  {d} 收盤後背離 {gap:+.1%} → {e} 開盤進 {ent:,.0f}，{x} 收盤{'出' if done else '（持有中，暫算）'} {exv:,.0f}：每 1x {r:+.2%}、0.5x {0.5 * r:+.2%}")
                k = k + 5
                continue
        k += 1
    if not dt_:
        L.append("  上線後沒有觸發")
    L.append("")

    # ---- D-001 ----
    L.append("四、D-001 日內順勢（backtest/health_d001.py）")
    try:
        o = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "health_d001.py")], capture_output=True, text=True, encoding="utf-8", timeout=600).stdout
        L += ["  " + x for x in o.strip().splitlines()]
    except Exception as ex:
        L.append(f"  執行失敗：{ex}")
    L.append("")
    L.append("五、V 爆量收黑、F 外資雙指標：只在主策略在場時做；上線後主策略狀態見第一段")
    L.append("六、年底（12/28 收盤進、2027/1/8 收盤出）與春節（2027/1/27 進、2/1 出）尚未到")
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2049_實盤追蹤.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
