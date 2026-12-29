# -*- coding: utf-8 -*-
"""
从本地 kline 构建全市场日截面面板，缓存到 allpct.pkl
字段: date, code, pct(涨跌幅%), amount, close, is_zt, is_dt
"""
import os, glob, pickle
import pandas as pd, numpy as np

KL = r"D:\量化数据\kline"
OUT = r"D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/数据\allpct.pkl"

def limit_pct(code):
    """返回涨跌停幅度"""
    c = str(code)
    if c.startswith(('300', '301', '688', '689')):
        return 0.20
    if c.startswith(('8', '4', '9')):
        return 0.30
    return 0.10

rows = []
files = sorted(glob.glob(os.path.join(KL, "*.csv")))
print("files:", len(files))
for i, f in enumerate(files):
    code = os.path.basename(f)[:-4]
    try:
        df = pd.read_csv(f)
    except Exception:
        continue
    if df.empty or 'close' not in df.columns:
        continue
    df = df.dropna(subset=['close']).sort_values('date').reset_index(drop=True)
    prev = df['close'].shift(1)
    df['pct'] = (df['close'] / prev - 1.0) * 100.0
    df = df.iloc[1:].copy()          # 首日无涨跌幅
    lp = limit_pct(code.split('.')[0])
    df['lim'] = lp * 100.0
    df['code'] = code
    rows.append(df[['date', 'code', 'pct', 'amount', 'close', 'lim', 'high', 'low', 'open']])
    if (i + 1) % 1000 == 0:
        print("  ...", i + 1)

all_df = pd.concat(rows, ignore_index=True)
print("raw rows:", len(all_df))

# 涨停: 收盘涨幅 >= 限幅 - 0.5个百分点(容差); 跌停类似
all_df['is_zt'] = all_df['pct'] >= (all_df['lim'] - 0.8)
all_df['is_dt'] = all_df['pct'] <= -(all_df['lim'] - 0.8)

all_df.to_pickle(OUT)
print("saved:", OUT)
print(all_df.head())
print("date range:", all_df['date'].min(), all_df['date'].max())

# 每日截面统计
g = all_df.groupby('date')
daily = pd.DataFrame({
    'n': g.size(),
    'zt': g['is_zt'].sum(),
    'dt': g['is_dt'].sum(),
    'red': g.apply(lambda d: (d['pct'] > 0).sum(), include_groups=False),
    'green': g.apply(lambda d: (d['pct'] < 0).sum(), include_groups=False),
})
daily.to_pickle(r"D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/数据\daily_stat.pkl")
print(daily.head(10))
print(daily.tail(5))
