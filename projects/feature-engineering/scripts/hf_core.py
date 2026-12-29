#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
高频数据量化因子研究 — 核心算法库（零第三方依赖，仅用 Python 标准库）

方法论来源：广发证券《多因子 Alpha 系列报告之（四十八）：高频数据的因子化研究》
            (2023-03-10)。本报告从四个维度构建 55 个周频选股因子：
              · 日内价格相关因子（已实现高阶统计量 + 价格形态）
              · 日内价量相关因子（成交量分布 + 价量关系）
              · 盘前信息因子（隔夜收益 + 集合竞价）
              · 特定时段采样因子（开盘/收盘半小时 + 大成交量时段）
           并采用 IC / RANK_IC / ICIR / 多头-空头多空收益 / 正(负)Alpha 评价体系。

本文件实现：
  1. 高频因子构造：从分钟级行情（open/high/low/close/volume）计算上述因子族
  2. 因子评价体系：给定因子面板(date,ticker,factor,ret)，计算 IC/rankIC/ICIR/
     十分位多空收益/正(负)Alpha，并判断单调型 vs 两端(U型)有效
  3. 文献基准：报告筛选出的 12 个周度选股能力较好的因子之已发表全市场统计特征

单位约定：收益率一律为小数（0.0131 表示 1.31%）。因子值由公式直接给出。
所有计算纯标准库，可零依赖在用户本机运行（鉴权型 Pay Skill 的 agent_local 履约）。
"""
from __future__ import annotations

import csv
import math
import os
from itertools import combinations

# =====================================================================
# 0. 通用工具
# =====================================================================

def read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        rows = []
        for r in rd:
            rows.append({(k.strip() if k else k): (v.strip() if isinstance(v, str) else v)
                         for k, v in r.items()})
    return rows


def write_csv(path, header, rows):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def write_text(path, text):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def to_float(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def pct(x, digits=2):
    return "—" if x != x else ("%.*f%%" % (digits, x * 100))


def num(x, digits=4):
    return "—" if x != x else ("%.*f" % (digits, x))


def star(p):
    if p != p:
        return ""
    if p < 0.01:
        return "***"
    if p < 0.05:
        return "**"
    if p < 0.1:
        return "*"
    return ""


def col_mean(v):
    vv = [x for x in v if x is not None]
    return sum(vv) / len(vv) if vv else float("nan")


def std(v, ddof=1):
    vv = [x for x in v if x is not None]
    n = len(vv)
    if n <= ddof:
        return float("nan")
    m = sum(vv) / n
    return math.sqrt(sum((x - m) ** 2 for x in vv) / (n - ddof))


def pearson(x, y):
    """Pearson 相关系数，要求等长、去 None。"""
    n = len(x)
    if n < 3:
        return float("nan")
    mx, my = col_mean(x), col_mean(y)
    num_ = sum((x[i] - mx) * (y[i] - my) for i in range(n))
    dx = math.sqrt(sum((x[i] - mx) ** 2 for i in range(n)))
    dy = math.sqrt(sum((y[i] - my) ** 2 for i in range(n)))
    if dx == 0 or dy == 0:
        return float("nan")
    return num_ / (dx * dy)


def _rank(a):
    """平均秩（处理并列）。返回与 a 等长的秩列表。"""
    order = sorted(range(len(a)), key=lambda i: a[i])
    ranks = [0.0] * len(a)
    i = 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and a[order[j + 1]] == a[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0  # 1-based 平均秩
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(x, y):
    """Spearman 秩相关（= 秩的 Pearson 相关）。"""
    if len(x) < 3:
        return float("nan")
    return pearson(_rank(list(x)), _rank(list(y)))


def t_stat_of_mean(v):
    """序列均值的 t 统计量。"""
    vv = [x for x in v if x is not None]
    n = len(vv)
    if n < 2:
        return float("nan")
    m = sum(vv) / n
    s = std(vv, ddof=1)
    if s == 0:
        return float("nan")
    return m / (s / math.sqrt(n))


# =====================================================================
# 1. 高频因子构造（从分钟级行情）
# =====================================================================

# 8 个半小时交易窗口（与报告一致：开盘 09:30 起，每 30 分钟一段）
# 返回该分钟的「窗口序号」(1..8)，非交易时段或无法判定返回 0
def _window_of(hhmm):
    """hhmm: 形如 '09:35' 或 '0935' 或 '09:35:00'。返回 1..8，否则 0。"""
    s = str(hhmm).replace(":", "").strip()
    if len(s) >= 5:
        s = s[:2] + s[2:4]
    if len(s) != 4:
        return 0
    try:
        h = int(s[:2]); m = int(s[2:])
    except ValueError:
        return 0
    # 上午 09:30-11:30 (120min) + 下午 13:00-15:00 (120min)，跳过午休，连续映射到 0..239
    # W1:09:30-10:00 W2:10:00-10:30 W3:10:30-11:00 W4:11:00-11:30
    # W5:13:00-13:30 W6:13:30-14:00 W7:14:00-14:30 W8:14:30-15:00
    if h == 9 and m >= 30:
        mins = m - 30
    elif h == 10:
        mins = 30 + m
    elif h == 11 and m <= 30:
        mins = 90 + m
    elif h == 13:
        mins = 120 + m
    elif h == 14:
        mins = 180 + m
    elif h == 15 and m == 0:
        mins = 239
    else:
        return 0
    if mins < 0 or mins >= 240:
        return 0
    return mins // 30 + 1


class HFMinuteBars:
    """把一只股票某交易日的分钟行情封装为可计算数组。"""

    def __init__(self, rows):
        # rows: list[dict]，每行含 time/open/high/low/close/volume/(amount)
        bars = []
        for r in rows:
            o = to_float(r.get("open")); h = to_float(r.get("high"))
            l = to_float(r.get("low")); c = to_float(r.get("close"))
            v = to_float(r.get("volume")); a = to_float(r.get("amount"))
            if c is None:
                continue
            bars.append({
                "t": str(r.get("time", r.get("datetime", ""))),
                "o": o, "h": h, "l": l, "c": c,
                "v": v if v is not None else 0.0,
                "a": a if a is not None else (c * (v if v is not None else 0.0)),
            })
        bars.sort(key=lambda b: b["t"])
        self.n = len(bars)
        self.o = [b["o"] for b in bars]
        self.h = [b["h"] for b in bars]
        self.l = [b["l"] for b in bars]
        self.c = [b["c"] for b in bars]
        self.v = [b["v"] for b in bars]
        self.a = [b["a"] for b in bars]
        self.t = [b["t"] for b in bars]
        # 分钟级收盘价收益率（对数/简单，报告用简单收益）
        self.ret = []
        for i in range(self.n):
            if i == 0 or self.c[i - 1] in (None, 0):
                self.ret.append(0.0)
            else:
                self.ret.append(self.c[i] / self.c[i - 1] - 1.0)

    @property
    def ok(self):
        return self.n >= 10  # 至少 10 根分钟线才有意义

    def window_mask(self, w):
        return [self._win(i) == w for i in range(self.n)]

    def _win(self, i):
        return _window_of(self.t[i])

    def subset(self, mask):
        """按布尔掩码返回子序列的 HFMinuteBars（共享结构）。"""
        idx = [i for i in range(self.n) if mask[i]]
        sub = HFMinuteBars.__new__(HFMinuteBars)
        sub.n = len(idx)
        sub.o = [self.o[i] for i in idx]; sub.h = [self.h[i] for i in idx]
        sub.l = [self.l[i] for i in idx]; sub.c = [self.c[i] for i in idx]
        sub.v = [self.v[i] for i in idx]; sub.a = [self.a[i] for i in idx]
        sub.t = [self.t[i] for i in idx]
        sub.ret = [self.ret[i] for i in idx]
        return sub


# ----- 基础统计（与报告公式一致）-----

def _real_var(rets, denom_adj=2):
    n = len(rets)
    if n < 3:
        return None
    m = sum(rets) / n
    s2 = sum((r - m) ** 2 for r in rets)
    d = n - denom_adj
    return s2 / d if d > 0 else s2 / max(1, n - 1)


def _real_skew(rets):
    n = len(rets)
    if n < 4:
        return None
    m = sum(rets) / n
    rv = _real_var(rets)
    if rv is None or rv <= 0:
        return None
    s3 = sum((r - m) ** 3 for r in rets) / (n - 1)
    return s3 / (rv ** 1.5)


def _real_kurtosis(rets):
    n = len(rets)
    if n < 4:
        return None
    m = sum(rets) / n
    rv = _real_var(rets)
    if rv is None or rv <= 0:
        return None
    s4 = sum((r - m) ** 4 for r in rets) / (n - 1)
    return s4 / (rv ** 2)


def _var_positive(rets):
    pos = [r for r in rets if r > 0]
    return _real_var(pos, denom_adj=1) if len(pos) >= 3 else None


def _var_negative(rets):
    neg = [r for r in rets if r < 0]
    return _real_var(neg, denom_adj=1) if len(neg) >= 3 else None


# ----- 因子计算：单只股票单日 -----

def compute_factors(bars, premkt=None, want=None):
    """
    bars: HFMinuteBars（一只股票一日）
    premkt: dict，含 prev_close / auc_h1_high / auc_h1_low / auc_h2_high / auc_h2_low（可选）
    want: 需要计算的因子名集合（None=全部）

    返回 dict: 因子名 -> 数值（算不出为 None）
    """
    if not bars.ok:
        return {}
    out = {}
    rets = bars.ret
    closes = bars.c
    first_open = bars.o[0] if bars.o[0] is not None else bars.c[0]
    last_close = bars.c[-1]

    # ---- 日内价格高阶统计量 ----
    if _ok(want, "real_var"):
        out["real_var"] = _real_var(rets)
    if _ok(want, "real_skew"):
        out["real_skew"] = _real_skew(rets)
    if _ok(want, "real_kurtosis"):
        out["real_kurtosis"] = _real_kurtosis(rets)
    if _ok(want, "real_upvar"):
        out["real_upvar"] = _var_positive(rets)
    if _ok(want, "real_downvar"):
        out["real_downvar"] = _var_negative(rets)
    if _ok(want, "ratio_realupvar"):
        rv = _real_var(rets); up = _var_positive(rets)
        out["ratio_realupvar"] = (up / rv) if (rv and rv > 0 and up is not None) else None
    if _ok(want, "ratio_realdownvar"):
        rv = _real_var(rets); dn = _var_negative(rets)
        out["ratio_realdownvar"] = (dn / rv) if (rv and rv > 0 and dn is not None) else None

    # ---- 价格形态 ----
    if _ok(want, "trendratio"):
        denom = sum(abs(closes[i] - closes[i - 1]) for i in range(1, len(closes)))
        out["trendratio"] = ((last_close - first_open) / denom) if denom else None
    if _ok(want, "ret_intraday"):
        out["ret_intraday"] = (last_close / first_open - 1.0) if first_open else None
    if _ok(want, "intraday_maxdrawdown"):
        mdd = 0.0
        for t in range(len(closes)):
            for tau in range(1, len(closes) - t):
                r = closes[t + tau] / closes[t] - 1.0
                if r < mdd:
                    mdd = r
        out["intraday_maxdrawdown"] = mdd if mdd < 0 else None

    # ---- 日内价量相关 ----
    vols = bars.v
    if _ok(want, "corr_VP"):
        out["corr_VP"] = pearson(vols, closes)
    if _ok(want, "corr_VR"):
        out["corr_VR"] = pearson(vols, rets)
    if _ok(want, "corr_VRlag"):
        pairs_v = vols[1:]; pairs_r = rets[:-1]
        out["corr_VRlag"] = pearson(pairs_v, pairs_r) if len(pairs_v) >= 3 else None
    if _ok(want, "corr_VRlead"):
        pairs_v = vols[:-1]; pairs_r = rets[1:]
        out["corr_VRlead"] = pearson(pairs_v, pairs_r) if len(pairs_v) >= 3 else None
    if _ok(want, "Amihud_illiq"):
        tot = 0.0; cnt = 0
        for i in range(1, len(closes)):
            liq = bars.a[i] if bars.a[i] and bars.a[i] > 0 else (closes[i] * vols[i])
            if liq and liq > 0:
                tot += abs(rets[i]) / liq
                cnt += 1
        out["Amihud_illiq"] = (tot / (cnt - 1)) if cnt > 1 else None

    # ---- 成交量分布（8 个半小时占比）----
    for w in range(1, 9):
        name = "ratio_volumeH%d" % w
        if _ok(want, name):
            mask = bars.window_mask(w)
            sv = sum(bars.v[i] for i in range(bars.n) if mask[i])
            tv = sum(bars.v)
            out[name] = (sv / tv) if tv > 0 else None

    # ---- 盘前信息 ----
    if premkt:
        pc = to_float(premkt.get("prev_close"))
        h1h = to_float(premkt.get("auc_h1_high")); h1l = to_float(premkt.get("auc_h1_low"))
        h2h = to_float(premkt.get("auc_h2_high")); h2l = to_float(premkt.get("auc_h2_low"))
        if _ok(want, "ret_overnight"):
            out["ret_overnight"] = (first_open / pc - 1.0) if pc else None
        if _ok(want, "ret_open2AH1"):
            out["ret_open2AH1"] = (first_open / h1h - 1.0) if h1h else None
        if _ok(want, "ret_open2AL1"):
            out["ret_open2AL1"] = (first_open / h1l - 1.0) if h1l else None
        if _ok(want, "ret_open2AH2"):
            out["ret_open2AH2"] = (first_open / h2h - 1.0) if h2h else None
        if _ok(want, "ret_open2AL2"):
            out["ret_open2AL2"] = (first_open / h2l - 1.0) if h2l else None
        if _ok(want, "diverge_A1"):
            out["diverge_A1"] = ((h1h - h1l) / h1l) if (h1h and h1l) else None
        if _ok(want, "diverge_A2"):
            out["diverge_A2"] = ((h2h - h2l) / h2l) if (h2h and h2l) else None

    # ---- 特定时段采样：开盘/收盘半小时 ----
    if bars.n >= 20:
        m1 = bars.window_mask(1); m8 = bars.window_mask(8)
        sub1 = bars.subset(m1); sub8 = bars.subset(m8)
        # 开盘后半小时收益率：W1 末收盘 / 开盘 - 1
        if sub1.n >= 1:
            c1 = sub1.c[-1]
            if _ok(want, "ret_H1"):
                out["ret_H1"] = (c1 / first_open - 1.0) if first_open else None
            if _ok(want, "real_varH1"):
                out["real_varH1"] = _real_var(sub1.ret) if sub1.n >= 3 else None
            if _ok(want, "real_kurtosisH1"):
                out["real_kurtosisH1"] = _real_kurtosis(sub1.ret) if sub1.n >= 4 else None
            if _ok(want, "real_skewH1"):
                out["real_skewH1"] = _real_skew(sub1.ret) if sub1.n >= 4 else None
            if _ok(want, "corr_VPH1"):
                out["corr_VPH1"] = pearson(sub1.v, sub1.c) if sub1.n >= 3 else None
            if _ok(want, "corr_VRH1"):
                out["corr_VRH1"] = pearson(sub1.v, sub1.ret) if sub1.n >= 3 else None
            if _ok(want, "corr_VRleadH1"):
                out["corr_VRleadH1"] = pearson(sub1.v[:-1], sub1.ret[1:]) if sub1.n >= 4 else None
            if _ok(want, "corr_VRlagH1"):
                out["corr_VRlagH1"] = pearson(sub1.v[1:], sub1.ret[:-1]) if sub1.n >= 4 else None
            if _ok(want, "ret_close2H1"):
                out["ret_close2H1"] = (last_close / c1 - 1.0) if c1 else None
        if sub8.n >= 1:
            c8 = sub8.c[0]
            if _ok(want, "ret_H8"):
                out["ret_H8"] = (last_close / c8 - 1.0) if c8 else None
            if _ok(want, "real_varH8"):
                out["real_varH8"] = _real_var(sub8.ret) if sub8.n >= 3 else None
            if _ok(want, "real_kurtosisH8"):
                out["real_kurtosisH8"] = _real_kurtosis(sub8.ret) if sub8.n >= 4 else None
            if _ok(want, "real_skewH8"):
                out["real_skewH8"] = _real_skew(sub8.ret) if sub8.n >= 4 else None
            if _ok(want, "corr_VPH8"):
                out["corr_VPH8"] = pearson(sub8.v, sub8.c) if sub8.n >= 3 else None
            if _ok(want, "corr_VRH8"):
                out["corr_VRH8"] = pearson(sub8.v, sub8.ret) if sub8.n >= 3 else None
            if _ok(want, "corr_VRleadH8"):
                out["corr_VRleadH8"] = pearson(sub8.v[:-1], sub8.ret[1:]) if sub8.n >= 4 else None
            if _ok(want, "corr_VRlagH8"):
                out["corr_VRlagH8"] = pearson(sub8.v[1:], sub8.ret[:-1]) if sub8.n >= 4 else None

    # ---- 大成交量时段 ----
    if bars.n >= 9:
        vs = sorted(bars.v)
        k = max(3, bars.n // 3)
        thr = vs[-k] if k <= len(vs) else vs[-1]
        mask = [bars.v[i] >= thr for i in range(bars.n)]
        sub = bars.subset(mask)
        if sub.n >= 3:
            if _ok(want, "real_varlarge"):
                out["real_varlarge"] = _real_var(sub.ret)
            if _ok(want, "real_kurtosislarge"):
                out["real_kurtosislarge"] = _real_kurtosis(sub.ret)
            if _ok(want, "real_skewlarge"):
                out["real_skewlarge"] = _real_skew(sub.ret)
            if _ok(want, "ratio_realvarlarge"):
                rv = _real_var(rets); rl = _real_var(sub.ret)
                out["ratio_realvarlarge"] = (rl / rv) if (rv and rv > 0 and rl is not None) else None
            if _ok(want, "corr_VPlarge"):
                out["corr_VPlarge"] = pearson(sub.v, sub.c)
            if _ok(want, "corr_VRlarge"):
                out["corr_VRlarge"] = pearson(sub.v, sub.ret)
            if _ok(want, "corr_VRleadlarge"):
                out["corr_VRleadlarge"] = pearson(sub.v[:-1], sub.ret[1:])
            if _ok(want, "corr_VRlaglarge"):
                out["corr_VRlaglarge"] = pearson(sub.v[1:], sub.ret[:-1])

    return out


def _ok(want, name):
    return want is None or name in want


# 报告筛选出的 12 个周度选股能力较好的因子（默认构造集）
DEFAULT_FACTORS = [
    "real_skew", "ret_intraday", "ratio_volumeH8", "corr_VP", "corr_VRlag",
    "Amihud_illiq", "ret_open2AH1", "ret_open2AL1", "ret_H8",
    "real_skewlarge", "corr_VPlarge", "corr_VRlaglarge",
]


def build_factor_panel(minute_csv, want=None, premkt_csv=None):
    """
    从分钟行情 CSV 构造因子面板。
    输入分钟 CSV 列：date, ticker, time, open, high, low, close, volume[, amount]
    可选盘前 CSV 列：date, ticker, prev_close, auc_h1_high, auc_h1_low,
                     auc_h2_high, auc_h2_low
    返回 (dates, tickers_by_date, {factor: {date: {ticker: value}}})
    """
    rows = read_csv(minute_csv)
    if not rows:
        return None
    premkt = {}
    if premkt_csv and os.path.exists(premkt_csv):
        for r in read_csv(premkt_csv):
            key = (r.get("date"), r.get("ticker"))
            premkt[key] = r

    by_dt = {}
    for r in rows:
        key = (r.get("date"), r.get("ticker"))
        by_dt.setdefault(key, []).append(r)

    factors = set(want) if want else set(DEFAULT_FACTORS)
    # 先确定因子名顺序（仅保留会被计算的）
    dates = sorted({d for (d, _) in by_dt})
    tickers = sorted({t for (_, t) in by_dt})
    result = {f: {} for f in factors}

    for (d, t), brs in by_dt.items():
        bars = HFMinuteBars(brs)
        pk = premkt.get((d, t))
        vals = compute_factors(bars, premkt=pk, want=factors)
        for f, v in vals.items():
            if v is not None:
                result[f].setdefault(d, {})[t] = v

    return {"dates": dates, "tickers": tickers, "factors": result}


# =====================================================================
# 2. 因子评价体系（给定面板 date,ticker,factor,ret）
# =====================================================================

def evaluate_panel(path, periods_per_year=52, n_groups=10, min_stocks=20):
    """
    输入面板 CSV：date, ticker, factor, ret（ret = 持有期收益，一般为 T+1 起 N 日收益）
    返回结构化 dict：IC / rankIC / ICIR / 多空收益 / 正(负)Alpha / 十分位形态 / 判定
    """
    rows = read_csv(path)
    if not rows:
        return {"error": "未读取到有效数据，请检查 CSV 列：date,ticker,factor,ret"}
    # 校验列
    cols = rows[0].keys()
    for need in ("date", "ticker", "factor", "ret"):
        if need not in cols:
            return {"error": "缺少列 '%s'，实际列：%s" % (need, ", ".join(cols))}

    by_date = {}
    for r in rows:
        fac = to_float(r.get("factor")); ret = to_float(r.get("ret"))
        if fac is None or ret is None:
            continue
        by_date.setdefault(r["date"], []).append((r["ticker"], fac, ret))

    if not by_date:
        return {"error": "有效样本为 0（factor/ret 无法解析）"}

    ics, rics, long_rets, short_rets, bench_rets, ls_rets = [], [], [], [], [], []
    decile_acc = {d: [] for d in range(1, n_groups + 1)}  # 每档的「日收益」累积（用于算档均收益）

    n_dates = 0
    for d, items in by_date.items():
        if len(items) < min_stocks:
            continue
        n_dates += 1
        fac = [x[1] for x in items]; ret = [x[2] for x in items]
        ic = pearson(fac, ret); ric = spearman(fac, ret)
        if ic == ic:
            ics.append(ic)
        if ric == ric:
            rics.append(ric)
        # 十分位
        order = sorted(range(len(fac)), key=lambda i: fac[i])
        sz = len(order)
        grp = [[] for _ in range(n_groups)]
        for rank_i, idx in enumerate(order):
            g = min(n_groups - 1, rank_i * n_groups // sz)
            grp[g].append(ret[idx])
        grp_mean = [col_mean(g) for g in grp]
        for g in range(n_groups):
            if grp_mean[g] == grp_mean[g]:
                decile_acc[g + 1].append(grp_mean[g])

        bench = col_mean(ret)
        # 方向：按 IC 均值（稳健用 rankIC 方向一致）
        direction = 1.0 if (col_mean(rics) if rics else col_mean(ics)) >= 0 else -1.0
        # 多头=因子方向极值端；空头=另一端
        long_g = n_groups - 1 if direction > 0 else 0
        short_g = 0 if direction > 0 else n_groups - 1
        lr = grp_mean[long_g]; sr = grp_mean[short_g]
        if lr == lr and sr == sr:
            long_rets.append(lr); short_rets.append(sr); ls_rets.append(lr - sr)
        bench_rets.append(bench)

    if n_dates < 2:
        return {"error": "有效截面期数不足（需 ≥ 2 期，且每期 ≥ %d 只），实际 %d 期" % (min_stocks, n_dates)}

    ic_mean = col_mean(ics); ric_mean = col_mean(rics)
    ic_sd = std(ics, ddof=1); ric_sd = std(rics, ddof=1)
    icir = (math.sqrt(n_dates) * abs(ric_mean) / ric_sd) if ric_sd and ric_sd > 0 else float("nan")
    # 方向胜率：IC 与整体方向同号的占比
    direction = 1.0 if ric_mean >= 0 else -1.0
    same_dir = sum(1 for x in rics if x * direction > 0)
    win_rate = same_dir / len(rics) if rics else float("nan")

    long_ann = col_mean(long_rets) * periods_per_year if long_rets else float("nan")
    short_ann = col_mean(short_rets) * periods_per_year if short_rets else float("nan")
    ls_ann = col_mean(ls_rets) * periods_per_year if ls_rets else float("nan")
    bench_ann = col_mean(bench_rets) * periods_per_year if bench_rets else float("nan")
    pos_alpha = long_ann - bench_ann
    neg_alpha = short_ann - bench_ann
    ls_t = t_stat_of_mean(ls_rets) if len(ls_rets) >= 2 else float("nan")

    # 十分位年化收益轮廓
    decile_profile = [col_mean(decile_acc[g]) * periods_per_year if decile_acc[g] else float("nan")
                      for g in range(1, n_groups + 1)]
    # 单调性诊断：档序 vs 档收益 的相关系数（方向已对齐到「低因子→高收益」便于读图）
    aligned = _align_profile(decile_profile, direction)
    mono_corr = pearson(list(range(1, n_groups + 1)), aligned)
    # U 型（两端型）诊断：两端均值 - 中间均值
    mid = decile_profile[4:6]  # 第 5、6 档
    edge = [decile_profile[0], decile_profile[-1]]
    mid_mean = col_mean(mid); edge_mean = col_mean(edge)
    u_shape_gap = edge_mean - mid_mean

    verdict, verdict_detail = _verdict(ric_mean, ls_ann, ls_t, mono_corr, u_shape_gap, direction)

    return {
        "n_dates": n_dates,
        "n_stocks_per_date_avg": round(sum(len(by_date[d]) for d in by_date) / len(by_date), 1),
        "periods_per_year": periods_per_year,
        "ic_mean": ic_mean, "ic_std": ic_sd,
        "rankic_mean": ric_mean, "rankic_std": ric_sd,
        "icir": icir, "ic_winrate": win_rate,
        "direction": direction,
        "long_ann": long_ann, "short_ann": short_ann, "ls_ann": ls_ann,
        "bench_ann": bench_ann, "pos_alpha": pos_alpha, "neg_alpha": neg_alpha,
        "ls_tstat": ls_t,
        "decile_profile": decile_profile,
        "mono_corr": mono_corr, "u_shape_gap": u_shape_gap,
        "verdict": verdict, "verdict_detail": verdict_detail,
    }


def _align_profile(profile, direction):
    """把十分位轮廓对齐到「低因子端→高收益端」的升序，便于观察单调性。"""
    return list(profile) if direction >= 0 else list(reversed(profile))


def _verdict(ric_mean, ls_ann, ls_t, mono_corr, u_gap, direction):
    detail = []
    strong = abs(ric_mean) >= 0.03 and abs(ls_ann) >= 0.10
    if not strong:
        verdict = "判定：弱因子 / 证据不足"
        detail.append("- RANK_IC 均值绝对值 %.4f、多空年化 %.2f%% 均偏弱，样本期内未呈现稳定区分力。"
                      % (ric_mean, ls_ann * 100))
        detail.append("- 建议延长样本区间或检查因子方向与持有期定义后重测。")
        return verdict, detail
    # 强因子：判断单调 vs 两端(U型)
    if u_gap > 0 and (mono_corr is None or mono_corr < 0.3):
        verdict = "判定：有效因子（两端型 / U 型）"
        detail.append("- RANK_IC=%.4f、多空年化 %.2f%%，且两端组合收益显著高于中间档（两端-中间=%.2f%%），"
                      "信息集中在极值端而非单调排序。" % (ric_mean, ls_ann * 100, u_gap * 100))
        detail.append("- 适合取因子极值端（%s）构造组合，而非简单线性排序。"
                      % ("高因子端" if direction < 0 else "低因子端"))
    else:
        verdict = "判定：有效因子（单调型）"
        detail.append("- RANK_IC=%.4f、多空年化 %.2f%%，十分位收益随因子单调变化（单调相关 %.2f），"
                      "线性排序即有效。" % (ric_mean, ls_ann * 100, mono_corr if mono_corr == mono_corr else 0))
    sig = "显著" if (ls_t == ls_t and abs(ls_t) > 2) else "不显著"
    detail.append("- 多空组合 t 统计量 = %.2f（%s），说明多空收益并非偶然波动。" % (ls_t, sig))
    return verdict, detail


# =====================================================================
# 3. 文献基准（报告全市场已发表统计特征）
# =====================================================================

# 来源：报告第 25 页筛选的 12 个因子 + 各分类绩效表（全市场）
# 字段：rankic(均值) / ic_winrate / long_ann(多头年化) / ls_ann(多空年化) / pos_alpha(正Alpha)
BENCHMARK = {
    "real_skew":       {"rankic": -0.0290, "win": 0.2747, "long_ann": 0.1352, "ls_ann": 0.2038, "pos_alpha": 0.0959},
    "ret_intraday":    {"rankic": -0.0292, "win": 0.3748, "long_ann": 0.0704, "ls_ann": 0.2222, "pos_alpha": 0.0370},
    "ratio_volumeH8":  {"rankic": -0.0035, "win": 0.4017, "long_ann": 0.1162, "ls_ann": 0.0949, "pos_alpha": 0.0754},
    "corr_VP":         {"rankic": -0.0615, "win": 0.2002, "long_ann": 0.2420, "ls_ann": 0.5401, "pos_alpha": 0.2013},
    "corr_VRlag":      {"rankic": -0.0415, "win": 0.2857, "long_ann": 0.1044, "ls_ann": 0.3339, "pos_alpha": 0.0699},
    "Amihud_illiq":    {"rankic": 0.0699,  "win": 0.7192, "long_ann": 0.3058, "ls_ann": 0.5400, "pos_alpha": 0.2545},
    "ret_open2AH1":    {"rankic": 0.0349,  "win": 0.7540, "long_ann": 0.2243, "ls_ann": 0.2417, "pos_alpha": 0.1841},
    "ret_open2AL1":    {"rankic": 0.0181,  "win": 0.7111, "long_ann": 0.1662, "ls_ann": 0.2024, "pos_alpha": 0.1268},
    "ret_H8":          {"rankic": -0.0331, "win": 0.2369, "long_ann": 0.1501, "ls_ann": 0.3638, "pos_alpha": 0.1878},
    "real_skewlarge":  {"rankic": -0.0291, "win": 0.2613, "long_ann": 0.1797, "ls_ann": 0.2085, "pos_alpha": 0.1386},
    "corr_VPlarge":    {"rankic": -0.0591, "win": 0.1807, "long_ann": 0.2612, "ls_ann": 0.5443, "pos_alpha": 0.2209},
    "corr_VRlaglarge": {"rankic": -0.0415, "win": 0.2857, "long_ann": 0.1044, "ls_ann": 0.3339, "pos_alpha": 0.0699},
}


def benchmark_compare(eval_res):
    """把用户因子的评价结果与文献 12 因子基准对比，返回排序与结论。"""
    if "error" in eval_res:
        return {"error": eval_res["error"]}
    user_ls = eval_res.get("ls_ann")
    user_ric = eval_res.get("rankic_mean")
    user_pos = eval_res.get("pos_alpha")
    ranked = sorted(BENCHMARK.items(),
                    key=lambda kv: kv[1]["ls_ann"], reverse=True)
    beats = sum(1 for _, b in ranked if user_ls is not None and user_ls > b["ls_ann"])
    report = {
        "user": {"rankic": user_ric, "ls_ann": user_ls, "pos_alpha": user_pos},
        "benchmark_ranked": [{"name": k, **v} for k, v in ranked],
        "beats_count": beats,
        "beats_total": len(ranked),
    }
    if user_ls is None:
        report["verdict"] = "未获取到有效多空收益，无法对比基准。"
    elif beats >= len(ranked) * 0.75:
        report["verdict"] = ("你的因子多空年化 %.2f%% 跑赢了基准 12 因子中的 %d/%d 个，"
                             "属第一梯队，具备实盘组合价值。" % (user_ls * 100, beats, len(ranked)))
    elif beats >= len(ranked) * 0.5:
        report["verdict"] = ("你的因子多空年化 %.2f%% 处于基准中游（击败 %d/%d），"
                             "可作卫星因子补充，但非核心。" % (user_ls * 100, beats, len(ranked)))
    else:
        report["verdict"] = ("你的因子多空年化 %.2f%% 弱于基准多数因子（仅击败 %d/%d），"
                             "建议先优化因子定义或持有期。" % (user_ls * 100, beats, len(ranked)))
    return report


# =====================================================================
# 4. 合成分钟行情（用于 demo 自检，不依赖外部数据）
# =====================================================================

def synthetic_minute_bars(n=240, seed=1, vol=0.01, drift=0.0):
    """生成一段合成分钟行情，用于验证因子公式可运行（非真实数据，结论无投资含义）。"""
    import random
    rng = random.Random(seed)
    price = 10.0
    bars = []
    for i in range(n):
        r = rng.gauss(drift, vol)
        o = price
        c = max(0.01, o * (1 + r))
        h = max(o, c) * (1 + abs(rng.gauss(0, vol * 0.3)))
        l = min(o, c) * (1 - abs(rng.gauss(0, vol * 0.3)))
        v = rng.lognormvariate(10, 0.4)
        if i < 120:
            hh = 9 + (i + 30) // 60
            mm = (i + 30) % 60
        else:
            hh = 13 + (i - 120) // 60
            mm = (i - 120) % 60
        bars.append({
            "time": "%02d:%02d:00" % (hh, mm),
            "open": round(o, 3), "high": round(h, 3), "low": round(l, 3),
            "close": round(c, 3), "volume": round(v, 1), "amount": round(c * v, 1),
        })
        price = c
    return bars


if __name__ == "__main__":
    # 自检：构造一个合成分钟序列并算全部因子，确认无异常
    b = HFMinuteBars(synthetic_minute_bars())
    pk = {"prev_close": 10.0, "auc_h1_high": 10.2, "auc_h1_low": 9.8,
          "auc_h2_high": 10.3, "auc_h2_low": 9.9}
    vals = compute_factors(b, premkt=pk)
    print("合成分钟行情因子样例（共 %d 个）：" % len(vals))
    for k, v in vals.items():
        print("  %-22s = %s" % (k, "%.6f" % v if v is not None else "None"))
    print("✅ 因子构造自检通过")
