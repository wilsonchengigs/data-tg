"""研究 2013（session D，稽核，接研究 103）：融資資料延遲 1 天的代價來自哪些事件
研究 103：每天檢查過熱，融資延遲 0／1 天 全期 27.6％／24.6％、回檔 -33.1％／-42.8％；差最多的年份 2026、2003、2007。
做法：延遲 1 天＝第 i 天用第 i-1 天的偏離／z。兩條每日淨值逐日比較，報酬不同的連續日期合成一段（事件），
列每段 起訖、天數、延遲 0 vs 1 的累積報酬差（對數），依貢獻排序；再算「拿掉前 k 大事件後」全期年化差還剩多少。
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy_v3 as V  # noqa: E402

DEV0, Z0 = V.DEV, V.Z


def curve(delay, start="2002-01-01", end="2026-12-31", real=False):
    if delay:
        V.DEV = [None] * delay + DEV0[:-delay]
        V.Z = [None] * delay + Z0[:-delay]
    try:
        c, m, eq = V.run(start, end, real=real, curve=True)
    finally:
        V.DEV, V.Z = DEV0, Z0
    return c, m, eq


def main():
    i0 = next(i for i, d in enumerate(V.DAYS) if d >= "2002-01-01")
    c0, m0, e0 = curve(0)
    c1, m1, e1 = curve(1)
    L = ["研究 2013：融資資料延遲 1 天的代價拆解（2002～；每天檢查過熱）",
         f"延遲 0：{c0:.1%}／{m0:.1%}｜延遲 1：{c1:.1%}／{m1:.1%}｜差 {c0 - c1:+.1%}"]
    r0 = [0.0] + [e0[k] / e0[k - 1] - 1 for k in range(1, len(e0))]
    r1 = [0.0] + [e1[k] / e1[k - 1] - 1 for k in range(1, len(e1))]
    segs, cur = [], None
    for k in range(len(r0)):
        diff = abs(r0[k] - r1[k]) > 1e-12
        if diff:
            if cur is None:
                cur = [k, k, 0.0]
            cur[1] = k
            cur[2] += math.log1p(r0[k]) - math.log1p(r1[k])
        elif cur is not None and k - cur[1] > 3:
            segs.append(cur)
            cur = None
    if cur:
        segs.append(cur)
    tot = sum(s[2] for s in segs)
    yrs = (len(e0) - 1) / V.bt.TD
    L.append(f"報酬不同的事件 {len(segs)} 段；合計對數差 {tot:+.3f}（≈ 每年 {tot / yrs:+.2%}）")
    segs.sort(key=lambda s: -abs(s[2]))
    L.append("\n貢獻最大的 15 段（延遲 0 減 延遲 1，對數報酬；+ 代表即時資料比較好）")
    for a, b, g in segs[:15]:
        da, db = V.DAYS[i0 + a], V.DAYS[i0 + b]
        px = V.PX[i0 + b] / V.PX[i0 + a - 1] - 1
        L.append(f"  {da}～{db}（{b - a + 1:2d} 天）{g:+.3f}｜期間加權 {px:+.1%}")
    pos = sorted((s for s in segs if s[2] > 0), key=lambda s: -s[2])
    L.append("\n拿掉前 k 大『有利』事件後，延遲 0 相對延遲 1 每年還多：")
    for k in (0, 1, 2, 3, 5, 10):
        rest = tot - sum(s[2] for s in pos[:k])
        L.append(f"  k={k:2d}：{rest / yrs:+.2%}／年")
    L.append(f"\n有利段數 {len(pos)}、不利段數 {sum(s[2] < 0 for s in segs)}；有利合計 {sum(s[2] for s in pos):+.3f}、不利合計 {sum(s[2] for s in segs if s[2] < 0):+.3f}")
    rc0 = curve(0, "2015-09-01", real=True)
    rc1 = curve(1, "2015-09-01", real=True)
    L.append(f"00631L 真實（2015-09～）：延遲 0 {rc0[0]:.1%}／{rc0[1]:.1%}｜延遲 1 {rc1[0]:.1%}／{rc1[1]:.1%}")
    out = "\n".join(L)
    print(out)
    with open(os.path.join(HERE, "結果_研究2013_融資延遲代價拆解.txt"), "w", encoding="utf-8") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
