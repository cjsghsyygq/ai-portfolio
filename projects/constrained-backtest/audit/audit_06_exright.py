# -*- coding: utf-8 -*-
"""
全面自检 06：除权污染扫描
问题：信通 07-17 是 10转5 除权日，kline 未复权导致 pc 显示 -26.76%（实为涨停）。
     其他 50+ 笔是否也有除权日？会污染信号识别（涨跌幅/形态类因子）。
方法：集合竞价给出「集合竞价涨幅%」和「竞价成交价」，可反推当日参考前收
     ref = 竞价价 / (1 + 竞价涨幅/100)，与 kline 前收比较，差异>1% 判定为除权/除息。
"""
import os
import numpy as np
import pandas as pd

XL = r'D:\学习资料\金蛇\七剑融合_满仓单吊_②强切_真实复利_2025_2026.xlsx'
NPZ = r'D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/数据\cache_px2.npz'
JJ = r'D:\量化数据\淘宝下载\_ext\集合竞价'

d = np.load(NPZ, allow_pickle=True)
cols = np.array([str(c) for c in d['cols']])
dates = pd.to_datetime(d['dates'])
px = d['px']
di = {str(pd.Timestamp(x).date()): i for i, x in enumerate(dates)}
ci = {c: i for i, c in enumerate(cols)}

# 收集所有交易
rows = []
for sh in ['带闸逐笔', '无闸对照逐笔']:
    df = pd.read_excel(XL, sheet_name=sh)
    for _, r in df.iterrows():
        code = str(r['股票代码']).zfill(6)
        rows.append(dict(sheet=sh, code=code, name=r['股票名称'],
                         sword=r['所属剑'],
                         bd=pd.to_datetime(r['买入日期']).date(),
                         sd=pd.to_datetime(r['卖出日期']).date(),
                         bp=float(r['买入价格']), sp=float(r['卖出价格']),
                         ret=float(r['单笔盈亏比率%'])))
tr = pd.DataFrame(rows)
print('总笔数:', len(tr))

# 需要检查的日期 -> 该日期需要查的股票
need = {}
for _, r in tr.iterrows():
    for dt in (r['bd'], r['sd']):
        need.setdefault(dt, set()).add(r['code'])
print('涉及交易日:', len(need))

# 读集合竞价文件
exright = []
missing_days = []
for dt in sorted(need):
    f = os.path.join(JJ, dt.strftime('%Y%m%d') + '.csv')
    if not os.path.exists(f):
        missing_days.append(dt)
        continue
    try:
        jj = pd.read_csv(f, dtype={'代码': str}, encoding='utf-8-sig')
    except Exception:
        continue
    if '代码' not in jj.columns:
        continue
    jj['code6'] = jj['代码'].astype(str).str[:6]
    sub = jj[jj['code6'].isin(need[dt])]
    for _, j in sub.iterrows():
        try:
            gz = float(j['集合竞价涨幅%'])
            jp = float(j['集合竞价成交价'])
        except Exception:
            continue
        if jp <= 0 or gz <= -100:
            continue
        ref = jp / (1 + gz / 100.0)          # 反推参考前收
        c6 = j['code6']
        # 匹配 kline 代码
        cand = [c for c in cols if c[:6] == c6]
        if not cand:
            continue
        c = cand[0]
        t = di.get(str(dt))
        if t is None or t == 0:
            continue
        kprev = px[t - 1, ci[c]]
        if not np.isfinite(kprev) or kprev <= 0:
            continue
        diff = abs(ref - kprev) / kprev
        if diff > 0.01:                        # 差异>1% 判定除权/除息
            exright.append(dict(日期=dt, 代码=c, 名称=j.get('名称', ''),
                               kline前收=round(kprev, 3), 竞价反推前收=round(ref, 3),
                               差异=round((ref / kprev - 1) * 100, 2),
                               推断比例=round(ref / kprev, 4)))

print('\n无集合竞价文件的交易日:', len(missing_days), missing_days[:8])
ex = pd.DataFrame(exright)
if len(ex):
    print('\n=== 检出除权/除息日（差异>1%）:', len(ex), '条 ===')
    print(ex.to_string(index=False))
    # 关联到交易笔
    print('\n=== 与账本交易关联 ===')
    hits = []
    for _, e in ex.iterrows():
        m = tr[(tr['code'].str[:6] == e['代码'][:6]) &
               ((tr['bd'] == e['日期']) | (tr['sd'] == e['日期']))]
        for _, r in m.iterrows():
            hits.append(dict(日期=e['日期'], 代码=r['code'], 名称=r['name'], 剑=r['sword'],
                            是否买入日=(r['bd'] == e['日期']), 盈亏=r['ret'],
                            前收差异pct=e['差异'], 推断因子=e['推断比例']))
    h = pd.DataFrame(hits)
    if len(h):
        print(h.to_string(index=False))
        print('\n其中【买入日】除权的笔数:', int(h['是否买入日'].sum()))
    else:
        print('（未直接命中账本买卖日）')
else:
    print('\n未检出除权/除息日')
