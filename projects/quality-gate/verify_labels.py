# -*- coding: utf-8 -*-
"""
verify_labels.py — 表头/口径核对关卡（跨项目通用）
==================================================
用途：交付报告/表格/结论前，机械检查"数字有没有说明是什么口径"。
      防的是今天真实病因：毛 vs 费用后混写、组数/笔数/交易日混用、收益列无标签。
      verify_facts.py 只验"数字是否存在"，本关补"数字贴没贴对标签"。

用法：python3 verify_labels.py <文档> [--strict]
  文档 = .md / .csv / .html 纯文本
退出码：0 = 通过；1 = 有 ❌（禁止交付）

四关：
  ① 有收益类数字就必须声明口径（费用后 / 毛 / 可实现）
  ② 含"收益"的列头若不含口径词 → 需有全局声明（否则 ❌）
  ③ 同一行同时出现"毛"和"费用后"却没标主口径 → ❌ 口径混写
  ④ 出现"N组 / N笔 / N个交易日" → ⚠ 提示人工核数（不阻断）
边界：只验标签是否存在/是否混用，不验数字对不对（那是 verify_facts.py 的活）。
"""
import re, sys, os

LABELS = ('费用后', '可实现', '毛收益', '毛口径', '毛均值', '毛收益口径')
YIELD_WORDS = ('收益%', '收益率', '平均收益', '均值收益', '期末本金', '单笔均值', '收益(')
HAS_YIELD = re.compile(r'收益|期末本金|盈亏')
STRICT = '--strict' in sys.argv

def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) < 1:
        print(__doc__); sys.exit(1)
    path = args[0]
    text = open(path, encoding='utf-8-sig', errors='replace').read()
    lines = text.splitlines()
    errs, warns = [], []

    has_yield = bool(HAS_YIELD.search(text))
    declared = [w for w in LABELS if w in text]
    if has_yield and not declared:
        errs.append('① 含收益类数字但全文无口径声明（须写明 费用后/毛/可实现 之一）')

    # ② 含"收益"的列头
    for i, line in enumerate(lines, 1):
        if line.lstrip().startswith('|') and '收益' in line and not any(w in line for w in LABELS):
            if has_yield and not declared:
                errs.append(f'② L{i} 收益列头无口径标签且全文无声明')
            elif declared:
                warns.append(f'② L{i} 收益列头未带标签（全文已声明 {"/".join(declared)}，建议列名也带）')
            break

    # ③ 同行混写
    for i, line in enumerate(lines, 1):
        if ('费用后' in line or '可实现' in line) and re.search(r'毛(收益|均值|口径)', line):
            if '主口径' not in line and '口径为' not in line and '本表' not in line:
                errs.append(f'③ L{i} 同行混用毛/费用后且未标主口径')
    if '毛' in text and '费用后' in text and '主口径' not in text and '口径' not in text:
        warns.append('③ 全文同时出现毛/费用后，建议显式写明主口径')

    # ④ 单位混用启发式
    groups = set(re.findall(r'(\d+)\s*组', text))
    trades = set(re.findall(r'(\d+)\s*笔', text))
    days = set(re.findall(r'(\d+)\s*个?交易日', text))
    if len(groups) > 1 or len(trades) > 1:
        warns.append(f'④ 组数{groups} / 笔数{trades} 有多种取值，人工核对是否混用')
    if groups & trades:
        warns.append(f'④ 组数与笔数出现相同数字 {groups & trades}，确认不是把"7组"说成"7笔"')

    print(f'文档: {path}')
    print(f'口径声明: {"/".join(declared) if declared else "无"}')
    print(f'❌ 阻断 {len(errs)} 项:')
    for e in errs: print(f'   {e}')
    print(f'⚠ 提醒 {len(warns)} 项:')
    for w in warns[:8]: print(f'   {w}')
    if not errs and not warns: print('   ✅ 口径标签齐全')
    sys.exit(1 if errs else 0)

if __name__ == '__main__':
    main()
