# -*- coding: utf-8 -*-
"""
自检 07：剑2 候选池区间 的 leave-one-out（循环论证检验）
背景：11 号剑2 分位 85.3 是"全样本"口径——因子区间由 7 笔反推，又用同区间评估这 7 笔。
检验：逐笔剔除 -> 用剩余 6 笔重算区间 -> 看被剔除的这笔是否还落在区间内
     若仍能命中 => 区间稳健（非单笔撑开）；若不命中 => 该笔是端点支撑者，存在过拟合
因子定义（与 feat_build.py / diag_alpha_source.py 一致）：
    ZT15  = (pc>=9.8).rolling(15).max()
    DROP  = px / HI20 - 1.0
    VR    = am / MA5A
    AMP60 = (HI60 - LO60) / LO60
"""
import numpy as np
import pandas as pd

NPZ = r'D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/数据\cache_px2.npz'
XL = r'D:\学习资料\金蛇\七剑融合_满仓单吊_②强切_真实复利_2025_2026.xlsx'

RULE_INTERVALS = dict(          # 11 号 §3.4 公布的剑2 区间
    DROP=(-0.148, -0.1035),
    VR=(0.345, 0.605),
    AMP60=(0.265, 0.575),
)

# ---------- 加载行情 ----------
d = np.load(NPZ, allow_pickle=True)
cols = np.array([str(c) for c in d['cols']])
dates = pd.to_datetime(d['dates'])
px, hi, lo, am, pc = d['px'], d['hi'], d['lo'], d['am'], d['pc']
di = {str(pd.Timestamp(x).date()): i for i, x in enumerate(dates)}
ci = {c: i for i, c in enumerate(cols)}

nT, nC = px.shape
def rmax(a, w):
    out = np.full_like(a, np.nan)
    for t in range(w - 1, nT):
        out[t] = np.nanmax(a[t - w + 1:t + 1], axis=0)
    return out
def rmin(a, w):
    out = np.full_like(a, np.nan)
    for t in range(w - 1, nT):
        out[t] = np.nanmin(a[t - w + 1:t + 1], axis=0)
    return out
def rmean(a, w):
    out = np.full_like(a, np.nan)
    for t in range(w - 1, nT):
        out[t] = np.nanmean(a[t - w + 1:t + 1], axis=0)
    return out

print('计算因子矩阵 ...')
HI20 = rmax(hi, 20)
HI60 = rmax(hi, 60)
LO60 = rmin(lo, 60)
MA5A = rmean(am, 5)
with np.errstate(divide='ignore', invalid='ignore'):
    DROP = px / HI20 - 1.0
    VR = am / MA5A
    AMP60 = (HI60 - LO60) / LO60
ZT = (pc >= 9.8).astype(float)
ZT15 = np.zeros_like(ZT)
for t in range(14, nT):
    ZT15[t] = np.nanmax(ZT[t - 14:t + 1], axis=0)

# ---------- 读剑2 交易 ----------
df = pd.read_excel(XL, sheet_name='带闸逐笔')
j2 = df[df['所属剑'].astype(str).str.contains('2', na=False)].copy()
j2['bd'] = pd.to_datetime(j2['买入日期']).dt.date
print(f'\n剑2 笔数 = {len(j2)}')

rows = []
for _, r in j2.iterrows():
    code = str(r['股票代码']).zfill(6)
    cand = [c for c in cols if c[:6] == code]
    if not cand:
        print('  代码缺失:', code); continue
    c = cand[0]
    ds = str(r['bd'])
    if ds not in di:
        print('  日期超缓存:', code, ds); continue
    t, j = di[ds], ci[c]
    rows.append(dict(date=ds, code=code, name=r['股票名称'],
                     DROP=float(DROP[t, j]), VR=float(VR[t, j]),
                     AMP60=float(AMP60[t, j]), ZT15=float(ZT15[t, j]),
                     ret=float(r['单笔盈亏比率%'])))
F = pd.DataFrame(rows)
print('\n=== 剑2 七笔的因子值 ===')
print(F.to_string(index=False, float_format=lambda x: f'{x:.4f}'))

print('\n=== 11 号公布区间 vs 实际 7 笔的 min/max ===')
for k, (lo_, hi_) in RULE_INTERVALS.items():
    mn, mx = F[k].min(), F[k].max()
    print(f'{k:<6} 公布区间=[{lo_:.4f}, {hi_:.4f}]   实际=[{mn:.4f}, {mx:.4f}]')

# ---------- leave-one-out ----------
TOL = 0.005
print('\n' + '=' * 88)
print('leave-one-out：剔除该笔 -> 用剩余 6 笔重算区间 -> 检验被剔除笔是否仍命中')
print('=' * 88)
print(f"{'剔除笔':<18}{'DROP区间(剩余6笔)':<26}{'是否命中':<10}{'越界因子'}")
res = []
for i in range(len(F)):
    others = F.drop(F.index[i])
    iv = {k: (others[k].min(), others[k].max()) for k in RULE_INTERVALS}
    row = F.iloc[i]
    inside, bad = True, []
    for k, (mn, mx) in iv.items():
        v = row[k]
        lo_b = mn - abs(mn) * TOL - TOL * 0
        hi_b = mx + abs(mx) * TOL
        if not (mn * (1 - TOL) - 1e-9 <= v <= mx * (1 + TOL) + 1e-9):
            inside = False
            bad.append(k)
    lbl = f"{row['date']} {row['name']}"
    ivl = f"[{iv['DROP'][0]*100:.2f},{iv['DROP'][1]*100:.2f}]%"
    print(f"{lbl:<18}{ivl:<26}{'是' if inside else '否':<10}{','.join(bad)}")
    res.append(inside)

hit = sum(res)
print(f'\n结果：{hit}/{len(res)} 笔在 leave-one-out 下仍命中')
if hit == len(res):
    print('=> 区间对每个样本都不是"单笔撑开"，8 笔之外的容忍度存在，循环论证风险较低。')
else:
    print(f'=> 有 {len(res)-hit} 笔靠自身撑开区间端点，存在过拟合/循环论证，分位 85.3 需谨慎。')

# 同时给出：若用剩余6笔区间，筛选出的全市场规模
print('\n' + '=' * 88)
print('附：用剩余6笔区间在各交易日筛出的候选池规模（该笔当日）')
print('=' * 88)
for i in range(len(F)):
    others = F.drop(F.index[i])
    iv = {k: (others[k].min(), others[k].max()) for k in RULE_INTERVALS}
    row = F.iloc[i]
    t = di[row['date']]
    m = np.ones(nC, bool)
    for k, arr in (('DROP', DROP), ('VR', VR), ('AMP60', AMP60)):
        mn, mx = iv[k]
        m &= np.isfinite(arr[t]) & (arr[t] >= mn * (1 - TOL)) & (arr[t] <= mx * (1 + TOL))
    # 剔北交所
    bj = np.array([c[:3] in ('920', '83', '87', '43') for c in cols])
    m &= ~bj
    print(f"  剔除 {row['name']:<8} -> 该日池 = {int(m.sum())}")
