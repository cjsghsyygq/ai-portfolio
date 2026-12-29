# -*- coding: utf-8 -*-
"""
对齐回测设定 · 第 5 步：在【金蛇自己的 18 笔非主板交易】上检验
「9.8% 阈值」与「按板块真实涨停」两种口径是否给出不同答案
——决定这个口径问题是否实质影响金蛇的选股，以及值不值得反馈给金蛇
"""
import sys, numpy as np, pandas as pd
sys.path.insert(0, r'D:/量化数据/_索引')
from dataloader import DL

dates = DL.dates; codes = DL.codes
IDX = {d: i for i, d in enumerate(dates)}
pc_adj = DL.pc_adj                      # 比值
pc_raw = DL.pc_raw_pct                  # 百分比数值
up_pool = DL.limit_up


def board(c):
    c = str(c)
    if c[:3] in ('688', '689'):
        return '科创板'
    if c[:3] in ('300', '301'):
        return '创业板'
    return '主板'


def norm(c):
    c = str(c).zfill(6)
    return c + ('.SH' if c[0] in '56' else ('.SZ' if c[:3] in ('000', '001', '002', '003', '012', '300', '301') else '.SH'))


d = DL.ledger()
d['code'] = d['股票代码'].map(norm)
d['bd'] = d['买入日期'].astype(str).str[:10]
d['board'] = d['code'].map(board)
sub = d[d['board'] != '主板'].drop_duplicates(subset=['bd', 'code']).copy()
print('金蛇账本去重后非主板交易 %d 笔' % len(sub))
print(sub['board'].value_counts().to_string())

rows = []
for _, r in sub.iterrows():
    c = r['code']; bd = r['bd']
    if c not in DL.codes or bd not in IDX:
        rows.append(dict(日期=bd, 代码=c, 名称=r['股票名称'], 板块=r['board'],
                         剑=r.get('所属剑', ''), 备注='不在缓存')); continue
    i = IDX[bd]
    i0 = max(0, i - 14)                       # ZT15 窗口: 买入日往前 15 个交易日(含当日)
    win = dates[i0:i + 1]
    # 口径 A: 9.8% 阈值
    a_hit = [dd for dd in win if pc_raw.loc[dd, c] >= 9.8]
    # 口径 B: 真实涨停(涨停池, 收盘封死)
    b_hit = [dd for dd in win if c in up_pool.get(dd, [])]
    # 口径 C: 按板块涨跌幅上限(20%)
    lim = DL.limit_of(c, r['股票名称'], bd)
    c_hit = [dd for dd in win if pc_adj.loc[dd, c] >= lim - 0.002]
    same = (len(a_hit) > 0) == (len(b_hit) > 0)
    rows.append(dict(日期=bd, 代码=c, 名称=r['股票名称'], 板块=r['board'],
                     剑=r.get('所属剑', ''),
                     A_9p8=len(a_hit), B_真实涨停=len(b_hit), C_板块上限=len(c_hit),
                     两口径一致='是' if same else '★否',
                     A日期=','.join(a_hit)[:40], B日期=','.join(b_hit)[:40]))

t = pd.DataFrame(rows)
pd.set_option('display.width', 250)
print()
print('=' * 100)
print('ZT15 窗口内「15日内是否有涨停」的三种口径对比')
print('=' * 100)
print(t.to_string(index=False))
n_diff = (t['两口径一致'] == '★否').sum()
print()
print('口径 A(9.8%%) 与 口径 B(真实涨停) 结论不同的笔数: %d / %d' % (n_diff, len(t)))
if n_diff:
    print('→ 这批交易上，9.8%% 阈值与真实涨停判定【给出了不同的选股结论】')
else:
    print('→ 在这批交易上两种口径结论一致（说明 9.8%% 虽不严谨，但未改变这些票的归属）')
