# -*- coding: utf-8 -*-
"""
verify_facts.py v2 — 文档数字对账（必要不充分关卡 / 回源提醒器）
================================================================
诚实定位（2026-11-05 定性修正）：
  ✅ 拦得住：**无出处数字**（编造/记错，源文件里根本没有）；**错引节号**（数字存在但不在所引节内）。
  ❌ 拦不住：**语义错位**（数字在源里、也引对了节，但标签口径错——毛/费用后、34 vs 54 归属、窗口过时）。
     那类错靠"文档写作四关"的人工表头核对。**禁止拿"过了本关卡"代替人工语义核对。**
用法:
  python3 verify_facts.py <文档> <源1> [源2 ...]
  文档中的数字若带节号标注(如 123,877（§40）或 -0.38%【§40】)，将额外校验该数字是否出现在源文件的 §40 节内。
输出:
  ✅ 存在且节内对上 / ⚠存在但节内找不到(错引嫌疑) / ❌不存在(编造嫌疑) / ℹ无节号标注(仅过存在性)
匹配规则(v2): 按**数值相等+词边界**匹配(修 v1 子串误放行: 0.4 不再匹配 10.40; %/元/逗号归一)。
"""
import re, sys, os

TOKEN = re.compile(r'[-+]?\d[\d,]*(?:\.\d+)?%?')
CITE = re.compile(r'[（(\[【]§\s*([0-9一二三四五六七八九十]+)[^）)\]】]*[）)\]】]')

def parse_num(t):
    s = t.replace(',', '').rstrip('%').rstrip('元')
    try: return float(s)
    except ValueError: return None

def src_numbers(text):
    out = set()
    for m in TOKEN.finditer(text):
        v = parse_num(m.group(0))
        if v is not None: out.add(round(v, 6))
    return out

def section_range(text, sec):
    pats = [rf'##\s*{re.escape(sec)}[\s\.、．]', rf'§\s*{re.escape(sec)}\b']
    starts = []
    for p in pats:
        for m in re.finditer(p, text):
            starts.append(m.start())
    if not starts: return None
    s0 = min(starts)
    nxt = re.search(r'\n## ', text[s0+3:])
    e0 = s0 + 3 + nxt.start() if nxt else len(text)
    return (s0, e0)

def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    doc_path, src_paths = sys.argv[1], sys.argv[2:]
    text = open(doc_path, encoding='utf-8-sig').read()
    srcs = [(p, open(p, encoding='utf-8-sig', errors='replace').read()) for p in src_paths]
    all_vals = set()
    for _, t in srcs: all_vals |= src_numbers(t)

    ok, wrong_sec, missing, untagged = [], [], [], []
    for line in text.splitlines():
        cites = CITE.findall(line)
        for m in TOKEN.finditer(line):
            t = m.group(0)
            v = parse_num(t)
            if v is None: continue
            if re.fullmatch(r'\d{4}', t): continue
            if re.fullmatch(r'\d{1,2}', t) and not cites: continue
            if round(v, 6) in all_vals:
                if cites:
                    hit = False
                    for sec in cites:
                        for p, st in srcs:
                            rng = section_range(st, sec)
                            if rng and round(v, 6) in src_numbers(st[rng[0]:rng[1]]):
                                hit = True
                    (ok if hit else wrong_sec).append((t, cites, line.strip()[:70]))
                else:
                    untagged.append((t, line.strip()[:70]))
            else:
                missing.append((t, line.strip()[:70]))

    print(f"文档: {doc_path}")
    print(f"源:   {', '.join(os.path.basename(p) for p in src_paths)}")
    print(f"✅ 存在且节内对上 {len(ok)} 处")
    print(f"⚠ 存在但节内找不到(错引嫌疑) {len(wrong_sec)} 处:")
    for t, c, ctx in wrong_sec: print(f"   {t:>12} 引§{','.join(c)}  ← {ctx}")
    print(f"❌ 源中不存在(编造嫌疑) {len(missing)} 处:")
    for t, ctx in missing: print(f"   {t:>12}  ← {ctx}")
    print(f"ℹ 无节号标注(仅过存在性) {len(untagged)} 处" + (f"，示例: {untagged[0][0]}" if untagged else ""))
    sys.exit(1 if (missing or wrong_sec) else 0)

if __name__ == '__main__':
    main()
