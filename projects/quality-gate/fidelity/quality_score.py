#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""质量门禁：100 分制评分

六维权重与 references/quality-gate.md **双向一致**：
  Q1 信息完整 25 / Q2 结构保真 20 / Q3 可复用性 20
  Q4 锚点可溯 15 / Q5 表达密度 10 / Q6 交付规范 10

一票否决五项（命中即判 ≤90 并回炉）：
  1. 出现连续原书原文 >100 字
  2. 无锚点断言进入正文骨架
  3. 声称还原作者原意
  4. 缺失 AI 生成属性标注
  5. 引用总量超过蒸馏稿 5%

用法：
  python quality_score.py --input 蒸馏稿.md --genre 商业管理
  python quality_score.py --self-test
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

# ---- 权重（与 quality-gate.md 双向一致）
W = {"Q1": 25, "Q2": 20, "Q3": 20, "Q4": 15, "Q5": 10, "Q6": 10}
PASS_SCORE = 95
MARGIN_SCORE = 90

# ---- 品类 PC 硬门（与 fidelity_gate.py / genre-playbooks.md 一致）
GENRE_PC = {
    "商业管理": 0.92, "心理自助": 0.90, "科普": 0.90, "历史纪实": 0.90,
    "工具方法": 0.95, "哲学思想": 0.92, "传记": 0.90, "教材": 0.92, "文学": 0.85,
}
GENRE_PC_DEFAULT = 0.90

# ---- 注水句词表（Q5，只收多字词，避免误报）
WATER_WORDS = [
    "值得注意的是", "不难看出", "众所周知", "毋庸置疑", "总而言之",
    "换句话说", "需要指出的是", "可以说", "从某种意义上说", "不言而喻",
]
# ---- 冗余前缀（Q5.2）
REDUNDANT_PREFIX = ["作者认为", "作者指出", "作者强调", "作者提出", "书中提到", "书中指出"]
# ---- 一票否决：意图断言（Q 二审，仅文学类严格）
INTENT_WORDS = ["作者想要表达", "作者的意图是", "作者的本意是", "作者意在"]
# ---- 六段结构（Q6.1）
REQUIRED_SECTIONS = ["属性声明", "契约卡", "还原索引", "剔除台账", "复核清单"]
# ---- 三项标注（Q6.3）
MUST_LABEL = [("AI 生成属性", ["AI 辅助生成", "AI 生成", "人工智能生成"]),
              ("知识截止", ["知识截止"]),
              ("版权提示", ["版权", "知识产权", "著作权", "非原书替代品"])]

CITATION_MAX_TOTAL = 0.05       # 引用总量上限
CITATION_MAX_SINGLE = 100       # 单条引用上限（字）


def _sec(text, key):
    """取含 key 的标题块：优先任意层级块（sub_block），退回 H2 段（split_sections）。"""
    b = pt.sub_block(text, key)
    if b.strip():
        return b
    secs = pt.split_sections(text)
    for k, v in secs.items():
        if key in k:
            return v
    return ""


def check_veto(text, genre=""):
    """返回 (hit_list, details)。hit_list 非空即一票否决。"""
    hits = []
    details = []

    # 1. 连续原文 >100 字：以 > 引用块为对象（去 markdown 标记后计中文字数）
    for i, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if s.startswith(">") and "蒸馏者按语" not in s:
            body = re.sub(r"^>+\s*", "", s)
            if pt.count_chinese(body) > CITATION_MAX_SINGLE:
                hits.append("连续原文 >%d 字" % CITATION_MAX_SINGLE)
                details.append("第 %d 行引用块 %d 字" % (i, pt.count_chinese(body)))

    # 2. 无锚点断言进入正文骨架：命题表中 AR 为 100% 之外，另查骨架节点是否带锚点
    skel = _sec(text, "骨架")
    if skel:
        lines = pt.bullet_lines(skel)
        no_anchor = [l for l in lines if ("章" not in l and "节" not in l and "p." not in l.lower())]
        # 仅当骨架行数 >=3 且全部无锚点时才判否决（避免误报）
        if len(lines) >= 3 and len(no_anchor) == len(lines):
            hits.append("无锚点断言进入正文骨架")
            details.append("骨架段 %d 行无一带锚点" % len(lines))

    # 3. 声称还原作者原意
    for w in INTENT_WORDS:
        if w in text:
            hits.append("声称还原作者原意")
            details.append("命中「%s」" % w)
            break

    # 4. 缺 AI 生成属性标注
    if not any(x in text for x in MUST_LABEL[0][1]):
        hits.append("缺失 AI 生成属性标注")
        details.append("未找到「AI 辅助生成 / AI 生成 / 人工智能生成」")

    # 5. 引用总量 > 5%
    body_total = pt.body_chars(text) or 1
    cite_total = 0
    for line in text.splitlines():
        s = line.strip()
        if s.startswith(">") and "蒸馏者按语" not in s:
            cite_total += pt.count_chinese(re.sub(r"^>+\s*", "", s))
    if cite_total / float(body_total) > CITATION_MAX_TOTAL:
        hits.append("引用总量超 5%%")
        details.append("引用 %d / 正文 %d = %.1f%%" % (cite_total, body_total,
                                                      cite_total / float(body_total) * 100))
    return hits, details


def score(text, genre="", book_l1=0, sf=None, pc=None):
    """返回 (总分, 明细行列表, 否决命中列表)。"""
    rows = []
    veto, vdetail = check_veto(text, genre)
    props = pt.parse_propositions(text)
    body = pt.body_chars(text)

    # ---------- Q1 信息完整 25
    q1 = 0.0
    hard = GENRE_PC.get(genre, GENRE_PC_DEFAULT)
    l1 = [p for p in props if p["layer"] == "L1"]
    if book_l1 > 0:
        pc_val = min(1.0, len(l1) / float(book_l1))
        q1_1 = 10.0 if pc_val >= hard else max(0.0, 10.0 * (pc_val / hard))
        rows.append(("Q1.1 命题覆盖率", "%.2f / 硬门 %.2f" % (pc_val, hard), "%.2f/10" % q1_1))
    else:
        q1_1 = 7.0
        rows.append(("Q1.1 命题覆盖率", "未提供原书 L1 数，按默认给分", "%.2f/10" % q1_1))
    l2 = [p for p in props if p["layer"] == "L2"]
    q1_2 = 7.0 if l2 else 0.0
    rows.append(("Q1.2 论证链完整", "L2 命题 %d 条" % len(l2),
                 "%.2f/7" % q1_2 + ("" if l2 else "（无 L2，疑为结论堆砌）")))
    # 限定词：查正文是否保留「通常/往往/在…条件下/不适用」
    qual = sum(1 for w in ["通常", "往往", "在", "条件下", "不适用", "失效", "仅适用"] if w in text)
    q1_3 = min(5.0, 1.0 * qual)
    rows.append(("Q1.3 限定词保留", "命中 %d 类限定表述" % qual, "%.2f/5" % q1_3))
    led = pt.parse_ledger(text)
    empty = [r["id"] for r in led
             if not r["summary"] or not r["types"] or not r["reason"]
             or not r["anchor"] or not r["recoverable"]]
    q1_4 = 3.0 if (led and not empty) else (1.5 if led else 0.0)
    rows.append(("Q1.4 剔除台账完整", "%d 条 / 空字段 %d" % (len(led), len(empty)), "%.2f/3" % q1_4))
    q1 = q1_1 + q1_2 + q1_3 + q1_4

    # ---------- Q2 结构保真 20
    q2 = 0.0
    skel = _sec(text, "骨架")
    q2_1 = 8.0 if ("骨架类型" in skel or "骨架类型" in text) else 0.0
    rows.append(("Q2.1 骨架类型判定", "已判定" if q2_1 else "未找到骨架类型判定", "%.2f/8" % q2_1))
    if sf is None:
        q2_2 = 5.0
        rows.append(("Q2.2 SF 结构保真", "未提供，按默认给分", "%.2f/7" % q2_2))
    else:
        ok = sf >= 0.85
        q2_2 = 7.0 if ok else max(0.0, 7.0 * sf / 0.85)
        rows.append(("Q2.2 SF 结构保真", "%.2f / 硬门 0.85" % sf, "%.2f/7" % q2_2))
    # 骨架节点为命题名（非章节标题）：章节标题常以「第X章」「第一部分」开头
    nodes = [re.sub(r"^\s*(?:[-+*]|\d+[.)])\s+", "", n).strip() for n in pt.bullet_lines(skel)]
    chap_like = [n for n in nodes if re.match(r"^(第\s*[0-9一二三四五六七八九十]+\s*[章部分节]|Chapter)", n)]
    q2_3 = 5.0 if (nodes and len(chap_like) <= len(nodes) * 0.3) else (2.5 if nodes else 0.0)
    rows.append(("Q2.3 骨架节点为命题名", "节点 %d / 章节式 %d" % (len(nodes), len(chap_like)),
                 "%.2f/5" % q2_3))
    q2 = q2_1 + q2_2 + q2_3

    # ---------- Q3 可复用性 20
    q3 = 0.0
    # Q3.1 去原书后仍成立：出现「本书第 N 章」「如前文所述」式指代即扣
    refs = len(re.findall(r"本书第\s*[0-9一二三四五六七八九十]+\s*章", text))
    q3_1 = 8.0 if refs == 0 else max(0.0, 8.0 - refs * 1.5)
    rows.append(("Q3.1 脱离原书仍成立", "自指代 %d 处" % refs, "%.2f/8" % q3_1))
    # Q3.2 含可执行产物
    exec_signals = ["触发", "验收", "时长", "Mermaid", "frontmatter", "复现", "SOP"]
    n_exec = sum(1 for s in exec_signals if s in text)
    q3_2 = min(7.0, 1.4 * n_exec)
    rows.append(("Q3.2 可执行产物", "信号 %d 项" % n_exec, "%.2f/7" % q3_2))
    q3_3 = 5.0 if ("应用示例" in text or "应用" in text) else 2.0
    rows.append(("Q3.3 跨场景成立", "含应用字段" if q3_3 == 5.0 else "未找到应用字段", "%.2f/5" % q3_3))
    q3 = q3_1 + q3_2 + q3_3

    # ---------- Q4 锚点可溯 15
    q4 = 0.0
    if props:
        good = med = 0
        for p in props:
            ok, lv = pt.anchor_valid(p["anchor"])
            if ok:
                good += 1
                if lv == "medium":
                    med += 1
        ar = good / float(len(props))
        q4_1 = 7.0 if ar >= 0.95 else max(0.0, 7.0 * ar / 0.95)
        rows.append(("Q4.1 锚点率", "%.2f / 硬门 0.95" % ar, "%.2f/7" % q4_1))
        q4_2 = 5.0 if good and med <= good * 0.2 else max(0.0, 5.0 - med * 0.5)
        rows.append(("Q4.2 锚点颗粒度", "粗粒度 %d / %d" % (med, good), "%.2f/5" % q4_2))
    else:
        q4_1 = q4_2 = 0.0
        rows.append(("Q4.1 锚点率", "无命题表", "0/7"))
        rows.append(("Q4.2 锚点颗粒度", "无命题表", "0/5"))
    idx = pt.parse_index(text)
    q4_3 = 3.0 if idx else 0.0
    rows.append(("Q4.3 还原索引可操作", "%d 条" % len(idx), "%.2f/3" % q4_3))
    q4 = q4_1 + q4_2 + q4_3

    # ---------- Q5 表达密度 10
    q5 = 0.0
    water = sum(text.count(w) for w in WATER_WORDS)
    q5_1 = 4.0 if water == 0 else max(0.0, 4.0 - water * 0.8)
    rows.append(("Q5.1 无注水句", "%d 处" % water, "%.2f/4" % q5_1))
    pref = sum(text.count(w) for w in REDUNDANT_PREFIX)
    q5_2 = 3.0 if pref <= 2 else max(0.0, 3.0 - (pref - 2) * 0.4)
    rows.append(("Q5.2 无冗余前缀", "%d 处" % pref, "%.2f/3" % q5_2))
    n_tables = len(re.findall(r"^\s*\|.*\|\s*$", text, re.M))
    q5_3 = 3.0 if n_tables >= 12 else (1.5 if n_tables >= 4 else 0.0)
    rows.append(("Q5.3 表格优先", "表格行 %d" % n_tables, "%.2f/3" % q5_3))
    q5 = q5_1 + q5_2 + q5_3

    # ---------- Q6 交付规范 10
    q6 = 0.0
    miss = [s for s in REQUIRED_SECTIONS if s not in text]
    q6_1 = 4.0 if not miss else max(0.0, 4.0 - len(miss) * 1.0)
    rows.append(("Q6.1 六段结构齐全", "缺 %s" % (miss or "无"), "%.2f/4" % q6_1))
    fn = os.path.basename(getattr(score, "_path", "") or "")
    q6_2 = 3.0 if re.search(r"《.+》_.+_[SML]_v\d+\.\d+\.\d+\.md", fn) else 1.5
    rows.append(("Q6.2 文件名规范", fn or "未提供", "%.2f/3" % q6_2))
    label_ok = 0
    for name, keys in MUST_LABEL:
        if any(k in text for k in keys):
            label_ok += 1
    q6_3 = round(3.0 * label_ok / 3.0, 2)
    rows.append(("Q6.3 三项标注齐全", "%d/3" % label_ok, "%.2f/3" % q6_3))
    q6 = q6_1 + q6_2 + q6_3

    total = round(q1 + q2 + q3 + q4 + q5 + q6, 2)
    if veto:
        total = min(total, 90.0)
    return total, rows, veto, vdetail


# ---------------------------------------------------------------- self-test
def _good_doc():
    return """# 《测试书》蒸馏稿 · D1精华 · M

## 〇、内容属性声明

- 本蒸馏稿由 AI 辅助生成，是原书的知识加工成果，非原书替代品。
- 知识截止：2026-09。版权说明：本稿不含原书连续正文。

## 一、蒸馏契约卡

| 字段 | 取值 |
|---|---|
| 蒸馏形态 | D1 精华 |
| 深度档位 | M |

## 二、正文主体

### 全书骨架

**骨架类型**：论证型
**判定依据**：每章独立论证一个分论点

- 刺激与回应之间存在选择空间（第1章·第2节）
- 先定义终点再选路径，可避免路径漂移（第2章·第1节）
- 要事优先于一时的紧急（第3章·第2节）

### 分层摘要

一句话：本书主张选择自由，靠自我意识实现，适用于知识工作者。
一页纸正文……该结论通常在知识型工作中成立，在流水线作业条件下不适用。
本模型的失效条件当外部约束完全刚性时出现。
行动卡：触发为每次感到被冒犯时，动作为默数三秒，时长 3 分钟，验收为当次未在 3 秒内回话。

| 字段 | 内容 |
|---|---|
| 触发 | 每次感到被冒犯时 |
| 动作 | 默数 3 秒 |
| 时长 | 3 分钟 |
| 验收 | 当次未在 3 秒内回话 |

| 字段 | 内容 |
|---|---|
| 触发 | 每天 08:30 |
| 动作 | 列出今日要事 |
| 时长 | 5 分钟 |
| 验收 | 日历中存在该条目 |

**应用示例**：把该模型用于会议中的冲突处理。

## 三、还原索引

| 命题编号 | 命题摘要 | 原书锚点 |
|---|---|---|
| P001 | 选择空间 | 第1章·第2节·第3段 |

## 四、剔除台账

| 编号 | 被删内容摘要 | 冗余类型 | 删除理由 | 原书锚点 | 可挽回性 |
|---|---|---|---|---|---|
| X-001 | 重复论述 | R1 | 与 P001 同构 | 第4章·第1节 | 可读回原文 |

## 五、复核清单

1. 骨架命题是否覆盖全部章？
"""


def _props_block(n_l1=4, n_l2=3, anchors=None):
    rows = []
    for i in range(n_l1):
        a = (anchors or {}).get("L1_%d" % i, "第%d章·第2节·第3段" % (i + 1))
        rows.append("| P%03d | 骨架命题 %d | L1 | 1.0 | %s | 原书 |" % (i + 1, i + 1, a))
    for i in range(n_l2):
        rows.append("| P%03d | 论证链 %d | L2 | 0.7 | 第%d章·第3节 | 原书 |" % (n_l1 + i + 1, i + 1, (i % n_l1) + 1))
    return "\n".join(rows)


def self_test():
    ok = total = 0

    def chk(desc, cond):
        nonlocal ok, total
        total += 1
        if cond:
            ok += 1
        print("  %s %s" % ("[PASS]" if cond else "[FAIL]", desc))

    chk("已复用下层模块", _REUSE is True)
    chk("六维权重合计 = 100", sum(W.values()) == 100)
    chk("合格线 = 95", PASS_SCORE == 95)

    doc = _good_doc() + "\n## 命题表\n\n| 编号 | 命题内容 | 层级 | 权重 | 锚点 | 来源 |\n|---|---|---|---|---|---|\n" + _props_block() + "\n"
    s, rows, veto, vd = score(doc, genre="商业管理", book_l1=4, sf=0.90)
    chk("正样本无一票否决", veto == [])
    chk("正样本得分 >= 95", s >= 95)

    # 反样本：注水句
    bad1 = doc.replace("### 全书骨架", "### 全书骨架\n\n值得注意的是，不难看出，众所周知，总而言之。")
    s1, rows1, veto1, _ = score(bad1, genre="商业管理", book_l1=4, sf=0.90)
    chk("注水句拉低得分", s1 < s)

    # 反样本：缺 AI 属性标注 → 一票否决
    bad2 = doc.replace("本蒸馏稿由 AI 辅助生成", "本蒸馏稿是加工成果")
    s2, rows2, veto2, _ = score(bad2, genre="商业管理", book_l1=4, sf=0.90)
    chk("缺 AI 标注被否决", any("AI 生成属性" in v for v in veto2))
    chk("否决后总分 <= 90", s2 <= 90.0)

    # 反样本：声称还原作者原意
    bad3 = doc.replace("### 全书骨架", "### 全书骨架\n\n作者想要表达的是选择自由。")
    s3, rows3, veto3, _ = score(bad3, genre="文学", book_l1=4, sf=0.90)
    chk("意图断言被否决", any("作者原意" in v for v in veto3))

    # 反样本：超长引用 → 一票否决
    bad4 = doc + "\n> " + "这是一段被直接抄录的原书正文内容。" * 12 + "\n"
    s4, rows4, veto4, _ = score(bad4, genre="商业管理", book_l1=4, sf=0.90)
    chk("超长引用被否决", any("连续原文" in v for v in veto4))

    # 反样本：无锚点断言骨架
    bad5 = doc.replace("- 刺激与回应之间存在选择空间（第1章·第2节）", "- 刺激与回应之间存在选择空间")
    bad5 = bad5.replace("- 先定义终点再选路径，可避免路径漂移（第2章·第1节）", "- 先定义终点再选路径，可避免路径漂移")
    bad5 = bad5.replace("- 要事优先于一时的紧急（第3章·第2节）", "- 要事优先于一时的紧急")
    s5, rows5, veto5, _ = score(bad5, genre="商业管理", book_l1=4, sf=0.90)
    chk("无锚点骨架被否决", any("无锚点断言" in v for v in veto5))

    # 反样本：非法锚点 → Q4 掉分
    doc_bad = _good_doc() + "\n## 命题表\n\n| 编号 | 命题内容 | 层级 | 权重 | 锚点 | 来源 |\n|---|---|---|---|---|---|\n" + \
        _props_block(anchors={"L1_0": "原书", "L1_1": "原书", "L1_2": "原书", "L1_3": "原书"}) + "\n"
    s6, rows6, veto6, _ = score(doc_bad, genre="商业管理", book_l1=4, sf=0.90)
    chk("非法锚点拉低得分", s6 < s)

    print("quality_score self-test：%d/%d 通过" % (ok, total))
    return 0 if ok == total else 1


def main():
    ap = argparse.ArgumentParser(description="100 分制质量评分")
    ap.add_argument("--input", help="蒸馏稿 .md")
    ap.add_argument("--genre", default="", help="品类")
    ap.add_argument("--book-l1", type=int, default=0, help="原书 L1 骨架命题总数")
    ap.add_argument("--sf", type=float, default=None, help="结构保真度（由 fidelity_gate 得出）")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.input:
        ap.error("需要 --input 或 --self-test")
    if not os.path.isfile(a.input):
        print("[FAIL] 找不到文件 %s" % a.input)
        return 2
    score._path = a.input
    text = open(a.input, encoding="utf-8").read()
    s, rows, veto, vdetail = score(text, genre=a.genre, book_l1=a.book_l1, sf=a.sf)
    print("质量评分 · 品类 %s" % (a.genre or "未指定"))
    print("-" * 72)
    for name, val, got in rows:
        print("  %-22s %-34s %s" % (name, val, got))
    print("-" * 72)
    if veto:
        print("  [一票否决] %s" % "；".join(veto))
        for d in vdetail:
            print("             %s" % d)
    print("总分: %.2f / 100" % s)
    if s >= PASS_SCORE and not veto:
        print("结论: 合格 — 准入交付")
    elif s >= MARGIN_SCORE and not veto:
        print("结论: 边际 — 列扣分项，定向迭代一次后重审")
    else:
        print("结论: 不合格 — 回炉，按最低分维度回对应阶段")
    return 0 if (s >= PASS_SCORE and not veto) else 1


if __name__ == "__main__":
    sys.exit(main())
