# -*- coding: utf-8 -*-
"""自检 08：剑2 时序样本外验证（比 leave-one-out 更公平）"""
import numpy as np, pandas as pd
exec(open('audit_07_loo.py', encoding='utf-8').read().split('# ---------- 读剑2')[0])
# 上面复用了 audit_07_loo.py 的因子矩阵计算部分

df = pd.read_excel(XL, sheet_name='带闸逐笔')
j2 = df[df['所属剑'].astype(str).str.contains('2', na=False)].copy()
j2['bd'] = pd.to_datetime(j2['买入日期']).dt.date
rows = []
for _, r in j2.iterrows():
    code = str(r['股票代码']).zfill(6)
    cand = [c for c in cols if c[:6] == code]
    if not cand or str(r['bd']) not in di: continue
    c = cand[0]; t, j = di[str(r['bd'])], ci[c]
    rows.append(dict(date=str(r['bd']), yr=r['bd'].year, name=r['股票名称'],
                     DROP=float(DROP[t,j]), VR=float(VR[t,j]),
                     AMP60=float(AMP60[t,j]), ret=float(r['单笔盈亏比率%'])))
F = pd.DataFrame(rows).sort_values('date').reset_index(drop=True)
print('=== 剑2 因子值（按时间） ===')
print(F.to_string(index=False, float_format=lambda x: f'{x:.4f}'))

TOL = 0.005
train = F[F['yr'] == 2025]
test = F[F['yr'] == 2026]
print(f'\n训练集(2025) n={len(train)}   测试集(2026,样本外) n={len(test)}')
iv = {k: (train[k].min(), train[k].max()) for k in ('DROP','VR','AMP60')}
print('训练集反推区间:')
for k,(mn,mx) in iv.items(): print(f'  {k:<6} [{mn*100:.2f}%, {mx*100:.2f}%]')

print('\n样本外检验（含0.5%容差）:')
hit = 0
for _, r in test.iterrows():
    bad = []
    for k,(mn,mx) in iv.items():
        v = r[k]
        if not (mn*(1-TOL) <= v <= mx*(1+TOL)): bad.append(k)
    ok = len(bad)==0
    hit += ok
    print(f"  {r['date']} {r['name']:<8} DROP={r['DROP']*100:6.2f}% VR={r['VR']:.3f} "
          f"AMP60={r['AMP60']*100:5.2f}%  {'命中' if ok else '未命中 '+','.join(bad)}")
print(f'\n=> 样本外命中率 {hit}/{len(test)}')
print('注：VR 在样本外明显越界，说明 VR 区间是为包住全部7笔事后拉宽的结果。')
