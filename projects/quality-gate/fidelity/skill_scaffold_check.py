#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D4 技能编译骨架验收

验收清单与 references/skill-compilation.md 第 5 节**双向一致**（10 项）：
  1 目录名 == frontmatter name
  2 七件套字段齐全且非空
  3 三个描述字段长度均 ≤1000
  4 无「半角冒号 + 空格」、无尖括号
  5 根下一级目录 ⊆ {references, scripts, templates, assets}
  6 SKILL.md 存在且以 --- 开头
  7 正文含祈使句步骤序列（至少 3 步）
  8 至少 1 个 .py，且带 --self-test 入口
  9 至少 1 个 references 文件被 SKILL.md 以 @references/ 引用且路径可解析
 10 不存在空壳目录

用法：
  python skill_scaffold_check.py --dir /path/to/derived-skill
  python skill_scaffold_check.py --self-test
"""

import argparse
import os
import re
import shutil
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

REQUIRED_FM = ["description", "description_zh", "description_en",
               "display_name", "display_name_en", "agent_created", "version"]
DESC_LIMIT = 1000
ALLOWED_TOP = {"references", "scripts", "templates", "assets"}
STEP_RE = re.compile(r"^\s*(?:\d+[.)]|[-*+])\s*\S")
IMPERATIVE_HINT = ["Read", "Write", "Extract", "Apply", "Run", "Check", "Output",
                   "读取", "输出", "执行", "校验", "生成", "提取", "落盘", "运行"]


def read_fm(skill_md):
    text = open(skill_md, encoding="utf-8").read()
    if not text.startswith("---"):
        return {}, text, "SKILL.md 未以 --- 开头"
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text, "frontmatter 未闭合"
    fm = {}
    for line in text[3:end].splitlines():
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)$", line)
        if m:
            v = m.group(2).strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            fm[m.group(1)] = v
    return fm, text, ""


def check_dir(src):
    rows = []

    def add(name, detail, ok, hard=True):
        rows.append((name, detail, "PASS" if ok else ("FAIL" if hard else "WARN")))

    src = os.path.abspath(src)
    name = os.path.basename(src)
    skill_md = os.path.join(src, "SKILL.md")

    # 6) SKILL.md 存在且以 --- 开头
    if not os.path.isfile(skill_md):
        add("6 SKILL.md 存在且含 frontmatter", "未找到 SKILL.md", False)
        return rows, False
    fm, text, err = read_fm(skill_md)
    add("6 SKILL.md 存在且含 frontmatter", err or "以 --- 开头且闭合", not err)

    # 2) 七件套
    missing = [k for k in REQUIRED_FM if not fm.get(k)]
    add("2 frontmatter 七件套齐全", "缺 %s" % (missing or "无"), not missing)

    # 1) 目录名 == name
    nm = fm.get("name", "")
    add("1 目录名 == name", "目录 %s / name %s" % (name, nm or "(未声明)"),
        (not nm) or nm == name, hard=bool(nm))

    # 3) 描述长度
    over = [(k, len(fm.get(k, ""))) for k in ("description", "description_zh", "description_en")
            if len(fm.get(k, "")) > DESC_LIMIT]
    add("3 描述三字段 ≤%d" % DESC_LIMIT,
        "超限 %s" % (over or "无"), not over)

    # 4) 冒号+空格 / 尖括号
    bad = [k for k, v in fm.items() if re.search(r":\s", v) or "<" in v or ">" in v]
    add("4 值内无「半角冒号+空格」/尖括号", "命中 %s" % (bad or "无"), not bad)

    # 5) 根下一级目录合法
    tops = set()
    for d in sorted(os.listdir(src)):
        fp = os.path.join(src, d)
        if os.path.isdir(fp) and d not in ("__pycache__", ".git"):
            tops.add(d)
    illegal = tops - ALLOWED_TOP
    add("5 根下一级目录合法", "、".join(sorted(tops)) or "(无)", not illegal)

    # 7) 祈使句步骤序列 ≥3
    steps = [l for l in text.splitlines() if STEP_RE.match(l)]
    imp = [l for l in steps if any(h in l for h in IMPERATIVE_HINT)]
    add("7 含祈使句步骤序列 ≥3", "步骤 %d / 祈使 %d" % (len(steps), len(imp)),
        len(imp) >= 3)

    # 8) 至少 1 个 .py 且带 --self-test
    scripts = []
    sdir = os.path.join(src, "scripts")
    if os.path.isdir(sdir):
        scripts = [f for f in sorted(os.listdir(sdir)) if f.endswith(".py")]
    has_st = False
    for f in scripts:
        try:
            if "--self-test" in open(os.path.join(sdir, f), encoding="utf-8",
                                     errors="ignore").read():
                has_st = True
                break
        except OSError:
            pass
    add("8 含脚本且带 --self-test", "脚本 %d 个 / 含自检 %s" % (len(scripts), has_st),
        bool(scripts) and has_st)

    # 9) references 被 @ 引用且路径可解析
    refs = sorted(set(re.findall(r"@references/([A-Za-z0-9_\-\.]+)", text)))
    rdir = os.path.join(src, "references")
    existing = set(os.listdir(rdir)) if os.path.isdir(rdir) else set()
    broken = [r for r in refs if r not in existing]
    add("9 @references 引用可解析", "引用 %d / 断链 %s" % (len(refs), broken or "无"),
        bool(refs) and not broken)

    # 10) 无空壳目录
    empty = []
    for d in sorted(tops):
        dp = os.path.join(src, d)
        if not any(os.scandir(dp)):
            empty.append(d)
    add("10 无空壳目录", "空目录 %s" % (empty or "无"), not empty)

    all_pass = all(r[2] == "PASS" for r in rows)
    return rows, all_pass


# ---------------------------------------------------------------- self-test
def _mk_good(root):
    d = os.path.join(root, "demo-derived")
    os.makedirs(os.path.join(d, "references"))
    os.makedirs(os.path.join(d, "scripts"))
    open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8", newline="\n").write(
        "---\n"
        "name: demo-derived\n"
        "description: \"从书蒸馏出的能力\"\n"
        "description_zh: \"中文描述\"\n"
        "description_en: \"English description\"\n"
        "display_name: \"演示技能\"\n"
        "display_name_en: \"Demo Skill\"\n"
        "agent_created: true\n"
        "version: 1.0.0\n"
        "---\n\n"
        "# 演示\n\n"
        "当用户需要 X 时：\n"
        "1. Read 输入文件\n"
        "2. Extract 关键字段\n"
        "3. Apply 判定规则\n"
        "4. Write 输出文件\n\n"
        "详见 @references/method-core.md。\n")
    open(os.path.join(d, "references", "method-core.md"), "w",
         encoding="utf-8", newline="\n").write("# 方法论\n")
    open(os.path.join(d, "scripts", "gate.py"), "w", encoding="utf-8", newline="\n").write(
        "import argparse\nap = argparse.ArgumentParser()\n"
        "ap.add_argument('--self-test', action='store_true')\n"
        "a = ap.parse_args()\nprint('ok' if a.self_test else 'run')\n")
    return d


def self_test():
    ok = total = 0

    def chk(desc, cond):
        nonlocal ok, total
        total += 1
        if cond:
            ok += 1
        print("  %s %s" % ("[PASS]" if cond else "[FAIL]", desc))

    chk("七件套常量 7 项", len(REQUIRED_FM) == 7)
    chk("描述上限 1000", DESC_LIMIT == 1000)
    chk("允许目录 4 个", ALLOWED_TOP == {"references", "scripts", "templates", "assets"})

    tmp = tempfile.mkdtemp(prefix="scaffold_")
    try:
        good = _mk_good(tmp)
        rows, allp = check_dir(good)
        chk("正样本 10 项全过", allp is True and len(rows) == 10)

        # 反样本：缺 agent_created
        t = open(os.path.join(good, "SKILL.md"), encoding="utf-8").read()
        open(os.path.join(good, "SKILL.md"), "w", encoding="utf-8", newline="\n").write(
            t.replace("agent_created: true\n", ""))
        rows1, allp1 = check_dir(good)
        chk("缺 agent_created → FAIL", allp1 is False)

        # 反样本：描述超限
        open(os.path.join(good, "SKILL.md"), "w", encoding="utf-8", newline="\n").write(
            t.replace('description_en: "English description"',
                      'description_en: "' + "A" * 1001 + '"'))
        rows2, allp2 = check_dir(good)
        chk("描述_en 超限 → FAIL", allp2 is False)

        # 反样本：@references 断链
        t3 = t.replace("method-core.md", "not-exist.md")
        open(os.path.join(good, "SKILL.md"), "w", encoding="utf-8", newline="\n").write(t3)
        rows3, allp3 = check_dir(good)
        chk("引用断链 → FAIL", allp3 is False)

        # 反样本：非法根下一级目录
        open(os.path.join(good, "SKILL.md"), "w", encoding="utf-8", newline="\n").write(t)
        os.makedirs(os.path.join(good, "data-library"), exist_ok=True)
        open(os.path.join(good, "data-library", "x.md"), "w", encoding="utf-8").write("x")
        rows4, allp4 = check_dir(good)
        chk("非法目录 → FAIL", allp4 is False)

        # 反样本：无脚本自检入口
        open(os.path.join(good, "scripts", "gate.py"), "w", encoding="utf-8").write("print(1)\n")
        rows5, allp5 = check_dir(good)
        chk("脚本缺 --self-test → FAIL", allp5 is False)

        # 反样本：空壳目录
        open(os.path.join(good, "scripts", "gate.py"), "w", encoding="utf-8").write(
            "import argparse\nap=argparse.ArgumentParser()\n"
            "ap.add_argument('--self-test',action='store_true')\nap.parse_args()\n")
        os.makedirs(os.path.join(good, "templates"), exist_ok=True)
        rows6, allp6 = check_dir(good)
        chk("空壳目录 → FAIL", allp6 is False)

        # 反样本：步骤不足
        open(os.path.join(good, "SKILL.md"), "w", encoding="utf-8", newline="\n").write(
            "---\nname: demo-derived\ndescription: \"x\"\ndescription_zh: \"y\"\n"
            "description_en: \"z\"\ndisplay_name: \"a\"\ndisplay_name_en: \"b\"\n"
            "agent_created: true\nversion: 1.0.0\n---\n\n# t\n\n无步骤。\n")
        rows7, allp7 = check_dir(good)
        chk("步骤不足 → FAIL", allp7 is False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("skill_scaffold_check self-test：%d/%d 通过" % (ok, total))
    return 0 if ok == total else 1


def main():
    ap = argparse.ArgumentParser(description="D4 技能编译骨架验收（10 项）")
    ap.add_argument("--dir", help="编译产物目录")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.dir:
        ap.error("需要 --dir 或 --self-test")
    if not os.path.isdir(a.dir):
        print("[FAIL] 目录不存在 %s" % a.dir)
        return 2
    rows, allp = check_dir(a.dir)
    print("技能编译骨架验收 · %s" % os.path.basename(os.path.abspath(a.dir)))
    print("-" * 72)
    for name, detail, verdict in rows:
        print("  %-6s %-30s %s" % (verdict, name, detail))
    print("-" * 72)
    n_fail = sum(1 for r in rows if r[2] == "FAIL")
    print("结论: %s" % ("10/10 通过 — 准入交付" if allp else "%d 项不通过" % n_fail))
    return 0 if allp else 1


if __name__ == "__main__":
    sys.exit(main())
