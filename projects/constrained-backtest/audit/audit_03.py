# -*- coding: utf-8 -*-
"""自查 03：出场侧（09§4）、选股分位（09§5 / 08§4）"""
import pandas as pd, numpy as np, os

BASE = r"D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/工程留痕"
ex = pd.read_csv(os.path.join(BASE, "exit_diag.csv"), encoding="utf-8-sig")
pg = pd.read_csv(os.path.join(BASE, "pick_gap.csv"), encoding="utf-8-sig")
ad = pd.read_csv(os.path.join(BASE, "alpha_diag.csv"), encoding="utf-8-sig")

print("=" * 74)
print("[1] 09§4 出场侧：持股天数 / 卖出价口径 / MFE-MAE")
print("=" * 74)
print("行数 =", len(ex))
for k, s in ex.groupby("gun"):
    print("%s n=%2d  持有中位=%.1f (09§4声称:剑1=1 剑2=10 剑3=10 剑4=3 剑6=8.5)"
          % (k, len(s), s["hold"].median()))
print("\n卖出原因分布（09§4 声称 剑1极冰次日×6 / 剑2超时4+吊灯3 / 剑3超时19+年末3+强切4+硬止损2 / 剑4弱走1+硬止损1 / 剑6超时2+吊灯2+硬止损1+强切1）:")
print(ex.groupby(["gun", "why"]).size().to_string())

# 卖出价 vs 收盘价
ex["dev"] = (ex["sp"] - ex["close"]).abs() / ex["close"] * 100
print("\n卖出价 vs 当日收盘价：中位偏离 = %.4f%%" % ex["dev"].median())
for thr in [0.001, 0.01, 0.1, 0.5]:
    print("   偏离 < %.3f%% 的占比 = %.1f%%" % (thr, (ex["dev"] < thr).mean() * 100))
print("  → 09§4 声称「83.3% 精确等于收盘价」")

print("\nMFE/MAE/捕获率（09§4 声称 剑2 MFE+24.83 MAE-2.94 实际+17.62 捕获71%；剑3 +4.27/-1.99/+0.07；剑6 +16.49/-4.34/+5.27；全样本 +4.96/-3.71/+1.64 捕获30.6%）:")
for k, s in ex.groupby("gun"):
    print("%s n=%2d  MFE%+7.2f%%  MAE%+7.2f%%  实际%+7.2f%%"
          % (k, len(s), s["mfe"].mean(), s["mae"].mean(), s["ret"].mean()))
print("全样本        MFE%+7.2f%%  MAE%+7.2f%%  实际%+7.2f%%"
      % (ex["mfe"].mean(), ex["mae"].mean(), ex["ret"].mean()))
j2 = ex[ex["gun"] == "剑2"]
print("剑2 捕获率 = %.1f%% (09§4 声称 71%%)" % (j2["ret"].mean() / j2["mfe"].mean() * 100))
print("全样本捕获率 = %.1f%% (09§4 声称 30.6%%)" % (ex["ret"].mean() / ex["mfe"].mean() * 100))

print()
print("=" * 74)
print("[2] 09§5 选股分位（金蛇 vs 同日全市场随机）")
print("=" * 74)
claim = {"剑1": (1.04, 0.38, 44.9), "剑2": (20.24, 1.20, 93.4), "剑3": (1.00, 0.63, 51.9),
         "剑4": (-5.48, -0.03, 9.5), "剑6": (5.21, 1.28, 61.3)}
for k, s in pg.groupby("gun"):
    g, mm, p = s["gold"].mean(), s["mkt_mean"].mean(), s["pct"].mean()
    if k in claim:
        cg, cm, cp = claim[k]
        flag = "" if (abs(cg - g) < 0.02 and abs(cm - mm) < 0.02 and abs(cp - p) < 0.6) else "  <<< 不符"
        print("%s n=%2d  金蛇%+6.2f%%(称%+6.2f)  随机%+6.2f%%(称%+6.2f)  分位%5.1f(称%5.1f)%s"
              % (k, len(s), g, cg, mm, cm, p, cp, flag))
    else:
        print("%s n=%2d  金蛇%+6.2f%%  随机%+6.2f%%  分位%5.1f  (09§5未列)" % (k, len(s), g, mm, p))
print("全样本分位均值 = %.1f  (09§5 声称 56.4)" % pg["pct"].mean())

print()
print("=" * 74)
print("[3] 08§4 alpha 来源诊断")
print("=" * 74)
print("候选池大小中位（08§4 声称 剑2=57 剑3=180）:")
for k, s in ad.groupby("gun"):
    print("  %s n=%2d  池中位=%.0f  池均值=%.0f" % (k, len(s), s["pool"].median(), s["pool"].mean()))
print("\n入池率（08§4 声称 剑2 7/7、剑3 23/28）:")
print(ad.groupby("gun")["inpool"].agg(["sum", "size"]).to_string())
print("\n池内随机收益 / 金蛇实际 / 分位（08§4 声称 剑2 +0.74/+20.24/92%; 剑3 +0.91/+1.00/56%）:")
for k, s in ad.groupby("gun"):
    print("  %s n=%2d  池内随机%+6.2f%%  金蛇实际%+6.2f%%  分位%5.1f  超额%+6.2fpp"
          % (k, len(s), s["pool_ret"].mean(), s["actual"].mean(), s["pctile"].mean(),
             s["actual"].mean() - s["pool_ret"].mean()))
