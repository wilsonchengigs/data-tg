"""研究 2018b：當沖占比只看極端偏離（不用 z）：偏離 >40／60／80% → 出場且不進場（與融資過熱聯集）；平移 200 次家族檢定
接 2018：A 最高五分之一（偏離 >+24%）之後 13 週只 +1.3%（中間組 +5～6%），但含 z>2 的濾網觸發太頻繁而變差
"""
import contextlib, importlib.util, io, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
s = importlib.util.spec_from_file_location("r2018", os.path.join(HERE, "research_2018_現股當沖.py")); R = importlib.util.module_from_spec(s)
with contextlib.redirect_stdout(io.StringIO()): s.loader.exec_module(R)
dev, _ = R.dz(R.SBL); TH = (0.40, 0.60, 0.80)
fl = lambda d, th: R.to_daily([x is not None and x > th for x in d])
base = R.periods()
L = ["研究 2018b：當沖占比極端偏離（不用 z）當濾網｜2015～ | 2015～2019 | 2020～ | 真實", f"  v3（現行）        {R.fmt(base)}"]
best = -1
for th in TH:
    rs = R.periods(fl(dev, th)); best = max(best, rs[0][0])
    n = sum(1 for x in dev if x is not None and x > th)
    L.append(f"  偏離 >{th:.0%}（{n:3d} 週） {R.fmt(rs)}{' ✅四段都勝' if all(rs[j][0] > base[j][0] for j in range(4)) else ''}")
    hits = [R.WD[k] for k, x in enumerate(dev) if x is not None and x > th]
    L.append(f"    觸發期間：{hits[0] if hits else '-'}～{hits[-1] if hits else '-'}；年份 {sorted(set(h[:4] for h in hits))}")
rnd = random.Random(20182); sims = []
for _ in range(200):
    sh = rnd.randint(52, len(dev) - 52); d2 = dev[-sh:] + dev[:-sh]
    sims.append(max(R.periods(fl(d2, th))[0][0] for th in TH))
sims.sort(); p = (sum(v >= best for v in sims) + 1) / 201
L.append(f"  家族（最佳 {best:.1%}）平移最佳中位 {sims[100]:.1%}｜p {p:.3f}")
L.append(f"\n目前（{R.WD[-1]}）當沖占比 {R.SBL[-1]:.1f}%，相對 52 週平均偏離 {dev[-1]:+.1%}")
out = "\n".join(L); print(out)
open(os.path.join(HERE, "結果_研究2018b_當沖極端.txt"), "w", encoding="utf-8").write(out + "\n")
