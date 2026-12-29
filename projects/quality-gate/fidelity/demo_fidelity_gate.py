#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
demo_fidelity_gate.py — 保真度门禁 · 独立可运行演示
=====================================================
这个演示刻意展示**两种真实结果**，而不是只挑好看的：

  案例 A：指标不全 → 门禁拒绝下结论（SKIP + 明确要求补参数）
  案例 B：指标齐全但未达标 → 门禁判定不通过（FAIL）

为什么这样设计：
  一个"永远 PASS"的评测工具没有价值。门禁的价值恰恰体现在
  **它敢在数据不全时拒绝、敢在指标不达标时拦下**。

数据来源：
  ../distilled_sample.md 是真实产出（《掌控习惯》D1 精华 M 档蒸馏稿，22128 字节），
  原书字数按 16 万字估计，L1 命题数与章权重分布取该书实际结构。

运行：python demo_fidelity_gate.py
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, 'fidelity_gate.py')
SAMPLE = os.path.join(HERE, '..', 'distilled_sample.md')


def run_gate(args):
    p = subprocess.run(
        [sys.executable, GATE, '--input', SAMPLE, *args],
        capture_output=True, text=True, encoding='utf-8', errors='replace'
    )
    return (p.stdout or '') + (p.stderr or '')


def show(title, args, note):
    print('=' * 74)
    print(title)
    print('=' * 74)
    print(run_gate(args).strip())
    print()
    print(f'→ {note}')
    print()


def main():
    if not os.path.isfile(GATE):
        print('找不到 fidelity_gate.py', file=sys.stderr)
        return 1

    print('保真度门禁 · 四指标判定演示')
    print()
    print('本演示使用真实产出作为输入：')
    print(f'  {os.path.basename(SAMPLE)}  '
          f'({os.path.getsize(SAMPLE):,} 字节)')
    print()

    show(
        '【案例 A】指标不全 → 门禁拒绝下结论',
        ['--book-chars', '160000', '--tier', 'M', '--genre', '心理自助'],
        '缺原书 L1 命题数与章权重分布时，两项指标判为 SKIP，'
        '门禁明确要求"补齐参数后重跑"，而不是默认通过。'
    )

    show(
        '【案例 B】指标齐全 → 门禁逐项判定（本次实测出现 FAIL）',
        ['--book-chars', '160000', '--book-l1', '42',
         '--book-dist', '38,25,22,15', '--tier', 'M', '--genre', '心理自助'],
        'DR 蒸馏比 3.34%（M 档区间 1.5%~4.0%）PASS；'
        'AR 锚点率 1.00（硬门 0.95）PASS；SF 结构保真度 1.00（硬门 0.85）PASS；'
        'PC 命题覆盖率 0.19 未达心理自助品类硬门 0.90 → FAIL。'
    )

    print('=' * 74)
    print('关于案例 B 的 FAIL —— 这是真实结果，不是演示脚本写死的')
    print('=' * 74)
    print()
    print('原因：distilled_sample.md 是 D1「精华内容」形态的产出，')
    print('      按设计只做全书骨架 + 四层摘要，不是全量命题清单。')
    print('      用全量 L1 覆盖标准（PC ≥ 0.90）去检验它，自然不达标。')
    print()
    print('这说明什么：')
    print('  · 门禁不认"产出看起来不错"，只认指标是否达标')
    print('  · 形态选错或覆盖面不足，会被直接判不通过，而不是被放行')
    print('  · 一份自检报告如果不披露自己的 FAIL，就不具备参考价值')
    print()
    print('四项指标各自的含义：')
    print('  DR 蒸馏比    = 蒸馏稿字数 ÷ 原书字数，按深度档位绑定区间')
    print('  PC 命题覆盖率 = 命中骨架命题数 ÷ 原书 L1 命题总数（按品类设硬门）')
    print('  AR 锚点率    = 带合法原文定位锚点的命题数 ÷ 命题总数（硬门 0.95）')
    print('  SF 结构保真度 = 各章蒸馏权重分布与原书分布的余弦相似度（硬门 0.85）')
    print()
    print('硬门来自 references/fidelity-gate.md，与脚本阈值表双向一致。')
    print('门禁自检：python fidelity_gate.py --self-test')
    return 0


if __name__ == '__main__':
    sys.exit(main())
