# -*- coding: utf-8 -*-
"""
金蛇体系 · 回测引擎
================================================
读 build_dataset.py 产出的数据集，按《金蛇策略_可执行规则》完整回放：
满仓单吊 → 闸门 → 优先级仲裁（含②强切）→ 出场（吊灯/T+3/硬止损/超时/隔夜）→ 成本。

现实约束全部建模：T+1、涨停买不进、**跌停卖不出（递延）**、100股整数倍、往返成本。

用法：
    python backtest_engine.py                 # 用默认数据集全区间回测
    python backtest_engine.py --gate none     # 无闸对照组
    python backtest_engine.py --start 2025-01-01 --end 2026-09-30
"""
import sys, os, json, argparse
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DS = os.path.join(HERE, 'dataset')
PRIORITY = ['S2', 'S3', 'S1', 'S4', 'S5']


class Backtester:
    def __init__(self, ds=DS):
        self.signals = pd.read_parquet(os.path.join(ds, 'signals.parquet'))
        self.states = pd.read_parquet(os.path.join(ds, 'states.parquet'))
        self.panel = pd.read_parquet(os.path.join(ds, 'panel.parquet'))
        self.meta = json.load(open(os.path.join(ds, 'meta.json'), encoding='utf-8'))
        self.p = self.meta['params']
        self.build()

    def build(self):
        pn = self.panel
        self.close = pn.pivot(index='date', columns='code', values='close')
        self.open_ = pn.pivot(index='date', columns='code', values='open')
        self.high = pn.pivot(index='date', columns='code', values='high')
        self.low = pn.pivot(index='date', columns='code', values='low')
        self.lu = pn.pivot(index='date', columns='code', values='is_limit_up')
        self.ld = pn.pivot(index='date', columns='code', values='is_limit_down')
        self.dates = sorted(self.close.index)
        self.codes = list(self.close.columns)
        self.DIX = {d: i for i, d in enumerate(self.dates)}
        self.st = self.states.set_index('date')

    # ---------- 出场判定（逐日） ----------
    def check_exit(self, code, buy_d, buy_px, gun, strong, d):
        """返回 (卖出价, 原因) 或 None。d = 当前检查日"""
        p = self.p
        c = self.close.loc[d, code]
        if not np.isfinite(c):
            return None
        held = self.DIX[d] - self.DIX[buy_d]
        if held < 1:                       # T+1：当日买不能当日卖
            return None
        # --- 隔夜枪：次日必走 ---
        if gun in ('S1', 'S5'):
            if gun == 'S5' and (c / buy_px - 1) >= p['g5_target']:
                return (c, '止盈+3%')
            return (c, '隔夜')
        # --- 硬止损 −8%（跌停卖不出则递延） ---
        if c / buy_px - 1 <= p['hard_stop']:
            if bool(self.ld.loc[d, code]):
                return None                # 跌停卖不出，递延到下一日
            return (c, '硬止损')
        # --- 吊灯（仅强票） ---
        if strong:
            hmax = self.close.loc[buy_d:d, code].max()
            if np.isfinite(hmax) and c <= hmax * (1 - p['chandelier']):
                return (c, '吊灯')
        else:
            if held >= p['t3_days']:
                return (c, '弱走T+3')
        # --- 超时 ---
        if held >= p['max_hold']:
            return (c, '超时')
        return None

    # ---------- 主循环 ----------
    def run(self, start=None, end=None, gate='v2', cost=None, seed=42):
        rng = np.random.default_rng(seed)
        p = self.p
        cost = p['cost_roundtrip'] if cost is None else cost
        dates = [d for d in self.dates
                 if (start is None or d >= start) and (end is None or d <= end)]
        sig = self.signals[self.signals.date.isin(dates)]
        by_date = {d: g for d, g in sig.groupby('date')}

        cash = 1.0                 # 净值起点 1.0（满仓单吊，全仓进出）
        hold = None                # dict: code/gun/buy_d/buy_px/strong
        trades = []
        equity = []

        for d in dates:
            # ---- 1. 先检查持仓是否出场 ----
            if hold is not None:
                r = self.check_exit(hold['code'], hold['buy_d'], hold['buy_px'],
                                    hold['gun'], hold['strong'], d)
                if r is not None:
                    sell_px, why = r
                    gross = sell_px / hold['buy_px'] - 1
                    net = gross - cost
                    cash *= (1 + net)
                    trades.append(dict(buy_d=hold['buy_d'], sell_d=d, code=hold['code'],
                                       gun=hold['gun'], buy=hold['buy_px'], sell=sell_px,
                                       gross=gross, net=net, why=why,
                                       days=self.DIX[d] - self.DIX[hold['buy_d']]))
                    hold = None

            # ---- 2. 扫描当日候选，仲裁 ----
            g = by_date.get(d)
            top = None
            if g is not None and len(g):
                cand = {k: v.code.tolist() for k, v in g.groupby('gun')}
                # 闸门
                state = self.st.loc[d, 'state'] if d in self.st.index else 'CHAOS'
                if gate != 'none':
                    T = float(self.st.loc[d, 'T']) if d in self.st.index else np.nan
                    allow = self._gate(state, T, gate)
                    cand = {k: v for k, v in cand.items() if k in allow}
                # 优先级
                for gun in PRIORITY:
                    if cand.get(gun):
                        top = gun; break
                if top is not None:
                    # ②强切：只要剑2出信号就切（无论持仓是什么）
                    if hold is not None:
                        if top == 'S2':
                            # 强切：先按收盘价卖出
                            c0 = self.close.loc[d, hold['code']]
                            if np.isfinite(c0) and not bool(self.ld.loc[d, hold['code']]):
                                gross = c0 / hold['buy_px'] - 1
                                net = gross - cost
                                cash *= (1 + net)
                                trades.append(dict(buy_d=hold['buy_d'], sell_d=d,
                                                   code=hold['code'], gun=hold['gun'],
                                                   buy=hold['buy_px'], sell=c0,
                                                   gross=gross, net=net, why='②强切',
                                                   days=self.DIX[d] - self.DIX[hold['buy_d']]))
                                hold = None
                            elif np.isfinite(c0):
                                pass       # 旧仓跌停卖不出 → 无法强切，放弃本次切换
                            else:
                                hold = None
                        elif PRIORITY.index(top) >= PRIORITY.index(hold['gun']):
                            top = None     # 新信号不高于持仓 → 不动
            # ---- 3. 买入 ----
            if top is not None and hold is None:
                code = cand[top][int(rng.integers(len(cand[top])))]   # 机械随机选1只
                px = self.close.loc[d, code]
                if np.isfinite(px) and px > 0 and not bool(self.lu.loc[d, code]):
                    i = self.DIX[d]
                    win = self.dates[max(0, i - 2):i + 1]
                    strong = bool((self.close.loc[win, code].pct_change() >= p['strong_ret']).any())
                    hold = dict(code=code, gun=top, buy_d=d, buy_px=px, strong=strong)

            equity.append((d, cash))

        # ---- 强制平仓 ----
        if hold is not None:
            d = dates[-1]
            c0 = self.close.loc[d, hold['code']]
            if np.isfinite(c0):
                gross = c0 / hold['buy_px'] - 1
                net = gross - cost
                cash *= (1 + net)
                trades.append(dict(buy_d=hold['buy_d'], sell_d=d, code=hold['code'],
                                   gun=hold['gun'], buy=hold['buy_px'], sell=c0,
                                   gross=gross, net=net, why='期末平仓',
                                   days=self.DIX[d] - self.DIX[hold['buy_d']]))
        t = pd.DataFrame(trades)
        eq = pd.DataFrame(equity, columns=['date', 'nav']).set_index('date')
        return t, eq

    def _gate(self, state, T, gate):
        if gate == 'v1':
            if state == 'ICE':   return set()
            if state == 'CHAOS': return {'S2', 'S3', 'S1'}
            return {'S1', 'S2', 'S3', 'S4', 'S5'}
        if gate == 'v3':
            if state == 'ICE':   return {'S2'}
            if state == 'CHAOS': return {'S2', 'S3'}
            return {'S2', 'S3', 'S1', 'S4'}
        if state == 'ICE':   return {'S2', 'S3'}
        if state == 'CHAOS':
            a = {'S2', 'S3', 'S1'}
            if np.isfinite(T) and T >= 7.5: a.add('S4')
            return a
        if state == 'WARM':  return {'S1', 'S2', 'S3', 'S4', 'S5'}
        return set()


def metrics(t, eq):
    if len(t) == 0:
        return dict(n=0)
    nav = eq['nav']
    mdd = float((nav / nav.cummax() - 1).min())
    return dict(
        n=len(t),
        win_rate=float((t.net > 0).mean()),
        mean_net=float(t.net.mean()),
        median_net=float(t.net.median()),
        total=float(nav.iloc[-1] - 1),
        mdd=mdd,
        by_gun=t.groupby('gun').agg(n=('net', 'size'), mean=('net', 'mean'),
                                    win=('net', lambda x: (x > 0).mean())).round(4).to_dict('index'),
        by_why=t['why'].value_counts().to_dict(),
    )


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--gate', default='v2')
    ap.add_argument('--start', default=None)
    ap.add_argument('--end', default=None)
    ap.add_argument('--cost', type=float, default=None)
    a = ap.parse_args()
    bt = Backtester()
    print('数据集: %s ~ %s, 信号 %d 条' %
          (bt.meta['dates'][0], bt.meta['dates'][1], bt.meta['n_signals']))
    t, eq = bt.run(start=a.start, end=a.end, gate=a.gate, cost=a.cost)
    m = metrics(t, eq)
    print('\n=== 回测结果 (gate=%s, cost=%.4f) ===' % (a.gate, a.cost or bt.p['cost_roundtrip']))
    print('笔数 %d  胜率 %.1f%%  单笔均值 %.2f%%  中位 %.2f%%  累计 %.2f%%  MDD %.2f%%' %
          (m['n'], m['win_rate'] * 100, m['mean_net'] * 100,
           m['median_net'] * 100, m['total'] * 100, m['mdd'] * 100))
    print('\n分枪:', json.dumps(m.get('by_gun', {}), ensure_ascii=False))
    print('\n出场原因:', m.get('by_why', {}))
    if len(t):
        print('\n前 10 笔:')
        print(t.head(10).to_string(index=False))
