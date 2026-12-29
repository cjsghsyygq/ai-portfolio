# -*- coding: utf-8 -*-
"""自查 05：定位 11§2 剑2 分位 89.2 的来源口径
决定性测试：同一批数据，分别用「带0.5%容差」与「不带容差」算 7 个买入日的池大小。"""
import pandas as pd, numpy as np

BASE = r'D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/数据'
z = np.load(BASE + r'\cache_px2.npz', allow_pickle=True)
cols = list(z['cols']); dates = [str(d)[:10] for d in z['dates']]
pxA = z['px']; hiA = z['hi']; loA = z['lo']; pcA = z['pc']; amA = z['am']
N = len(dates); IDX = {d: i for i, d in enumerate(dates)}
pxD = pd.DataFrame(pxA, index=dates, columns=cols); amD = pd.DataFrame(amA, index=dates, columns=cols)
pcD = pd.DataFrame(pcA, index=dates, columns=cols)
MA20 = pxD.rolling(20).mean(); MA5A = amD.rolling(5).mean(); HI20 = pxD.rolling(20).max()
VR = amD / MA5A; DROP = pxD / HI20 - 1
ZT15 = (pcD >= 9.8).rolling(15).max().fillna(0).astype(bool)
hi60 = pxD.rolling(60).max(); lo60 = pxD.rolling(60).min(); AMP60 = (hi60 - lo60) / lo60
BJ = np.array([c[:3] in ('920', '830', '831', '832', '833', '834', '835', '836', '837', '838',
                         '839', '870', '871', '872', '873', '874', '875', '876', '877', '878',
                         '879', '430', '831') for c in cols])

TARGET = ['2025-01-17', '2025-03-17', '2025-07-17', '2025-09-29',
          '2026-01-06', '2026-01-19', '2026-04-02']
CODES = ['300433.SZ', '600936.SH', '002564.SZ', '002040.SZ',
         '301237.SZ', '002279.SZ', '301200.SZ']
CLAIM = [7, 5, 16, 16, 3, 47, 7]      # 11§2 声称的池大小
V2 = [7, 5, 17, 19, 4, 54, 8]          # 本次 v2 跑出来的

print("11§2 声称池: ", CLAIM)
print("v2 实测池  : ", V2)
print()

for tol, nm in [(0.0, '不带容差(v1口径)'), (0.005, '带0.5%容差(v2口径)')]:
    D_lo, D_hi = -0.147 - tol, -0.104 + tol
    V_lo, V_hi = 0.35 - tol, 0.60 + tol
    A_lo, A_hi = 0.27 - tol, 0.57 + tol
    got = []
    for d in TARGET:
        i = IDX[d]
        s = (ZT15.iloc[i].to_numpy() & (DROP.iloc[i].to_numpy() >= D_lo) & (DROP.iloc[i].to_numpy() <= D_hi)
             & (VR.iloc[i].to_numpy() >= V_lo) & (VR.iloc[i].to_numpy() <= V_hi)
             & (AMP60.iloc[i].to_numpy() >= A_lo) & (AMP60.iloc[i].to_numpy() <= A_hi))
        s = np.nan_to_num(s, nan=False).astype(bool) & (~BJ)
        got.append(int(s.sum()))
    print("%-22s 池 = %s" % (nm, got))
    print("   与 11§2 声称一致: %s   与 v2 一致: %s"
          % (got == CLAIM, got == V2))

print()
print("结论：11§2 剑2 的池大小来自上面哪一种口径，即为该报告的源口径。")
