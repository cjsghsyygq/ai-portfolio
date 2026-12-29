# -*- coding: utf-8 -*-
"""自查 04：直接从原始 Excel 复核（不再依赖二手 CSV）"""
import pandas as pd, numpy as np

F = r'D:/学习资料/金蛇/七剑融合_满仓单吊_②强切_真实复利_2025_2026.xlsx'
dz = pd.read_excel(F, sheet_name='带闸逐笔', header=None, skiprows=1,
                   names=['年份','剑','代码','名称','买入日','买入价','买入金额','持股','卖出日','卖出价','原因','盈亏额','盈亏%','总资产'])
wz = pd.read_excel(F, sheet_name='无闸对照逐笔', header=None, skiprows=1,
                   names=['年份','剑','代码','名称','买入日','买入价','买入金额','持股','卖出日','卖出价','原因','盈亏额','盈亏%','总资产'])

print("=" * 74)
print("[1] 账本原始规模")
print("=" * 74)
print("带闸逐笔 = %d 行   无闸逐笔 = %d 行" % (len(dz), len(wz)))
print("\n带闸 按年:\n" + dz['年份'].value_counts().sort_index().to_string())
print("\n带闸 按剑:\n" + dz['剑'].value_counts().sort_index().to_string())
print("\n无闸 按剑:\n" + wz['剑'].value_counts().sort_index().to_string())

print("\n--- 对照：我的报告里说的年份分布 ---")
rp = pd.read_csv(r'D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/工程留痕/replay_diag.csv', encoding='utf-8-sig')
mine = pd.to_datetime(rp['bd']).dt.year.value_counts().sort_index()
print(mine.to_string())
print("→ 若上面的 26/23 与这里的 25/24 不符，说明某笔被归到了不同年份")

# 找出年份归属不同的那笔
dz = dz.dropna(subset=['代码'])
dz['bd'] = pd.to_datetime(dz['买入日'])
dz['yr_actual'] = dz['bd'].dt.year
diff = dz[dz['年份'] != dz['yr_actual']]
print("\nExcel 内「年份」列 与 买入日真实年份 不一致的笔：")
print(diff[['年份','剑','代码','名称','买入日','yr_actual','盈亏%']].to_string(index=False) if len(diff) else "  无不一致")

print()
print("=" * 74)
print("[2] 复核 08§1「49/49 买入价 100% 精确匹配，误差中位 0.00%」")
print("=" * 74)
z = np.load(r'D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/数据/cache_px2.npz', allow_pickle=True)
cols = list(z['cols']); dates = [str(d)[:10] for d in z['dates']]
IDXc = {c: i for i, c in enumerate(cols)}; IDXd = {d: i for i, d in enumerate(dates)}
px = z['px']
rows = []
for _, r in dz.iterrows():
    code = str(int(r['代码'])).zfill(6)
    key = None
    for suf in ['.SH', '.SZ', '.BJ']:
        if code + suf in IDXc: key = code + suf; break
    d = str(pd.to_datetime(r['买入日']).date())
    if key is None or d not in IDXd:
        rows.append((r['代码'], r['名称'], d, None, None)); continue
    rows.append((r['代码'], r['名称'], d, r['买入价'], px[IDXd[d], IDXc[key]]))
res = pd.DataFrame(rows, columns=['代码','名称','买入日','账本买入价','本地收盘'])
res['err%'] = (res['本地收盘'] - res['账本买入价']) / res['账本买入价'] * 100
ok = res.dropna(subset=['err%'])
print("可比对 %d / %d 笔" % (len(ok), len(res)))
print("误差中位 = %.4f%%   |误差|<0.01%% 的有 %d 笔   |误差|<0.5%% 的有 %d 笔"
      % (ok['err%'].abs().median(), (ok['err%'].abs() < 0.01).sum(), (ok['err%'].abs() < 0.5).sum()))
print("最大abs误差 = %.4f%%" % ok['err%'].abs().max())
bad = ok[ok['err%'].abs() >= 0.5]
if len(bad):
    print("\n偏离 >=0.5% 的笔：")
    print(bad.to_string(index=False))

print()
print("=" * 74)
print("[3] 复核 09§3「无闸 54/55 笔」")
print("=" * 74)
print("无闸原始行数 = %d" % len(wz))
wz = wz.dropna(subset=['代码'])
print("去空后 = %d" % len(wz))
print("复利累计 = %+.2f%%   胜率 %.1f%%   均值 %+.2f%%"
      % (((1 + wz['盈亏%'] / 100).prod() - 1) * 100, (wz['盈亏%'] > 0).mean() * 100, wz['盈亏%'].mean()))
print("→ 09§3 声称 54 笔 / 53.7% / +3.02% / +297.2%")
