# -*- coding: utf-8 -*-
"""
对齐回测设定 · 第 4 步：按【现实交易规则】重新判定涨跌停，量化旧口径 pc>=9.8 的误差
现实规则（有出处）：
  沪深主板(600/601/603/605.SH, 000/001/002/003.SZ) : ±10%
  创业板(300/301.SZ) / 科创板(688/689.SH)          : ±20%
  北交所(8xxxxx/920xxx.BJ)                          : ±30%
  主板 ST/*ST : 2026-07-06 之前 ±5%，自 2026-07-06 起 ±10%
      （沪深北交易所《交易规则(2026年修订)》2026-04-24 发布, 2026-07-06 施行）
  创业/科创风险警示股 : ±20% 不变; 北交所风险警示股 : ±30% 不变
判定：涨停价 = round(昨日收盘价 × (1+limit), 2)，收盘价 == 涨停价 即为涨停
数据源：_extracted/日K（2019~2026-08-28）+ 股票日K_按日期（2026-08-24~10-15），含「昨日收盘价/收盘价/名称」
"""
import pandas as pd, numpy as np, os, glob

DK1 = r'D:/量化数据/淘宝下载/_extracted/日K'
DK2 = r'D:/量化数据/淘宝下载/股票日K_按日期'
BASE = r'D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/数据'
ST_DATE = '2026-07-06'      # 主板 ST 涨跌幅 5% -> 10% 的分界


def limit_of(code, name, d):
    """返回当日涨跌幅限制（比值）"""
    st = ('ST' in str(name).upper().replace('*', ''))
    if code.endswith('.BJ'):
        return 0.30
    if code.startswith('688') or code.startswith('689'):
        return 0.20
    if code.startswith('300') or code.startswith('301'):
        return 0.20
    if code.startswith('60') or code[:3] in ('000', '001', '002', '003'):
        if st:
            return 0.10 if d >= ST_DATE else 0.05
        return 0.10
    return np.nan


def read_day(dstr):
    for root in (DK1, DK2):
        p = os.path.join(root, dstr.replace('-', '') + '.csv')
        if os.path.exists(p):
            try:
                return pd.read_csv(p, encoding='utf-8-sig',
                                   usecols=['代码', '名称', '昨日收盘价', '收盘价', '涨幅%'],
                                   dtype={'代码': str, '名称': str})
            except Exception:
                return None
    return None


# 抽样日期：覆盖规则变更前后 + 各季度
z = np.load(BASE + r'/cache_px2.npz', allow_pickle=True)
dates = [str(x) for x in z['dates']]
samp = dates[::max(1, len(dates) // 40)]
if '2026-07-02' in dates:
    samp += ['2026-07-02', '2026-07-03', '2026-07-06', '2026-07-07']
samp = sorted(set(samp))

tot = dict(n=0, real_up=0, old_up=0, both=0, only_old=0, only_real=0)
by_board = {}
st_rows = []
for d in samp:
    x = read_day(d)
    if x is None or len(x) == 0:
        continue
    x = x.dropna(subset=['收盘价', '昨日收盘价'])
    x = x[x['昨日收盘价'] > 0]
    lim = x.apply(lambda r: limit_of(r['代码'], r['名称'], d), axis=1)
    m = lim.notna()
    x = x[m]; lim = lim[m]
    up_price = (x['昨日收盘价'] * (1 + lim)).round(2)
    real_up = np.abs(x['收盘价'] - up_price) < 1e-9          # 真实涨停(收盘封死)
    old_up = x['涨幅%'] >= 9.8                                # 旧口径
    tot['n'] += len(x)
    tot['real_up'] += int(real_up.sum())
    tot['old_up'] += int(old_up.sum())
    tot['both'] += int((real_up & old_up).sum())
    tot['only_old'] += int((old_up & ~real_up).sum())         # 旧口径误判为涨停
    tot['only_real'] += int((real_up & ~old_up).sum())        # 旧口径漏掉
    for code, nm, ru, ou, pct in zip(x['代码'], x['名称'], real_up, old_up, x['涨幅%']):
        b = ('北交所' if code.endswith('.BJ') else
             '创业/科创' if (code[:3] in ('300', '301', '688', '689')) else '主板')
        r = by_board.setdefault(b, dict(n=0, real=0, old=0, only_old=0, only_real=0))
        r['n'] += 1; r['real'] += int(ru); r['old'] += int(ou)
        r['only_old'] += int(ou and not ru); r['only_real'] += int(ru and not ou)

print('=' * 76)
print('抽样 %d 个交易日, 样本 %d 条' % (len(samp), tot['n']))
print('=' * 76)
print('真实涨停(收盘封死, 按现实规则) : %d' % tot['real_up'])
print('旧口径 pc>=9.8 判为涨停       : %d' % tot['old_up'])
print('两者一致                      : %d' % tot['both'])
print('【旧口径误判】(不是涨停却算成涨停): %d  ← 假涨停' % tot['only_old'])
print('【旧口径漏判】(是涨停却没算出来)  : %d  ← 漏涨停' % tot['only_real'])
print()
print('%-10s %8s %8s %8s %10s %10s' % ('板块', '样本', '真实涨停', '旧口径', '误判', '漏判'))
for b, r in sorted(by_board.items()):
    print('%-10s %8d %8d %8d %10d %10d' % (b, r['n'], r['real'], r['old'], r['only_old'], r['only_real']))

print()
print('结论提示：误判主要来自 创业/科创板(±20%%)，其涨 10%% 未涨停却被旧口径判为涨停；')
print('          漏判主要来自 主板 ST 在 2026-07-06 前(±5%%)，永远达不到 9.8%%。')
