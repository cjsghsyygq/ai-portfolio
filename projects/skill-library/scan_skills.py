#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scan_skills.py — 技能库结构体检器
==================================
用途：对一个技能目录做结构化体检，输出"这个库到底有多少可执行能力"的客观报告。

为什么要有这个：
  "我有一堆技能文件"不是能力陈述。能力陈述是：
  ① 这些技能能不能被机器调度（有没有结构化入口）
  ② 有没有可执行的实现（scripts/），而不只是说明文档
  ③ 边界写清楚了没有（明确声明不做什么，避免被误用）
  ④ 描述能不能被正确检索（frontmatter 的 name/description 完整性）

本工具检查的维度（全部基于 SKILL.md frontmatter 与目录结构）：
  S1  frontmatter 完整性   —— 有 name / description / 可选 version
  S2  可执行实现           —— 是否有 scripts/ 且含可执行代码
  S3  参考资料             —— 是否有 references/ 支撑深度
  S4  边界声明             —— 是否声明了"不做什么"
  S5  触发条件             —— 是否写明何时该用（When to Use）
  S6  描述检索质量         —— description 是否足够具体（长度与关键词）

运行：
  python scan_skills.py <技能目录>            # 扫描并输出报告
  python scan_skills.py <技能目录> --json     # 输出机器可读结果
  python scan_skills.py <技能目录> --top 15   # 展示前 N 个
"""

import argparse
import json
import os
import re
import sys

FM_RE = re.compile(r'^---\s*\n(.*?)\n---\s*\n', re.S)


def parse_frontmatter(text):
    """解析 SKILL.md frontmatter，返回 (dict, body)"""
    m = FM_RE.match(text)
    if not m:
        return {}, text
    raw, body = m.group(1), text[m.end():]
    meta, in_list = {}, False
    for line in raw.split('\n'):
        if re.match(r'^\s*-\s+', line):
            if in_list:
                key = list(meta.keys())[-1] if meta else None
                if key and isinstance(meta.get(key), list):
                    meta[key].append(line.strip().lstrip('- ').strip('"\''))
            continue
        if re.match(r'^\w[\w-]*\s*:', line):
            in_list = False
            k, _, v = line.partition(':')
            k = k.strip()
            v = v.strip()
            if v in ('', '>-', '|', '>- ', '| '):
                meta[k] = []
                in_list = True
            elif v.startswith('[') and v.endswith(']'):
                meta[k] = [x.strip().strip('"\'') for x in v[1:-1].split(',') if x.strip()]
            else:
                meta[k] = v.strip('"\'')
    return meta, body


def scan_one(skill_dir):
    """扫描单个技能目录"""
    skill_md = os.path.join(skill_dir, 'SKILL.md')
    name = os.path.basename(skill_dir)
    res = {'name': name, 'has_skill_md': False, 'issues': [], 'scores': {}}

    if not os.path.isfile(skill_md):
        res['issues'].append('缺少 SKILL.md')
        return res

    res['has_skill_md'] = True
    text = open(skill_md, encoding='utf-8', errors='replace').read()
    meta, body = parse_frontmatter(text)
    res['meta'] = {k: (v if not isinstance(v, list) else v[:5]) for k, v in meta.items()}

    # S1 frontmatter 完整性
    s1 = 0
    if meta.get('name'):
        s1 += 1
    else:
        res['issues'].append('frontmatter 缺 name')
    if meta.get('description'):
        s1 += 1
    else:
        res['issues'].append('frontmatter 缺 description')
    if meta.get('version'):
        s1 += 1
    res['scores']['S1_frontmatter'] = s1

    # S2 可执行实现
    scripts_dir = os.path.join(skill_dir, 'scripts')
    py_files = []
    if os.path.isdir(scripts_dir):
        for root, _, files in os.walk(scripts_dir):
            for f in files:
                if f.endswith(('.py', '.sh', '.js', '.ts', '.ps1')):
                    py_files.append(os.path.join(root, f))
    res['scripts_count'] = len(py_files)
    res['scores']['S2_executable'] = 1 if py_files else 0
    if not py_files:
        res['issues'].append('无 scripts/ 可执行实现')

    # S3 参考资料
    ref_dir = os.path.join(skill_dir, 'references')
    n_ref = 0
    if os.path.isdir(ref_dir):
        n_ref = sum(1 for r, _, fs in os.walk(ref_dir) for f in fs if f.endswith('.md'))
    res['refs_count'] = n_ref
    res['scores']['S3_references'] = 1 if n_ref else 0

    # S4 边界声明
    neg_markers = ('不做', '不输出', '不提供', '不替代', '边界', '不适用', '不预测',
                   '不自动', '不是', '排除', '不构成', '❌', '排除项')
    s4 = 1 if any(m in body for m in neg_markers) else 0
    res['scores']['S4_boundary'] = s4
    if not s4:
        res['issues'].append('未声明能力边界')

    # S5 触发条件
    trig = ('When to Use', '何时使用', '触发', '使用场景', '适用', 'Workflow', '使用方法')
    s5 = 1 if any(t in body for t in trig) else 0
    res['scores']['S5_trigger'] = s5
    if not s5:
        res['issues'].append('未写明触发条件/工作流')

    # S6 描述检索质量
    desc = meta.get('description', '')
    if isinstance(desc, list):
        desc = ' '.join(desc)
    dlen = len(desc)
    s6 = 0
    if dlen >= 40:
        s6 += 1
    if any(k in desc for k in ('当', '用于', '需要', '时', '适用', '触发')):
        s6 += 1
    if dlen >= 80:
        s6 += 1
    res['scores']['S6_description'] = s6
    res['desc_len'] = dlen
    if dlen < 40:
        res['issues'].append('description 过短，检索质量差')

    res['total'] = sum(res['scores'].values())
    res['max'] = 10
    return res


def main():
    ap = argparse.ArgumentParser(description='技能库结构体检器')
    ap.add_argument('root', help='技能目录（含多个技能子目录的父目录）')
    ap.add_argument('--json', action='store_true', help='输出 JSON')
    ap.add_argument('--top', type=int, default=0, help='展示前 N 个技能明细')
    ap.add_argument('--exclude-links', action='store_true',
                    help='排除符号链接目录（第三方包安装的技能）')
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(f'目录不存在：{root}', file=sys.stderr)
        return 1

    skill_dirs = []
    linked = 0
    for entry in sorted(os.listdir(root)):
        d = os.path.join(root, entry)
        if not os.path.isdir(d):
            continue
        # 识别第三方包安装的技能（符号链接 / 重解析点 / 真实路径指向目录外）。
        # Windows 上 os.path.islink 对 Git Bash 风格的符号链接常返回 False，
        # 因此同时用 realpath 是否落在 root 之外来判定。
        is_external = False
        if os.path.islink(d):
            is_external = True
        else:
            try:
                rp = os.path.realpath(d)
                if not os.path.abspath(rp).startswith(os.path.abspath(root) + os.sep):
                    is_external = True
            except OSError:
                pass
        if is_external:
            linked += 1
            if args.exclude_links:
                continue
        if os.path.isfile(os.path.join(d, 'SKILL.md')):
            skill_dirs.append(d)

    if not skill_dirs:
        print(f'{root} 下未找到任何含 SKILL.md 的技能目录', file=sys.stderr)
        return 1

    results = [scan_one(d) for d in skill_dirs]

    total = len(results)
    with_scripts = sum(1 for r in results if r.get('scripts_count', 0) > 0)
    with_refs = sum(1 for r in results if r.get('refs_count', 0) > 0)
    script_files = sum(r.get('scripts_count', 0) for r in results)
    ref_files = sum(r.get('refs_count', 0) for r in results)
    full_score = sum(1 for r in results if r['total'] == r['max'])
    avg = sum(r['total'] for r in results) / total

    if args.json:
        print(json.dumps({
            'root': root, 'total': total, 'with_scripts': with_scripts,
            'with_refs': with_refs, 'script_files': script_files,
            'ref_files': ref_files, 'full_score': full_score,
            'avg_score': round(avg, 2), 'results': results
        }, ensure_ascii=False, indent=2))
        return 0

    print('=' * 74)
    print('技能库结构体检报告')
    print('=' * 74)
    print(f'扫描目录：{root}')
    if linked:
        print(f'已排除符号链接目录：{linked} 个（第三方包安装的技能，不计入自建数）')
    print()
    print(f'技能总数        : {total}')
    print(f'含可执行实现    : {with_scripts}  （合计 {script_files} 个脚本文件）')
    print(f'含参考资料      : {with_refs}  （合计 {ref_files} 个参考文档）')
    print(f'六维全通过      : {full_score}')
    print(f'平均得分        : {avg:.2f} / 10')
    print()

    print('-' * 74)
    print('六维定义')
    print('-' * 74)
    print('  S1 frontmatter 完整性   name / description / version 各 1 分')
    print('  S2 可执行实现           有 scripts/ 且含可执行代码')
    print('  S3 参考资料             有 references/ 支撑深度')
    print('  S4 边界声明             明确写出"不做什么"')
    print('  S5 触发条件             写明何时该用 / 工作流')
    print('  S6 描述检索质量         description 长度与触发词')
    print()

    # 维度统计
    dims = ['S1_frontmatter', 'S2_executable', 'S3_references',
            'S4_boundary', 'S5_trigger', 'S6_description']
    dim_names = {
        'S1_frontmatter': 'frontmatter 完整',
        'S2_executable': '有可执行实现',
        'S3_references': '有参考资料',
        'S4_boundary': '声明了边界',
        'S5_trigger': '写了触发条件',
        'S6_description': '描述可检索',
    }
    print('-' * 74)
    print('维度通过率')
    print('-' * 74)
    for dim in dims:
        n = sum(1 for r in results if r['scores'].get(dim, 0) > 0)
        bar_len = int(n / total * 40)
        print(f'  {dim_names[dim]:<14} {n:>4}/{total}  '
              f'{"█" * bar_len}{"·" * (40 - bar_len)} {n / total:>6.1%}')
    print()

    # 问题聚类
    issue_count = {}
    for r in results:
        for i in r['issues']:
            issue_count[i] = issue_count.get(i, 0) + 1
    if issue_count:
        print('-' * 74)
        print('待改进项聚类')
        print('-' * 74)
        for issue, n in sorted(issue_count.items(), key=lambda x: -x[1]):
            print(f'  {n:>4} 个技能 · {issue}')
        print()

    if args.top:
        print('-' * 74)
        print(f'技能明细（按得分排序，前 {args.top}）')
        print('-' * 74)
        ranked = sorted(results, key=lambda r: -r['total'])
        for i, r in enumerate(ranked[:args.top], 1):
            desc = r.get('meta', {}).get('description', '')
            if isinstance(desc, list):
                desc = ' '.join(desc)
            print(f'  {i:>3}. [{r["total"]}/{r["max"]}] {r["name"]}')
            print(f'       scripts={r.get("scripts_count",0)} refs={r.get("refs_count",0)} '
                  f'desc={r.get("desc_len",0)}字')
            if desc:
                print(f'       {desc[:88]}')
            if r['issues']:
                print(f'       ⚠ {", ".join(r["issues"])}')
        print()

    print('=' * 74)
    print('说明：S1 计 3 分（name/description/version），S6 计 3 分（长度与触发词），')
    print('      S2~S5 各计 1 分，满分 10 分。')
    print('      体检只检查结构与可调度性，不评判内容质量。')
    print('=' * 74)
    return 0


if __name__ == '__main__':
    sys.exit(main())
