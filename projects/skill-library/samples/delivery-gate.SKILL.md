---
name: delivery-gate
description: >-
  交付前数字与口径核对关卡。凡要产出「报告 / 文档 / 表格 / 汇总 / 统计 / 回测 / 盘点 / 勘误 / 结论」等含数字的可交付内容，
  必须先用本 Skill 的两道关卡核对，未过不得交付。触发词：写报告、出报告、生成文档、统计、汇总、回测、逐笔明细、
  盘点、勘误、对账、核数、交付、结论、数据表、价格分布、成功率、收益、期末本金。
  也用于用户问「这个数字对不对」「两边结果为什么不同」。
agent_created: true
version: 1.0.0
display_name: "交付前数字与口径核对"
description_zh: "任何含数字的交付物，交付前强制过两关：数字出处核对 + 表头口径核对。"
---

# 交付前数字与口径核对（BLOCKING）

> 这是 WorkBuddy 内**跨项目全局**的强制层：本 Skill 位于用户级 `~/.workbuddy/skills/`，
> 所有项目、所有新对话都会注入。匹配时是 **BLOCKING REQUIREMENT**，必须先执行再给结论。
> 规则正文主本：`D:\WorkBuddy本地\股票项目\股票项目_底线.md` 第 14/15 条；本 Skill 是它的机械执行件。

## 何时必须调用

只要本次回复/交付物里出现**任何数字**（收益率、笔数、样本量、期末本金、阈值、日期区间统计值）就触发。
不适用：纯闲聊、纯代码编辑、无数字的定性讨论。

## 两道关卡（缺一不可，非 0 就停止交付）

```bash
PY="C:/Users/Administrator/.workbuddy/binaries/python/envs/default/Scripts/python.exe"
GATE="C:/Users/Administrator/.workbuddy/scripts"

# 关 1：数字出处核对（防编造 / 记错 / 错引节号）
"$PY" "$GATE/verify_facts.py" <交付文档> <源文件1> [源文件2 ...]
# 关 2：表头口径核对（防 毛/费用后/可实现 混写、组数/笔数/交易日 混用）
"$PY" "$GATE/verify_labels.py" <交付文档>
```

- 任何一个 `exit != 0` → **停止交付**，逐条列出 ❌，回源核对后再跑；不许"先交付后补核对"。
- 若交付物是聊天回复而非文件，把回复正文写成临时 `.md` 再跑同样的两关。

## 交付前必做的三件事（对应底线 14/15 条）

1. **数字带出处**：每个口径数字标出来源文件 + 节号；给不出 → 写「我拟·待确认」并问用户，不许脑补。
2. **口径贴对标签**：收益数字必须写明是 毛 / 费用后 / 可实现；组数、笔数、交易日不许混称。
3. **抽查只认外部文件**：禁止拿记忆自证"已核验"；`I checked` 的含义是**打开了文件**，不是"我记得打开过"。

## 已知边界（不许拿当免死金牌）

- `verify_facts.py` 只验「数字是否在源里 / 是否错引节号」，**不验数字用在这个语境对不对**。
  语义错位（毛写成费用后、34 笔写成 54 笔）靠 `verify_labels.py` + **人工表头核对**，过关卡 ≠ 可以不做人工。
- 派生数（相除/汇总）会被列为「无出处」，需人工裁决是派生还是编造。
- 这两关是 WorkBuddy 内的 Skill 层强制，**不是 OS 级 hook**：模型仍可能不调用本 Skill。
  因此全局纪律正文另写在用户级 `MEMORY.md`（每次会话注入），两者互为兜底。

## 附：跨项目规则该写在哪

| 范围 | 文件 | 生效方式 |
|---|---|---|
| **所有项目** | `~/.workbuddy/user-...-personal/MEMORY.md` | `<user_memory>` 每次会话注入 |
| **所有项目·行为** | `~/.workbuddy/user-...-personal/SOUL.md` | identity_context 注入 |
| **所有项目·强制层** | `~/.workbuddy/skills/delivery-gate/`（本 Skill） | skill 列表注入 + 匹配时 BLOCKING |
| 单个项目 | 项目 instructions（服务端/UI 设置，本地无文件） | `<project-instructions>` 注入 |
| 单个工作区 | `{workspace}/.workbuddy/memory/MEMORY.md` | working_memory 注入 |
