"""研究 837（session B）：主策略空手、還沒站上進場線（MA60×1.01），5 日內加權急彈 ≥ k%
事件：每段空手期第一次觸發（獨立事件，研究 717）；k＝8／10／12%
看：之後 5／10／20／60 日加權報酬、多久 v3 進場、進場前會不會跌回事件日以下
對照：同一批空手且在進場線下的日子隨機抽同樣筆數 2000 次（p 值＝隨機平均 ≥ 事件平均的比例）
"""
import os, random, statistics as st, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V

N, DAYS, PX, WE, M60, M80 = V.N, V.DAYS, V.PX, V.WE, V.M60, V.M80
# v3 狀態（與 V.run 相同邏輯，只記狀態）
STATE = [0] * N
state, heat_out = 0, False
for i in range(N):
    if i >= 260 and not WE[i] and state == 1 and V.hot_at(i):
        state, heat_out = 0, True
    elif WE[i] and i >= 260:
        hot = V.hot_at(i); p = PX[i]; above = p >= M80[i] * 0.975
        if state == 0:
            if heat_out and not above:
                heat_out = False
            cooled = V.DEV[i] is None or (V.DEV[i] < 0.125 and V.Z[i] <= 2.0)
            if (p > M60[i] * 1.01 and not hot) or (heat_out and cooled and above):
                state, heat_out = 1, False
        elif hot:
            state, heat_out = 0, True
        elif not above:
            state, heat_out = 0, False
    STATE[i] = state

def fwd(i, h):
    return PX[i + h] / PX[i] - 1 if i + h < N else None

H = [5, 10, 20, 60]
pool = [i for i in range(265, N - 60) if STATE[i] == 0 and PX[i] <= M60[i] * 1.01]
print(f"資料 {DAYS[0]}～{DAYS[-1]}；最後一天 狀態={STATE[-1]} 加權={PX[-1]:.0f} 進場線={M60[-1]*1.01:.0f} 5日={PX[-1]/PX[-6]-1:+.1%}")
for k in (0.08, 0.10, 0.12):
    ev, last_seg = [], None
    for i in range(265, N):
        if STATE[i] == 0 and PX[i] <= M60[i] * 1.01 and PX[i] / PX[i - 5] - 1 >= k:
            seg = max(j for j in range(i + 1) if STATE[j - 1] == 1 or j == 265) if True else 0
            if seg != last_seg:
                ev.append(i); last_seg = seg
    print(f"\n== k={k:.0%}：{len(ev)} 次 ==")
    for i in ev:
        j = next((j for j in range(i, N) if STATE[j] == 1), None)
        wait = (j - i) if j else None
        dip = min(PX[i:j + 1 if j else N]) / PX[i] - 1
        ent = f"{DAYS[j]} 等{wait}天 進場價比事件 {PX[j]/PX[i]-1:+.1%}" if j else "尚未進場"
        fs = " ".join(f"{h}日{fwd(i,h):+.1%}" if fwd(i, h) is not None else f"{h}日 -" for h in H)
        print(f"  {DAYS[i]} 距進場線 {PX[i]/(M60[i]*1.01)-1:+.1%} | {fs} | {ent} | 期間最低 {dip:+.1%}")
    for h in H:
        xs = [fwd(i, h) for i in ev if fwd(i, h) is not None]
        if not xs: continue
        base = [fwd(i, h) for i in pool]
        m = st.mean(xs); random.seed(837 + h)
        sims = [st.mean(random.sample(base, len(xs))) for _ in range(2000)]
        p = sum(s >= m for s in sims) / len(sims)
        print(f"  {h} 日：事件平均 {m:+.2%}（中位 {st.median(xs):+.2%}，正 {sum(x>0 for x in xs)}/{len(xs)}）vs 空手日平均 {st.mean(base):+.2%}；p={p:.3f}")
