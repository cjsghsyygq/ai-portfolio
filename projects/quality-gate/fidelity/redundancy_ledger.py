#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""剔除台账校验与渲染

台账格式与 references/redundancy-rules.md 第 3 节**双向一致**：
  6 列 = 编号 | 被删内容摘要 | 冗余类型 | 删除理由 | 原书锚点 | 可挽回性
  冗余类型仅允许 R1~R5（可多标，如 R2/R4）
  可挽回性仅三选一：可读回原文 / 已登记论据索引 / 要点已保留

用法：
  python redundancy_ledger.py --input 蒸馏稿.md
  python redundancy_ledger.py --render --input 蒸馏稿.md     # 输出标准台账
  python redundancy_ledger.py --self-test
"""

import argparse
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
try:
    import proposition_table as pt
    _REUSE = True
except Exception:
    pt = None
    _REUSE = False

VALID_TYPES = {"R1", "R2", "R3", "R4", "R5"}
TYPE_NAME = {"R1": "同义复述", "R2": "例证过剩", "R3": "修辞冗余",
             "R4": "背景冗余", "R5": "自我指涉"}
VALID_RECOVER = ["可读回原文", "已登记论据索引", "要点已保留"]
PLACEHOLDER = ["待填", "待判", "待补", "______", "（待）", "待核验", "TBD", "TODO"]


def validate(text):
    """返回 (rows, all_pass)。rows = [(编号, 问题, 判定)]"""
    rows = []
    all_pass = True
    led = pt.parse_ledger(text)
    if not led:
        return [("—", "未解析到剔除台账（请补「剔除台账」段，6 列表格）", "FAIL")], False

    seen = set()
    for r in led:
        probs = []
        if r["id"] in seen:
            probs.append("编号重复")
        seen.add(r["id"])
        for field, label in (("summary", "被删内容摘要"), ("reason", "删除理由"),
                             ("anchor", "原书锚点"), ("recoverable", "可挽回性")):
            v = (r[field] or "").strip()
            if not v:
                probs.append("%s为空" % label)
            elif any(p in v for p in PLACEHOLDER):
                probs.append("%s含占位符" % label)
        types = [t.strip().upper() for t in re.split(r"[/,、\s]+", r["types"]) if t.strip()]
        bad = [t for t in types if t not in VALID_TYPES]
        if not types:
            probs.append("冗余类型为空")
        if bad:
            probs.append("非法冗余类型 %s" % bad)
        if r["recoverable"] and r["recoverable"] not in VALID_RECOVER:
            probs.append("可挽回性取值非法（仅三选一）")
        ok = not probs
        all_pass = all_pass and ok
        rows.append((r["id"], "；".join(probs) if probs else "字段完备", "PASS" if ok else "FAIL"))
    return rows, all_pass


def render(text):
    """渲染标准台账（含类型中文名）。"""
    led = pt.parse_ledger(text)
    out = ["| 编号 | 被删内容摘要 | 冗余类型 | 删除理由 | 原书锚点 | 可挽回性 |",
           "|---|---|---|---|---|---|"]
    for r in led:
        types = "/".join(t.strip().upper() for t in re.split(r"[/,、\s]+", r["types"]) if t.strip())
        out.append("| %s | %s | %s | %s | %s | %s |"
                   % (r["id"], r["summary"], types, r["reason"], r["anchor"], r["recoverable"]))
    return "\n".join(out)


def stats(text):
    led = pt.parse_ledger(text)
    by_type = {k: 0 for k in sorted(VALID_TYPES)}
    for r in led:
        for t in re.split(r"[/,、\s]+", r["types"]):
            t = t.strip().upper()
            if t in by_type:
                by_type[t] += 1
    return len(led), by_type


# ---------------------------------------------------------------- self-test
GOOD = """# 《测试书》蒸馏稿

## 四、剔除台账

| 编号 | 被删内容摘要 | 冗余类型 | 删除理由 | 原书锚点 | 可挽回性 |
|---|---|---|---|---|---|
| X-001 | 第4章第三次论述 | R1 | 与 P001 同构 | 第4章·第1节 | 可读回原文 |
| X-002 | 存钱案例 | R2 | 与糖果实验同构 | 第3章·第2节 | 已登记论据索引 |
| X-003 | 知识像海洋比喻 | R3/R4 | 不承载新信息 | 导言·第3段 | 可读回原文 |
"""


def self_test():
    ok = total = 0

    def chk(desc, cond):
        nonlocal ok, total
        total += 1
        if cond:
            ok += 1
        print("  %s %s" % ("[PASS]" if cond else "[FAIL]", desc))

    chk("已复用下层模块", _REUSE is True)
    chk("合法类型集合 = R1~R5", VALID_TYPES == {"R1", "R2", "R3", "R4", "R5"})
    chk("可挽回性三选一", len(VALID_RECOVER) == 3)

    rows, allp = validate(GOOD)
    chk("正样本 3 条全过", allp is True and len(rows) == 3)

    n, bt = stats(GOOD)
    chk("统计条目数 = 3", n == 3)
    chk("统计 R1 = 1", bt["R1"] == 1)
    chk("统计 R3 = 1（多标拆分）", bt["R3"] == 1 and bt["R4"] == 1)

    # 反样本：空字段
    bad1 = GOOD.replace("| X-002 | 存钱案例 | R2 | 与糖果实验同构 | 第3章·第2节 | 已登记论据索引 |",
                        "| X-002 | 存钱案例 | R2 |  | 第3章·第2节 | 已登记论据索引 |")
    rows1, allp1 = validate(bad1)
    chk("空删除理由 → FAIL", allp1 is False)
    chk("空字段被定位到 X-002", any(r[0] == "X-002" and r[2] == "FAIL" for r in rows1))

    # 反样本：非法冗余类型
    bad2 = GOOD.replace("R2", "R9")
    rows2, allp2 = validate(bad2)
    chk("非法类型 R9 → FAIL", allp2 is False)

    # 反样本：可挽回性取值非法
    bad3 = GOOD.replace("可读回原文", "不知道")
    rows3, allp3 = validate(bad3)
    chk("非法可挽回性 → FAIL", allp3 is False)

    # 反样本：占位符残留
    bad4 = GOOD.replace("与 P001 同构", "待填")
    rows4, allp4 = validate(bad4)
    chk("占位符残留 → FAIL", allp4 is False)

    # 反样本：编号重复
    bad5 = GOOD.replace("| X-002 |", "| X-001 |")
    rows5, allp5 = validate(bad5)
    chk("编号重复 → FAIL", allp5 is False)

    # 反样本：无台账
    rows6, allp6 = validate("# 空稿\n\n无台账\n")
    chk("无台账 → FAIL", allp6 is False)

    # 渲染
    r = render(GOOD)
    chk("渲染含表头", "冗余类型" in r and "可挽回性" in r)
    chk("渲染行数正确", len(r.splitlines()) == 5)

    print("redundancy_ledger self-test：%d/%d 通过" % (ok, total))
    return 0 if ok == total else 1


def main():
    ap = argparse.ArgumentParser(description="剔除台账校验与渲染")
    ap.add_argument("--input", help="蒸馏稿 .md")
    ap.add_argument("--render", action="store_true", help="输出标准台账")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.input:
        ap.error("需要 --input 或 --self-test")
    if not os.path.isfile(a.input):
        print("[FAIL] 找不到文件 %s" % a.input)
        return 2
    text = open(a.input, encoding="utf-8").read()
    if a.render:
        print(render(text))
        return 0
    rows, allp = validate(text)
    n, bt = stats(text)
    print("剔除台账校验 · 共 %d 条" % n)
    print("-" * 72)
    for i, p, v in rows:
        print("  %-8s %-5s %s" % (i, v, p))
    print("-" * 72)
    print("  类型分布: %s" % "、".join("%s(%s) %d" % (k, TYPE_NAME[k], v) for k, v in bt.items()))
    n_bad = sum(1 for r in rows if r[2] == "FAIL")
    print("结论: %s" % ("准入交付" if allp else "%d 条不合格，补齐字段后重跑" % n_bad))
    return 0 if allp else 1


if __name__ == "__main__":
    sys.exit(main())
