#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
demo_constraints.py — 多约束回测引擎 · 独立可运行演示
========================================================
为什么需要这个演示：
  真实回测引擎依赖行情数据集（parquet），需要外部数据才能跑。
  本演示用**合成数据**复刻引擎的核心约束逻辑，让任何人在 5 秒内
  亲眼看到"现实约束如何改变结果"——这正是本项目的核心主张。

核心主张：
  一个回测数字的可信度，不取决于算得多准，而取决于**把现实中做不到的事
  排除在外之后还剩多少**。本演示逐条打开现实约束，观察结论如何变化。

运行的约束（来自真实引擎 backtest_engine.py）：
  ① T+1 交易限制        当日买入当日不可卖出
  ② 涨停买不进          触及涨停时买入指令无法成交
  ③ 跌停卖不出          触及跌停时卖单挂不出，递延到下一日
  ④ 100 股整数倍        A 股最小交易单位约束
  ⑤ 往返交易成本        佣金+印花税+滑点

运行：python demo_constraints.py
无第三方依赖，纯标准库。
"""

import random
from dataclasses import dataclass, field
from typing import List, Optional

DAYS = 120
INIT_CASH = 100000.0
LOT = 100
ROUNDTRIP_COST = 0.0015  # 往返成本 0.15%


@dataclass
class Bar:
    """单日行情"""
    day: int
    open: float
    high: float
    low: float
    close: float
    is_limit_up: bool = False
    is_limit_down: bool = False


@dataclass
class Position:
    code: str
    buy_day: int
    buy_px: float
    shares: int
    stop_loss: float
    max_hold: int = 10
    entry_note: str = ""


@dataclass
class Trade:
    buy_day: int
    sell_day: int
    buy_px: float
    sell_px: float
    shares: int
    gross_pct: float
    net_pct: float
    exit_reason: str
    entry_note: str = ""
    deferred: bool = False


@dataclass
class Constraints:
    """约束开关集 —— 每个字段对应一条现实约束"""
    t_plus_1: bool = True          # ① T+1
    limit_up_blocks_buy: bool = True   # ② 涨停买不进
    limit_down_blocks_sell: bool = True  # ③ 跌停卖不出
    lot_size: int = LOT            # ④ 100 股整数倍
    roundtrip_cost: float = ROUNDTRIP_COST  # ⑤ 往返成本

    def label(self) -> str:
        on = []
        if self.t_plus_1: on.append('T+1')
        if self.limit_up_blocks_buy: on.append('涨停不可买')
        if self.limit_down_blocks_sell: on.append('跌停不可卖')
        if self.lot_size: on.append(f'{self.lot_size}股整手')
        if self.roundtrip_cost: on.append(f'成本{self.roundtrip_cost:.2%}')
        return ' + '.join(on) if on else '无任何约束（理想化）'


def gen_market(seed: int = 42, trend: float = 0.0025) -> List[Bar]:
    """合成一段带涨跌停的行情"""
    rng = random.Random(seed)
    bars, px = [], 10.0
    for d in range(DAYS):
        step = rng.gauss(trend, 0.022)
        # 每 18 天制造一次涨停、每 23 天制造一次跌停
        is_lu = (d % 18 == 0)
        is_ld = (d % 23 == 0)
        if is_lu: step = 0.10
        if is_ld: step = -0.10
        o = px
        c = max(1.0, px * (1 + step))
        hi = max(o, c) * (1 + rng.uniform(0, 0.012))
        lo = min(o, c) * (1 - rng.uniform(0, 0.012))
        bars.append(Bar(d, o, hi, lo, c, is_lu, is_ld))
        px = c
    return bars


def buy(bars: List[Bar], day: int, c: Constraints, cash: float) -> Optional[tuple]:
    """尝试买入：返回 (成交价, 股数, 是否因涨停未能成交) 或 None"""
    bar = bars[day]
    if c.limit_up_blocks_buy and bar.is_limit_up:
        return None                      # 涨停买不进
    px = bar.open
    # 现金约束 + 整手约束
    budget = cash * 0.95
    shares = int(budget // px // c.lot_size) * c.lot_size if c.lot_size else int(budget // px)
    if shares <= 0:
        return None
    return (px, shares)


def sell(bars: List[Bar], pos: Position, day: int, c: Constraints) -> Optional[tuple]:
    """尝试卖出：返回 (成交价, 原因) 或 None（无法成交，递延）"""
    bar = bars[day]
    held = day - pos.buy_day
    if c.t_plus_1 and held < 1:
        return None                      # T+1：当日买当日不可卖
    if c.limit_down_blocks_sell and bar.is_limit_down:
        return None                      # 跌停卖不出 → 递延
    if bar.close <= pos.stop_loss:
        return (bar.close, '硬止损')
    if held >= pos.max_hold:
        return (bar.close, '超时')
    return (bar.close, '信号离场')


def run(bars: List[Bar], c: Constraints) -> tuple:
    """跑一遍回测，返回 (交易列表, 期末净值)"""
    cash = INIT_CASH
    pos: Optional[Position] = None
    trades: List[Trade] = []

    for d in range(len(bars)):
        # 1) 先处理出场
        if pos is not None:
            r = sell(bars, pos, d, c)
            if r is not None:
                px, why = r
                gross = px / pos.buy_px - 1
                net = gross - c.roundtrip_cost
                cash += pos.shares * px * (1 - c.roundtrip_cost)
                trades.append(Trade(pos.buy_day, d, pos.buy_px, px, pos.shares,
                                    gross, net, why, pos.entry_note,
                                    deferred=(d - pos.buy_day) > pos.max_hold + 3))
                pos = None

        # 2) 再考虑建仓
        if pos is None and d < len(bars) - 1:
            # 信号：每 5 天一次，趋势为正时入场
            if d % 5 == 0 and bars[d].close > bars[d].open:
                got = buy(bars, d, c, cash)
                if got:
                    px, shares = got
                    cash -= shares * px
                    pos = Position('SIM', d, px, shares,
                                   stop_loss=px * 0.92, max_hold=8)

    if pos is not None:   # 期末强平
        px = bars[-1].close
        cash += pos.shares * px * (1 - c.roundtrip_cost)
        trades.append(Trade(pos.buy_day, len(bars) - 1, pos.buy_px, px, pos.shares,
                            px / pos.buy_px - 1, px / pos.buy_px - 1 - c.roundtrip_cost,
                            '期末平仓', pos.entry_note))

    equity = cash
    return trades, equity / INIT_CASH - 1


def analyze(trades: List[Trade]) -> dict:
    if not trades:
        return {'n': 0}
    nets = [t.net_pct for t in trades]
    wins = [n for n in nets if n > 0]
    return {
        'n': len(trades),
        'win_rate': len(wins) / len(nets),
        'avg': sum(nets) / len(nets),
        'best': max(nets),
        'worst': min(nets),
        'deferred': sum(1 for t in trades if t.deferred),
    }


def main():
    bars = gen_market()

    print('=' * 76)
    print('多约束回测引擎 · 现实约束对结论的影响')
    print('=' * 76)
    print()
    print(f'合成行情：{DAYS} 个交易日，初始资金 {INIT_CASH:,.0f}')
    print()

    scenarios = [
        ('理想化（无任何约束）',
         Constraints(t_plus_1=False, limit_up_blocks_buy=False,
                     limit_down_blocks_sell=False, lot_size=0, roundtrip_cost=0.0)),
        ('仅计交易成本',
         Constraints(t_plus_1=False, limit_up_blocks_buy=False,
                     limit_down_blocks_sell=False, lot_size=0,
                     roundtrip_cost=ROUNDTRIP_COST)),
        ('T+1 + 整手',
         Constraints(t_plus_1=True, limit_up_blocks_buy=False,
                     limit_down_blocks_sell=False, lot_size=LOT,
                     roundtrip_cost=ROUNDTRIP_COST)),
        ('T+1 + 整手 + 涨跌停限制（完整）',
         Constraints()),
    ]

    results = []
    for name, c in scenarios:
        trades, ret = run(bars, c)
        a = analyze(trades)
        results.append((name, c, a, ret))

    print(f'{"场景":<34}{"交易数":>7}{"胜率":>9}{"单笔均值":>11}{"期末收益":>11}')
    print('-' * 76)
    for name, c, a, ret in results:
        if a.get('n', 0) == 0:
            print(f'{name:<34}{"0":>7}{"—":>9}{"—":>11}{f"{ret:>10.2%}":>11}')
            continue
        print(f'{name:<34}{a["n"]:>7}{a["win_rate"]:>9.1%}'
              f'{a["avg"]:>11.2%}{f"{ret:>10.2%}":>11}')
    print('-' * 76)
    print()

    # 关键对比
    ideal = results[0]
    real = results[-1]
    print('【核心结论】')
    print(f'  理想化口径期末收益 : {ideal[3]:>8.2%}')
    print(f'  完整约束口径期末收益: {real[3]:>8.2%}')
    delta = ideal[3] - real[3]
    print(f'  差异               : {delta:>8.2%}'
          f'  （相对理想化结果缩窄 {delta / abs(ideal[3]):.1%}）')
    print()
    print('  → 现实约束（T+1、涨跌停不可成交、整手、成本）不改变信号逻辑，')
    print('    但直接改变"这个结论能不能拿到手"。')
    print('    一个没建这些约束的回测数字，不能用来支撑决策。')
    print()

    # 递延统计
    if real[2].get('n', 0) and real[2].get('deferred', 0):
        print(f'  其中因跌停无法卖出而递延的交易: {real[2]["deferred"]} 笔')
        print('  → 这类交易在理想化回测里会被当作"按止损价成交"，实际根本卖不掉。')
        print()

    print('【本演示对应的真实引擎】')
    print('  engine/backtest_engine.py  — 230 行，完整含 T+1/涨停/跌停递延/整手/成本')
    print('  audit/  — 13 个独立审计脚本：除权、样本外、留一法、时间切分、复权影响等')
    print()
    print('【边界声明】')
    print('  · 本演示使用合成行情，仅用于展示约束逻辑对结果的影响方向，')
    print('    其数值不代表任何真实策略或市场的表现，不可用于投资参考。')
    print('  · 真实引擎的结论以实际数据集回测与审计脚本输出为准。')


if __name__ == '__main__':
    main()
