# AI 作品集 · AI Engineering Portfolio

> 一句话：**我做的不是「用 AI 写代码」，是「让 AI 产出可验证的东西」。**

## 怎么读这个作品集

四个项目，对应四种能力。每个都能**本地跑起来**，不是截图演示。

| # | 项目 | 证明什么 | 一句话 |
|---|---|---|---|
| 1 | [交付质量门禁](projects/quality-gate/) | 把「AI 产出能不能信」变成脚本判定 | 两道门禁 + 11 个验证用例 + 四指标保真度门禁 |
| 2 | [多约束回测引擎](projects/constrained-backtest/) | 在约束下做决策验证，并证明结论不脆弱 | 现实约束让结果缩水 29.7%，13 个独立审计脚本 |
| 3 | [特征工程与有效性诊断](projects/feature-engineering/) | 工具只给数据，判断留给业务 | 55 个特征族 + IC/分组诊断 + 基准对照 |
| 4 | [AI 技能库与结构体检](projects/skill-library/) | 把能力封装成可被机器调度的单元 | 109 个技能 + 六维体检器（能指出自己的问题） |

---

## 快速验证（全部零依赖或自带依赖，Python 3.8+）

```bash
# ① 交付门禁：11 个用例证明它真的会拦住问题
python projects/quality-gate/test_gates.py

# ② 约束建模：现实约束如何改变结论（纯标准库，5 秒）
python projects/constrained-backtest/demo_constraints.py

# ③ 保真度门禁：21 项自检 + 两个真实判定案例（含 FAIL）
python projects/quality-gate/fidelity/fidelity_gate.py --self-test
python projects/quality-gate/fidelity/demo_fidelity_gate.py

# ④ 特征工程：55 个特征族自检 + 真实数据体检
python projects/feature-engineering/scripts/hf_core.py
python projects/feature-engineering/scripts/run_local.py evaluate \
    --panel projects/feature-engineering/examples/panel_sample.csv --out /tmp/r.md

# ⑤ 技能库体检：109 个自建技能的结构报告
python projects/skill-library/scan_skills.py ~/.workbuddy/skills/ --exclude-links --top 10
```

---

## 我做的事，和大多数人的差别

### 差别一：把「可信」变成可执行判定

大模型输出的问题不在能力，在**可信度**。而可信度靠人审是审不出来的。

我做的是把它脚本化：

```
verify_facts.py    → 数字必须存在于源文件，且节号引对，否则退出码非 0
verify_labels.py   → 收益数字必须标口径，毛/费用后不得混写
fidelity_gate.py   → 蒸馏比/命题覆盖率/锚点率/结构保真度四指标，不达标即 FAIL
```

关键点：**判定结果直接绑定进程退出码，无法被忽略。**
不是「建议检查一下」，是「不过就跑不了」。

### 差别二：敢让工具判不通过

保真度门禁的演示里，**有一个真实案例是 FAIL 的**：

```
DR 蒸馏比           3.340%         PASS  档位 M 区间 1.5%~4.0%
PC 命题覆盖率         0.19           FAIL  L1 8 / 原书 42 · 硬门 0.90
AR 锚点率           1.00           PASS  合法 19 / 19 · 硬门 0.95
SF 结构保真度         1.00           PASS  硬门 0.85
结论: 3 PASS / 1 FAIL — 不达标，按不通过项回落对应阶段
```

我没把这个藏掉，也没去改门禁源码让它通过——
而是把失败原因写清楚，并把这条边界固化进测试用例。

**一个永远 PASS 的评测工具没有价值。** 门禁的价值恰恰在于它敢拒、敢拦。

### 差别三：暴露自己的短板

技能库体检器对我自己的库同样不留情面：

```
49 个技能 · 无 scripts/ 可执行实现
36 个技能 · 未写明触发条件/工作流
33 个技能 · 未声明能力边界
23 个技能 · description 过短，检索质量差
```

一个只会说「我做得很好」的体检器没人信。**能指出自己问题的东西，才有资格用来评判别人。**

### 差别四：知道方法论能迁移

「在约束下做决策验证，并证明结论不脆弱」不是金融专属：

| 场景 | 约束建模 | 审计方式 |
|---|---|---|
| 交易决策 | T+1、涨跌停、整手、成本 | 样本外、时间切分、留一法 |
| 供应链排产 | 产能、交期、最小批量 | 压力测试、敏感性分析 |
| 质量判定 | 公差、返修率、抽检规则 | 一致性检验、误判率核算 |
| 库存策略 | 资金占用、存储上限、到货延迟 | 参数敏感性、留一法 |

---

## 技术栈

**语言与工具**：Python（标准库为主）、bash、SQL、MCP、Git
**方法论**：约束建模、独立审计与样本外检验、口径治理、门禁式交付、
Skill 封装与结构化检索、Agent 工作流编排
**数据**：pandas / numpy / parquet / CSV
**Agent 生态**：OpenClaw、QClaw、WorkBuddy 的实际使用与跨工具行为统一脚本

## 诚实的边界

- 深度学习训练、模型微调、GPU 推理优化：**未做过**
- LangChain / LangGraph / Dify / Coze：**未使用**（正在补）
- FastAPI / 后端服务 / 数据库应用：**未做过**
- 本作品集的代码大部分由 AI 协助生成——**但让它成立的是我在旁边做的三件事**：
  把业务规则拆成可判定条件、给 AI 立门禁规矩、最后自己验证能复现

## 联系与投递

本作品集随简历一同投递。
技术细节可现场演示：任何一个项目的演示脚本，5 秒内能跑出上面那些真实输出。

---

*所有数字均来自本机工程文件的实测输出，可复现。*
*详细出处见各项目的 README 与代码注释。*
