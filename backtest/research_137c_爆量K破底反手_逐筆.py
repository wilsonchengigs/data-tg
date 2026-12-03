"""研究 137c：馬克羊夜盤當沖（影片「【實戰覆盤】夜盤當沖交易手法公開」Whisper 轉錄，research/videos/）——逐筆回測

影片裡的規則（研究 137／137b 測的「順著爆量 K 方向追」不是他的做法）：
- 爆大量的長紅 K：低點是支撐。之後價格跌破低點 1 點（低點 − 1）就空單進場（觸價單）
  爆大量的長黑 K 對稱：高點是壓力，突破高點 + 1 就多單進場
- 停損：那根爆量 K 的另一端外 1 點（例：高點 16400 → 出現 16401 就停損；實例停損 10～35 點）
- 停利：至少停損的 2～3 倍，抓前低／前高（實例 1 比 6：停損 10、停利 60）；停損大時減少口數，所以用 R（停損距離）當單位
- 進場後掛好停損停利就不用看盤
這裡的量化：
- 爆量：1 分 K 量 ≥ V 口（使用者轉述 400 口），而且是長 K（實體 ≥ B 點）
- 觸發價：最近一根爆量 K 的低點 − 1（紅 K）／高點 + 1（黑 K），新的爆量 K 出現就換成新的；有效到時段結束
- 成交：逐筆第一次碰到觸發價的那筆價格（可能跳價）；停損＝爆量 K 另一端 ± 1；停利＝進場 ∓ R 倍風險
- 一次一筆；成本每筆 C 點；時段結束強制平倉
- 結果用「每筆平均幾 R」（1 R＝停損距離，扣成本後）與「固定 1 口的點數」兩種表示
用法：python -X utf8 backtest/research_137c_爆量K破底反手_逐筆.py
"""
import importlib.util
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("r137b", os.path.join(HERE, "research_137b_夜盤爆量當沖_逐筆.py"))
r137b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r137b)
COST = float(os.environ.get("R137_COST", "2"))


def to_tick_ts(ts, add_min=1):
    from datetime import datetime, timedelta
    return (datetime.strptime(ts, "%Y-%m-%d %H:%M") + timedelta(minutes=add_min)).strftime("%Y%m%d%H%M00")


def run_session(bars, ticks, V, B, R, max_risk=None, sig_idx=None, window=None):
    """bars: [(ts, o, h, l, c, v)]；回傳 [(訊號時間, 方向, 點數損益, 風險點數)]"""
    # 依時間把 1 分 K 收盤事件與逐筆合併：每根爆量 K 收盤後（下一分鐘起）更新觸發價
    events = []
    for k, (ts, o, h, l, c, v) in enumerate(bars):
        big = (v >= V and abs(c - o) >= B and c != o) if sig_idx is None else (k in sig_idx and c != o)
        if big and (not window or window[0] <= ts[11:16] < window[1]):
            side = -1 if c > o else 1  # 紅 K 破低做空、黑 K 過高做多
            trig = l - 1 if side < 0 else h + 1
            stop = h + 1 if side < 0 else l - 1
            events.append((to_tick_ts(ts), ts, side, trig, stop))
    out = []
    ei = 0
    cur = None  # 目前有效的觸發設定
    pos = None  # (side, entry, stop, tp, 訊號時間, 風險)
    for t, px in ticks:
        while ei < len(events) and events[ei][0] <= t:
            if pos is None:
                cur = events[ei]
            ei += 1
        if pos is not None:
            side, entry, stop, tp, sts, risk = pos
            if (side > 0 and (px <= stop or px >= tp)) or (side < 0 and (px >= stop or px <= tp)):
                out.append((sts, side, side * (px - entry) - COST, risk))
                pos = None
                cur = None
            continue
        if cur is not None:
            _t0, sts, side, trig, stop = cur
            if (side < 0 and px <= trig) or (side > 0 and px >= trig):
                risk = abs(stop - px)
                if risk <= 0 or (max_risk and risk > max_risk):
                    cur = None
                    continue
                pos = (side, px, stop, px + side * R * risk, sts, risk)
    if pos is not None:
        side, entry, stop, tp, sts, risk = pos
        out.append((sts, side, side * (ticks[-1][1] - entry) - COST, risk))
    return out


def load():
    import csv
    from collections import defaultdict
    bars = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(HERE, "tx_1min.csv"), encoding="utf-8")):
        bars[(r["trade_day"], r["session"])].append((r["ts"], *(float(r[x]) for x in ("open", "high", "low", "close", "volume"))))
    _b, T = r137b.load()
    return {k: sorted(v) for k, v in bars.items() if k in T}, T


def summary(tr):
    if not tr:
        return "  0 筆"
    rs = [p / r for _s, _d, p, r in tr]
    pts = [p for _s, _d, p, _r in tr]
    w = sum(p > 0 for p in pts)
    return (f"{len(tr):3d} 筆、勝率 {w / len(tr):4.0%}、每筆 {sum(rs) / len(rs):+5.2f} R、1 口合計 {sum(pts):+7.0f} 點、"
            f"平均停損 {sum(r for *_x, r in tr) / len(tr):4.1f} 點")


def collect(B_, T, sess, **kw):
    return [x for k, b in B_.items() if k[1] == sess for x in run_session(b, T[k], **kw)]


def main():
    Bs, T = load()
    days = sorted({d for d, _ in Bs})
    L = [f"研究 137c：爆量 K 破底做空／過高做多（影片規則；{days[0]}～{days[-1]}，{len(days)} 個交易日，逐筆成交；成本 {COST:g} 點／筆）", ""]
    for sess, vols in (("night", (300, 400, 600)), ("day", (800, 1200))):
        L.append(f"【{'夜盤' if sess == 'night' else '日盤'}】量門檻 × 長 K 實體 × 停利倍數 R：")
        for V in vols:
            for B in (0, 10, 20):
                for R in (2, 3, 6):
                    L.append(f"  量≥{V:4d} 實體≥{B:2d} 停利 {R}R：{summary(collect(Bs, T, sess, V=V, B=B, R=R))}")
        L.append("")
    L.append("夜盤 400 口、實體 ≥ 10、停損上限（太遠不做）：")
    for mr in (15, 25, 40):
        for R in (2, 3, 6):
            L.append(f"  停損 ≤ {mr} 點 停利 {R}R：{summary(collect(Bs, T, 'night', V=400, B=10, R=R, max_risk=mr))}")
    # 隨機對照：每個時段隨機挑同數量的 1 分 K 當「爆量 K」，其餘規則相同
    rng = random.Random(1371)
    L.append("")
    for R in (2, 3, 6):
        real = collect(Bs, T, "night", V=400, B=10, R=R)
        rr = sum(p / r for *_x, p, r in real)
        K, beat = 200, 0
        for _ in range(K):
            tot = 0.0
            for k, b in Bs.items():
                if k[1] != "night":
                    continue
                m = sum(1 for x in b if x[5] >= 400 and abs(x[4] - x[1]) >= 10)
                idx = set(rng.sample(range(len(b)), min(m, len(b))))
                tot += sum(p / r for *_x, p, r in run_session(b, T[k], V=0, B=0, R=R, sig_idx=idx))
            beat += tot >= rr
        L.append(f"夜盤 400 口 實體≥10 停利 {R}R：合計 {rr:+.1f} R；同數量隨機 K 棒對照 p {(beat + 1) / (K + 1):.3f}")
    txt = "\n".join(L) + "\n"
    print(txt)
    open(os.path.join(HERE, "結果_研究137c_爆量K破底反手_逐筆.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
