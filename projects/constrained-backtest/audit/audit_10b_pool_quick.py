# -*- coding: utf-8 -*-
"""
快速验证「涨停池 / 跌停池」口径：池内股票的 OHLC 特征
只抽样 12 个交易日，秒级完成。
"""
import json, numpy as np, pandas as pd

D = r'D:/量化数据'
BASE = r'D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/数据'
up = json.load(open(D + r'/limit_up_pool_a.json', encoding='utf-8'))
dn = json.load(open(D + r'/limit_down_pool_a.json', encoding='utf-8'))
ms = pd.read_csv(D + r'/market_sentiment.csv')
print('涨停池 %d 天 (%s ~ %s)' % (len(up), min(up), max(up)))
print('跌停池 %d 天 (%s ~ %s)' % (len(dn), min(dn), max(dn)))
print('market_sentiment %d 行 (%s ~ %s)' % (len(ms), ms.date.min(), ms.date.max()))

# 计数一致性
rows = []
for _, r in ms.iterrows():
    d = str(r['date'])
    if d in up and d in dn:
        rows.append((d, int(r['limit_up_count']), len(up[d]),
                     int(r['limit_down_count']), len(dn[d])))
c = pd.DataFrame(rows, columns=['date', 'sent_up', 'pool_up', 'sent_dn', 'pool_dn'])
print('\n池计数 vs market_sentiment 计数 (可比 %d 天):' % len(c))
print('  涨停 完全相等 %d (%.1f%%)' % ((c.sent_up == c.pool_up).sum(), (c.sent_up == c.pool_up).mean() * 100))
print('  跌停 完全相等 %d (%.1f%%)' % ((c.sent_dn == c.pool_dn).sum(), (c.sent_dn == c.pool_dn).mean() * 100))
print(c.head(5).to_string(index=False))

z = np.load(BASE + r'/cache_px2.npz', allow_pickle=True)
cols = list(z['cols']); dates = [str(x) for x in z['dates']]
IDX = {d: i for i, d in enumerate(dates)}; CIDX = {c: j for j, c in enumerate(cols)}
px, hi, lo, op, pc = z['px'], z['hi'], z['lo'], z['op'], z['pc']

samp = sorted(up.keys())[-8:] + sorted(dn.keys())[-8:]
for name, pool in (('涨停', up), ('跌停', dn)):
    rec = []
    for d in sorted(pool.keys())[-10:]:
        if d not in IDX:
            continue
        i = IDX[d]
        for code in pool[d]:
            if code not in CIDX:
                continue
            j = CIDX[code]
            if not np.isfinite(px[i, j]) or not np.isfinite(hi[i, j]) or hi[i, j] <= 0:
                continue
            rec.append(dict(pc=pc[i, j], c_over_h=px[i, j] / hi[i, j],
                            c_over_l=px[i, j] / lo[i, j] if lo[i, j] > 0 else np.nan,
                            yizi=abs(hi[i, j] - lo[i, j]) < 1e-9))
    t = pd.DataFrame(rec)
    print('\n=== %s池 近10日 池内样本 n=%d ===' % (name, len(t)))
    if len(t) == 0:
        continue
    print('  涨跌幅%%: 中位 %.2f  均值 %.2f  |>=9.8|占比 %.2f%%'
          % (t.pc.median(), t.pc.mean(), (t.pc.abs() >= 9.8).mean() * 100))
    print('  收/高 中位 %.4f ; 收==高(差<1e-9) 占比 %.2f%%'
          % (t.c_over_h.median(), (np.abs(t.c_over_h - 1) < 1e-9).mean() * 100))
    print('  收/低 中位 %.4f ; 一字(高==低) 占比 %.2f%%'
          % (t.c_over_l.median(), t.yizi.mean() * 100))
    if name == '涨停':
        print('  → 若「收==高」占比很高 且 涨跌幅中位≈+10%% ⇒ 池=【收盘封死涨停】')
    else:
        print('  → 若「收/低」≈1 且 涨跌幅中位≈−10%% ⇒ 池=【收盘封死跌停】')
