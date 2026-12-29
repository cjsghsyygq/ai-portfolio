# -*- coding: utf-8 -*-
"""自查 01：复核 08/09/11 三篇报告的账本级数字。
只读 CSV，不重算行情。每个数字都要能从工具输出里追到源。"""
import pandas as pd, numpy as np, io, os

BASE = r"D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/工程留痕"

rp = pd.read_csv(os.path.join(BASE, "replay_diag.csv"), encoding="utf-8-sig")
lf = pd.read_csv(os.path.join(BASE, "ledger_features.csv"), encoding="utf-8-sig")

print("=" * 70)
print("[1] 账本规模与剑种分布")
print("=" * 70)
print("replay 行数 =", len(rp), " ledger_features 行数 =", len(lf))
vc = rp["gun"].value_counts().sort_index()
print(vc.to_string())
print("合计 =", int(vc.sum()))
d = pd.to_datetime(rp["bd"])
print("日期区间: %s  ~  %s" % (d.min().date(), d.max().date()))
print("按年: \n" + d.dt.year.value_counts().sort_index().to_string())

print()
print("=" * 70)
print("[2] 复核 09 号 A/B 累计（复利连乘）")
print("=" * 70)


def comp(x):
    return (np.prod(1 + np.asarray(x) / 100.0) - 1) * 100


A = comp(rp["ret_gold"])
B = comp(rp["ret_mine"])
print("A 金蛇实际  = %+.2f%%   (09号声称 +447.3%%)" % A)
print("B 我的出场  = %+.2f%%   (09号声称 +510.5%%)" % B)
print("单笔均值 A  = %+.4f%%   (09号声称 +4.00%%)" % rp["ret_gold"].mean())
print("单笔均值 B  = %+.4f%%   (09号声称 +4.24%%)" % rp["ret_mine"].mean())
print("A 胜率 = %.1f%%  (声称 57.1%%)" % ((rp["ret_gold"] > 0).mean() * 100))
print("B 胜率 = %.1f%%  (声称 59.2%%)" % ((rp["ret_mine"] > 0).mean() * 100))

print()
print("--- 逐剑种：A(金蛇) / B(我的) 单笔均值 ---")
g = rp.groupby("gun")
for k, s in g:
    print("%s n=%2d  A均值%+7.2f%%  B均值%+7.2f%%   A累计%+8.2f%%  B累计%+8.2f%%"
          % (k, len(s), s["ret_gold"].mean(), s["ret_mine"].mean(),
             comp(s["ret_gold"]), comp(s["ret_mine"])))

print()
print("--- 剑2 七笔逐笔（核对 11 号明细） ---")
j2 = rp[rp["gun"] == "剑2"].sort_values("bd")
nm = lf.set_index("code")["name"].to_dict()
for _, r in j2.iterrows():
    print("  %s %s %-6s 持有金蛇%2d天 我的%2d天  A%+7.2f%%  B%+7.2f%%  A原因:%s"
          % (r["bd"], r["code"], nm.get(r["code"], "?"), r["hold_gold"],
             r["hold_mine"], r["ret_gold"], r["ret_mine"], r["why_gold"]))
print("  剑2 A均值 = %+.2f%%  (09/08 声称 +20.24%%)" % j2["ret_gold"].mean())
print("  剑2 B均值 = %+.2f%%  (11 声称 金蛇持有期 +20.04%%)" % j2["ret_mine"].mean())
print("  剑2 A累计 = %+.2f%%  (08§5 声称 3.48x = +248%%)" % comp(j2["ret_gold"]))

print()
print("=" * 70)
print("[3] 复核 08§2 的因子区间（原始声称值）")
print("=" * 70)
claim = {
    "剑2": {"VR": (0.35, 0.60), "DROP": (-14.7, -10.4), "AMP60": (27, 57), "NEARMA": (0.7, 8.0)},
    "剑3": {"VR": (0.58, 0.81), "DROP": (-4.5, -0.4), "AMP60": (7.6, 24.6), "NEARMA": (0.2, 6.5)},
    "剑1": {"VR": (1.03, 2.09), "DROP": (-26.2, -2.7)},
    "剑6": {"VR": (2.17, 2.72)},
}
for k in ["剑2", "剑3", "剑1", "剑6", "剑4"]:
    s = lf[lf["剑"] == k]
    if len(s) == 0:
        print("%s 无样本" % k); continue
    print("%s n=%2d 实测 VR[%.2f,%.2f] DROP[%.1f,%.1f] AMP60[%.1f,%.1f] NEARMA[%.1f,%.1f] T[%.1f,%.1f] ZT15%s"
          % (k, len(s),
             s.VR.min(), s.VR.max(), s.DROP.min(), s.DROP.max(),
             s.AMP60.min(), s.AMP60.max(), s.NEARMA.min(), s.NEARMA.max(),
             s["T"].min(), s["T"].max(), sorted(s.ZT15.unique())))
    if k in claim:
        for f, (lo, hi) in claim[k].items():
            got = (s[f].min(), s[f].max())
            ok = "OK " if (abs(got[0] - lo) < 0.02 and abs(got[1] - hi) < 0.02) else "!! "
            print("     %s声称 %-6s [%.2f,%.2f]  实测 [%.2f,%.2f]" % (ok, f, lo, hi, got[0], got[1]))

print()
print("=" * 70)
print("[4] 复核 06 号温度公式")
print("=" * 70)
tf = pd.read_csv(os.path.join(BASE, "recomputed_temperature_final.csv"), encoding="utf-8-sig")
print("列:", list(tf.columns))
tcol = "t_panel" if "t_panel" in tf.columns else "t_recomputed"
sc = "score" if "score" in tf.columns else None
print("温度列 =", tcol, " 行数 =", len(tf))
if sc:
    pred = np.round((4 * tf[sc] - 2) / 9.0, 1)
    miss = (np.abs(pred - tf[tcol]) > 0.05).sum()
    print("公式 t=round((4*score-2)/9,1)  未命中 %d / %d  = %.2f%% 命中"
          % (miss, len(tf), (1 - miss / len(tf)) * 100))
else:
    print("!! 无 score 列，无法验证公式")
