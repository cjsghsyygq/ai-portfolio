# -*- coding: utf-8 -*-
"""
对齐回测设定 · 第 2 步：量化「未复权 → 后复权」对因子与账本的实际影响
1) 重算跨日因子 ZT15 / DROP / AMP60 / VR（后复权口径）
2) 对比两口径下 剑2 / 剑3 候选池差异
3) 复核账本每笔交易的【买入日 / 卖出日 / 持有期】是否踩到除权日
   —— 复核 audit_06_exright.py「只有 2 笔」的结论是否漏检
"""
import numpy as np, pandas as pd

BASE = r'D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/数据'
F_LED = r'D:/学习资料/金蛇/七剑融合_满仓单吊_②强切_真实复利_2025_2026.xlsx'

raw = np.load(BASE + r'/cache_px2.npz', allow_pickle=True)
adj = np.load(BASE + r'/cache_px3_adj.npz', allow_pickle=True)
cols = list(raw['cols']); dates = list(raw['dates'])
CIDX = {c: j for j, c in enumerate(cols)}
IDX = {d: i for i, d in enumerate(dates)}


def norm_code(c):
    c = str(c).strip()
    if '.' in c:
        return c
    n = c.zfill(6)
    if n[0] in '56':
        return n + '.SH'
    if n[0] in '0123':
        return n + ('.SZ' if n[:3] in ('000', '001', '002', '003', '012', '300', '301', '302') else '.SH')
    return n + '.SH'


def factors(z, tag, pct_unit=False):
    """pct_unit=True 表示 z['pc'] 的单位是「百分比数值」(如 -1.82 表示 -1.82%)，需 /100。
    cache_px2 的 pc 为百分比；cache_px3_adj 的 pc 为比值。"""
    px = pd.DataFrame(z['px'], index=dates, columns=cols)
    pc = pd.DataFrame(z['pc'], index=dates, columns=cols)
    if pct_unit:
        pc = pc / 100.0
    am = pd.DataFrame(z['am'], index=dates, columns=cols)
    ZT = (pc >= 0.098)
    ZT15 = ZT.rolling(15).max().fillna(0).astype(bool)
    DROP = px / px.rolling(20).max() - 1.0
    hi60 = px.rolling(60).max(); lo60 = px.rolling(60).min()
    AMP60 = (hi60 - lo60) / lo60
    MA5A = am.rolling(5).mean()
    VR = am / MA5A
    return dict(tag=tag, px=px, ZT15=ZT15, DROP=DROP, AMP60=AMP60, VR=VR)


R = factors(raw, '未复权', pct_unit=True)
A = factors(adj, '后复权', pct_unit=False)
# 单位自检：两口径 pc 的分布应在同一量级
print('单位自检  未复权 pc 中位=%.6f   后复权 pc 中位=%.6f  (应同量级, 否则单位错了)'
      % (np.nanmedian(R['px'].to_numpy() * 0 + np.nanmedian(raw['pc']) / 100.0),
         np.nanmedian(adj['pc'])))
F = adj['factor']

print('=' * 78)
print('【1】因子层面：未复权 vs 后复权')
print('=' * 78)
for key in ['ZT15', 'DROP', 'AMP60', 'VR']:
    a = R[key].to_numpy(); b = A[key].to_numpy()
    if key == 'ZT15':
        m = np.isfinite(a) & np.isfinite(b)
        diff = (a[m] != b[m])
    else:
        m = np.isfinite(a) & np.isfinite(b)
        d = np.abs(a[m] - b[m])
        diff = d > 1e-9
    print('%6s: 可比 %d, 取值不同 %d (%.4f%%)' % (key, m.sum(), diff.sum(), diff.mean() * 100))
    if key == 'ZT15':
        print('        其中 后复权=1 而 未复权=0（未复权漏掉涨停）: %d' % int((b[m] & ~a[m]).sum()))
        print('        其中 未复权=1 而 后复权=0（未复权多算涨停）: %d' % int((a[m] & ~b[m]).sum()))
    else:
        dd = np.abs(a[m] - b[m])
        print('        差异 均值 %.5f / 中位 %.6f / P99 %.4f / 最大 %.4f'
              % (dd.mean(), np.median(dd), np.percentile(dd, 99), dd.max()))

print()
print('=' * 78)
print('【2】账本交易：是否踩到除权日（复核 audit_06 的「只有 2 笔」）')
print('=' * 78)
xl = pd.ExcelFile(F_LED)
print('Excel sheets:', xl.sheet_names)
frames = []
for sh in xl.sheet_names:
    t = pd.read_excel(F_LED, sheet_name=sh)
    if '股票代码' in t.columns and '买入日期' in t.columns:
        t = t.copy(); t['_sheet'] = sh
        frames.append(t)
        print('  采用 sheet「%s」%d 行' % (sh, len(t)))
d = pd.concat(frames, ignore_index=True)
d['code'] = d['股票代码'].map(norm_code)
d['bd'] = d['买入日期'].astype(str).str[:10]
d['sd'] = d['卖出日期'].astype(str).str[:10]
print('账本 %d 笔' % len(d))

# 除权日 = 复权因子相对前一日发生跳变
chg = np.zeros_like(F, dtype=bool)
chg[1:, :] = np.abs(F[1:, :] - F[:-1, :]) > 1e-9

rows = []
for _, r in d.iterrows():
    c = r['code']
    if c not in CIDX:
        rows.append((r['bd'], str(r['股票名称']), c, 'NA', 'NA', 'NA', '代码不在缓存')); continue
    j = CIDX[c]
    bi = IDX.get(r['bd']); si = IDX.get(r['sd'])
    ex_hold = 0; ex_buy = 0; ex_sell = 0
    if bi is not None and bi > 0:
        ex_buy = int(chg[bi, j])
    if si is not None and si > 0:
        ex_sell = int(chg[si, j])
    if bi is not None and si is not None and si > bi:
        ex_hold = int(chg[bi + 1:si + 1, j].sum())
    rows.append((r['bd'], str(r['股票名称']), c, ex_buy, ex_sell, ex_hold,
                 '' if (ex_buy or ex_sell or ex_hold) else ''))

res = pd.DataFrame(rows, columns=['买入日', '名称', '代码', '买入日除权', '卖出日除权', '持有期除权天数', '备注'])
nb = int(res['买入日除权'].sum()); ns = int(res['卖出日除权'].sum())
nh = int((res['持有期除权天数'] > 0).sum())
print('买入日踩除权: %d 笔' % nb)
print('卖出日踩除权: %d 笔' % ns)
print('持有期内(含两端内)有除权: %d 笔' % nh)
sub = res[(res['买入日除权'] > 0) | (res['卖出日除权'] > 0) | (res['持有期除权天数'] > 0)]
if len(sub):
    print('\n明细:')
    print(sub.to_string(index=False))
else:
    print('无')

print()
print('=' * 78)
print('【3】结论提示')
print('=' * 78)
print('注：本脚本的除权判定 =「复权因子相对前一日跳变」，包含现金分红（因子变化通常 <5%），')
print('    比 audit_06 用集合竞价反推（阈值 diff>1%）的判定更敏感，故命中数会更多。')
