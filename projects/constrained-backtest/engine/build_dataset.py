# -*- coding: utf-8 -*-
"""
导出【回测数据集】——把回测需要的一切预先算好落盘，回测时只读盘、不重算。

产出（写到 D:/WorkBuddy本地/股票项目/金蛇体系_量化转译/数据/dataset/）：
  signals.parquet   逐日 × 逐枪 的候选信号明细（date, gun, code, 买入价, 是否可买）
  states.parquet    逐日 温度 T / 三态 state
  panel.parquet     行情面板（后复权 OHLC / 涨跌停标记 / 常用因子）
  meta.json         数据集元信息（口径、覆盖、生成时间、参数指纹）

用法：
    python build_dataset.py            # 全量构建（较慢）
    python build_dataset.py --quick    # 只算最近 120 个交易日（冒烟用）
"""
import sys, os, json, time
import numpy as np, pandas as pd

sys.path.insert(0, r'D:/量化数据/_索引')
from dataloader import DL
from jinshe_strategy import JinsheEngine, DEFAULT_PARAMS

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dataset')
os.makedirs(OUT, exist_ok=True)


def build(quick=False):
    t0 = time.time()
    eng = JinsheEngine()
    dates = eng.dates[-120:] if quick else eng.dates
    print('构建区间: %s ~ %s (%d 天)' % (dates[0], dates[-1], len(dates)))

    # ---- 1. 温度与三态 ----
    print('[1/4] 计算温度与三态 ...')
    st = eng.states().set_index('date')
    states = st.loc[[d for d in dates if d in st.index]].reset_index()

    # ---- 2. 逐日扫描信号 ----
    print('[2/4] 扫描五枪信号 ...')
    rows = []
    for n, d in enumerate(dates, 1):
        if n % 50 == 0:
            print('    ... %d/%d  %s' % (n, len(dates), d), flush=True)
        T = eng.temperature(d)
        state = st.loc[d, 'state'] if d in st.index else 'CHAOS'
        allow = eng.gate(state, T)
        px_d = eng.px.loc[d]
        mk = eng.masks_day(d, T)          # ★ 向量化，取代逐股票循环
        for gun in ('S1', 'S2', 'S3', 'S4', 'S5'):
            if gun not in allow:
                continue
            for c in mk.get(gun, []):
                rows.append(dict(date=d, gun=gun, code=c,
                                 buy_px=float(px_d[c]),
                                 amt=float(eng.am.loc[d, c]),
                                 limit_up=eng.is_limit_up(c, d),
                                 T=T, state=state))
    signals = pd.DataFrame(rows)

    # ---- 3. 行情面板（含涨跌停标记，供出场判定） ----
    print('[3/4] 构建行情面板 ...')
    idx = pd.MultiIndex.from_product([dates, eng.codes], names=['date', 'code'])
    panel = pd.DataFrame(index=idx)
    for nm, df in (('close', eng.px), ('open', eng.op), ('high', eng.hi),
                   ('low', eng.lo), ('ret', eng.pc), ('amount', eng.am)):
        v = df.loc[dates].stack()
        v.index.names = ['date', 'code']
        panel[nm] = v
    panel = panel.reset_index()
    panel['is_limit_up'] = [eng.is_limit_up(c, d) for d, c in zip(panel.date, panel.code)]
    panel['is_limit_down'] = [eng.is_limit_down(c, d) for d, c in zip(panel.date, panel.code)]
    # 只保留有成交的行，压体积
    panel = panel[panel['close'].notna() & (panel['close'] > 0)]

    # ---- 4. 落盘 ----
    print('[4/4] 写盘 ...')
    signals.to_parquet(os.path.join(OUT, 'signals.parquet'), index=False)
    states.to_parquet(os.path.join(OUT, 'states.parquet'), index=False)
    panel.to_parquet(os.path.join(OUT, 'panel.parquet'), index=False)
    meta = dict(
        built_at=time.strftime('%Y-%m-%d %H:%M:%S'),
        dates=[dates[0], dates[-1]], n_days=len(dates),
        n_codes=len(eng.codes),
        n_signals=int(len(signals)),
        signals_by_gun=signals['gun'].value_counts().to_dict() if len(signals) else {},
        states_dist=states['state'].value_counts().to_dict(),
        params=DEFAULT_PARAMS,
        caliber=dict(price='后复权', cost_roundtrip=0.0070,
                     limit_up_rule='按板块+日期分档（涨停池=收盘封死）',
                     t1=True, limit_down_cannot_sell=True),
    )
    json.dump(meta, open(os.path.join(OUT, 'meta.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('\n完成，用时 %.1fs' % (time.time() - t0))
    print('信号总数 %d；分枪: %s' % (len(signals), meta['signals_by_gun']))
    print('状态分布: %s' % meta['states_dist'])
    print('输出目录:', OUT)


if __name__ == '__main__':
    build(quick=('--quick' in sys.argv))
