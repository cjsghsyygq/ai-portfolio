#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命题表解析与权重汇总（下层复用件）

本模块是 book-distillation 全部门禁脚本的公共下层：
  · 中文计数口径
  · 命题表解析（命题表 / 还原索引 / 剔除台账）
  · 锚点合法性分级
  · 四层权重汇总

铁律：**上层脚本必须 import 本模块，不得自行重写解析或计数逻辑**，
否则「同一段文字两个结论」必然发生。import 失败时上层须保留降级分支，
并在报告中显式标注「降级：未复用下层模块」。

用法：
  python proposition_table.py --input 蒸馏稿.md
  python proposition_table.py --self-test
"""

import argparse
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# ---------------------------------------------------------------- 常量口径
# 四层权重（与 references/information-weighting.md 双向一致）
LAYER_WEIGHT = {"L1": 1.0, "L2": 0.7, "L3": 0.3, "L4": 0.1, "—": 0.0}
VALID_LAYERS = set(LAYER_WEIGHT.keys())

# 锚点有效性
ANCHOR_INVALID = ("", "-", "—", "无", "无锚点", "原书", "待补", "待核验")
ANCHOR_COARSE_RE = re.compile(r"^第\s*[0-9一二三四五六七八九十百零]+\s*章$")

# 章节标题识别
SEC_RE = re.compile(r"^#{1,4}\s*(.+?)\s*$")
# 表格行
ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
# 列表项：标记后**必须**跟空白。若写成「以 - 或 * 开头」，
# 加粗行 `**判定依据**：…` 会被误判为列表项（2026-09-17 实录缺陷）。
BULLET_RE = re.compile(r"^\s*(?:[-+*]|\d+[.)])\s+\S")


def count_chinese(text):
    """中文字数口径：汉字 1 字计 1，中文标点计 1，连续拉丁/数字串计 1。

    与 references/layered-summary.md 第 2 节口径一致。
    """
    if not text:
        return 0
    # 先摘掉 markdown 标记
    t = re.sub(r"```.*?```", "", text, flags=re.S)
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    cjk = re.findall(r"[\u4e00-\u9fff]", t)
    punct = re.findall(r"[，。；：！？、“”‘’（）《》【】〈〉—…·]", t)
    latin = re.findall(r"[A-Za-z0-9]+", t)
    return len(cjk) + len(punct) + len(latin)


def split_sections(text):
    """按二级标题切段，返回 {标题: 正文}。"""
    parts = {}
    cur = "_head"
    buf = []
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            parts[cur] = "\n".join(buf)
            cur = m.group(1).strip()
            buf = []
        else:
            buf.append(line)
    parts[cur] = "\n".join(buf)
    return parts


def sub_block(text, key):
    """提取**任意层级**标题中含 key 的那个标题块（直到同级或更高级标题为止）。

    与 split_sections 的区别：split_sections 只认 H2；本函数认 H1~H6，
    用于定位「### 全书骨架」这类三级标题块。
    命中多个时返回最长的那块。
    """
    lines = text.splitlines()
    heads = []
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2).strip()))
    best = ""
    for idx, (start, lvl, title) in enumerate(heads):
        if key not in title:
            continue
        end = len(lines)
        for j in range(idx + 1, len(heads)):
            if heads[j][1] <= lvl:
                end = heads[j][0]
                break
        block = "\n".join(lines[start + 1:end])
        if len(block) > len(best):
            best = block
    return best


def body_chars(text):
    """蒸馏稿正文字数：剔除属性声明 / 还原索引 / 剔除台账 / 复核清单等元信息段。"""
    exclude_keys = ("属性声明", "契约卡", "还原索引", "剔除台账", "复核清单")
    secs = split_sections(text)
    total = 0
    for k, v in secs.items():
        if any(e in k for e in exclude_keys):
            continue
        total += count_chinese(v)
    return total


def parse_table_rows(section_text):
    """把 markdown 表格解析成行列表（跳过表头与分隔行）。

    表头判定：该行含至少 2 个非空单元格，且下一行是分隔行。
    """
    lines = [l for l in section_text.splitlines() if ROW_RE.match(l)]
    rows = []
    i = 0
    while i < len(lines):
        cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
        is_sep = all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells) and cells
        if is_sep:
            i += 1
            continue
        # 表头：下一行是分隔行
        if i + 1 < len(lines):
            nxt = [c.strip() for c in lines[i + 1].strip().strip("|").split("|")]
            if nxt and all(re.fullmatch(r":?-{2,}:?", c or "-") for c in nxt):
                i += 2
                continue
        rows.append(cells)
        i += 1
    return rows


def parse_propositions(text):
    """解析命题表，返回 [{'id','content','layer','weight','anchor','source'}]。

    契约（references/information-weighting.md 第 4 节）：
      列序 = 编号 | 命题内容 | 层级 | 权重 | 锚点 | 来源
    仅接受编号形如 P001 的行。
    """
    props = []
    secs = split_sections(text)
    target = None
    for k in secs:
        if "命题表" in k:
            target = secs[k]
            break
    if target is None:
        target = text
    for cells in parse_table_rows(target):
        if len(cells) < 5:
            continue
        pid = cells[0].strip().strip("`*")
        if not re.fullmatch(r"P\d{3,}", pid):
            continue
        layer = cells[2].strip().strip("`*").upper()
        w_raw = cells[3].strip().strip("`*")
        try:
            weight = float(w_raw)
        except ValueError:
            weight = LAYER_WEIGHT.get(layer, 0.0)
        props.append({
            "id": pid,
            "content": cells[1].strip(),
            "layer": layer,
            "weight": weight,
            "anchor": cells[4].strip(),
            "source": cells[5].strip() if len(cells) > 5 else "",
        })
    return props


def parse_ledger(text):
    """解析剔除台账，返回 [{'id','summary','types','reason','anchor','recoverable'}]。"""
    rows_out = []
    secs = split_sections(text)
    target = None
    for k in secs:
        if "剔除台账" in k or "冗余台账" in k:
            target = secs[k]
            break
    if target is None:
        return rows_out
    for cells in parse_table_rows(target):
        if len(cells) < 6:
            continue
        if not re.fullmatch(r"X-?\d{3,}", cells[0].strip().strip("`*")):
            continue
        rows_out.append({
            "id": cells[0].strip(),
            "summary": cells[1].strip(),
            "types": cells[2].strip(),
            "reason": cells[3].strip(),
            "anchor": cells[4].strip(),
            "recoverable": cells[5].strip(),
        })
    return rows_out


def parse_index(text):
    """解析还原索引，返回 [(命题编号, 锚点)]。"""
    out = []
    secs = split_sections(text)
    target = None
    for k in secs:
        if "还原索引" in k:
            target = secs[k]
            break
    if target is None:
        return out
    for cells in parse_table_rows(target):
        if len(cells) < 3:
            continue
        pid = cells[0].strip().strip("`*")
        if re.fullmatch(r"P\d{3,}", pid):
            out.append((pid, cells[2].strip()))
    return out


def anchor_valid(anchor):
    """锚点合法性分级。

    返回 (ok, level)：
      ok=True / level='fine'   合法且颗粒度达标
      ok=True / level='medium' 合法但颗粒度偏粗（可接受，扣分项）
      ok=False                 无效锚点
    """
    a = (anchor or "").strip()
    if a in ANCHOR_INVALID:
        return False, "invalid"
    if "待核验" in a or "待补" in a:
        return False, "invalid"
    # 整合/归纳型锚点先判：章节号只是取材范围，颗粒度天然偏粗
    if "整合" in a or "归纳" in a:
        return True, "medium"
    if ANCHOR_COARSE_RE.match(a):
        return True, "medium"
    if "章" in a or "节" in a or "p." in a.lower() or "页" in a:
        return True, "fine"
    return True, "medium"


def bullet_lines(block):
    """提取真正的列表项（排除加粗行 `**…**`）。

    判定用 BULLET_RE：列表标记后必须跟空白。
    """
    out = []
    for line in (block or "").splitlines():
        if BULLET_RE.match(line) and not line.strip().startswith("**"):
            out.append(line.strip())
    return out


def weighted_total(props):
    """命题集合的加权信息总量。"""
    return sum(float(p.get("weight") or 0.0) for p in props)


def layer_counts(props):
    counts = {k: 0 for k in VALID_LAYERS}
    for p in props:
        counts[p["layer"]] = counts.get(p["layer"], 0) + 1
    return counts


# ---------------------------------------------------------------- self-test
def _mk_props():
    return [
        {"id": "P001", "content": "a", "layer": "L1", "weight": 1.0,
         "anchor": "第1章·第2节·第3段", "source": "原书"},
        {"id": "P002", "content": "b", "layer": "L2", "weight": 0.7,
         "anchor": "第1章·第2节", "source": "原书"},
        {"id": "P003", "content": "c", "layer": "L3", "weight": 0.3,
         "anchor": "第2章·案例", "source": "原书"},
        {"id": "P004", "content": "d", "layer": "L4", "weight": 0.1,
         "anchor": "导言", "source": "原书"},
    ]


def self_test():
    ok = total = 0

    def chk(desc, cond):
        nonlocal ok, total
        total += 1
        if cond:
            ok += 1
        print("  %s %s" % ("[PASS]" if cond else "[FAIL]", desc))

    # 1) 中文计数口径
    chk("中文计数: 纯汉字", count_chinese("书籍蒸馏") == 4)
    chk("中文计数: 含标点", count_chinese("书籍蒸馏。") == 5)
    chk("中文计数: 拉丁串计 1", count_chinese("Attention") == 1)
    chk("中文计数: 混合", count_chinese("AI 帮助。") == 4)  # AI(1) + 帮 + 助 + 。
    chk("中文计数: 空串", count_chinese("") == 0)

    # 2) 权重
    chk("权重表 L1=1.0", LAYER_WEIGHT["L1"] == 1.0)
    chk("权重表 按语=0.0", LAYER_WEIGHT["—"] == 0.0)
    p = _mk_props()
    chk("加权总量 = 2.1", abs(weighted_total(p) - 2.1) < 1e-9)
    lc = layer_counts(p)
    chk("层计数 L1..L4 各 1", lc["L1"] == 1 and lc["L4"] == 1)

    # 3) 锚点分级
    chk("锚点: 细粒度合法", anchor_valid("第1章·第2节·第3段") == (True, "fine"))
    chk("锚点: 仅章级为 medium", anchor_valid("第1章") == (True, "medium"))
    chk("锚点: 空为非法", anchor_valid("")[0] is False)
    chk("锚点: '原书' 为非法", anchor_valid("原书")[0] is False)
    chk("锚点: 待核验为非法", anchor_valid("待核验")[0] is False)
    chk("锚点: 页码合法", anchor_valid("p.87")[0] is True)
    chk("锚点: 跨章整合为 medium", anchor_valid("第3、5章整合") == (True, "medium"))

    # 4) 命题表解析（真实句式）
    md = """# t

## 命题表

| 编号 | 命题内容 | 层级 | 权重 | 锚点 | 来源 |
|---|---|---|---|---|---|
| P001 | 刺激与回应之间存在选择空间 | L1 | 1.0 | 第1章·第2节·第3段 | 原书 |
| P002 | 选择空间取决于自我意识 | L2 | 0.7 | 第1章·第2节 | 原书 |
| P003 | 蒸馏者按语：与成长型思维互补 | — | 0.0 | 外部 | 按语 |

## 剔除台账

| 编号 | 被删内容摘要 | 冗余类型 | 删除理由 | 原书锚点 | 可挽回性 |
|---|---|---|---|---|---|
| X-001 | 第4章第三次论述 | R1 | 与 P001 同构 | 第4章·第1节 | 可读回原文 |
| X-002 | 存钱案例 | R2 | 与糖果实验同构 | 第3章·第2节 | 已登记论据索引 |
"""
    props = parse_propositions(md)
    chk("命题解析: 命中 3 条", len(props) == 3)
    chk("命题解析: L1 权重 1.0", props[0]["weight"] == 1.0)
    chk("命题解析: 按语层为 —", props[2]["layer"] == "—")
    chk("命题解析: 锚点正确", props[0]["anchor"] == "第1章·第2节·第3段")
    led = parse_ledger(md)
    chk("台账解析: 命中 2 条", len(led) == 2)
    chk("台账解析: 类型正确", led[0]["types"] == "R1")
    chk("台账解析: 可挽回性正确", led[1]["recoverable"] == "已登记论据索引")

    # 5) 正文字数剔除元信息
    doc = """## 一、蒸馏契约卡

这是契约卡内容不应计入正文。

## 二、正文主体

核心主张在此。全书有七个习惯。

## 三、还原索引

| 命题编号 | 命题摘要 | 原书锚点 |
|---|---|---|
| P001 | x | 第1章 |

## 四、剔除台账

| 编号 | 被删内容摘要 | 冗余类型 | 删除理由 | 原书锚点 | 可挽回性 |
|---|---|---|---|---|---|
| X-001 | y | R1 | z | 第1章 | 可读回原文 |
"""
    bc = body_chars(doc)
    chk("正文字数: 剔除元信息段", 10 <= bc <= 30)

    # 6) 表头状态机：数据行含关键字不被误判为表头
    md2 = """## 剔除台账

| 编号 | 被删内容摘要 | 冗余类型 | 删除理由 | 原书锚点 | 可挽回性 |
|---|---|---|---|---|---|
| X-001 | 含「缺口」字样的数据行 | R1 | 同构 | 第1章 | 可读回原文 |
| X-002 | 普通行 | R2 | 同构 | 第2章 | 可读回原文 |
"""
    chk("表头状态机: 数据行不被误判", len(parse_ledger(md2)) == 2)

    # 7) sub_block 认任意层级标题（H3 块也能取到）
    md3 = """## 二、正文主体

### 全书骨架

- 节点一（第1章）

### 分层摘要

一句话摘要。
"""
    blk = sub_block(md3, "骨架")
    chk("sub_block: 取到 H3 块", "节点一" in blk and "分层摘要" not in blk)
    chk("sub_block: 未命中返回空", sub_block(md3, "不存在") == "")

    # 8) 列表项识别：加粗行不得被误判为列表项（真实缺陷回归）
    md4 = "**判定依据**：每章独立论证\n- 真列表项（第1章）\n* 另一项\n1. 有序项\n"
    bl = bullet_lines(md4)
    chk("列表识别: 加粗行被排除", len(bl) == 3)
    chk("列表识别: 保留真列表项", any("真列表项" in x for x in bl))
    chk("列表识别: 保留有序项", any("有序项" in x for x in bl))

    print("proposition_table self-test：%d/%d 通过" % (ok, total))
    return 0 if ok == total else 1


def main():
    ap = argparse.ArgumentParser(description="命题表解析与权重汇总（下层复用件）")
    ap.add_argument("--input", help="蒸馏稿 .md")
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
    props = parse_propositions(text)
    led = parse_ledger(text)
    idx = parse_index(text)
    print("[命题表] %d 条 · 加权总量 %.2f" % (len(props), weighted_total(props)))
    print("[层分布] %s" % layer_counts(props))
    bad = [p["id"] for p in props if not anchor_valid(p["anchor"])[0]]
    print("[锚点] 非法 %d 条 %s" % (len(bad), bad[:5]))
    print("[剔除台账] %d 条" % len(led))
    print("[还原索引] %d 条" % len(idx))
    print("[正文字数] %d" % body_chars(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
