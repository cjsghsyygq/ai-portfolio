# -*- coding: utf-8 -*-
"""
对齐回测设定 · 第 3 步：验证「涨停池 / 跌停池」口径，建立买卖可行性判定
数据源：D:/量化数据/limit_up_pool_a.json / limit_down_pool_a.json
        D:/量化数据/market_sentiment.csv
口径问题：池里到底是「收盘封死」还是「盘中触及」？——决定能否用它判定买卖可行性
"""
import json, numpy as np, pandas as pd

D = r'D:/量化数据'
BASE = r'D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/数据'

up = json.load(open(D + r'/limit_up_pool_a.json', encoding='utf-8'))
dn = json.load(open(D + r'/limit_down_pool_a.json', encoding='utf-8'))
ms = pd.read_csv(D + r'/market_sentiment.csv')
print('涨停池: %d 天, %s ~ %s' % (len(up), min(up), max(up)))
print('跌停池: %d 天, %s ~ %s' % (len(dn), min(dn), max(dn)))
print('市场情绪 csv: %d 行, %s ~ %s' % (len(ms), ms['date'].min(), ms['date'].max()))

# 池的计数 与 market_sentiment 的计数 是否一致 → 判断是否同一口径
cmp_rows = []
for _, r in ms.iterrows():
    d = str(r['date'])
    if d in up and d in dn:
        cmp_rows.append((d, r['limit_up_count'], len(up[d]), r['limit_down_count'], len(dn[d])))
c = pd.DataFrame(cmp_rows, columns=['date', 'sent_up', 'pool_up', 'sent_dn', 'pool_dn'])
print('\n=== 池计数 vs market_sentiment 计数 ===')
print('可比天数 %d' % len(c))
print('涨停: 完全相等 %d / %d (%.2f%%)' % ((c.sent_up == c.pool_up).sum(), len(c), (c.sent_up == c.pool_up).mean() * 100))
print('跌停: 完全相等 %d / %d (%.2f%%)' % ((c.sent_dn == c.pool_dn).sum(), len(c), (c.sent_dn == c.pool_dn).mean() * 100))
print(c.head(8).to_string(index=False))

# ---------- 口径检验：池内股票当日 OHLC 特征 ----------
z = np.load(BASE + r'/cache_px2.npz', allow_pickle=True)
cols = list(z['cols']); dates = list(z['dates'])
IDX = {d: i for i, d in enumerate(dates)}
CIDX = {c: j for j, c in enumerate(cols)}
# ⚠ 必须一次性取出：z 是延迟加载的 NpzFile，
# 循环内写 z['am'][i,j] 会每次重新解压整个数组（实测 0.201 秒/次 × 5万次 ≈ 2.8 小时）
px, hi, lo, op, pc, am = z['px'], z['hi'], z['lo'], z['op'], z['pc'], z['am']   # pc 单位=%


def check(pool, name, sign):
    rows = []
    for d, lst in pool.items():
        if d not in IDX:
            continue
        i = IDX[d]
        for code in lst:
            if code not in CIDX:
                continue
            j = CIDX[code]
            if not np.isfinite(px[i, j]) or not np.isfinite(hi[i, j]):
                continue
            rows.append(dict(d=d, code=code, pc=pc[i, j],
                             c_over_h=px[i, j] / hi[i, j] if hi[i, j] else np.nan,
                             o_eq_c=abs(op[i, j] - px[i, j]) < 1e-9,
                             h_eq_l=abs(hi[i, j] - lo[i, j]) < 1e-9,
                             amt=am[i, j]))
    t = pd.DataFrame(rows)
    print('\n=== %s 池内样本 OHLC 特征 (n=%d) ===' % (name, len(t)))
    if len(t) == 0:
        return t
    print('  涨跌幅: 均值 %.2f%%  中位 %.2f%%  <8%% 占比 %.3f%%  >=9.8%% 占比 %.3f%%'
          % (t.pc.mean(), t.pc.median(), (t.pc < 8).mean() * 100, (t.pc >= 9.8).mean() * 100))
    print('  收/高: 中位 %.4f  收==高(差<1e-9) 占比 %.2f%%' %
          (t.c_over_h.median(), (np.abs(t.c_over_h - 1) < 1e-9).mean() * 100))
    print('  开==收 占比 %.2f%%   高==低(一字) 占比 %.2f%%'
          % (t.o_eq_c.mean() * 100, t.h_eq_l.mean() * 100))
    return t


UP = check(up, '涨停', 1)
DN = check(dn, '跌停', -1)

print('\n=== 判定建议 ===')
if len(UP):
    n_close = (np.abs(UP.c_over_h - 1) < 1e-9).mean() * 100
    print('涨停池内「收盘价==最高价」占比 %.2f%% → 若接近 100%%，说明池=【收盘封死涨停】' % n_close)
if len(DN):
    n_low = (np.abs(DN.c_over_h - 1) < 1e-9).mean() * 100
    print('跌停池内「收盘价==最高价」占比 %.2f%%（跌停应接近 0%% 才合理）' % n_low)
    print('跌停池 涨跌幅 中位 %.2f%%（应接近 -10%%）' % DN.pc.median())
