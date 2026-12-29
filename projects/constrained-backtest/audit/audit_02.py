# -*- coding: utf-8 -*-
"""自查 02：温度 806 天 + 08§2 区间来源假设 + 剑2 池大小"""
import pandas as pd, numpy as np, json, os

BASE = r"D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/工程留痕"
pt = pd.read_csv(os.path.join(BASE, "panel_temp_full.csv"), encoding="utf-8-sig")
st = json.load(open(os.path.join(BASE, "score_table_final.json"), encoding="utf-8"))
steps = st["steps"]

print("=" * 70)
print("[1] 面板 806 天：用面板自己的七维反推 score → 验证温度公式")
print("=" * 70)
print("面板行数 =", len(pt))

score = np.zeros(len(pt), dtype=int)
for dim, cfg in steps.items():
    e = np.array(cfg["edges"]); lv = np.array(cfg["levels"])
    v = pt[dim].values.astype(float)
    idx = np.searchsorted(e, v, side="right") - 1
    idx = np.clip(idx, 0, len(lv) - 1)
    score += lv[idx]

print("score 取值域 = [%d, %d]" % (score.min(), score.max()))
print("score 唯一值 =", sorted(np.unique(score)))
pred = np.round((4 * score - 2) / 9.0, 1)
hit = np.abs(pred - pt["t"].values) <= 0.05
print("命中 %d / %d  =  %.4f%%   (06号声称 803/806 = 99.63%%)"
      % (hit.sum(), len(pt), hit.mean() * 100))

bad = pt.loc[~hit, ["d", "zt", "dt", "up", "dn", "red", "lb", "zb", "t"]].copy()
bad["score_true"] = np.round((9 * pt.loc[~hit, "t"].values + 2) / 4.0)
bad["score_calc"] = score[~hit]
print("\n未命中明细（06号称 3 天）:")
print(bad.to_string(index=False))

print()
print("=" * 70)
print("[2] 验证 08§2 区间：是否来自「命中子集」而非全样本")
print("=" * 70)
lf = pd.read_csv(os.path.join(BASE, "ledger_features.csv"), encoding="utf-8-sig")
rp = pd.read_csv(os.path.join(BASE, "replay_diag.csv"), encoding="utf-8-sig")

# 08§2 声称剑2 命中 7/7、剑3 命中 23/28；取「满足 08 声称区间」的笔数，看是否=23
c3 = lf[lf["剑"] == "剑3"]
inrange = c3[(c3.DROP >= -4.7) & (c3.DROP <= -0.2) & (c3.VR >= 0.56) & (c3.VR <= 0.83)]
print("剑3 全样本 DROP 范围 = [%.1f, %.1f]  (08§2 声称 -0.4~-4.5)" % (c3.DROP.min(), c3.DROP.max()))
print("剑3 落在 08§2 声称区间内的笔数 = %d / 28" % len(inrange))
print("  → 若等于 23，说明 08§2 的区间是按命中子集写的；若等于 28 则区间写错")

# 剑2 AMP60：08 声称 27~57
c2 = lf[lf["剑"] == "剑2"]
print("\n剑2 AMP60 实测 = %s   08§2 声称 27~57" % (sorted(c2.AMP60.round(1).tolist())))
print("剑2 AMP60 max = %.2f → 报告写 57 属四舍五入/取整" % c2.AMP60.max())

print()
print("=" * 70)
print("[3] 剑2 候选池大小：11§3.4 声称「池中位 9」")
print("=" * 70)
print("11§2 逐笔列出的池大小: 7, 5, 16, 16, 3, 47, 7")
ps = [7, 5, 16, 16, 3, 47, 7]
print("  中位数 = %.1f   均值 = %.1f" % (np.median(ps), np.mean(ps)))
print("  → 中位 7 ≠ 声称的 9")

print()
print("=" * 70)
print("[4] 11§2 选股分位：逐笔反算均值/中位")
print("=" * 70)
for nm_, vals, rets in [
    ("剑2", [71.4, 80.0, 100.0, 93.8, 100.0, 93.6, 85.7],
     [17.63, -2.50, 41.95, 18.42, 21.23, 14.51, 29.05]),
    ("剑3", None, None),
]:
    if vals is None: continue
    print("%s 分位均值 = %.2f (11声称 89.2)  中位 = %.1f (11声称 93.6)"
          % (nm_, np.mean(vals), np.median(vals)))
    print("%s 收益均值 = %.2f%% (11声称 +20.04%%)  池内均值 11声称 +0.37%%  超额 = %.2fpp (声称 +19.68pp)"
          % (nm_, np.mean(rets), np.mean(rets) - 0.37))
