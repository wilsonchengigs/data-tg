"""研究 2000（session D 稽核）：report.py strategy_state 與 strategy_v3 回測引擎，全期間逐日比對主策略狀態

重點：日報的 strategy_state 每次只拿 taiex_daily(date, months=14) 的收盤（約 13～14 個月）從「空手」開始重跑，
回測從 1997 年一路跑下來。進出場線不對稱（進 MA60×1.01、出 MA80×0.975）＋過熱出場旗標都是路徑相依，
冷啟動可能和真實狀態不同。這裡：
  A. 全歷史一次跑 report.strategy_state（同一份收盤、同一份融資熱度）→ 應與回測 100% 一致（規則等價）
  B. 每個交易日 d 都模擬日報的 14 個月窗口冷啟動 → 與回測狀態不同的日子有幾天、在哪裡
融資熱度兩邊共用 strategy_v3 的 DEV／Z（只檢驗狀態機與窗口，不檢驗資料來源；資料來源一致性見研究 198）
"""
import os
import sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import strategy_v3 as V  # noqa: E402
import report  # noqa: E402

DAYS = [d.replace("-", "") for d in V.DAYS]
WE = dict(zip(DAYS, V.WE))
report.is_week_end = lambda d: WE[d]  # 不連網；用回測的週末旗標（研究 270 的休市處理在回測裡等同）
HEAT = {d: (V.DEV[i], V.Z[i]) for i, d in enumerate(DAYS) if V.DEV[i] is not None}
CLOSES = list(zip(DAYS, V.PX))


def bt_states():
    """strategy_v3.run 的狀態機（不算淨值），回傳每天收盤後的 state"""
    st, heat_out, out = 0, False, []
    for i in range(V.N):
        if i >= 260:
            if not V.WE[i] and st == 1 and V.hot_at(i):
                st, heat_out = 0, True
            elif V.WE[i]:
                hot, p, above = V.hot_at(i), V.PX[i], V.PX[i] >= V.M80[i] * 0.975
                if st == 0:
                    if heat_out and not above:
                        heat_out = False
                    cooled = V.DEV[i] is None or (V.DEV[i] < 0.125 and V.Z[i] <= 2.0)
                    if (p > V.M60[i] * 1.01 and not hot) or (heat_out and cooled and above):
                        st, heat_out = 1, False
                elif hot:
                    st, heat_out = 0, True
                elif not above:
                    st, heat_out = 0, False
        out.append(st)
    return out


def window_start(d):
    """report.taiex_daily(date, months=14) 的起點"""
    return (datetime.strptime(d[:6] + "01", "%Y%m%d") - timedelta(days=31 * 13)).strftime("%Y%m01")


def main():
    bs = bt_states()
    i0 = DAYS.index(next(d for d in DAYS if d >= "20020101"))
    # A：全歷史一次（report 版從第 1 天就算過熱、回測 260 天後才開始，所以從 2002 比）
    diff_a = []
    for i in range(i0, V.N, 1):
        if i % 20 and i != V.N - 1:  # 全歷史每 20 天抽一次（每次都要從頭跑，O(N²)）
            continue
        st = report.strategy_state(CLOSES[:i + 1], HEAT)[0]
        if int(st) != bs[i]:
            diff_a.append(DAYS[i])
    n_a = len(range(i0, V.N, 20))
    print(f"A. 全歷史一次跑：抽 {n_a} 天，不一致 {len(diff_a)} 天 {diff_a[:10]}")

    # B：日報 14 個月窗口冷啟動
    diff_b = []
    for i in range(i0, V.N):
        d = DAYS[i]
        s = window_start(d)
        w = [c for c in CLOSES[:i + 1] if c[0] >= s]
        st = report.strategy_state(w, HEAT)[0]
        if int(st) != bs[i]:
            diff_b.append((d, bs[i], int(st)))
    n_b = V.N - i0
    print(f"B. 日報 14 個月窗口冷啟動：{n_b} 個交易日，不一致 {len(diff_b)} 天（{len(diff_b) / n_b:.2%}）")
    # 併成段
    segs, cur = [], None
    for d, b, r in diff_b:
        if cur and DAYS.index(d) == DAYS.index(cur[1]) + 1:
            cur[1] = d
        else:
            cur = [d, d, b, r]
            segs.append(cur)
    for a, b, bv, rv in segs:
        print(f"   {a}～{b}  回測={'在場' if bv else '空手'}  日報={'在場' if rv else '空手'}")
    recent = [x for x in diff_b if x[0] >= "20250101"]
    print(f"   2025 年起不一致 {len(recent)} 天")


if __name__ == "__main__":
    main()
