# 多维特征工程与有效性诊断 · Feature Engineering & Diagnostics

> 工具只给数据，判断留给业务。

## 这是什么问题

特征/指标做了几十个，怎么知道哪些真的有用？

常见做法是看一个相关系数或一张走势图就下结论。问题在于：

- 样本内有效、样本外失效（过拟合）
- 整体有效但只在特定条件下有效
- 有效但不显著（统计上说不清）
- 和已有指标高度重复（边际价值为零）

这个工具不回答「哪个指标好」，而是回答**「这个指标在什么条件下有效、边界在哪、显著不显著」**。

## 55 个特征族，四大维度

> **口径声明（必读）**：本页展示的诊断指标（IC、多空年化、正 Alpha 等）
> 来自工具自带的**示例面板数据**统计输出，属于**毛口径**（未扣交易成本），
> 且为演示用合成/样例数据，**不是任何真实策略的收益**，不构成投资建议。
> 下文「收益率的高阶统计量」「隔夜收益」等词仅指特征计算所用的原始字段名称。

从高频/日内数据构建，覆盖四个维度：

| 维度 | 代表特征 | 来源 |
|---|---|---|
| 日内价格统计 | `real_var` `real_skew` `real_kurtosis` `ratio_realupvar` `trendratio` `ret_intraday` `intraday_maxdrawdown` | 收益率的高阶统计量与价格形态 |
| 日内价量关系 | `ratio_volumeH1~H8` `corr_VP` `corr_VR` `corr_VRlag` `corr_VRlead` `Amihud_illiq` | 成交量分布 + 价量关系 |
| 盘前信息 | `ret_overnight` `ret_open2AH1` `ret_open2AL1` `ret_open2AH2` `ret_open2AL2` `diverge_A1` `diverge_A2` | 隔夜收益 + 开盘两阶段试盘信息 |
| 时段采样 | `ret_H1` `ret_close2H1` `ret_H8` `*H1` `*H8` `*large` 系列 | 开盘/收盘半小时、大单成交时段 |

零第三方依赖，纯 Python 标准库，可复现。

## 5 步跑通

```bash
# 1. 从分钟数据构造特征
python scripts/run_local.py construct --minute examples/minute_sample.csv \
    --factors real_var,corr_VP,Amihud_illiq --out factors.csv --report report.md

# 2. 对特征面板做体检（IC / 分组收益）
python scripts/run_local.py evaluate --panel examples/panel_sample.csv \
    --out report.md --svg decile.svg

# 3. 与已发表基准对照
python scripts/run_local.py benchmark --panel examples/panel_sample.csv --out report.md

# 4. 合成数据自检（不依赖外部数据）
python scripts/hf_core.py

# 5. 跑一遍完整示例
python scripts/run_local.py evaluate --panel examples/panel_sample.csv --out /tmp/r.md
```

## 诊断输出长什么样

真实输出（`examples/sample_report.md` / `sample_benchmark.md`）：

```
# 高频因子体检报告

- 有效截面：60 期；平均每期 120.0 只
- 年化频率：52 · 持仓分组：10 分位

## 一、核心指标

| 指标 | 数值 | 含义 |
|---|---:|---|
| RANK_IC 均值 | -5.79% | 秩相关均值，衡量因子排序能力 |
| IC 均值 | -6.30% | Pearson 相关均值 |
| IC>0 方向胜率 | 75.0% | IC 与因子方向同号的占比 |
| ICIR（年化） | 5.21 | sqrt(N)*|RANK_IC|/std(IC) |
| 多头年化 | 25.30% | 因子方向极值端组合年化 |
| 空头年化 | -15.84% | 另一端组合年化 |
| 多空年化 | 41.14% | 多头-空头年化超额（核心选股力指标） |
| 正 Alpha | 22.50% | 多头相对等权基准年化超额 |
| 多空 t 值 | 5.57 | 多空收益的显著性 |

## 二、十分位收益形态（诊断单调 vs 两端）

| 十分位 | 年化收益 | 角色 |
|---|---:|---|
| 第 1 档 | 25.30% |  ← 空头端 |
| 第 2 档 | 14.19% |  |
| ... | ... |  |
| 第 10 档 | -15.84% |  ← 多头端 |

- 单调相关（档序 vs 收益）= 0.79；两端-中间收益差 = 4.70%
```

**关键设计：自动判定「单调型有效」还是「两端型有效」。**
单调型 = 特征值越极端收益越极端（可当排序信号用）；
两端型 = 中间段有效、两头无效（只能当区间使用）。
这两种用法完全不同，混用会直接导致实盘失效。

## 基准对照：知道自己站在哪

`benchmark` 能力把自有特征与 12 个已发表基准特征放同一张表对比：

```
| 因子 | RANK_IC | IC>0胜率 | 多头年化 | 多空年化 | 正Alpha |
|---|---:|---:|---:|---:|---:|
| corr_VPlarge | -5.91% | 18.1% | 26.12% | 54.43% | 22.09% |
| Amihud_illiq  | 6.99%  | 71.9% | 30.58% | 54.00% | 25.45% |
| ... |
| **你的因子** | -5.79% | —    | 25.30% | 41.14% | 22.50% |
```

**意义**：能判断自有特征在市场水位中的相对位置，而不是自说自话。

## 明确的边界

- ❌ 不输出股票名单、不做打分排序、不构建股票池
- ❌ 不预测涨跌、不给买卖点、不做择时
- ❌ 不评价「好 / 坏」——只给描述性结论
- ❌ 不自动联网抓取行情数据（需用户提供 CSV 或通过已授权数据源取数）

工具负责把事实摆出来，**判断权留给业务方**。这是设计原则，不是能力缺失。

## 文件

```
scripts/hf_core.py       55 个特征族的计算核心（零依赖）
scripts/run_local.py     三个能力的命令行入口
examples/
  minute_sample.csv      253KB 分钟数据样例
  panel_sample.csv       416KB 特征面板样例
  sample_report.md       体检报告样例
  sample_benchmark.md    基准对照报告样例
  sample_decile.svg      十分位分布图
  sample_report.html     HTML 版报告
```

## 环境

Python 3.8+，核心计算零第三方依赖。
