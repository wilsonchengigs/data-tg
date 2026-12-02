"""研究 842（session B）：主策略進場那一週的「突破幅度」與該段報酬
問題：週五收盤剛好擠過 MA60×1.01 就進場，和一口氣大幅突破（遠高於進場線、當週大漲）才進場，之後那一段行情有沒有差？
     （若大幅突破較差＝追高風險，可考慮分批；若較好＝動能確認）
段：v3 狀態（S138.ST）0→1 的訊號日 i，隔天收盤進、出場訊號隔天收盤出；1x＝加權報酬（不含息），也看持有天數、段內最大回檔
特徵：M＝PX[i]/(MA60[i]×1.01)−1（離進場線多遠）；W＝當週（5 日）漲幅；只看「價格進場」（排除過熱出場後的回補）
檢定：Spearman 相關的置換 p（打亂特徵 20000 次）；M 中位數切兩組；前段 2002～2013／後段 2014～
"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import research_138_金字塔加碼與分段停損 as S
V = S.V
PX = np.array(S.PX, float); ST = np.array(S.ST); N = len(PX); M60 = np.array([m if m else np.nan for m in S.M60], float)
D = [str(x)[:10] for x in S.DAYS]

segs = []
i = 1
while i < N - 1:
    if ST[i] == 1 and ST[i - 1] == 0 and D[i] >= "2002":
        j = i
        while j + 1 < N and ST[j + 1] == 1: j += 1
        a, b = i + 1, min(j + 1, N - 1)
        path = PX[a:b + 1]
        dd = (path / np.maximum.accumulate(path) - 1).min()
        price_entry = PX[i] > M60[i] * 1.01
        segs.append(dict(d=D[i], M=PX[i] / (M60[i] * 1.01) - 1, W=PX[i] / PX[i - 5] - 1, R=PX[b] / PX[a] - 1,
                         L=b - a, dd=dd, price=price_entry, open_=(j + 1 >= N)))
        i = j + 1
    i += 1

def spearman(x, y):
    rx = np.argsort(np.argsort(x)); ry = np.argsort(np.argsort(y)); return np.corrcoef(rx, ry)[0, 1]

out = [__doc__]
for s in segs:
    out.append(f"{s['d']} M {s['M']*100:+5.1f}% W {s['W']*100:+5.1f}% → 段 {s['R']*100:+6.1f}%  {s['L']:4d} 日 回檔 {s['dd']*100:+5.1f}%{'' if s['price'] else '  (回補)'}{'  (持有中)' if s['open_'] else ''}")
P = [s for s in segs if s["price"] and not s["open_"]]
out.append(f"\n價格進場且已結束的段：{len(P)}")
rng = np.random.default_rng(842)
for key, nm in (("M", "離進場線距離"), ("W", "當週漲幅")):
    x = np.array([s[key] for s in P]); y = np.array([s["R"] for s in P]); z = np.array([s["dd"] for s in P])
    rho = spearman(x, y); sims = np.array([spearman(rng.permutation(x), y) for _ in range(20000)])
    p = (np.sum(np.abs(sims) >= abs(rho)) + 1) / 20001
    med = np.median(x); hi = x > med
    out.append(f"{nm}：Spearman(段報酬) {rho:+.2f} 雙尾 p {p:.3f}；Spearman(段回檔) {spearman(x, z):+.2f}")
    out.append(f"  高於中位 {med*100:.1f}%：{hi.sum()} 段 平均 {y[hi].mean()*100:+.1f}% 中位 {np.median(y[hi])*100:+.1f}% 勝 {(y[hi]>0).mean():.0%} 回檔 {z[hi].mean()*100:.1f}%"
               f"｜低於：{(~hi).sum()} 段 平均 {y[~hi].mean()*100:+.1f}% 中位 {np.median(y[~hi])*100:+.1f}% 勝 {(y[~hi]>0).mean():.0%} 回檔 {z[~hi].mean()*100:.1f}%")
    for lo_, hi_, nm2 in (("2002", "2014", "前段 2002～2013"), ("2014", "2100", "後段 2014～")):
        k = np.array([lo_ <= s["d"] < hi_ for s in P])
        if k.sum() >= 6:
            out.append(f"  {nm2}：{k.sum()} 段 Spearman {spearman(x[k], y[k]):+.2f}；高 {y[k & hi].mean()*100:+.1f}%/{(k&hi).sum()} 低 {y[k & ~hi].mean()*100:+.1f}%/{(k&~hi).sum()}")
txt = "\n".join(out); open(os.path.join(HERE, "結果_研究842_進場突破幅度.txt"), "w", encoding="utf-8").write(txt); print(txt)
