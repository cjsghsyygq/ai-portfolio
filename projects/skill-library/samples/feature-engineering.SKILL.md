---
name: "hf-quant-factor-research"
slug: "hf-quant-factor-research"
display_name: "高频数据量化因子研究"
display_name_en: "HF Quant Factor Research"
description: "从分钟级行情构建高频/量价选股因子并做系统性体检：覆盖日内价格高阶统计量、日内价量关系、盘前集合竞价信息、特定时段（开盘/收盘半小时与大成交量时段）采样四大类共 55 个周频因子族，并采用 IC/RANK_IC/ICIR/十分位多空收益/正(负)Alpha 评价体系对因子进行有效性诊断与文献基准对照。仅做因子研究与统计归因，不构成投资建议，不输出任何股票名单或买卖标的。"
description_zh: "从分钟级行情构建高频/量价选股因子并做系统性体检：覆盖日内价格高阶统计量、日内价量关系、盘前集合竞价信息、特定时段（开盘/收盘半小时与大成交量时段）采样四大类共 55 个周频因子族，并采用 IC/RANK_IC/ICIR/十分位多空收益/正(负)Alpha 评价体系对因子进行有效性诊断与文献基准对照。仅做因子研究与统计归因，不构成投资建议，不输出任何股票名单或买卖标的。"
description_en: "Builds 55 weekly high-frequency/volume-price factor families from minute bars with systematic health-check across 4 categories; IC/RANK_IC/ICIR/decile long-short diagnostics."
version: "1.0.1"
author: "零一迭代智能"
category: "investment-finance"
tags: [量化,高频因子,量价因子,因子研究,金融工程,选股因子]
agent_created: true
displayName: "高频数据量化因子研究"
---

# 高频数据量化因子研究

## Overview

**这是一个高频/量价因子研究工具，不是选股工具。**

它回答三个问题：
1. **因子怎么造**——把一只股票某交易日的分钟级 open/high/low/close/volume 行情，按成熟的量价方法论加工成一组因子值（已实现偏度、价量相关性、尾盘成交量占比、盘前集合竞价收益率、大成交量时段统计量……）；
2. **因子好不好**——给定一张「因子值 × 下期收益」面板，用 IC / RANK_IC / ICIR / 十分位多空 / 正(负)Alpha 量化它的选股区分力，并自动判定「单调型 vs 两端型」有效；
3. **站在谁的肩膀上**——把你的因子和一组已发表的周频量价因子（全市场统计特征）放在同一张表里对比，看它处于什么水位。

方法论源自高频量价因子化研究的公开文献，从四个维度构建 55 个周频选股因子，报告筛选了 12 个选股能力较好的因子作为基准。本 Skill 把这套可迁移的方法沉淀为可复现的零依赖算法（纯 Python 标准库），**结论可与原文数值交叉校验**。

**四大因子维度（55 个因子族）**

| 维度 | 代表性因子 | 信息来源 |
|------|-----------|---------|
| 日内价格相关 | real_var / real_skew / real_kurtosis / ratio_realupvar / trendratio / ret_intraday / intraday_maxdrawdown | 分钟收益率的高阶统计量与价格形态 |
| 日内价量相关 | ratio_volumeH1~H8 / corr_VP / corr_VR / corr_VRlag / corr_VRlead / Amihud_illiq | 成交量分布 + 成交量与价格/收益的关系 |
| 盘前信息 | ret_overnight / ret_open2AH1 / ret_open2AL1 / ret_open2AH2 / ret_open2AL2 / diverge_A1 / diverge_A2 | 隔夜收益 + 开盘集合竞价两阶段试盘信息 |
| 特定时段采样 | ret_H1 / ret_close2H1 / ret_H8 / *H1 / *H8 系列 / *large（大成交量时段）系列 | 开盘后半小时、收盘前半小时、大单成交时段的重点信息 |

**边界（明确不做；遇到这类请求如实说明，别硬凑）**

- ❌ **不输出股票名单、不做因子打分排序、不构建股票池**——本 Skill 是因子研究工具，不是选股/荐股工具；
- ❌ **不预测涨跌、不给买卖点、不做择时**——只做因子值计算与已发生收益的统计归因；
- ❌ **不评价"好/坏"**——只给描述性结论（如「RANK_IC=−5.91%，多空年化 54.43%」），不说"这个因子值得用/该买"；
- ❌ 不自动联网抓取分钟级行情。分钟行情由用户提供（CSV），或由用户在 WorkBuddy 内通过已授权数据源取数后交给本 Skill；
- ❌ 不替代合规披露或实盘交易决策。

## When to Use（触发条件）

**A. 想从分钟行情挖因子（首要场景）**

- 用户说「帮我把这批分钟行情算成高频因子」「从 tick/分钟数据做价量因子工程」时；
- 用户说「算一下 corr_VP / Amihud_illiq / 尾盘成交量占比」「把日内已实现偏度做出来」时；
- 用户有分钟级 open/high/low/close/volume，想批量产出因子面板喂给回测/选股框架时。

**B. 想给已有因子做体检**

- 用户说「我有个因子，帮我看看 IC / 多空收益」「这个因子的 RANK_IC 怎么样、显著吗」时；
- 用户说「我的因子是单调有效还是两端有效」「十分位分布是不是 U 型」时；
- 用户有 `date,ticker,factor,ret` 面板（ret = 持有期收益），想量化区分力与显著性时。

**C. 想和已发表因子对标**

- 用户说「我的因子和文献里的高频因子比怎么样」「这个因子在多空年化上处于什么水平」时；
- 用户想在动手之前先知道：文献里那些量价因子到底有多强，自己的因子有没有增量。

**明确的排除项**（用户这么问时，如实说明本 Skill 不做）：

- 「帮我选几只股票」「按这个因子给我一个股票池」「哪只值得买」→ 属选股与投资建议，不做。

## Workflow（工作流）

**Step 0 澄清输入（不要凭空假设）**

| 项 | 说明 |
|---|---|
| ① 要做什么 | 构造因子（A）/ 体检因子（B）/ 文献对标（C）？三者是独立的三个 CLI 子命令 |
| ② 分钟行情 | 构造因子需要：CSV 列 `date,ticker,time,open,high,low,close,volume[,amount]`；可选盘前 CSV `date,ticker,prev_close,auc_h1_high,auc_h1_low,auc_h2_high,auc_h2_low`（仅盘前类因子需要） |
| ③ 因子面板 | 体检/对标需要：CSV 列 `date,ticker,factor,ret`（ret = 持有期收益，一般为因子形成后的下期收益） |
| ④ 持有期频率 | 周频=52、月频=12、日频=252，决定年化换算；报告默认周频 52 |
| ⑤ 单位 | 收益率必须是**小数**（`0.0131` = 1.31%）。若给的是百分数（1.31），必须先除以 100 |

**Step 1（构造因子）**——从分钟行情产出因子面板

```
python3 scripts/run_local.py construct \
    --minute minute.csv [--premkt premkt.csv] \
    [--factors real_skew,corr_VP,Amihud_illiq] \
    --out factors.csv --report report.md
```

默认计算报告精选的 12 个因子；`--factors` 可指定任意因子名（支持全部 55 个因子族中的可计算项）。
输出 `factors.csv`（列：`date,ticker,<因子1>,<因子2>...`）与可选 Markdown 报告（含各因子覆盖度）。

**Step 2（因子体检）**——对 `date,ticker,factor,ret` 面板做有效性诊断

```
python3 scripts/run_local.py evaluate \
    --panel panel.csv [--periods-per-year 52] [--n-groups 10] [--min-stocks 20] \
    --out report.md [--svg decile.svg]
```

报告重点：RANK_IC / IC / ICIR / 方向胜率 / 多头·空头·多空年化 / 正(负)Alpha / 十分位收益形态（单调 vs U 型）/ 有效性判定（含多空 t 值显著性）。
`--svg` 额外输出一张零依赖的十分位年化收益分布图。

**Step 3（文献对标）**——与 12 个已发表周频量价因子同台对比

```
python3 scripts/run_local.py benchmark --panel panel.csv --out report.md
```

报告把你的因子的 RANK_IC / 多头年化 / 多空年化 / 正Alpha 与文献基准（全市场统计）并列，
给出「击败基准 12 因子中的几个」的水位结论。

**Step 4（自检，可选）**——用合成数据验证本机脚本可跑通

```
python3 scripts/run_local.py demo --out report.md
```

用程序生成的合成分钟行情 + 合成面板跑通「因子构造 → 评价引擎 → 判定」全链路。**结论无投资含义**，仅用于排查环境。

## Output（输出规范）

- **默认输出中文 Markdown 报告**，结构见 `references/output_templates.md`；
- **数字口径**：收益率统一用百分比展示（保留 2 位小数），IC/RANK_IC 保留 4 位小数，ICIR/t 保留 2 位；
- **显著性标记**：多空 t 值 `|t|>2` 记为显著，否则不显著；
- **缺失处理**：取不到的数据一律写「未获取」并说明原因，**严禁编造未获取的数据**；
  截面期数不足或单期样本 < min_stocks 时直接报错并说明需要多少期，不得硬算；
- **结论纪律**（两条都必须严守）：
  - 因子弱（RANK_IC 绝对值偏小、多空年化低）时必须明确说「未呈现稳定区分力」，不夸大；
  - **只描述，不评价**。不出现"好/差/值得用/该买"等评价性措辞，不输出任何股票名单或标的排序。
    用户追问"那我买什么"时，如实说明本工具不提供该功能。

## Notes / Constraints（约束）

- **免责声明**：本 Skill 产出的是**因子研究的统计结果**，不构成投资建议，不预测未来收益。
  每份报告末尾必须带风险提示（因子拥挤、过拟合、样本外失效风险）。
- **不替代**：不替代合规披露、实盘交易决策或任何投资建议。
- **样本量底线**：评价至少需 2 期有效截面、且每期 ≥ min_stocks 只（默认 20），否则无法计算多空与 ICIR。
- **频率一致性**：面板内 `date` 须为同一频率（周/月/日），`periods_per_year` 须与之匹配，否则年化失真。
- **因子方向**：RANK_IC 的正负决定多头端在因子高值还是低值侧；评价引擎自动判定方向，无需用户指定。
- **单调 vs 两端**：评价引擎会诊断因子是「线性排序即有效」（单调型）还是「信息集中在极值端」（两端/U 型），
  并据此提示更适合的取数方式（全排序 vs 取极值端）。
- **分钟窗口映射**：A 股 8 个半小时窗口按交易时段连续映射——上午 09:30–11:30（W1–W4）+ 下午 13:00–15:00（W5–W8），
  午休跳过，与报告「每 30 分钟一段」口径一致；`ratio_volumeH8` 即尾盘半小时（14:30–15:00）成交量占比。
- **盘前因子依赖集合竞价数据**：`ret_open2AH1/AL1` 等需要盘前 CSV 提供两阶段集合竞价最高/最低价，缺失时自动跳过该类因子。
- **被误当成选股工具时**：用户问「那我买什么」「给我一个股票池」时，如实说明本 Skill 是**因子研究工具**，
  不具备选股能力，不要拿因子结果反向拼凑标的推荐。

---

## 资源引用（子资源）

本技能的补充知识、输出模板与规则细则存放于 `references/`，由技能运行器按以下声明加载为上下文：

- @references/output_templates.md
- @references/rules.md

本地履约脚本位于 `scripts/`，调用命令与参数见上文各步骤。
