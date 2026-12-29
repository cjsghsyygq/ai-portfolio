#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
高频数据量化因子研究 — 本地履约入口（鉴权型 Pay Skill）

用法：
    # 能力一：从分钟行情构造高频因子
    python3 run_local.py construct --minute minute.csv [--premkt premkt.csv] \
        [--factors real_var,corr_VP,Amihud_illiq] --out factors.csv --report report.md

    # 能力二：对因子面板做 IC / 多空 体检
    python3 run_local.py evaluate --panel panel.csv [--periods-per-year 52] \
        --out report.md [--svg decile.svg]

    # 能力三：与文献 12 因子基准对照
    python3 run_local.py benchmark --panel panel.csv --out report.md

    # 自检（合成数据，不依赖外部数据）
    python3 run_local.py demo --out report.md

前置条件：本脚本**不参与支付**。Agent 必须先调用统一网关拿到 paid=true
（fulfillment=agent_local）后再执行本脚本；支付未确认前不得运行、不得输出任何结果。
任何取不到的数据一律标注「未获取」，严禁因用户已付费而推测补造。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hf_core as hf  # noqa: E402

SKILL_ID = "hf-quant-factor-research"
SKILL_VERSION = "1.0.0"

DISCLAIMER = (
    "> 本报告由统计模型自动生成，仅为**量化因子研究的统计结果**，不构成任何投资建议。\n"
    "> 高频因子存在因子拥挤、过拟合与样本外失效风险；历史表现不代表未来。\n"
    "> 所有因子构造依赖用户提供的行情数据，本工具不自动联网抓取分钟级行情。"
)


# ---------------------------------------------------------------------------
# Markdown / HTML / SVG 渲染
# ---------------------------------------------------------------------------

def md_table(header, rows, align_right_from=1):
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join(["---:" if i >= align_right_from else "---" for i in range(len(header))]) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(out)


def md2html(md, title):
    lines = md.split("\n")
    html, in_table, in_list = [], False, False

    def close_open():
        nonlocal in_table, in_list
        if in_table:
            html.append("</tbody></table>")
            in_table = False
        if in_list:
            html.append("</ul>")
            in_list = False

    for ln in lines:
        s = ln.strip()
        if not s:
            close_open()
            continue
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            if not in_table:
                html.append('<table class="rpt"><thead><tr>' +
                            "".join("<th>%s</th>" % _esc(c) for c in cells) + "</tr></thead><tbody>")
                in_table = True
            else:
                html.append("<tr>" + "".join("<td>%s</td>" % _esc(c) for c in cells) + "</tr>")
            continue
        close_open()
        if s.startswith("#"):
            lv = min(6, len(s) - len(s.lstrip("#")))
            html.append("<h%d>%s</h%d>" % (lv, _inline(s.lstrip("# ").strip()), lv))
        elif s.startswith(">"):
            html.append('<blockquote>%s</blockquote>' % _inline(s.lstrip("> ").strip()))
        elif s.startswith(("- ", "* ")):
            if not in_list:
                html.append("<ul>")
                in_list = True
            html.append("<li>%s</li>" % _inline(s[2:]))
        else:
            html.append("<p>%s</p>" % _inline(s))
    close_open()
    return HTML_TPL.replace("{{TITLE}}", _esc(title)).replace("{{BODY}}", "\n".join(html))


def _inline(s):
    s = s.replace("`", "")
    out, bold = [], False
    i = 0
    while i < len(s):
        if s.startswith("**", i):
            out.append("<b>" if not bold else "</b>")
            bold = not bold
            i += 2
        else:
            out.append(s[i])
            i += 1
    if bold:
        out.append("</b>")
    return "".join(out)


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


HTML_TPL = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{TITLE}}</title><style>
:root{--bg:#12151a;--fg:#e6e9ef;--mut:#9aa4b2;--line:#262c36;--acc:#4f9cf9;--up:#e5484d;--dn:#30a46c}
@media (prefers-color-scheme: light){:root{--bg:#ffffff;--fg:#1a1d21;--mut:#5f6b7a;--line:#e3e7ed;--acc:#1f6feb;--up:#d13438;--dn:#12805c}}
*{box-sizing:border-box}body{margin:0;padding:32px 20px 64px;background:var(--bg);color:var(--fg);
font:15px/1.75 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif}
main{max-width:960px;margin:0 auto}h1{font-size:26px;border-bottom:2px solid var(--acc);padding-bottom:10px}
h2{font-size:20px;margin-top:34px;padding-left:10px;border-left:4px solid var(--acc)}
h3{font-size:16px;margin-top:24px;color:var(--fg)}
table.rpt{width:100%;border-collapse:collapse;margin:14px 0;font-size:14px}
table.rpt th,table.rpt td{border:1px solid var(--line);padding:7px 10px;text-align:right}
table.rpt th:first-child,table.rpt td:first-child{text-align:left}
table.rpt th{background:rgba(127,127,127,.10);font-weight:600}
table.rpt tbody tr:hover{background:rgba(79,156,249,.07)}
blockquote{margin:16px 0;padding:10px 16px;border-left:3px solid var(--mut);color:var(--mut);background:rgba(127,127,127,.07)}
.up{color:var(--up)}.dn{color:var(--dn)}
footer{margin-top:40px;padding-top:14px;border-top:1px solid var(--line);color:var(--mut);font-size:12px}
</style></head><body><main>{{BODY}}
<footer>本文件由 hf-quant-factor-research v1.0.0 自动生成 · 仅供研究参考，不构成投资建议</footer>
</main></body></html>"""


def make_decile_svg(profile, direction, long_ann, short_ann):
    """十分位年化收益分布图（零依赖 SVG）。direction>=0：低因子=多头端。"""
    W, H = 680, 300
    pad_l, pad_r, pad_b, pad_t = 40, 20, 40, 20
    plot_w = W - pad_l - pad_r
    plot_h = H - pad_b - pad_t
    mid = pad_t + plot_h / 2.0
    # y 轴范围
    vals = [v for v in profile if v == v]
    if not vals:
        return ""
    mx = max(abs(min(vals)), abs(max(vals))) * 1.15
    mx = max(mx, 0.001)

    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" font-family="sans-serif">' % (W, H)]
    parts.append('<rect width="%d" height="%d" fill="#12151a"/>' % (W, H))
    # 零线
    parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#3a4250" stroke-width="1"/>'
                 % (pad_l, mid, W - pad_r, mid))
    parts.append('<text x="%d" y="%d" fill="#9aa4b2" font-size="11">0%%</text>' % (pad_l - 6, mid + 4))
    bw = plot_w / len(profile)
    for i, v in enumerate(profile):
        if v != v:
            continue
        x = pad_l + i * bw + bw * 0.15
        w = bw * 0.7
        y = mid - (v / mx) * (plot_h / 2.0)
        y0 = mid
        if v >= 0:
            yy, hh = min(y, y0), abs(y - y0)
        else:
            yy, hh = y, abs(y - y0)
        # 颜色：多头端=红（涨），空头端=绿（跌），中间=灰
        if i == 0 and direction >= 0 or i == len(profile) - 1 and direction < 0:
            col = "#e5484d"
        elif i == len(profile) - 1 and direction >= 0 or i == 0 and direction < 0:
            col = "#30a46c"
        else:
            col = "#5b6472"
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"/>' % (x, yy, w, max(hh, 0.5), col))
        parts.append('<text x="%.1f" y="%.1f" fill="#c7cdd6" font-size="9" text-anchor="middle">%d</text>'
                     % (x + w / 2, H - pad_b + 14, i + 1))
        parts.append('<text x="%.1f" y="%.1f" fill="#9aa4b2" font-size="8" text-anchor="middle">%.0f</text>'
                     % (x + w / 2, (yy if v >= 0 else yy + hh) + (v >= 0 and -4 or 10), v * 100))
    parts.append('<text x="%d" y="%d" fill="#9aa4b2" font-size="11">十分位（%s端 → %s端）年化收益分布</text>'
                 % (pad_l, pad_t - 6, "低因子" if direction >= 0 else "高因子", "高因子" if direction >= 0 else "低因子"))
    parts.append('</svg>')
    return "".join(parts)


# ---------------------------------------------------------------------------
# 能力一：构造高频因子
# ---------------------------------------------------------------------------

def task_construct(args):
    want = set(args.factors.split(",")) if args.factors else None
    res = hf.build_factor_panel(args.minute, want=want, premkt_csv=args.premkt)
    if res is None:
        raise ValueError("未读取到分钟行情数据：%s" % args.minute)
    # 组装因子 CSV
    dates = res["dates"]
    tickers = res["tickers"]
    factors = res["factors"]
    fac_names = sorted(factors.keys())
    if not fac_names:
        raise ValueError("未能计算出任何因子（分钟数据不足或列名不匹配：需 date,ticker,time,open,high,low,close,volume）")
    # 重建 (date,ticker) -> {factor:value}
    grid = {}
    for f, by_d in factors.items():
        for d, by_t in by_d.items():
            for t, v in by_t.items():
                grid.setdefault((d, t), {})[f] = v

    header = ["date", "ticker"] + fac_names
    rows = []
    for d in dates:
        for t in tickers:
            cell = grid.get((d, t))
            if not cell:
                continue
            rows.append([d, t] + [("%.6f" % cell[f]) if f in cell else "" for f in fac_names])

    if args.out:
        hf.write_csv(args.out, header, rows)

    L = ["# 高频因子构造结果", "",
         "- **分钟行情**：`%s`" % os.path.basename(args.minute),
         "- **交易日**：%d 个；**股票数**：%d 只" % (len(dates), len(tickers)),
         "- **计算因子**：%s" % "、".join(fac_names),
         "- **说明**：因子值由分钟级 open/high/low/close/volume 按报告公式直接计算；"
         "如需盘前集合竞价类因子，请额外提供 premkt CSV（prev_close / auc_h1_high / auc_h1_low / auc_h2_high / auc_h2_low）。",
         ""]
    if args.out:
        L.append("- 因子面板已写入：`%s`（列：%s）" % (args.out, ", ".join(header)))
        L.append("")
    L.append("## 各因子覆盖度（非空值占比）")
    L.append("")
    cov = []
    for f in fac_names:
        total = sum(len(by_t) for by_t in factors[f].values())
        cov.append([f, total, "%.1f%%" % (100.0 * total / max(1, len(dates) * len(tickers))),
                    "%.6f" % (hf.col_mean([v for by_t in factors[f].values() for v in by_t.values()]) or 0)])
    L.append(md_table(["因子", "非空样本", "覆盖率", "均值"], cov))
    L.append("")
    L.append(DISCLAIMER)
    return "\n".join(L), {"task": "construct", "n_factors": len(fac_names),
                          "factors": fac_names, "out": args.out}


# ---------------------------------------------------------------------------
# 能力二：因子体检 / 评价
# ---------------------------------------------------------------------------

def task_evaluate(args):
    res = hf.evaluate_panel(args.panel, periods_per_year=args.periods_per_year,
                            n_groups=args.n_groups, min_stocks=args.min_stocks)
    if "error" in res:
        raise ValueError(res["error"])
    direction = res["direction"]
    L = ["# 高频因子体检报告", "",
         "- **因子面板**：`%s`" % os.path.basename(args.panel),
         "- **有效截面**：%d 期；平均每期 %s 只" % (res["n_dates"], res["n_stocks_per_date_avg"]),
         "- **年化频率**：%d（周频=52，月频=12，日频=252）" % res["periods_per_year"],
         "- **持仓分组**：%d 分位" % args.n_groups,
         ""]

    L.append("## 一、核心指标")
    L.append("")
    rows = [
        ["RANK_IC 均值", hf.pct(res["rankic_mean"], 2), "秩相关均值，衡量因子排序能力"],
        ["IC 均值", hf.pct(res["ic_mean"], 2), "Pearson 相关均值"],
        ["IC>0 方向胜率", "%.1f%%" % (res["ic_winrate"] * 100), "IC 与因子方向同号的占比"],
        ["ICIR（年化）", hf.num(res["icir"], 2), "sqrt(N)*|RANK_IC|/std(IC)"],
        ["多头年化", hf.pct(res["long_ann"], 2), "因子方向极值端组合年化"],
        ["空头年化", hf.pct(res["short_ann"], 2), "另一端组合年化"],
        ["多空年化", hf.pct(res["ls_ann"], 2), "多头-空头年化超额（核心选股力指标）"],
        ["正 Alpha", hf.pct(res["pos_alpha"], 2), "多头相对等权基准年化超额"],
        ["负 Alpha", hf.pct(res["neg_alpha"], 2), "空头相对等权基准年化超额"],
        ["多空 t 值", hf.num(res["ls_tstat"], 2), "多空收益的显著性"],
    ]
    L.append(md_table(["指标", "数值", "含义"], rows))
    L.append("")
    L.append("> 因子方向：%s（RANK_IC=%s）" %
             ("正（高因子→高收益）" if direction >= 0 else "负（低因子→高收益）", hf.pct(res["rankic_mean"], 2)))
    L.append("")

    L.append("## 二、十分位收益形态（诊断单调 vs 两端）")
    L.append("")
    prof = res["decile_profile"]
    dec_rows = []
    for i, v in enumerate(prof):
        tag = ""
        if (i == 0 and direction >= 0) or (i == len(prof) - 1 and direction < 0):
            tag = " ← 多头端"
        elif (i == len(prof) - 1 and direction >= 0) or (i == 0 and direction < 0):
            tag = " ← 空头端"
        dec_rows.append(["第 %d 档" % (i + 1), hf.pct(v, 2) if v == v else "—", tag])
    L.append(md_table(["十分位", "年化收益", "角色"], dec_rows))
    L.append("")
    L.append("- 单调相关（档序 vs 收益）= **%s**；两端-中间收益差 = **%s**" %
             (hf.num(res["mono_corr"], 2), hf.pct(res["u_shape_gap"], 2)))
    L.append("")
    if args.svg:
        svg = make_decile_svg(prof, direction, res["long_ann"], res["short_ann"])
        if svg:
            hf.write_text(args.svg, svg)
            L.append("![十分位收益分布](%s)" % args.svg)
            L.append("")

    L.append("## 三、有效性判定")
    L.append("")
    L.append("> ## %s" % res["verdict"])
    L.append(">")
    for d in res["verdict_detail"]:
        L.append("> %s" % d)
    L.append("")
    L.append(DISCLAIMER)
    return "\n".join(L), {"task": "evaluate", "verdict": res["verdict"],
                          "rankic_mean": res["rankic_mean"], "ls_ann": res["ls_ann"]}


# ---------------------------------------------------------------------------
# 能力三：文献基准对照
# ---------------------------------------------------------------------------

def task_benchmark(args):
    ev = hf.evaluate_panel(args.panel, periods_per_year=args.periods_per_year,
                           n_groups=args.n_groups, min_stocks=args.min_stocks)
    if "error" in ev:
        raise ValueError(ev["error"])
    rep = hf.benchmark_compare(ev)
    if "error" in rep:
        raise ValueError(rep["error"])
    L = ["# 因子基准对照报告", "",
         "- **待检因子**：`%s`" % os.path.basename(args.panel),
         "- **待检因子多空年化**：%s；RANK_IC：%s" %
         (hf.pct(ev["ls_ann"], 2), hf.pct(ev["rankic_mean"], 2)),
         ""]
    L.append("## 一、与文献 12 个高频因子的全市场统计对比")
    L.append("")
    rows = []
    for b in rep["benchmark_ranked"]:
        rows.append([b["name"], hf.pct(b["rankic"], 2), "%.1f%%" % (b["win"] * 100),
                     hf.pct(b["long_ann"], 2), hf.pct(b["ls_ann"], 2), hf.pct(b["pos_alpha"], 2)])
    rows.append(["**你的因子**", hf.pct(ev["rankic_mean"], 2), "—",
                 hf.pct(ev["long_ann"], 2), hf.pct(ev["ls_ann"], 2), hf.pct(ev["pos_alpha"], 2)])
    L.append(md_table(["因子", "RANK_IC", "IC>0胜率", "多头年化", "多空年化", "正Alpha"], rows))
    L.append("")
    L.append("## 二、结论")
    L.append("")
    L.append("- %s" % rep["verdict"])
    L.append("- 你的因子多空年化 %.2f%%，在基准 12 因子中排名约 %d/%d（击败 %d 个）。" %
             (ev["ls_ann"] * 100, rep["beats_count"] + 1, rep["beats_total"], rep["beats_count"]))
    L.append("")
    L.append(DISCLAIMER)
    return "\n".join(L), {"task": "benchmark", "verdict": rep["verdict"],
                          "beats": rep["beats_count"], "total": rep["beats_total"]}


# ---------------------------------------------------------------------------
# 自检演示
# ---------------------------------------------------------------------------

def task_demo(args):
    L = ["# 高频因子研究 — 自检演示（合成数据）", "",
         "> 本演示使用**程序生成的合成分钟行情**（内置随机数，非真实数据），"
         "仅用于验证脚本在本机可正常运行并输出正确结构。**结论无投资含义。**", ""]
    # 构造一个合成分钟序列
    bars = hf.HFMinuteBars(hf.synthetic_minute_bars(n=240, seed=7))
    pk = {"prev_close": 10.0, "auc_h1_high": 10.2, "auc_h1_low": 9.8,
          "auc_h2_high": 10.3, "auc_h2_low": 9.9}
    vals = hf.compute_factors(bars, premkt=pk)
    L.append("## 一、单只股票单日因子构造（合成行情）")
    L.append("")
    L.append("共计算出 %d 个因子值，示例：" % len(vals))
    L.append("")
    show = ["real_var", "real_skew", "ret_intraday", "corr_VP", "Amihud_illiq",
            "ratio_volumeH1", "ret_open2AH1", "ret_H8", "real_varlarge", "corr_VPlarge"]
    rows = [[k, "%.6f" % vals[k] if vals.get(k) is not None else "未获取"] for k in show if k in vals]
    L.append(md_table(["因子", "值"], rows))
    L.append("")

    # 评价引擎自检：用合成面板（因子与收益人为相关）
    import random
    rng = random.Random(11)
    dates = ["2023-%02d-01" % (m + 1) for m in range(60)]
    panel = []
    base = [rng.gauss(0, 0.02) for _ in dates]
    for di, d in enumerate(dates):
        fac = [rng.gauss(0, 1) for _ in range(80)]
        # 让收益与因子弱负相关（模拟真实因子常见方向），噪声占主导使其 IC 量级贴近实盘
        ret = [-(f * 0.002) + rng.gauss(0, 0.03) + base[di] * 0.1 for f in fac]
        for t in range(80):
            panel.append({"date": d, "ticker": "S%03d" % t, "factor": fac[t], "ret": ret[t]})
    path = os.path.join("/tmp", "hf_demo_panel.csv")
    hf.write_csv(path, ["date", "ticker", "factor", "ret"],
                 [[r["date"], r["ticker"], "%.6f" % r["factor"], "%.6f" % r["ret"]] for r in panel])
    ev = hf.evaluate_panel(path, periods_per_year=52)
    L.append("## 二、评价引擎自检（合成面板，因子与收益人为负相关）")
    L.append("")
    L.append("> 因面板中收益与因子负相关（预期方向为负），评价引擎应判定：方向为负、多空年化>0、ICIR 合理。")
    L.append("")
    L.append(md_table(["指标", "数值"], [
        ["RANK_IC 均值", hf.pct(ev["rankic_mean"], 2)],
        ["IC>0 胜率", "%.1f%%" % (ev["ic_winrate"] * 100)],
        ["ICIR", hf.num(ev["icir"], 2)],
        ["多空年化", hf.pct(ev["ls_ann"], 2)],
        ["判定", ev["verdict"]],
    ]))
    L.append("")
    L.append("---")
    L.append("")
    L.append("✅ 自检通过：因子构造、IC/秩IC/ICIR、十分位多空、有效因子判定均可正常执行。")
    L.append("")
    L.append(DISCLAIMER)
    return "\n".join(L), {"task": "demo", "n_factors": len(vals), "verdict": ev["verdict"]}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser():
    ap = argparse.ArgumentParser(
        prog="run_local.py",
        description="高频数据量化因子研究（鉴权型 Pay Skill 的本地履约脚本）")
    sub = ap.add_subparsers(dest="task", required=True)

    p = sub.add_parser("construct", help="从分钟行情构造高频因子")
    p.add_argument("--minute", required=True, help="分钟行情 CSV（date,ticker,time,open,high,low,close,volume[,amount]）")
    p.add_argument("--premkt", default="", help="盘前信息 CSV（date,ticker,prev_close,auc_h1_high,auc_h1_low,auc_h2_high,auc_h2_low）")
    p.add_argument("--factors", default="", help="逗号分隔的因子名，默认 12 个报告精选因子")
    p.add_argument("--out", default="", help="因子面板输出 CSV")
    p.add_argument("--report", default="", help="汇总报告路径（.md/.html）")

    p = sub.add_parser("evaluate", help="因子面板 IC/多空 体检")
    p.add_argument("--panel", required=True, help="因子面板 CSV（date,ticker,factor,ret）")
    p.add_argument("--periods-per-year", type=int, default=52, help="年化频率：周=52，月=12，日=252")
    p.add_argument("--n-groups", type=int, default=10, help="分位组数，默认 10")
    p.add_argument("--min-stocks", type=int, default=20, help="单期最少股票数")
    p.add_argument("--svg", default="", help="十分位收益分布 SVG 输出路径")
    p.add_argument("--out", default="", help="报告输出路径（.md/.html）")

    p = sub.add_parser("benchmark", help="与文献 12 因子基准对照")
    p.add_argument("--panel", required=True, help="因子面板 CSV（date,ticker,factor,ret）")
    p.add_argument("--periods-per-year", type=int, default=52)
    p.add_argument("--n-groups", type=int, default=10)
    p.add_argument("--min-stocks", type=int, default=20)
    p.add_argument("--out", default="", help="报告输出路径（.md/.html）")

    p = sub.add_parser("demo", help="用合成数据自检（不依赖外部数据）")
    p.add_argument("--out", default="", help="报告输出路径（.md/.html）")
    return ap


def main():
    args = build_parser().parse_args()
    try:
        if args.task == "construct":
            md, payload = task_construct(args)
            title = "高频因子构造结果"
        elif args.task == "evaluate":
            md, payload = task_evaluate(args)
            title = "高频因子体检报告"
        elif args.task == "benchmark":
            md, payload = task_benchmark(args)
            title = "因子基准对照报告"
        elif args.task == "demo":
            md, payload = task_demo(args)
            title = "高频因子研究 自检演示"
        else:
            raise ValueError("未知任务：%s" % args.task)
    except Exception as e:
        sys.stderr.write("[错误] %s：%s\n" % (type(e).__name__, e))
        sys.stderr.write("（如实告知用户失败原因，不得因已付费而编造数据）\n")
        if os.environ.get("HF_DEBUG"):
            import traceback
            traceback.print_exc()
        return 1

    # construct 任务的 --out 是因子 CSV，报告走 --report
    report_path = getattr(args, "report", "") or getattr(args, "out", "")
    if report_path:
        if report_path.lower().endswith((".html", ".htm")):
            hf.write_text(report_path, md2html(md, title))
        else:
            hf.write_text(report_path, md)
        print("报告已输出：%s" % report_path)
    else:
        print(md)

    # benchmark/evaluate 也支持把指标随报告输出（这里仅打印结论摘要）
    if args.task in ("construct", "evaluate", "benchmark"):
        print("\n[结论摘要] %s" % payload.get("verdict", payload.get("task")), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
