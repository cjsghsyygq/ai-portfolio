#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""保真度门禁：DR / PC / AR / SF 四指标

阈值与 references/fidelity-gate.md **双向一致**，改任一处必须同步另一处。

四指标：
  DR 蒸馏比      = 蒸馏稿正文字数 ÷ 原书字数                → 落在档位区间
  PC 命题覆盖率  = 命中骨架命题数 ÷ 原书骨架命题总数        → ≥ 品类硬门
  AR 锚点率      = 带合法锚点的命题数 ÷ 命题总数            → ≥ 0.95
  SF 结构保真度  = 各章蒸馏权重分布与原书权重分布余弦相似度 → ≥ 0.85

用法：
  python fidelity_gate.py --input 蒸馏稿.md --book-chars 180000 --tier M --genre 商业管理
  python fidelity_gate.py --input 蒸馏稿.md --book-l1 42 --book-dist "38,25,22,15"
  python fidelity_gate.py --self-test
"""

import argparse
import math
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# 复用下层模块（禁止自行重写解析与计数逻辑）
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
try:
    import proposition_table as pt
    _REUSE = True
except Exception:
    pt = None
    _REUSE = False

# ---------------------------------------------------------------- 阈值（与 fidelity-gate.md 双向一致）
TIER_DR = {
    "S": (0.005, 0.015),
    "M": (0.015, 0.040),
    "L": (0.040, 0.080),
}
GENRE_PC = {
    "商业管理": 0.92, "心理自助": 0.90, "科普": 0.90, "历史纪实": 0.90,
    "工具方法": 0.95, "哲学思想": 0.92, "传记": 0.90, "教材": 0.92,
    "文学": 0.85,
}
GENRE_DEFAULT_PC = 0.90
PC_SECONDHAND = 0.75          # 仅二手资料时的下调门限
AR_HARD = 0.95
SF_HARD = 0.85

CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7,
          "八": 8, "九": 9, "十": 10, "零": 0}
CH_RE = re.compile(r"第\s*([0-9]+|[一二三四五六七八九十]+)\s*章")


def _cn2int(s):
    if s.isdigit():
        return int(s)
    if s == "十":
        return 10
    if "十" in s:
        a, _, b = s.partition("十")
        return (CN_NUM.get(a, 1) if a else 1) * 10 + (CN_NUM.get(b, 0) if b else 0)
    return CN_NUM.get(s, 0)


def chapter_of(anchor):
    m = CH_RE.search(anchor or "")
    return _cn2int(m.group(1)) if m else 0


def cos_sim(a, b):
    if not a or not b or len(a) != len(b):
        return None
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return None
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def evaluate(text, book_chars=0, tier="M", genre="", book_l1=0,
             book_dist=None, secondhand=False):
    """返回 (rows, all_pass, summary)。

    rows = [(指标, 值字符串, 判定, 说明)]
    """
    if pt is None:
        raise RuntimeError("未复用下层模块 proposition_table")
    props = pt.parse_propositions(text)
    body = pt.body_chars(text)
    rows = []
    all_pass = True

    # 兜底：命题表缺失时，从正文中的命题行粗解析
    if not props:
        rows.append(("解析", "0 条命题", "FAIL", "未解析到命题表，无法计算门禁（请补「命题表」段）"))
        return rows, False, {"props": 0}

    # ---- DR
    if book_chars > 0:
        dr = body / float(book_chars)
        lo, hi = TIER_DR.get(tier, TIER_DR["M"])
        ok = lo <= dr <= hi
        all_pass &= ok
        rows.append(("DR 蒸馏比", "%.3f%%" % (dr * 100), "PASS" if ok else "FAIL",
                     "档位 %s 区间 %.1f%%~%.1f%%" % (tier, lo * 100, hi * 100)))
    else:
        rows.append(("DR 蒸馏比", "未提供原书字数", "SKIP", "需 --book-chars N"))

    # ---- PC
    l1 = [p for p in props if p["layer"] == "L1"]
    if book_l1 > 0:
        pc = min(1.0, len(l1) / float(book_l1))
        hard = GENRE_PC.get(genre, GENRE_DEFAULT_PC)
        if secondhand:
            hard = PC_SECONDHAND
        ok = pc >= hard
        all_pass &= ok
        rows.append(("PC 命题覆盖率", "%.2f" % pc, "PASS" if ok else "FAIL",
                     "L1 %d / 原书 %d · 硬门 %.2f%s"
                     % (len(l1), book_l1, hard, "（仅二手资料）" if secondhand else "")))
    else:
        rows.append(("PC 命题覆盖率", "未提供原书 L1 数", "SKIP", "需 --book-l1 N"))

    # ---- AR
    good = 0
    med = 0
    bad = []
    for p in props:
        ok, level = pt.anchor_valid(p["anchor"])
        if ok and level == "fine":
            good += 1
        elif ok and level == "medium":
            good += 1
            med += 1
        else:
            bad.append(p["id"])
    ar = good / float(len(props))
    ok = ar >= AR_HARD
    all_pass &= ok
    rows.append(("AR 锚点率", "%.2f" % ar, "PASS" if ok else "FAIL",
                 "合法 %d / %d（其中粗粒度 %d）· 硬门 %.2f" % (good, len(props), med, AR_HARD)))
    if bad:
        rows.append(("  无效锚点", "%d 条" % len(bad), "WARN", "、".join(bad[:8])))

    # ---- SF
    if book_dist:
        if isinstance(book_dist, str):
            book_dist = [x for x in book_dist.split(",") if x.strip()]
        book_vec = [float(x) for x in book_dist if str(x).strip() != ""]
        dist_map = {}
        for p in props:
            c = chapter_of(p["anchor"])
            if c > 0:
                dist_map[c] = dist_map.get(c, 0.0) + float(p["weight"] or 0)
        dist_vec = [dist_map.get(i + 1, 0.0) for i in range(len(book_vec))]
        sf = cos_sim(dist_vec, book_vec)
        if sf is None:
            rows.append(("SF 结构保真度", "无法计算", "SKIP", "分布向量全零或长度不匹配"))
        else:
            ok = sf >= SF_HARD
            all_pass &= ok
            rows.append(("SF 结构保真度", "%.2f" % sf, "PASS" if ok else "FAIL",
                         "硬门 %.2f（原书分布 %d 段）" % (SF_HARD, len(book_vec))))
    else:
        rows.append(("SF 结构保真度", "未提供原书分布", "SKIP", "需 --book-dist \"38,25,22,15\""))

    summary = {"props": len(props), "l1": len(l1), "body_chars": body,
               "ar": ar, "bad_anchor": bad}
    return rows, all_pass, summary


def _mk_doc(n_l1=4, n_l2=3, bad_anchor=False, body_repeat=30):
    body = "核心主张在于刺激与回应之间存在选择空间。" * body_repeat
    rows = []
    for i in range(n_l1):
        a = "第%d章·第2节·第3段" % (i + 1)
        if bad_anchor and i == 0:
            a = "原书"
        rows.append("| P%03d | 骨架命题 %d | L1 | 1.0 | %s | 原书 |" % (i + 1, i + 1, a))
    for i in range(n_l2):
        rows.append("| P%03d | 论证链 %d | L2 | 0.7 | 第%d章·第3节 | 原书 |" % (n_l1 + i + 1, i + 1, (i % n_l1) + 1))
    return """# 《测试书》蒸馏稿 · D1精华 · M

## 二、正文主体

%s

## 命题表

| 编号 | 命题内容 | 层级 | 权重 | 锚点 | 来源 |
|---|---|---|---|---|---|
%s
""" % (body, "\n".join(rows))


def self_test():
    ok = total = 0

    def chk(desc, cond):
        nonlocal ok, total
        total += 1
        if cond:
            ok += 1
        print("  %s %s" % ("[PASS]" if cond else "[FAIL]", desc))

    chk("已复用下层模块", _REUSE is True)
    chk("阈值表 S 档 = 0.5%%~1.5%%", TIER_DR["S"] == (0.005, 0.015))
    chk("阈值表 工具方法 PC = 0.95", GENRE_PC["工具方法"] == 0.95)
    chk("阈值表 文学 PC = 0.85", GENRE_PC["文学"] == 0.85)
    chk("AR 硬门 = 0.95", AR_HARD == 0.95)
    chk("SF 硬门 = 0.85", SF_HARD == 0.85)
    chk("中文数字转整数", _cn2int("十二") == 12)
    chk("章号提取", chapter_of("第3章·第2节") == 3)
    chk("章号缺失返回 0", chapter_of("导言") == 0)
    chk("余弦相似度 同向 = 1", abs(cos_sim([1, 2], [2, 4]) - 1.0) < 1e-9)

    # 正样本：四指标应全过
    doc = _mk_doc()
    body_len = pt.body_chars(doc)
    # 构造使其 DR 落在 M 档：原书字数 = 正文 / 0.03
    book_chars = int(body_len / 0.03)
    dist = "40,30,20,10"
    rows, allp, summ = evaluate(doc, book_chars=book_chars, tier="M",
                                genre="商业管理", book_l1=4, book_dist=dist)
    status = dict((r[0], r[2]) for r in rows)
    chk("正样本 DR 通过", status.get("DR 蒸馏比") == "PASS")
    chk("正样本 PC 通过", status.get("PC 命题覆盖率") == "PASS")
    chk("正样本 AR 通过", status.get("AR 锚点率") == "PASS")
    chk("正样本 SF 通过", status.get("SF 结构保真度") == "PASS")
    chk("正样本总体通过", allp is True)

    # 反样本 1：非法锚点 → AR 应 FAIL
    doc_bad = _mk_doc(bad_anchor=True)
    rows, allp, _ = evaluate(doc_bad, book_chars=int(pt.body_chars(doc_bad) / 0.03),
                             tier="M", genre="商业管理", book_l1=4, book_dist=dist)
    status = dict((r[0], r[2]) for r in rows)
    chk("非法锚点 → AR FAIL", status.get("AR 锚点率") == "FAIL")
    chk("非法锚点 → 总体 FAIL", allp is False)

    # 反样本 2：DR 超出上限 → FAIL
    rows, allp, _ = evaluate(doc, book_chars=int(body_len * 5), tier="M",
                             genre="商业管理", book_l1=4, book_dist=dist)
    status = dict((r[0], r[2]) for r in rows)
    chk("DR 低于下限 → FAIL", status.get("DR 蒸馏比") == "FAIL")

    # 反样本 3：PC 不足 → FAIL
    rows, allp, _ = evaluate(doc, book_chars=book_chars, tier="M",
                             genre="商业管理", book_l1=40, book_dist=dist)
    status = dict((r[0], r[2]) for r in rows)
    chk("PC 不足 → FAIL", status.get("PC 命题覆盖率") == "FAIL")

    # 反样本 4：无命题表 → FAIL
    rows, allp, _ = evaluate("# 空稿\n\n没内容\n", book_chars=1000)
    chk("无命题表 → 拦截", allp is False)

    # 未提供参数时明确 SKIP（不静默）
    rows, allp, _ = evaluate(doc, book_chars=0, tier="M", genre="商业管理")
    status = dict((r[0], r[2]) for r in rows)
    chk("缺 book-chars → DR 显式 SKIP", status.get("DR 蒸馏比") == "SKIP")

    print("fidelity_gate self-test：%d/%d 通过" % (ok, total))
    return 0 if ok == total else 1


def main():
    ap = argparse.ArgumentParser(description="四指标保真度门禁")
    ap.add_argument("--input", help="蒸馏稿 .md")
    ap.add_argument("--book-chars", type=int, default=0, help="原书中文字数")
    ap.add_argument("--tier", default="M", choices=["S", "M", "L"], help="深度档位")
    ap.add_argument("--genre", default="", help="品类（见 genre-playbooks.md）")
    ap.add_argument("--book-l1", type=int, default=0, help="原书 L1 骨架命题总数")
    ap.add_argument("--book-dist", default="", help="原书各部分权重占比，逗号分隔，如 38,25,22,15")
    ap.add_argument("--secondhand", action="store_true", help="仅二手资料（PC 门限下调）")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()

    if a.self_test:
        return self_test()
    if not a.input:
        ap.error("需要 --input 或 --self-test")
    if not os.path.isfile(a.input):
        print("[FAIL] 找不到文件 %s" % a.input)
        return 2
    if not _REUSE:
        print("[WARN] 降级：未复用下层模块 proposition_table（请检查同目录文件完整性）")

    text = open(a.input, encoding="utf-8").read()
    dist = [x for x in (a.book_dist or "").split(",") if x.strip()]
    rows, allp, summ = evaluate(text, book_chars=a.book_chars, tier=a.tier,
                                genre=a.genre, book_l1=a.book_l1,
                                book_dist=dist, secondhand=a.secondhand)
    print("保真度门禁 · 档位 %s · 品类 %s" % (a.tier, a.genre or "未指定"))
    print("-" * 72)
    for name, val, verdict, note in rows:
        print("  %-16s %-14s %-5s %s" % (name, val, verdict, note))
    print("-" * 72)
    n_pass = sum(1 for r in rows if r[2] == "PASS")
    n_fail = sum(1 for r in rows if r[2] == "FAIL")
    n_skip = sum(1 for r in rows if r[2] == "SKIP")
    print("结论: %d PASS / %d FAIL / %d SKIP — %s"
          % (n_pass, n_fail, n_skip, "准入交付" if allp and n_skip == 0 else
             ("不达标，按不通过项回落对应阶段" if n_fail else "指标不全，请补齐参数后重跑")))
    return 0 if (allp and n_skip == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
