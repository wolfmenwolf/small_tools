
# -*- coding: utf-8 -*-
# =====================================================================
# 注册链接（点击即可访问）
# https://www.mitkzrhvxpw.net/join/XS5YSQKP
# https://partner.bitget.store/bg/VZWAS7
# =====================================================================
""" 巴芒 × 三贤 · 双引擎融合选股脚本 v3.1 ===================================================================== Dual-Engine Fusion Scanner 把两份独立的选股脚本「取长补短、有机组合」，并接入仓位计算器： 引擎A（价值择时轨） <- 原『巴芒双轨 · 价值择时扫描器 v2.6』 四维评分：护城河 35 + 估值 30 + 安全边际 15 + 技术 20 = 100 交易价位：内在价值折扣 / 前日低-位置偏移 / 均线回踩；ATR 止损；R/ATR 分档止盈 引擎B（双轨共振轨） <- 原『巴菲特×芒格×利弗莫尔 三贤组合扫描器 v1.7』 巴芒两把锁（质量锁 + 估值锁）+ 利弗莫尔严格择时 （周线金叉 / 日线金叉 / 加速确认 / 回踩缩量 / 关键点 / 盈亏比 >= 1.33） 状态机：buy / wait / tech_only / watch / excluded 联合评分：巴芒分×0.70 + 利弗莫尔分×0.25 + 盈亏比加成 仓位层（执行） <- 原『仓位计算器 position_sizer v1.2』 固定分数 + 半凯利 + 半仓约束 → 建议手数 融合规则（本脚本「取长补短」的核心）： 1) 两引擎各自独立运行，各自产出 TOP3；各自的最优解记为 A1 / B1。 2) 新 TOP3 = [A1, B1]（保留两份最优解）+ 融合评分最高的第三支 （第三支从 A组TOP3 ∪ B组TOP3 去重后、排除 A1/B1 的剩余标的里选）。 3) 新最优解 = 新 TOP3 中「融合评分」最高者。 融合评分 = 0.5 × 引擎A归一得分 + 0.5 × 引擎B归一得分 + 利弗莫尔信号加成(0.05)。 数据源（自动降级，保证在无 baostock 的环境也能跑通）： 1) baostock（前复权日线 + 季频财务）——保留原脚本依赖 2) HTTP 备用源：新浪日线 + 东财财务主要指标 + 东财公司概况 本版修订（在保留两原脚本评分/阈值/状态机不变的前提下）： 1) 统一财务单位：ROE / 毛利率 / 净利率 / 资产负债率一律归一到「百分数」。 原『三贤』脚本把 baostock 的小数原样存进字段、却用百分数阈值比较，属单位缺陷，此处已修正。 2) HTTP 源每股收益由「报告期累计」改为「TTM 推算」： TTM = 最近报告期累计 + 上一完整财年 - 去年同期累计，与 baostock 的 epsTTM 口径一致。 3) 引擎A买入价标签与实际成交价一致：被宏观地板价上抬时标注「价格纪律」而非「内在价值N折」。 4) 引擎A剔除原因与异常照实写入报告（不再静默吞掉），便于定位数据问题。 5) 新增 --selftest：离线校验买入/止损/止盈不变量、评分上界、融合规则与仓位上限。 6) 清理未用导入与死代码；--no-sleep 节流真正生效。 7) 修复「第一止盈 = 第二止盈」缺陷：原引擎A 的 ATR 分档两档只差 1×ATR，ATR 极小 （如 0.007 元）或股价较高时，四舍五入到两位小数会把两档抹成同一个值；另有约一成的 样本两档间距不足 2%。现改为**统一分档止盈口径**：以「每股风险 R = 买入价 - 止损价」 锁定盈亏比，用 ATR 自适应波动率，内在价值仅作封顶，并对两档强制保留 ≥ max(1×ATR, 3%×买入价) 的间距；引擎B 同步改为同口径（+8%/+15% 降级为其下限）。 两档减仓比例亦区分（各 33%，余 34% 走移动止盈），杜绝两档语义重合。 8) 把引擎A「已算出却被丢弃」的两条警示接回报告（仅新增输出，不改评分/阈值/价位）： · 关键点警示（现价距52周高点 ≥95% 时提示「已到关键点」）——取『亢龙有悔』之意； · 芒格软性提示（未构成否决的 ⚠️ 项：净利润≤0、资产负债率偏高、毛利率下滑等）。 二者原本只写进结果字典、从未在报告中呈现，属信息丢失。 9) 新增【大盘预警层】：杰西·利弗莫尔关键点 × MACD(12,26,9) × EMA(12,26)，日线 / 周线共振判断； 命中「即将大跌」时弹出 cmd 提示框（20 秒自动关闭），并在【结论】下方追加【空仓告警】与原因， 不影响【结论】与其它显示。 10) 修复利弗莫尔「关键点破位」信号缺陷：原实现把当日 low 也算进近 N 日区间，而「收盘 < 区间 最低」对同一根 K 线恒为假，导致破位信号永不触发（死代码）；现改为以前 N 个交易日（不含当日） 的最低价为支撑位（_prior_low），并补入「高位滞涨后大斜率破位」离线回归用例。 ⚠️ 仅供学习参考，不构成任何投资建议。 """

import os
import sys
import math
import time
import json
import argparse
import subprocess
import tempfile
import threading
import urllib.request
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

if sys.version_info < (3, 8):
    print("需要 Python 3.8+")
    sys.exit(1)

import pandas as pd  # noqa: E402

# baostock 为可选依赖（缺失或登录失败时自动走 HTTP 备用源）
try:
    import baostock as bs
    _HAS_BS = True
except Exception:
    bs = None
    _HAS_BS = False


# =====================================================================
# 一、配置：股票池（合并两份原脚本，去重）
# =====================================================================
A_STOCK_POOL = [
    "601398", "601288", "601988", "601939", "601818",
    "600016", "601328", "600000", "000001", "600015",
    "601668", "601390", "601186", "601868", "600170", "600039", "002761",
    "600157", "600010", "600028", "601857", "601899", "600019",
    "601225", "600188", "601088", "600726", "601016", "600307",
    "000725", "000063", "002475", "000100", "002456", "000021",
    "002281", "000981", "002077",
    "600887", "600900", "600030", "601166", "000333", "000858",
    "600276", "002714", "000876", "600598", "600518",
    "601012", "002460", "600438", "300750", "002594",
    "000002", "600048", "601601", "601318", "600009", "601111",
    "601006", "600011", "600886", "601816",
    "600227", "600409", "000707", "600727", "603077",
    "600293", "600816", "600231", "000407", "000601", "600558",
    "002086", "002578", "002178", "600094", "000042", "600322",
    "600708", "600383", "600162", "000090",
]

BUFFETT_POOL = [
    "600887", "000858", "000568", "600519", "600600", "600276", "000333", "000651",
    "600690", "603288", "000895", "600436", "000538", "600085",
    "601398", "601288", "601988", "601939", "600016", "601328", "600000", "000001",
    "600036", "601318", "601166",
    "600900", "600886", "600011", "600028", "601857", "601088", "601225",
    "601668", "601390", "601186", "600019", "600031",
    "000063", "002415", "002475", "000725",
    "601006", "600009", "000002", "600048",
]

LIVERMORE_POOL = [
    "sh.601398", "sh.601288", "sh.601988", "sh.601939", "sh.601818",
    "sh.600016", "sh.601328", "sh.600000", "sz.000001", "sh.600015",
    "sh.601668", "sh.601390", "sh.601186", "sh.601868", "sh.600170", "sh.600039", "sz.002761",
    "sh.600157", "sh.600010", "sh.600028", "sh.601857", "sh.601899", "sh.600019",
    "sh.601225", "sh.600188", "sh.601088", "sh.600726", "sh.601016", "sh.600307",
    "sz.000725", "sz.000063", "sz.002475", "sz.000100", "sz.002456", "sz.000021",
    "sz.002281", "sz.000981", "sz.002077",
    "sh.600887", "sh.600900", "sh.600030", "sh.601166", "sz.000333", "sz.000858",
    "sh.600276", "sz.002714", "sz.000876", "sh.600598", "sh.600518",
    "sh.601012", "sz.002460", "sh.600438", "sz.300750", "sz.002594",
    "sz.000002", "sh.600048", "sh.601601", "sh.601318", "sh.600009", "sh.601111",
    "sh.601006", "sh.600011", "sh.600886", "sh.601816",
    "sh.600227", "sh.600409", "sz.000707", "sh.600727", "sh.603077",
    "sh.600293", "sh.600816", "sh.600231", "sz.000407", "sz.000601", "sh.600558",
    "sz.002086", "sz.002578", "sz.002178", "sh.600094", "sz.000042", "sh.600322",
    "sh.600708", "sh.600383", "sh.600162", "sz.000090",
]


def _normalize(code: str) -> str:
    code = str(code).strip().lower()
    for p in ("sh.", "sz.", "bj."):
        if code.startswith(p):
            code = code[len(p):]
            break
    # 兼容腾讯无点前缀：sz000001 / sh600000 / bj430047
    if len(code) > 6 and code[:2] in ("sh", "sz", "bj") and code[2:].isdigit():
        code = code[2:]
    return code


ALL_CODES: List[str] = sorted(set(
    [_normalize(c) for c in A_STOCK_POOL]
    + [_normalize(c) for c in BUFFETT_POOL]
    + [_normalize(c) for c in LIVERMORE_POOL]
))

# ---- 财务 / 价值阈值 ----
FINANCIAL_YEARS = 5
MIN_ROE = 12.0
EXCELLENT_ROE = 15.0
MIN_GROSS_MARGIN = 20.0
MAX_LIABILITY = 65.0
MIN_CFO_TO_NP = 0.8
MIN_LISTED_YEARS = 5            # 引擎A 上市年限
MIN_LISTED_YEARS_B = 2          # 引擎B 上市年限
MIN_SAFETY_MARGIN = 0.30
MIN_PRICE = 1.0
MAX_PRICE = 3000.0
MIN_KLINE = 60

# 引擎B 芒格阈值
MAX_LIABILITY_VETO = 85.0
MAX_LIABILITY_WARN = 75.0
MAX_LIABILITY_FINANCIAL = 93.0
MAX_LIABILITY_UNKNOWN_INDUSTRY = 92.0
MIN_ROE_VETO = 5.0
MIN_GROSS_MARGIN_VETO = 6.0
FINANCIAL_KEYWORDS = ("银行", "保险", "证券", "金融", "资本市场", "多元金融", "信托")

# ---- 技术指标参数 ----
MA_SHORT, MA_MID, MA_LONG = 5, 10, 20
MACD_FAST, MACD_SLOW, MACD_SIGNAL = 12, 26, 9
RSI_PERIOD = 14
BOLL_PERIOD, BOLL_STD = 20, 2.0
ATR_PERIOD = 14
LOOKBACK_LOW = 20
EMA_FAST, EMA_SLOW = 12, 26
ENTANGLE_THRESHOLD = 0.003
STEP = 0.01
MARKET_CLOSE_HOUR = 15
LIVERMORE_KEY_POINT_RATIO = 0.95

# ---- 大盘预警参数（杰西·利弗莫尔 × MACD(12,26,9) × EMA(12,26)，日线/周线共振）----
MARKET_INDEXES = [("上证综指", "sh.000001"), ("沪深300", "sh.000300")]
MARKET_ALERT_ENABLE = True
MARKET_ALERT_SCORE = 10          # 达到该预警分且日/周线同时偏空 -> 判定"即将大跌"并弹窗
MARKET_WARN_SCORE = 6            # 中度预警（提示减仓，不弹窗）
MARKET_SEVERE_SCORE = 14         # 高度预警
MARKET_POPUP_TIMEOUT = 20        # cmd 弹窗自动关闭秒数（题目要求 20 秒）
MARKET_KLINE_N = 400             # 大盘日线取样根数（周线由日线聚合）
MARKET_LOOKBACK_LOW = 20         # 利弗莫尔「关键点」：近 20 日低点
MARKET_LOOKBACK_MID = 60         # 利弗莫尔「关键点」：近 60 日低点（前低/重要支撑）
MARKET_DRAWDOWN_MID = 0.20       # 距 52 周高点回撤 20% -> 趋势受损
MARKET_DRAWDOWN_DEEP = 0.30      # 距 52 周高点回撤 30% -> 趋势破坏
MARKET_VOL_SURGE = 1.30          # 破位放量倍数（近 3 日均量 / 前 20 日均量）
MARKET_DEAD_CROSS_DAYS = 5       # MACD 死叉发生在最近 N 根内 -> 视为"刚死叉"

# ---- 打分权重（引擎A）----
W_QUALITY = 35
W_VALUATION = 30
W_SAFETY = 15
W_TECHNICAL = 20
SCORE_STRONG_BUY = 75
SCORE_BUY = 60
SCORE_WATCH = 50

# ---- 引擎B 参数 ----
SCORE_STRONG_BUY_B = 65
SCORE_BUY_B = 48
SCORE_WATCH_B = 40
VALUE_QUALITY_LOCK = 14
VALUE_SAFETY_TOLERANCE = -0.15
VALUE_VSCORE_LOCK = 6

WEEKLY_EMA_FAST, WEEKLY_EMA_SLOW = 12, 26
DAILY_EMA_FAST, DAILY_EMA_SLOW = 20, 60
ENTRY_BAND = 0.03
STOP_PCT = 0.05
FIRST_TP_PCT = 0.08
SECOND_TP_PCT = 0.15
MIN_TURNOVER = 30_000_000
WEEKLY_LOOKBACK_DAYS = 500
DAILY_LOOKBACK_DAYS = 300
ZIGZAG_THRESHOLD = 0.05
DOUBLE_TOLERANCE = 0.03
DOUBLE_LOOKBACK = 60
RECENT_LOW_LOOKBACK = 20
VOLUME_SHRINK_MULT = 0.80
VOLUME_SHORT_DAYS = 3
VOLUME_LONG_DAYS = 20
STOP_BUFFER = 0.01
MAX_STOP_PCT = 0.06
MIN_STOP_PCT = 0.02
TREND_ACCEL_WEEKLY = 4
TREND_ACCEL_DAILY = 5
TIME_STOP_DAYS = 10
MOVE_TP_TRAILING_PCT = 0.03
ESTIMATE_DISCOUNT = 0.98

# ---- 分档止盈参数（两引擎同口径：R 倍数 + ATR 自适应 + 最小涨幅 + 强制间距）----
# 设计要点：以「每股风险 R = 买入价 - 止损价」为标尺锁定盈亏比，用 ATR 自适应波动率，
# 内在价值仅作封顶；两档之间强制保留实质间距，杜绝「第一止盈 = 第二止盈」或几乎重合。
TP_R1, TP_R2 = 2.0, 3.5                 # 引擎A：第一/第二止盈的目标盈亏比
TP_ATR1, TP_ATR2 = 1.5, 3.0             # 引擎A：第一/第二止盈的 ATR 下限（倍数）
TP_MIN_GAIN1, TP_MIN_GAIN2 = 0.05, 0.10  # 引擎A：第一/第二止盈的最小涨幅
TP_GAP_ATR, TP_GAP_PCT = 1.0, 0.03       # 两档最小间距（ATR 倍数 / 买入价比例）
TP_B_R1, TP_B_R2 = 1.5, 3.5              # 引擎B：第一/第二止盈的盈亏比下限
TP_B_ATR1, TP_B_ATR2 = 1.0, 2.5          # 引擎B：第一/第二止盈的 ATR 下限（倍数）
ATR_FALLBACK_PCT = 0.02                  # ATR 缺失时，按买入价的 2% 作为波动单位兜底

# ---- 宏观闸门（三档执行参数，两引擎各持一套）----
MACRO_ENABLE = True
MACRO_TIER_ON = 3
MACRO_TIER_OFF = -3

MACRO_PROFILE_A = {
    "RISK_ON":  {"discount": 0.75, "stop_atr": 1.8, "position": 60,
                 "buy_floor": 0.93, "stop_ratio": 0.88},
    "NEUTRAL":  {"discount": 0.70, "stop_atr": 1.5, "position": 40,
                 "buy_floor": 0.90, "stop_ratio": 0.90},
    "RISK_OFF": {"discount": 0.60, "stop_atr": 1.2, "position": 20,
                 "buy_floor": 0.87, "stop_ratio": 0.92},
}
MACRO_PROFILE_B = {
    "RISK_ON":  {"discount": 0.75, "zone_low": 0.65, "stop_cap": 0.060,
                 "stop_floor": 0.055, "position": 40},
    "NEUTRAL":  {"discount": 0.70, "zone_low": 0.60, "stop_cap": 0.060,
                 "stop_floor": 0.050, "position": 20},
    "RISK_OFF": {"discount": 0.60, "zone_low": 0.50, "stop_cap": 0.035,
                 "stop_floor": 0.040, "position": 10},
}

CHINA_MACRO = {
    "asof":     "2026-11",
    "lpr1_now": 3.00, "lpr1_prev": 3.00,
    "lpr5_now": 3.50, "lpr5_prev": 3.50,
    "pmi_now": 49.4,  "pmi_prev": 49.3,
    "cpi_now": 0.6,   "cpi_prev": 0.7,
}
US_RATE_BAND = {"low": 4.00, "high": 4.25, "prev_low": 3.75, "prev_high": 4.00}
US_RATE_OVERRIDE = "hike"
US10Y_LOW, US10Y_HIGH = 4.0, 4.8
CN_CPI_LOW, CN_CPI_HIGH = 0.0, 3.0
US_CPI_LOW, US_CPI_HIGH = 2.5, 3.5


# =====================================================================
# 二、基础工具
# =====================================================================
def _pf(v) -> Optional[float]:
    if v is None or v == "" or v == "None":
        return None
    try:
        f = float(v)
        return None if f != f else f
    except (TypeError, ValueError):
        return None


def _round2(v: Optional[float]) -> Optional[float]:
    if v is None or v != v:
        return None
    return round(float(v), 2)


def _safe_div(a, b) -> Optional[float]:
    x, y = _pf(a), _pf(b)
    if x is None or y is None or y == 0:
        return None
    return x / y


def _floor_step(v: float, step: float = STEP) -> float:
    if v is None or v <= 0:
        return v
    return round(math.floor(v / step + 1e-9) * step, 4)


def calc_two_tier_tp(buy: float, stop: Optional[float], atr: Optional[float], iv: Optional[float], r1: float = TP_R1, r2: float = TP_R2, atr1: float = TP_ATR1, atr2: float = TP_ATR2, min_gain1: float = TP_MIN_GAIN1, min_gain2: float = TP_MIN_GAIN2, gap_atr: float = TP_GAP_ATR, gap_pct: float = TP_GAP_PCT ) -> Tuple[Optional[float], Optional[float], str]:
    """统一分档止盈（两引擎共用）。 标尺：R = 买入价 - 止损价（每股风险），U = ATR（缺失时按买入价 2% 兜底）。 · 第一止盈 = 买入价 + max(r1×R, atr1×U, min_gain1×买入价) —— 锁定盈亏比 r1，波动率与最小涨幅取更宽者 · 第二止盈 = 买入价 + max(r2×R, atr2×U, min_gain2×买入价, 1.6×第一档幅度) · 内在价值封顶：仅当内在价值高于第一止盈、且上行空间足以容纳完整阶梯时，第二止盈不越过内在价值 · 间距保护：第二止盈与第一止盈至少相距 max(gap_atr×U, gap_pct×买入价)，两档永不相等或重合 返回 (第一止盈, 第二止盈, 方法说明)。 """
    if buy is None or buy <= 0:
        return (None, None, "价格缺失")
    risk = (buy - stop) if (stop is not None and 0 < stop < buy) else buy * min_gain1
    u = atr if (atr is not None and atr > 0) else buy * ATR_FALLBACK_PCT
    gap = max(gap_atr * u, gap_pct * buy)                 # 两档最小间距
    g1 = max(r1 * risk, atr1 * u, min_gain1 * buy)        # 第一档涨幅
    g2 = max(r2 * risk, atr2 * u, min_gain2 * buy, 1.6 * g1)  # 第二档涨幅
    capped = False
    if iv is not None and iv > buy:
        room = iv - buy
        if room >= g1 + gap:                              # 上行空间足以容纳完整阶梯时才封顶
            g2 = min(g2, room)
            capped = True
    if g2 - g1 < gap:                                     # 间距保护
        g2 = g1 + gap
    # 按「分」取整，并再次确保两档不相重合（取整可能把微小间距抹平）
    c1 = int(round((buy + g1) * 100.0))
    c2 = int(round((buy + g2) * 100.0))
    gap_cents = max(1, int(math.ceil(gap * 100.0)))
    # 低价股取整保护：按「分」取整不得把第一止盈压回买入价，至少严格高 1 分
    c1 = max(c1, int(math.floor(buy * 100.0)) + 1)
    if c2 - c1 < gap_cents:
        c2 = c1 + gap_cents
    tp1, tp2 = round(c1 / 100.0, 2), round(c2 / 100.0, 2)
    method = "R/ATR分档：止盈1 = max({:g}R, {:g}ATR, +{:g}%)；止盈2 = max({:g}R, {:g}ATR, +{:g}%，1.6×第一档)".format(
        r1, atr1, min_gain1 * 100, r2, atr2, min_gain2 * 100)
    if capped:
        method += "，内在价值封顶"
    return (tp1, tp2, method)


def _bs_code(code: str) -> str:
    code = str(code).strip()
    if code.startswith(("sh.", "sz.", "bj.")):
        return code
    if code.startswith(("6", "9")):
        return "sh.{}".format(code)
    if code.startswith(("8", "4")):
        return "bj.{}".format(code)
    return "sz.{}".format(code)


def _tcode(code: str) -> str:
    """腾讯行情接口代码：sz000001 / sh600000（无小数点）"""
    return _bs_code(code).replace(".", "")


def _secucode(code: str) -> str:
    code = _normalize(code)
    if code.startswith(("6", "9")):
        return "{}.SH".format(code)
    if code.startswith(("8", "4")):
        return "{}.BJ".format(code)
    return "{}.SZ".format(code)


def _http_get(url: str, enc: str = "utf-8", timeout: int = 10, referer: Optional[str] = None) -> Optional[str]:
    for _ in range(2):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0",
                              "Referer": referer or url})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode(enc, errors="ignore")
        except Exception:
            time.sleep(0.3)
    return None

# =====================================================================
# 三、数据层（baostock 优先，失败自动降级到 HTTP 备用源）
# =====================================================================
class DataLayer:
    def __init__(self, prefer_baostock: bool = True):
        self.use_bs = False
        self._name_map: Dict[str, str] = {}
        self._industry_map: Dict[str, str] = {}
        self._ipo_map: Dict[str, str] = {}
        self._daily_cache: Dict[str, Optional[pd.DataFrame]] = {}
        self._weekly_cache: Dict[str, Optional[pd.DataFrame]] = {}
        self._fin_cache: Dict[str, Optional[Dict]] = {}
        self._idx_cache: Dict[str, Optional[pd.DataFrame]] = {}
        self._lock = threading.Lock()
        if prefer_baostock and _HAS_BS:
            try:
                lg = bs.login()
                if lg.error_code == "0":
                    self.use_bs = True
                    print("[数据层] baostock 登录成功，使用 baostock 数据源")
                else:
                    print("[数据层] baostock 登录失败({})，降级 HTTP 备用源".format(lg.error_msg))
            except Exception as e:
                print("[数据层] baostock 异常({})，降级 HTTP 备用源".format(e))
        else:
            print("[数据层] 未启用 baostock，使用 HTTP 备用源")

    # ---------- 元数据 ----------
    def load_meta(self, codes: List[str]):
        if self.use_bs:
            self._load_meta_bs()
            return
        # HTTP：名称批量 + 概况并发逐只
        self._load_names_http(codes)
        with ThreadPoolExecutor(max_workers=6) as ex:
            list(ex.map(self._load_orginfo_http, codes))

    def _load_meta_bs(self):
        try:
            rs = bs.query_stock_basic()
            if rs.error_code == "0":
                while rs.next():
                    row = rs.get_row_data()
                    if len(row) < 6 or str(row[4]) != "1":
                        continue
                    pure = _normalize(row[0])
                    self._name_map[pure] = str(row[1])
                    if row[2] and row[2] != "None":
                        self._ipo_map[pure] = str(row[2])
        except Exception:
            pass
        try:
            rs = bs.query_stock_industry()
            if rs.error_code == "0":
                while rs.next():
                    row = rs.get_row_data()
                    if len(row) < 5:
                        continue
                    self._industry_map[_normalize(row[1])] = str(row[3])
        except Exception:
            pass

    def _load_names_http(self, codes: List[str]):
        for i in range(0, len(codes), 40):
            chunk = codes[i:i + 40]
            q = ",".join(_tcode(c) for c in chunk)
            txt = _http_get("https://hq.sinajs.cn/list={}".format(q), enc="gbk",
                            referer="https://finance.sina.com.cn")
            if not txt:
                continue
            for line in txt.strip().split("\n"):
                if "=" not in line:
                    continue
                key = line.split("=")[0].strip()
                pure = _normalize(key.split("_")[-1])
                body = line.split("=", 1)[1].strip().strip('"').strip(";").strip('"')
                name = body.split(",")[0].strip()
                if name:
                    self._name_map[pure] = name

    def _load_orginfo_http(self, code: str):
        pure = _normalize(code)
        url = ("https://datacenter.eastmoney.com/securities/api/data/v1/get?"
               "reportName=RPT_F10_BASIC_ORGINFO&columns=ALL&"
               "filter=(SECUCODE%3D%22{}%22)&pageNumber=1&pageSize=1&"
               "source=HSF10&client=PC").format(_secucode(pure))
        txt = _http_get(url)
        if not txt:
            return
        try:
            rows = (json.loads(txt).get("result") or {}).get("data") or []
            if not rows:
                return
            row = rows[0]
            ind = row.get("EM2016") or row.get("INDUSTRYCSRC1") or ""
            if ind:
                self._industry_map[pure] = str(ind)
            ld = str(row.get("LISTING_DATE") or "")
            if ld and ld[:4].isdigit():
                self._ipo_map[pure] = ld[:10]
        except Exception:
            pass

    def name_of(self, code: str) -> str:
        return self._name_map.get(_normalize(code), "")

    def industry_of(self, code: str) -> str:
        return self._industry_map.get(_normalize(code), "")

    def years_since_ipo(self, code: str) -> Optional[int]:
        ipo = self._ipo_map.get(_normalize(code))
        if not ipo:
            return None
        try:
            return (datetime.now() - datetime.strptime(ipo[:10], "%Y-%m-%d")).days // 365
        except Exception:
            return None

    # ---------- K 线 ----------
    def _drop_today(self, df: pd.DataFrame, drop_today: bool) -> pd.DataFrame:
        if drop_today and not df.empty:
            today = pd.Timestamp.now().normalize()
            if df["date"].iloc[-1].normalize() == today and datetime.now().hour < MARKET_CLOSE_HOUR:
                df = df.iloc[:-1].reset_index(drop=True)
        return df

    def fetch_daily(self, code: str, n: int = 400, drop_today: bool = True) -> Optional[pd.DataFrame]:
        key = "{}|{}".format(_normalize(code), n)
        if key in self._daily_cache:
            df = self._daily_cache[key]
            return self._drop_today(df.copy(), drop_today) if df is not None else None
        df = self._kline_bs(code, "d", n) if self.use_bs else self._kline_http(code, "day", n)
        self._daily_cache[key] = df
        return self._drop_today(df.copy(), drop_today) if df is not None else None

    def fetch_weekly(self, code: str, n: int = 120) -> Optional[pd.DataFrame]:
        key = "{}|{}".format(_normalize(code), n)
        if key in self._weekly_cache:
            return self._weekly_cache[key]
        if self.use_bs:
            df = self._kline_bs(code, "w", n)
        else:
            # 周线直接由已缓存的日线聚合，避免二次网络请求
            daily = self.fetch_daily(code, n=400, drop_today=False)
            df = self._to_weekly(daily)
        self._weekly_cache[key] = df
        return df

    def fetch_index_kline(self, symbol: str, freq: str = "day", n: int = MARKET_KLINE_N) -> Optional[pd.DataFrame]:
        """大盘指数K线（独立缓存，避免与个股代码 000001 等混淆；日/周线通用）。 · baostock 模式：query_history_k_data_plus（指数代码 sh.000001 / sh.000300 等） · HTTP 模式：新浪指数K线为主源；周线由日线聚合（与个股口径一致） """
        key = "IDX|{}|{}|{}".format(str(symbol).lower(), freq, n)
        with self._lock:
            hit = key in self._idx_cache
            cached = self._idx_cache.get(key)
        if hit:
            return None if cached is None else cached.copy()
        df = None
        if self.use_bs:
            df = self._kline_bs(symbol, "w" if freq == "week" else "d", n)
        elif freq == "week":
            daily = self._kline_sina(symbol, min(int(n * 6) + 60, 1000))
            df = self._to_weekly(daily)
        else:
            df = self._kline_sina(symbol, n)
            if df is None:
                df = self._kline_tencent(symbol, "day", n)
        with self._lock:
            self._idx_cache[key] = df
        return None if df is None else df.copy()

    def _kline_bs(self, code: str, freq: str, n: int) -> Optional[pd.DataFrame]:
        try:
            days = n * 2 if freq == "d" else int(n * 1.5) * 7
            end = datetime.now().strftime("%Y-%m-%d")
            start = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
            rs = bs.query_history_k_data_plus(
                _bs_code(code), "date,open,high,low,close,volume",
                start_date=start, end_date=end, frequency=freq, adjustflag="2")
            if rs.error_code != "0":
                return None
            rows = []
            while rs.next():
                rows.append(rs.get_row_data())
            if not rows:
                return None
            return self._build_df(rows)
        except Exception:
            return None

    def _kline_http(self, code: str, freq: str, n: int) -> Optional[pd.DataFrame]:
        """HTTP 多源：日线优先新浪、备用腾讯；周线优先腾讯、否则由日线聚合。"""
        if freq == "day":
            df = self._kline_sina(code, n)
            if df is None:
                df = self._kline_tencent(code, "day", n)
            return df
        df = self._kline_tencent(code, "week", n)
        if df is not None:
            return df
        daily = self._kline_sina(code, min(int(n * 6) + 60, 1000))
        return self._to_weekly(daily)

    def _kline_sina(self, code: str, n: int) -> Optional[pd.DataFrame]:
        url = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
               "CN_MarketData.getKLineData?symbol={}&scale=240&ma=no&datalen={}").format(
                   _tcode(code), n)
        txt = _http_get(url, referer="https://finance.sina.com.cn")
        if not txt:
            return None
        try:
            arr = json.loads(txt)
        except Exception:
            return None
        if not isinstance(arr, list) or not arr:
            return None
        rows = []
        for x in arr:
            try:
                rows.append([x["day"], x["open"], x["high"], x["low"], x["close"], x["volume"]])
            except (KeyError, TypeError):
                continue
        if not rows:
            return None
        return self._build_df(rows)

    def _kline_tencent(self, code: str, freq: str, n: int) -> Optional[pd.DataFrame]:
        tcode = _tcode(code)
        url = ("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?"
               "param={},{},,,{},qfq").format(tcode, freq, n)
        txt = _http_get(url)
        if not txt or not txt.strip().startswith("{"):
            return None
        try:
            node = json.loads(txt)["data"][tcode]
        except Exception:
            return None
        arr = node.get("qfq" + freq) or node.get(freq)
        if not arr:
            return None
        rows = []
        for r in arr:
            if len(r) < 6:
                continue
            # 腾讯顺序: [date, open, close, high, low, volume, ...]
            rows.append([r[0], r[1], r[3], r[4], r[2], r[5]])
        if not rows:
            return None
        return self._build_df(rows)

@staticmethod
    def _to_weekly(daily: Optional[pd.DataFrame]) -> Optional[pd.DataFrame]:
        if daily is None or daily.empty:
            return None
        d = daily.copy()
        d["date"] = pd.to_datetime(d["date"], errors="coerce")
        d = d.dropna(subset=["date"]).set_index("date")
        w = d.resample("W-FRI").agg({"open": "first", "high": "max", "low": "min",
                                     "close": "last", "volume": "sum"}).dropna()
        if w.empty:
            return None
        return w.reset_index()

@staticmethod
    def _build_df(rows) -> Optional[pd.DataFrame]:
        df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
        for c in ["open", "high", "low", "close", "volume"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date", "open", "high", "low", "close"]).sort_values("date")
        df = df.reset_index(drop=True)
        return df if not df.empty else None

    # ---------- 财务 ----------
    def fetch_financials(self, code: str) -> Optional[Dict]:
        pure = _normalize(code)
        if pure in self._fin_cache:
            return self._fin_cache[pure]
        fin = self._fin_bs(pure) if self.use_bs else self._fin_http(pure)
        self._fin_cache[pure] = fin
        return fin

    def _fin_bs(self, code: str) -> Optional[Dict]:
        bs_code = _bs_code(code)
        cur = datetime.now().year
        annual = []
        for y in range(cur, cur - FINANCIAL_YEARS - 3, -1):
            p = self._bs_q("profit", bs_code, y, 4)
            if not p:
                continue
            b = self._bs_q("balance", bs_code, y, 4) or {}
            c = self._bs_q("cashflow", bs_code, y, 4) or {}
            g = self._bs_q("growth", bs_code, y, 4) or {}
            rec = {
                "year": y,
                "roe": None if _pf(p.get("roeAvg")) is None else _pf(p.get("roeAvg")) * 100,
                "np_margin": None if _pf(p.get("npMargin")) is None else _pf(p.get("npMargin")) * 100,
                "gp_margin": None if _pf(p.get("gpMargin")) is None else _pf(p.get("gpMargin")) * 100,
                "eps_ttm": _pf(p.get("epsTTM")),
                "net_profit": _pf(p.get("netProfit")),
                "liability": None if _pf(b.get("liabilityToAsset")) is None else _pf(b.get("liabilityToAsset")) * 100,
                "cfo_to_np": _pf(c.get("CFOToNP")),
                "yoy_ni": _pf(g.get("YOYNI")),
            }
            if rec["roe"] is not None:
                annual.append(rec)
            if len(annual) >= FINANCIAL_YEARS:
                break
        if not annual:
            return None
        annual.sort(key=lambda x: x["year"])
        latest = None
        for q in [4, 3, 2, 1]:
            p = self._bs_q("profit", bs_code, cur, q)
            if p and _pf(p.get("roeAvg")) is not None:
                latest = {"year": cur, "quarter": q,
                          "roe": _pf(p.get("roeAvg")) * 100,
                          "np_margin": None if _pf(p.get("npMargin")) is None else _pf(p.get("npMargin")) * 100,
                          "gp_margin": None if _pf(p.get("gpMargin")) is None else _pf(p.get("gpMargin")) * 100,
                          "eps_ttm": _pf(p.get("epsTTM"))}
                break
        if latest is None:
            latest = dict(annual[-1])
        return {"annual": annual, "latest": latest}

@staticmethod
    def _bs_q(kind, bs_code, year, quarter):
        funcs = {"profit": bs.query_profit_data, "balance": bs.query_balance_data,
                 "cashflow": bs.query_cash_flow_data, "growth": bs.query_growth_data}
        try:
            rs = funcs[kind](code=bs_code, year=year, quarter=quarter)
            if rs.error_code != "0" or not rs.next():
                return None
            return dict(zip(rs.fields, rs.get_row_data()))
        except Exception:
            return None

    def _fin_http(self, code: str) -> Optional[Dict]:
        url = ("https://datacenter.eastmoney.com/securities/api/data/v1/get?"
               "reportName=RPT_F10_FINANCE_MAINFINADATA&columns=ALL&"
               "filter=(SECUCODE%3D%22{}%22)&pageNumber=1&pageSize=40&"
               "sortTypes=-1&sortColumns=REPORT_DATE&source=HSF10&client=PC").format(_secucode(code))
        txt = _http_get(url)
        if not txt:
            return None
        try:
            rows = (json.loads(txt).get("result") or {}).get("data") or []
        except Exception:
            return None
        if not rows:
            return None
        annual = []
        for r in rows:
            rd = str(r.get("REPORT_DATE") or "")
            if rd[5:10] != "12-31":
                continue
            rec = {
                "year": int(rd[:4]),
                "roe": _pf(r.get("ROEJQ")),
                "np_margin": _pf(r.get("XSJLL")),
                "gp_margin": _pf(r.get("XSMLL")),
                "eps_ttm": _pf(r.get("EPSJB")),
                "net_profit": _pf(r.get("PARENTNETPROFIT")),
                "liability": _pf(r.get("ZCFZL")),
                "cfo_to_np": _safe_div(r.get("MGJYXJJE"), r.get("EPSJB")),
                "yoy_ni": _pf(r.get("PARENTNETPROFITTZ")),
            }
            if rec["roe"] is not None:
                annual.append(rec)
        annual.sort(key=lambda x: x["year"])
        annual = annual[-FINANCIAL_YEARS:]
        if not annual:
            return None
        # 报告期 -> (年, 季) 的每股收益映射，用于推算 TTM
        qmap = {"03-31": 1, "06-30": 2, "09-30": 3, "12-31": 4}
        eps_by = {}
        for r in rows:
            rd = str(r.get("REPORT_DATE") or "")
            q = qmap.get(rd[5:10])
            if q and rd[:4].isdigit():
                e = _pf(r.get("EPSJB"))
                if e is not None:
                    eps_by[(int(rd[:4]), q)] = e
        latest = None
        for r in rows:
            rd = str(r.get("REPORT_DATE") or "")
            roe = _pf(r.get("ROEJQ"))
            if roe is None:
                continue
            latest = {"year": int(rd[:4]) if rd[:4].isdigit() else 0,
                      "quarter": qmap.get(rd[5:10], 4),
                      "roe": roe, "np_margin": _pf(r.get("XSJLL")),
                      "gp_margin": _pf(r.get("XSMLL")), "eps_ttm": _pf(r.get("EPSJB"))}
            break
        if latest is None:
            latest = dict(annual[-1])
        else:
            # TTM = 最近报告期累计 + 上一完整财年 - 去年同期累计
            cur = eps_by.get((latest["year"], latest["quarter"]))
            ttm = None
            if cur is not None:
                if latest["quarter"] == 4:
                    ttm = cur
                else:
                    fy = eps_by.get((latest["year"] - 1, 4))
                    same = eps_by.get((latest["year"] - 1, latest["quarter"]))
                    if fy is not None and same is not None:
                        ttm = cur + fy - same
            latest["eps_ttm"] = ttm if ttm is not None else annual[-1].get("eps_ttm")
        return {"annual": annual, "latest": latest}

# =====================================================================
# 四、宏观闸门（共用投票逻辑；两引擎各用各的执行档位）
# =====================================================================
_MACRO_CTX: Optional[Dict] = None


def _fred_series(series_id: str) -> Optional[List[Tuple[str, float]]]:
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}".format(series_id)
    text = _http_get(url)
    if not text:
        return None
    out = []
    for i, line in enumerate(text.splitlines()):
        if i == 0 or not line.strip():
            continue
        parts = line.split(",")
        if len(parts) < 2:
            continue
        val = parts[1].strip().strip('"')
        if val in (".", "", "NA", "N/A"):
            continue
        try:
            out.append((parts[0].strip().strip('"'), float(val)))
        except ValueError:
            continue
    return out or None


def _fred_recent(series_id: str, n: int = 20) -> Optional[List[float]]:
    s = _fred_series(series_id)
    if not s:
        return None
    vals = [v for _d, v in s]
    return vals[-n:] if len(vals) >= n else vals


def _fred_yoy(series_id: str) -> Optional[float]:
    s = _fred_series(series_id)
    if not s or len(s) < 13:
        return None
    cur_d, cur_v = s[-1]
    try:
        key = "{:04d}-{:02d}".format(int(cur_d[:4]) - 1, int(cur_d[5:7]))
    except Exception:
        return None
    for d, v in reversed(s[:-1]):
        if d.startswith(key) and v:
            return (cur_v / v - 1.0) * 100.0
    return None


def _mv(v, nd=2):
    return "N/A" if v is None else ("{:." + str(nd) + "f}").format(v)


def _macro_votes() -> List[Dict]:
    votes = []
    cn = CHINA_MACRO
    v = 0
    if cn.get("lpr1_now") is not None and cn.get("lpr1_prev") is not None:
        dn = (cn["lpr1_now"] < cn["lpr1_prev"]) or (
            cn.get("lpr5_now") is not None and cn.get("lpr5_prev") is not None
            and cn["lpr5_now"] < cn["lpr5_prev"])
        up = (cn["lpr1_now"] > cn["lpr1_prev"]) or (
            cn.get("lpr5_now") is not None and cn.get("lpr5_prev") is not None
            and cn["lpr5_now"] > cn["lpr5_prev"])
        v = 1 if (dn and not up) else (-1 if (up and not dn) else 0)
    votes.append({"key": "中国LPR", "vote": v,
                  "detail": "1年 {}% / 5年 {}%（上期 {}% / {}%）".format(
                      _mv(cn.get("lpr1_now")), _mv(cn.get("lpr5_now")),
                      _mv(cn.get("lpr1_prev")), _mv(cn.get("lpr5_prev")))})

    v = 0
    pmi_now, pmi_prev = cn.get("pmi_now"), cn.get("pmi_prev")
    if pmi_now is not None:
        if pmi_now >= 50.0:
            v = 1 if (pmi_prev is None or pmi_now >= pmi_prev) else 0
        else:
            v = 0 if (pmi_prev is not None and pmi_now >= pmi_prev) else -1
    votes.append({"key": "中国制造业PMI", "vote": v,
                  "detail": "{}（上期 {}）".format(_mv(pmi_now, 1), _mv(pmi_prev, 1))})

    v = 0
    cpi = cn.get("cpi_now")
    if cpi is not None and (cpi < CN_CPI_LOW or cpi > CN_CPI_HIGH):
        v = -1
    votes.append({"key": "中国CPI同比", "vote": v,
                  "detail": "{}%（上期 {}%）".format(_mv(cpi), _mv(cn.get("cpi_prev")))})

    action = US_RATE_OVERRIDE
    if action is None:
        ser = _fred_recent("DFEDTARU", 200)
        if ser and len(ser) >= 2:
            action = "cut" if ser[-1] < ser[0] else ("hike" if ser[-1] > ser[0] else "hold")
    amap = {"cut": "降息", "hike": "加息", "hold": "持平"}
    v = {"cut": 1, "hike": -1}.get(action or "", 0)
    band = US_RATE_BAND or {}
    votes.append({"key": "美国联邦基金利率", "vote": v,
                  "detail": "{}（区间 {}%~{}%）".format(
                      amap.get(action or "", "数据缺失"),
                      _mv(band.get("low")), _mv(band.get("high")))})

    ser = _fred_recent("DGS10", 20)
    y10 = (sum(ser) / len(ser)) if ser else None
    v = 0
    if y10 is not None:
        v = 1 if y10 <= US10Y_LOW else (-1 if y10 >= US10Y_HIGH else 0)
    votes.append({"key": "美国10年期国债", "vote": v,
                  "detail": "{}%（20日均，最新 {}%）".format(
                      _mv(y10), _mv(ser[-1] if ser else None))})

    us_cpi = _fred_yoy("CPIAUCSL")
    v = 0
    if us_cpi is not None:
        v = 1 if us_cpi < US_CPI_LOW else (-1 if us_cpi > US_CPI_HIGH else 0)
    votes.append({"key": "美国CPI同比", "vote": v,
                  "detail": "{}%（FRED）".format(_mv(us_cpi))})
    return votes


def _tier_label(tier: str) -> str:
    return "{}（{}）".format(
        {"RISK_ON": "顺风", "NEUTRAL": "中性", "RISK_OFF": "逆风"}.get(tier, tier), tier)


def build_macro_layer(verbose: bool = False) -> Dict:
    global _MACRO_CTX
    try:
        if not MACRO_ENABLE:
            ctx = {"tier": "NEUTRAL", "score": 0, "votes": [], "enabled": False}
        else:
            votes = _macro_votes()
            score = sum(int(x.get("vote", 0)) for x in votes)
            tier = "RISK_ON" if score >= MACRO_TIER_ON else (
                "RISK_OFF" if score <= MACRO_TIER_OFF else "NEUTRAL")
            ctx = {"tier": tier, "score": score, "votes": votes, "enabled": True}
    except Exception as e:
        ctx = {"tier": "NEUTRAL", "score": 0, "votes": [], "enabled": False, "error": str(e)}
    tier = ctx["tier"]
    ctx["profile_A"] = dict(MACRO_PROFILE_A[tier])
    ctx["profile_B"] = dict(MACRO_PROFILE_B[tier])
    _MACRO_CTX = ctx
    if verbose:
        print("")
        print("=" * 72)
        print(" 【宏观闸门】{} 净分 {:+.0f} / 范围 -6~+6".format(
            _tier_label(tier), ctx.get("score", 0)))
        for x in ctx.get("votes", []):
            mark = {1: "[+]", 0: "[ ]", -1: "[-]"}.get(x.get("vote"), "[ ]")
            print(" {} {:<16s} {}".format(mark, x.get("key", ""), x.get("detail", "")))
        print(" => 引擎A: 折扣{:g}折 / 止损{:.1f}×ATR或-{:.0f}% / 首批{:.0f}%".format(
            ctx["profile_A"]["discount"] * 10, ctx["profile_A"]["stop_atr"],
            (1 - ctx["profile_A"]["stop_ratio"]) * 100, ctx["profile_A"]["position"]))
        print(" => 引擎B: 折扣{:g}折 / 止损上限{:.1f}% / 首批{:.0f}%".format(
            ctx["profile_B"]["discount"] * 10, ctx["profile_B"]["stop_cap"] * 100,
            ctx["profile_B"]["position"]))
        print("=" * 72)
    return ctx

# =====================================================================
# 五、引擎A：巴芒双轨（四维评分 + 交易价位）
# =====================================================================
def calc_indicators_A(df: pd.DataFrame) -> Dict[str, Optional[float]]:
    out: Dict[str, Optional[float]] = {}
    n = len(df)
    closes, highs, lows, volumes = df["close"], df["high"], df["low"], df["volume"]
    out["close"] = _pf(closes.iloc[-1])
    for span, key in [(MA_SHORT, "ma5"), (MA_MID, "ma10"), (MA_LONG, "ma20")]:
        out[key] = _pf(closes.rolling(span).mean().iloc[-1]) if n >= span else None
    if n >= 2:
        price, prev = closes.iloc[-1], closes.iloc[-2]
        if prev > 0:
            out["pct_change"] = _pf((price - prev) / prev * 100)
            out["amplitude"] = _pf((highs.iloc[-1] - lows.iloc[-1]) / prev * 100)
        out["prev_high"] = _pf(highs.iloc[-2])
        out["prev_low"] = _pf(lows.iloc[-2])
        v_t, v_p = volumes.iloc[-1], volumes.iloc[-2]
        out["volume_ratio"] = _pf(v_t / v_p) if (pd.notna(v_p) and v_p > 0) else None
    if n >= MACD_SLOW:
        ema_f = closes.ewm(span=MACD_FAST, adjust=False).mean()
        ema_s = closes.ewm(span=MACD_SLOW, adjust=False).mean()
        dif = ema_f - ema_s
        dea = dif.ewm(span=MACD_SIGNAL, adjust=False).mean()
        out["dif"] = _pf(dif.iloc[-1])
        out["dea"] = _pf(dea.iloc[-1])
        out["macd"] = _pf(((dif - dea) * 2).iloc[-1])
    if n >= RSI_PERIOD + 1:
        delta = closes.diff()
        gain = delta.where(delta > 0, 0.0)
        loss = -delta.where(delta < 0, 0.0)
        ag = gain.rolling(RSI_PERIOD).mean().iloc[-1]
        al = loss.rolling(RSI_PERIOD).mean().iloc[-1]
        if pd.notna(ag) and pd.notna(al):
            out["rsi"] = 100.0 if al == 0 else _pf(100 - 100 / (1 + ag / al))
    if n >= BOLL_PERIOD:
        ma_b = closes.rolling(BOLL_PERIOD).mean().iloc[-1]
        std_b = closes.rolling(BOLL_PERIOD).std().iloc[-1]
        if pd.notna(ma_b) and pd.notna(std_b):
            out["boll_mid"] = _pf(ma_b)
            out["boll_upper"] = _pf(ma_b + BOLL_STD * std_b)
            out["boll_lower"] = _pf(ma_b - BOLL_STD * std_b)
    if n >= ATR_PERIOD + 1:
        pc = closes.shift(1)
        tr = pd.concat([highs - lows, (highs - pc).abs(), (lows - pc).abs()], axis=1).max(axis=1)
        out["atr"] = _pf(tr.rolling(ATR_PERIOD).mean().iloc[-1])
    if n >= 1:
        out["recent_low"] = _pf(lows.tail(min(LOOKBACK_LOW, n)).min())
        out["high_52w"] = _pf(highs.tail(min(250, n)).max())
    if n >= EMA_SLOW + 1:
        out["ema12"] = _pf(closes.ewm(span=EMA_FAST, adjust=False).mean().iloc[-1])
        out["ema26"] = _pf(closes.ewm(span=EMA_SLOW, adjust=False).mean().iloc[-1])
    return out


def calc_atr_df(df: pd.DataFrame, period: int = ATR_PERIOD) -> Optional[float]:
    """通用 ATR（真实波幅均值）：与 calc_indicators_A 同口径，供引擎B的分档止盈自适应。"""
    if df is None or len(df) < period + 1:
        return None
    highs, lows, closes = df["high"], df["low"], df["close"]
    pc = closes.shift(1)
    tr = pd.concat([highs - lows, (highs - pc).abs(), (lows - pc).abs()], axis=1).max(axis=1)
    return _pf(tr.rolling(period).mean().iloc[-1])


def munger_veto_A(dl: DataLayer, code: str, fin: Dict) -> Tuple[bool, List[str]]:
    reasons, passed = [], True
    yrs = dl.years_since_ipo(code)
    if yrs is not None and yrs < MIN_LISTED_YEARS:
        reasons.append("❌ 上市仅{}年（<{}年）".format(yrs, MIN_LISTED_YEARS))
        passed = False
    annual = fin.get("annual", [])
    if len(annual) < 3:
        reasons.append("❌ 有效年报仅{}年（<3年）".format(len(annual)))
        return False, reasons
    recent3 = annual[-3:]
    cfo_list = [a.get("cfo_to_np") for a in recent3 if a.get("cfo_to_np") is not None]
    if cfo_list and all(c is not None and c < 0 for c in cfo_list):
        reasons.append("❌ 近3年经营现金流/净利润连续为负")
        passed = False
    roes = [a.get("roe") for a in recent3 if a.get("roe") is not None]
    if roes and max(roes) < 5:
        reasons.append("❌ 近3年ROE最高仅{:.1f}%".format(max(roes)))
        passed = False
    loss_years = [str(a["year"]) for a in recent3
                  if a.get("net_profit") is not None and a["net_profit"] <= 0]
    if loss_years:
        reasons.append("⚠️ {}年净利润≤0".format("、".join(loss_years)))
    latest_liab = recent3[-1].get("liability")
    if latest_liab is not None and latest_liab > 70:
        reasons.append("⚠️ 资产负债率{:.1f}% > 70%".format(latest_liab))
    elif latest_liab is not None and latest_liab > MAX_LIABILITY:
        reasons.append("⚠️ 资产负债率{:.1f}%偏高".format(latest_liab))
    if roes and max(roes) < 8:
        reasons.append("⚠️ 近3年ROE最高仅{:.1f}%偏弱".format(max(roes)))
    gp_list = [a.get("gp_margin") for a in recent3 if a.get("gp_margin") is not None]
    if gp_list and max(gp_list) < 10:
        reasons.append("⚠️ 近3年毛利率最高仅{:.1f}%".format(max(gp_list)))
    yoy_list = [a.get("yoy_ni") for a in recent3 if a.get("yoy_ni") is not None]
    if yoy_list and all(y < 0 for y in yoy_list):
        reasons.append("⚠️ 近3年净利润增速连续为负")
    if len(gp_list) >= 3 and gp_list[-1] < gp_list[0] * 0.8:
        reasons.append("⚠️ 毛利率较3年前下滑超20%")
    return passed, reasons


def score_quality_A(fin: Dict) -> Tuple[float, List[str]]:
    score, reasons = 0.0, []
    annual = fin.get("annual", [])
    roes = [a.get("roe") for a in annual if a.get("roe") is not None]
    if roes:
        avg_roe, min_roe = sum(roes) / len(roes), min(roes)
        if min_roe >= EXCELLENT_ROE and len(roes) >= 5:
            score += 13; reasons.append("✅ 护城河强：连续{}年ROE≥{:.0f}%（均值{:.1f}%）".format(len(roes), EXCELLENT_ROE, avg_roe))
        elif min_roe >= MIN_ROE:
            score += 10; reasons.append("✅ ROE稳定：最差{:.1f}%，均值{:.1f}%".format(min_roe, avg_roe))
        elif avg_roe >= MIN_ROE:
            score += 6; reasons.append("⚠️ ROE均值{:.1f}%达标，最差仅{:.1f}%".format(avg_roe, min_roe))
        elif avg_roe >= 8:
            score += 3; reasons.append("⚠️ ROE均值仅{:.1f}%".format(avg_roe))
        else:
            reasons.append("❌ ROE均值{:.1f}%，盈利能力弱".format(avg_roe))
    gps = [a.get("gp_margin") for a in annual if a.get("gp_margin") is not None]
    if gps:
        avg = sum(gps) / len(gps)
        if avg >= 40: score += 9; reasons.append("✅ 毛利率均值{:.1f}%，强定价权".format(avg))
        elif avg >= 25: score += 6; reasons.append("⚠️ 毛利率均值{:.1f}%".format(avg))
        elif avg >= 15: score += 3; reasons.append("⚠️ 毛利率均值{:.1f}%偏低".format(avg))
        else: reasons.append("❌ 毛利率均值{:.1f}%".format(avg))
    nps = [a.get("np_margin") for a in annual if a.get("np_margin") is not None]
    if nps:
        avg = sum(nps) / len(nps)
        if avg >= 15: score += 7; reasons.append("✅ 净利率均值{:.1f}%".format(avg))
        elif avg >= 8: score += 5; reasons.append("⚠️ 净利率均值{:.1f}%".format(avg))
        elif avg >= 3: score += 2; reasons.append("⚠️ 净利率均值{:.1f}%偏低".format(avg))
        else: reasons.append("❌ 净利率均值{:.1f}%".format(avg))
    cfos = [a.get("cfo_to_np") for a in annual if a.get("cfo_to_np") is not None]
    if cfos:
        avg = sum(cfos) / len(cfos)
        if avg >= 1.0: score += 6; reasons.append("✅ CFO/NP均值{:.2f}，含金量高".format(avg))
        elif avg >= MIN_CFO_TO_NP: score += 4; reasons.append("⚠️ CFO/NP均值{:.2f}".format(avg))
        elif avg > 0: score += 1; reasons.append("⚠️ CFO/NP均值{:.2f}偏低".format(avg))
        else: reasons.append("❌ CFO/NP均值{:.2f}".format(avg))
    return score, reasons


def calc_safety_margin(fin: Dict, price: float) -> Dict:
    """引擎A/B 共用：安全边际（格雷厄姆成长公式 + PB 模型）"""
    annual = fin.get("annual", [])
    latest = fin.get("latest", {})
    eps = latest.get("eps_ttm")
    if eps is None:
        eps = annual[-1].get("eps_ttm") if annual else None
    display_roe = latest.get("roe") or (annual[-1].get("roe") if annual else None)
    annual_roe = annual[-1].get("roe") if annual else None
    ni_data = [(a["year"], a["net_profit"]) for a in annual
               if a.get("net_profit") is not None and a["net_profit"] > 0]
    g = 0.0
    if len(ni_data) >= 3:
        span = ni_data[-1][0] - ni_data[0][0]
        if span > 0:
            try:
                g = ((ni_data[-1][1] / ni_data[0][1]) ** (1.0 / span) - 1) * 100
            except Exception:
                g = 0.0
    g = max(0.0, min(g, 15.0))
    fair_pe = min(8.5 + 2 * g, 15.0)
    current_pe = (price / eps) if (eps and eps > 0) else None
    pe_margin = (fair_pe - current_pe) / fair_pe if current_pe else None
    fair_pb = current_pb = pb_margin = None
    if annual_roe and annual_roe > 0 and eps and eps > 0:
        bvps = eps / (annual_roe / 100.0)
        if bvps > 0:
            fair_pb = min(annual_roe / 12.0, 5.0)
            current_pb = price / bvps
            pb_margin = (fair_pb - current_pb) / fair_pb if fair_pb > 0 else None
    margins = [m for m in [pe_margin, pb_margin] if m is not None]
    safety = min(margins) if margins else None
    return {"safety_margin": safety, "pe_margin": pe_margin, "pb_margin": pb_margin,
            "fair_pe": fair_pe, "current_pe": current_pe, "fair_pb": fair_pb,
            "current_pb": current_pb, "growth_rate": g, "eps_ttm": eps,
            "roe": display_roe, "annual_roe": annual_roe}


def score_valuation(sm: Dict) -> Tuple[float, List[str]]:
    """引擎A/B 共用：估值分（满分30）"""
    s = sm.get("safety_margin")
    reasons = []
    if sm.get("current_pe") and sm.get("fair_pe"):
        reasons.append("当前PE={:.1f} 合理PE={:.1f}".format(sm["current_pe"], sm["fair_pe"]))
    if sm.get("current_pb") and sm.get("fair_pb"):
        reasons.append("当前PB={:.2f} 合理PB={:.2f}".format(sm["current_pb"], sm["fair_pb"]))
    if s is None:
        reasons.append("⚠️ 估值数据缺失，按中性给15分")
        return 15.0, reasons
    if s >= 0.50: reasons.append("✅ 安全边际{:.1f}%，极度低估".format(s * 100)); return 30.0, reasons
    if s >= MIN_SAFETY_MARGIN: reasons.append("✅ 安全边际{:.1f}%，明显低估".format(s * 100)); return 24.0, reasons
    if s >= 0.10: reasons.append("⚠️ 安全边际{:.1f}%，接近合理".format(s * 100)); return 15.0, reasons
    if s >= 0: reasons.append("⚠️ 安全边际{:.1f}%，估值合理".format(s * 100)); return 8.0, reasons
    reasons.append("❌ 高于内在价值{:.1f}%".format(-s * 100))
    return 0.0, reasons


def score_safety_A(sm: Dict) -> Tuple[float, List[str]]:
    """引擎A：安全边际分（满分15）"""
    s = sm.get("safety_margin")
    if s is None:
        return 8.0, ["⚠️ 安全边际数据缺失，按中性给8分"]
    if s >= 0.30: return 15.0, ["✅ 安全边际{:.1f}%，充分（≥30%）".format(s * 100)]
    if s >= 0.20: return 11.0, ["⚠️ 安全边际{:.1f}%，一般".format(s * 100)]
    if s >= 0.10: return 7.0, ["⚠️ 安全边际{:.1f}%，勉强".format(s * 100)]
    if s >= 0: return 3.0, ["⚠️ 安全边际{:.1f}%，极薄".format(s * 100)]
    return 0.0, ["❌ 高估{:.1f}%".format(-s * 100)]


def score_technical_A(ind: Dict) -> Tuple[float, List[str]]:
    """引擎A：技术分（满分20，融合双轨1/2，仅用于择时）"""
    score, reasons = 0.0, []
    price = ind.get("close")
    if price is None or price <= 0:
        return 0.0, ["❌ 价格缺失"]
    ma5, ma10, ma20 = ind.get("ma5"), ind.get("ma10"), ind.get("ma20")
    if all(x is not None and x > 0 for x in (ma5, ma10, ma20)):
        if price > ma5 > ma10 > ma20: score += 3; reasons.append("✅ MA多头排列（+3）")
        elif price < ma5 < ma10 < ma20: reasons.append("❌ MA空头排列（0）")
        else: score += 1; reasons.append("⚠️ MA震荡纠缠（+1）")
    dif, dea, macd = ind.get("dif"), ind.get("dea"), ind.get("macd")
    if dif is not None and dea is not None and macd is not None:
        if dif > dea and macd > 0: score += 3; reasons.append("✅ MACD金叉红柱（+3）")
        elif dif < dea and macd < 0: reasons.append("❌ MACD死叉绿柱（0）")
        else: score += 1; reasons.append("⚠️ MACD方向不明（+1）")
    vr = ind.get("volume_ratio")
    if vr is not None:
        if 1.0 <= vr <= 2.5: score += 2; reasons.append("✅ 量比{:.2f}温和放量（+2）".format(vr))
        elif 0.7 <= vr < 1.0 or 2.5 < vr <= 4.0: score += 1; reasons.append("⚠️ 量比{:.2f}（+1）".format(vr))
        else: reasons.append("❌ 量比{:.2f}异常（0）".format(vr))
    rsi = ind.get("rsi")
    if rsi is not None:
        if rsi <= 30: score += 3; reasons.append("✅ RSI{:.1f}超卖（+3）".format(rsi))
        elif rsi <= 50: score += 2; reasons.append("⚠️ RSI{:.1f}偏弱（+2）".format(rsi))
        elif rsi <= 70: score += 1; reasons.append("RSI{:.1f}中性（+1）".format(rsi))
        else: reasons.append("❌ RSI{:.1f}超买（0）".format(rsi))
    bl, bu = ind.get("boll_lower"), ind.get("boll_upper")
    if bl is not None and bu is not None:
        if price <= bl: score += 2; reasons.append("✅ 触及布林下轨（+2）")
        elif price >= bu: reasons.append("❌ 触及布林上轨（0）")
        else: score += 1; reasons.append("⚠️ 布林通道内（+1）")
    h52 = ind.get("high_52w")
    if h52 is not None and h52 > 0:
        dd = (price - h52) / h52
        if dd <= -0.30: score += 3; reasons.append("✅ 距52周高点回撤{:.1f}%（+3）".format(dd * 100))
        elif dd <= -0.15: score += 2; reasons.append("⚠️ 回撤{:.1f}%（+2）".format(dd * 100))
        else: reasons.append("❌ 距高点仅回撤{:.1f}%（0）".format(dd * 100))
    e12, e26 = ind.get("ema12"), ind.get("ema26")
    if e12 is not None and e26 is not None:
        if abs(e12 - e26) / price < ENTANGLE_THRESHOLD: score += 1; reasons.append("⚠️ EMA纠缠（+1）")
        elif e12 > e26: score += 2; reasons.append("✅ EMA多头（+2）")
        else: reasons.append("❌ EMA空头（0）")
    supports = [x for x in (ind.get("ma20"), ind.get("recent_low")) if x is not None and 0 < x <= price]
    if supports:
        nearest = max(supports)
        dist = (price - nearest) / price
        if dist <= 0.03: score += 2; reasons.append("✅ 紧贴支撑（距{:.1f}%，+2）".format(dist * 100))
        elif dist <= 0.08: score += 1; reasons.append("⚠️ 距支撑{:.1f}%（+1）".format(dist * 100))
        else: reasons.append("❌ 距支撑{:.1f}%偏远（0）".format(dist * 100))
    return score, reasons


def calc_trade_levels_A(ind: Dict, sm: Dict, profile: Dict) -> Dict:
    price = ind.get("close")
    if price is None or price <= 0:
        return {"buy": None, "buy_reason": "价格缺失", "stop": None, "tp1": None,
                "tp2": None, "intrinsic_value": None, "tp_method": "", "key_point_warning": None}
    discount = profile.get("discount", 0.70)
    stop_atr_mult = profile.get("stop_atr", 1.5)
    position = profile.get("position", 40)
    buy_floor = profile.get("buy_floor", 0.90)
    stop_ratio = profile.get("stop_ratio", 0.90)
    atr, prev_low = ind.get("atr"), ind.get("prev_low")
    ema12, ema26, h52 = ind.get("ema12"), ind.get("ema26"), ind.get("high_52w")
    eps, fair_pe = sm.get("eps_ttm"), sm.get("fair_pe")
    iv = eps * fair_pe if (eps is not None and eps > 0 and fair_pe is not None) else None
    margin_buy = iv * discount if iv is not None else None
    key_point_warning = None
    if h52 is not None and h52 > 0 and price / h52 >= LIVERMORE_KEY_POINT_RATIO:
        key_point_warning = ("⚠️ 利弗莫尔警示：距52周高点仅{:.1f}%，已到关键点".format(price / h52 * 100))
    candidates: List[Tuple[float, str, int]] = []
    if margin_buy is not None and 0 < margin_buy < price * 0.99:
        candidates.append((margin_buy, "【巴菲特】内在价值{:g}折".format(discount * 10), 1))
    if prev_low is not None and 0 < prev_low < price:
        off = 0
        if ema12 is not None and ema26 is not None:
            lo = min(ema12, ema26) - 0.5 * STEP
            hi = max(ema12, ema26) + 0.5 * STEP
            off = 0 if price > hi else (1 if price >= lo else 2)
        plan_b_buy = prev_low - 0.5 * STEP - off * STEP
        if plan_b_buy > 0 and plan_b_buy < price * 0.99:
            candidates.append((plan_b_buy, "【双轨2】前日低-位置偏移(off={})".format(off), 2))
    for key, label in [("ma10", "MA10回踩"), ("ma20", "MA20回踩"),
                       ("boll_lower", "布林下轨"), ("recent_low", "近20日低")]:
        v = ind.get(key)
        if v is not None and 0 < v < price * 0.99:
            candidates.append((v, "【双轨1】" + label, 3))
    if candidates:
        candidates.sort(key=lambda x: (x[2], price - x[0]))
        buy, tag, _ = candidates[0]
    else:
        buy, tag = price * 0.96, "【兜底】现价-4%试探"
    buy = _floor_step(buy)
    # 价格纪律约束：下限不破 buy_floor、上限不超现价 99 折；标签须与最终买入价一致
    floor_buy = price * buy_floor
    cap_buy = price * 0.99
    if buy < floor_buy - 0.5 * STEP:
        tag = "【价格纪律】现价{:g}折".format(buy_floor * 10)
    if buy < floor_buy:
        buy = floor_buy
    if buy > cap_buy + 0.5 * STEP:
        tag = "【价格纪律】现价99折"
    if buy > cap_buy:
        buy = cap_buy
    if buy <= 0:
        buy = price * 0.95
    stop_pct = buy * stop_ratio
    if atr is not None and atr > 0:
        stop = min(buy - stop_atr_mult * atr, stop_pct)
    else:
        stop = stop_pct
    if stop <= 0:
        stop = buy * 0.85
    # ---- 分档止盈：R/ATR 定标 + 内在价值封顶 + 强制间距（两档永不重合）----
    tp1, tp2, tp_method = calc_two_tier_tp(buy, stop, atr, iv)
    return {"buy": _round2(buy), "buy_reason": tag, "stop": _round2(stop),
            "tp1": _round2(tp1), "tp2": _round2(tp2), "intrinsic_value": _round2(iv),
            "tp_method": tp_method, "key_point_warning": key_point_warning,
            "position": position, "macro_discount": discount,
            "macro_stop_atr": stop_atr_mult, "macro_buy_floor": buy_floor,
            "macro_stop_ratio": stop_ratio}


def analyze_A(dl: DataLayer, code: str, profile: Dict, drop_today: bool = True) -> Tuple[Optional[Dict], Optional[str]]:
    df = dl.fetch_daily(code, n=400, drop_today=drop_today)
    if df is None or len(df) < MIN_KLINE:
        return None, "K线不足（{}）".format(0 if df is None else len(df))
    ind = calc_indicators_A(df)
    price = ind.get("close")
    if price is None or price < MIN_PRICE or price > MAX_PRICE:
        return None, "价格{}超范围".format(price)
    fin = dl.fetch_financials(code)
    if not fin:
        return None, "无财务数据"
    passed, veto = munger_veto_A(dl, code, fin)
    if not passed:
        return None, "芒格否决：" + "；".join(veto)
    q, qr = score_quality_A(fin)
    sm = calc_safety_margin(fin, price)
    v, vr = score_valuation(sm)
    s, sr = score_safety_A(sm)
    t, tr = score_technical_A(ind)
    total = q + v + s + t
    e12, e26 = ind.get("ema12"), ind.get("ema26")
    livermore_warning = None
    if e12 is not None and e26 is not None and e12 <= e26:
        livermore_warning = "⚠️ 利弗莫尔警示：EMA12({:.2f})≤EMA26({:.2f})，趋势向下".format(e12, e26)
    if total >= SCORE_STRONG_BUY and (sm["safety_margin"] or 0) >= MIN_SAFETY_MARGIN:
        conclusion = "✓ 值得关注（趋势向下，暂缓建仓）" if livermore_warning else "★ 强烈关注（巴芒标准）"
    elif total >= SCORE_BUY:
        conclusion = "✓ 值得关注（趋势向下）" if livermore_warning else "✓ 值得关注"
    elif total >= SCORE_WATCH:
        conclusion = "· 观察名单"
    else:
        conclusion = "× 暂不推荐"
    levels = calc_trade_levels_A(ind, sm, profile)
    return {"code": code, "name": dl.name_of(code), "industry": dl.industry_of(code),
            "price": price, "ind": ind, "financials": fin, "veto_warnings": veto,
            "quality_score": round(q, 1), "quality_reasons": qr,
            "valuation_score": round(v, 1), "valuation_reasons": vr,
            "safety_score": round(s, 1), "safety_reasons": sr,
            "technical_score": round(t, 1), "technical_reasons": tr,
            "total_score": round(total, 1), "conclusion": conclusion,
            "safety_margin": sm, "levels": levels,
            "livermore_warning": livermore_warning}, None

# =====================================================================
# 六、引擎B：三贤组合（状态机 + 利弗莫尔择时）
# =====================================================================
def score_quality_B(fin: Dict) -> Tuple[float, List[str]]:
    score, reasons = 0.0, []
    annual = fin.get("annual", [])
    roes = [a.get("roe") for a in annual if a.get("roe") is not None]
    if roes:
        avg_roe, min_roe = sum(roes) / len(roes), min(roes)
        if min_roe >= EXCELLENT_ROE and len(roes) >= 5: score += 15; reasons.append("✅ 连续{}年ROE≥{:.0f}%（均值{:.1f}%）".format(len(roes), EXCELLENT_ROE, avg_roe))
        elif min_roe >= MIN_ROE: score += 11; reasons.append("✅ ROE稳定，最差{:.1f}%，均值{:.1f}%".format(min_roe, avg_roe))
        elif avg_roe >= MIN_ROE: score += 7; reasons.append("⚠️ ROE均值{:.1f}%达标，最差{:.1f}%".format(avg_roe, min_roe))
        elif avg_roe >= 8: score += 3; reasons.append("⚠️ ROE均值仅{:.1f}%".format(avg_roe))
        else: reasons.append("❌ ROE均值{:.1f}%".format(avg_roe))
    gps = [a.get("gp_margin") for a in annual if a.get("gp_margin") is not None]
    if gps:
        avg_gp = sum(gps) / len(gps)
        if avg_gp >= 40: score += 10; reasons.append("✅ 毛利率均值{:.1f}%".format(avg_gp))
        elif avg_gp >= 25: score += 6; reasons.append("⚠️ 毛利率{:.1f}%".format(avg_gp))
        elif avg_gp >= 15: score += 3; reasons.append("⚠️ 毛利率{:.1f}%偏低".format(avg_gp))
        else: reasons.append("❌ 毛利率{:.1f}%".format(avg_gp))
    nps = [a.get("np_margin") for a in annual if a.get("np_margin") is not None]
    if nps:
        avg_np = sum(nps) / len(nps)
        if avg_np >= 15: score += 8; reasons.append("✅ 净利率{:.1f}%".format(avg_np))
        elif avg_np >= 8: score += 5; reasons.append("⚠️ 净利率{:.1f}%".format(avg_np))
        elif avg_np >= 3: score += 2; reasons.append("⚠️ 净利率{:.1f}%偏低".format(avg_np))
        else: reasons.append("❌ 净利率{:.1f}%".format(avg_np))
    cfos = [a.get("cfo_to_np") for a in annual if a.get("cfo_to_np") is not None]
    if cfos:
        avg_cfo = sum(cfos) / len(cfos)
        if avg_cfo >= 1.0: score += 7; reasons.append("✅ CFO/NP均值{:.2f}".format(avg_cfo))
        elif avg_cfo >= MIN_CFO_TO_NP: score += 4; reasons.append("⚠️ CFO/NP{:.2f}".format(avg_cfo))
        elif avg_cfo > 0: score += 1; reasons.append("⚠️ CFO/NP{:.2f}存疑".format(avg_cfo))
        else: reasons.append("❌ CFO/NP{:.2f}恶化".format(avg_cfo))
    return score, reasons


def score_safety_B(sm: Dict) -> Tuple[float, List[str]]:
    sv = sm.get("safety_margin")
    if sv is None:
        return 8.0, ["⚠️ 安全边际数据缺失"]
    if sv >= 0.30: return 20.0, ["✅ 安全边际{:.1f}%充分".format(sv * 100)]
    if sv >= 0.20: return 15.0, ["⚠️ 安全边际{:.1f}%一般".format(sv * 100)]
    if sv >= 0.10: return 10.0, ["⚠️ 安全边际{:.1f}%勉强".format(sv * 100)]
    if sv >= 0: return 5.0, ["⚠️ 安全边际{:.1f}%极薄".format(sv * 100)]
    return 0.0, ["❌ 高估{:.1f}%".format(-sv * 100)]


def score_technical_B(df: pd.DataFrame) -> Tuple[float, List[str], Dict]:
    score, reasons, info = 0.0, [], {}
    n = len(df)
    if n < MIN_KLINE:
        return 0, ["K线不足60根"], info
    closes, highs, lows = df["close"], df["high"], df["low"]
    price = float(closes.iloc[-1])
    high_52w = float(highs.tail(min(250, n)).max())
    drawdown = (price - high_52w) / high_52w if high_52w > 0 else 0
    info["drawdown"], info["high_52w"] = drawdown, high_52w
    if drawdown <= -0.30: score += 3; reasons.append("✅ 距52周高点回撤{:.1f}%".format(drawdown * 100))
    elif drawdown <= -0.15: score += 2; reasons.append("⚠️ 回撤{:.1f}%".format(drawdown * 100))
    else: score += 0.5; reasons.append("⚠️ 回撤仅{:.1f}%".format(drawdown * 100))
    if n >= 15:
        delta = closes.diff()
        gain = delta.where(delta > 0, 0.0)
        loss = -delta.where(delta < 0, 0.0)
        ag, al = gain.rolling(14).mean().iloc[-1], loss.rolling(14).mean().iloc[-1]
        if pd.notna(ag) and pd.notna(al):
            rsi = 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)
            info["rsi"] = rsi
            if rsi <= 30: score += 2; reasons.append("✅ RSI={:.1f}超卖".format(rsi))
            elif rsi <= 45: score += 1; reasons.append("⚠️ RSI={:.1f}偏弱".format(rsi))
            elif rsi >= 70: reasons.append("❌ RSI={:.1f}超买".format(rsi))
            else: reasons.append("RSI={:.1f}中性".format(rsi))
    if n >= DAILY_EMA_SLOW + 1:
        ema12 = closes.ewm(span=12, adjust=False).mean().iloc[-1]
        ema26 = closes.ewm(span=26, adjust=False).mean().iloc[-1]
        info["ema12"], info["ema26"] = float(ema12), float(ema26)
        if ema12 > ema26: score += 2; reasons.append("✅ EMA12>EMA26多头")
        else: reasons.append("⚠️ EMA12<EMA26空头")
    ma20 = closes.rolling(20).mean().iloc[-1] if n >= 20 else None
    std20 = closes.rolling(20).std().iloc[-1] if n >= 20 else None
    if ma20 is not None and pd.notna(ma20):
        info["ma20"] = float(ma20)
        boll_low = float(ma20 - 2 * std20) if (std20 is not None and pd.notna(std20)) else None
        info["boll_lower"] = boll_low
        recent_low = float(lows.tail(RECENT_LOW_LOOKBACK).min())
        info["recent_low"] = recent_low
        supports = [s for s in [float(ma20), recent_low, boll_low] if s and s > 0 and s <= price]
        if supports:
            nearest = max(supports)
            dist = (price - nearest) / price
            if dist <= 0.03: score += 3; reasons.append("✅ 紧贴支撑（距{:.1f}%）".format(dist * 100))
            elif dist <= 0.08: score += 2; reasons.append("⚠️ 距支撑{:.1f}%".format(dist * 100))
            else: score += 0.5; reasons.append("⚠️ 距支撑{:.1f}%".format(dist * 100))
        else:
            reasons.append("❌ 已跌破所有支撑")
    info["price"] = price
    return score, reasons, info


def munger_veto_B(dl: DataLayer, code: str, fin: Dict, industry: str) -> Tuple[bool, List[str]]:
    reasons, passed = [], True
    yrs = dl.years_since_ipo(code)
    if yrs is not None and yrs < MIN_LISTED_YEARS_B:
        reasons.append("❌ 上市仅{}年 < {}年".format(yrs, MIN_LISTED_YEARS_B)); passed = False
    annual = fin.get("annual", [])
    if len(annual) < 3:
        reasons.append("❌ 有效年报不足3年")
        return False, reasons
    recent3 = annual[-3:]
    for a in recent3:
        np_ = a.get("net_profit")
        if np_ is not None and np_ <= 0:
            reasons.append("❌ {}年净利润≤0".format(a.get("year"))); passed = False
    latest_liab = recent3[-1].get("liability")
    if latest_liab is not None:
        if not industry:
            liab_hard, liab_warn = MAX_LIABILITY_UNKNOWN_INDUSTRY, 80.0
        elif any(k in industry for k in FINANCIAL_KEYWORDS):
            liab_hard, liab_warn = MAX_LIABILITY_FINANCIAL, 85.0
        else:
            liab_hard, liab_warn = MAX_LIABILITY_VETO, MAX_LIABILITY_WARN
        if latest_liab > liab_hard:
            reasons.append("❌ 资产负债率{:.1f}% > {:.0f}%".format(latest_liab, liab_hard)); passed = False
        elif latest_liab > liab_warn:
            reasons.append("⚠️ 资产负债率{:.1f}%偏高".format(latest_liab))
    roes = [a.get("roe") for a in recent3 if a.get("roe") is not None]
    if roes and max(roes) < MIN_ROE_VETO:
        reasons.append("❌ 近3年ROE最高{:.1f}% < {:.0f}%".format(max(roes), MIN_ROE_VETO)); passed = False
    cfo_list = [a.get("cfo_to_np") for a in recent3 if a.get("cfo_to_np") is not None]
    if cfo_list and all(c is not None and c < 0 for c in cfo_list):
        reasons.append("❌ 近3年现金流/净利润连续为负"); passed = False
    gp_list = [a.get("gp_margin") for a in recent3 if a.get("gp_margin") is not None]
    if gp_list and max(gp_list) < MIN_GROSS_MARGIN_VETO:
        reasons.append("❌ 近3年毛利率最高{:.1f}% < {:.0f}%".format(max(gp_list), MIN_GROSS_MARGIN_VETO)); passed = False
    yoy_list = [a.get("yoy_ni") for a in recent3 if a.get("yoy_ni") is not None]
    if yoy_list and all(y < 0 for y in yoy_list):
        reasons.append("⚠️ 近3年净利润增速连续为负")
    if len(gp_list) >= 3 and gp_list[-1] < gp_list[0] * 0.8:
        reasons.append("⚠️ 毛利率较3年前下滑超20%")
    return passed, reasons


def calc_ema(closes: List[float], span: int) -> List[float]:
    ema, mult = [], 2.0 / (span + 1)
    for i, p in enumerate(closes):
        ema.append(p if i == 0 else (p - ema[-1]) * mult + ema[-1])
    return ema


def find_pivots(highs: List[float], lows: List[float], threshold: float = ZIGZAG_THRESHOLD) -> List[Tuple[str, float, int]]:
    pivots, last_type, last_price, last_idx = [], None, 0.0, 0
    for i in range(len(highs)):
        h, l = highs[i], lows[i]
        if last_type is None:
            last_type, last_price, last_idx = 'H', h, i
            continue
        if last_type == 'H':
            if h > last_price: last_price, last_idx = h, i
            elif l < last_price * (1 - threshold):
                pivots.append(('H', last_price, last_idx)); last_type, last_price, last_idx = 'L', l, i
        else:
            if l < last_price: last_price, last_idx = l, i
            elif h > last_price * (1 + threshold):
                pivots.append(('L', last_price, last_idx)); last_type, last_price, last_idx = 'H', h, i
    if last_type is not None:
        pivots.append((last_type, last_price, last_idx))
    return pivots


def detect_double_bottom(daily_df: pd.DataFrame) -> Tuple[bool, float, str]:
    if len(daily_df) < 20:
        return False, 0.0, "数据不足"
    recent = daily_df.tail(DOUBLE_LOOKBACK) if len(daily_df) > DOUBLE_LOOKBACK else daily_df
    pivots = find_pivots(recent["high"].tolist(), recent["low"].tolist())
    l_idx = [i for i, p in enumerate(pivots) if p[0] == 'L']
    if len(l_idx) < 2:
        return False, 0.0, "低点不足"
    i1, i2 = l_idx[-2], l_idx[-1]
    l1, l2 = pivots[i1][1], pivots[i2][1]
    denom = max(l1, l2)
    if denom <= 0:
        return False, 0.0, "低点异常"
    if abs(l1 - l2) / denom > DOUBLE_TOLERANCE:
        return False, 0.0, "两低点差异{:.1f}%过大".format(abs(l1 - l2) / denom * 100)
    between = [p[1] for p in pivots[i1 + 1:i2] if p[0] == 'H']
    if not between:
        return False, 0.0, "颈线缺失"
    return True, max(between), "双底 低{:.2f}/{:.2f} 颈{:.2f}".format(l1, l2, max(between))


def check_volume_shrink(daily_df: pd.DataFrame) -> Tuple[bool, float, str]:
    if len(daily_df) < VOLUME_LONG_DAYS + VOLUME_SHORT_DAYS:
        return True, 1.0, "数据不足跳过"
    recent = daily_df.tail(VOLUME_LONG_DAYS + VOLUME_SHORT_DAYS)
    v = recent["volume"].tolist()
    short_avg = sum(v[-VOLUME_SHORT_DAYS:]) / VOLUME_SHORT_DAYS
    long_avg = sum(v[:VOLUME_LONG_DAYS]) / VOLUME_LONG_DAYS
    if long_avg <= 0:
        return True, 1.0, "均量为0跳过"
    ratio = short_avg / long_avg
    return ratio < VOLUME_SHRINK_MULT, ratio, \
        "近{}日/过去{}日={:.2f}x（<{:.2f}）".format(VOLUME_SHORT_DAYS, VOLUME_LONG_DAYS, ratio, VOLUME_SHRINK_MULT)


def check_trend_acceleration(w_ema12: List[float], d_ema20: List[float]) -> Tuple[bool, str]:
    if len(w_ema12) < TREND_ACCEL_WEEKLY + 1: return False, "周线不足"
    if len(d_ema20) < TREND_ACCEL_DAILY + 1: return False, "日线不足"
    w_base, d_base = w_ema12[-TREND_ACCEL_WEEKLY], d_ema20[-TREND_ACCEL_DAILY]
    if w_base <= 0 or d_base <= 0: return False, "EMA基准异常"
    w_slope = (w_ema12[-1] - w_base) / w_base
    d_slope = (d_ema20[-1] - d_base) / d_base
    if w_slope <= 0: return False, "周线EMA12近{}周未升".format(TREND_ACCEL_WEEKLY)
    if d_slope <= 0: return False, "日线EMA20近{}日未升".format(TREND_ACCEL_DAILY)
    return True, "周加速{:.2f}% / 日加速{:.2f}%".format(w_slope * 100, d_slope * 100)


def find_structural_stop(daily_df: pd.DataFrame) -> Tuple[float, str]:
    if len(daily_df) < RECENT_LOW_LOOKBACK + 1:
        return 0.0, "数据不足"
    recent_low = float(daily_df.tail(RECENT_LOW_LOOKBACK)["low"].min())
    if recent_low <= 0:
        return 0.0, "近期低点异常"
    return recent_low * (1 - STOP_BUFFER), "近{}日低{:.2f}下方{:.0f}%".format(
        RECENT_LOW_LOOKBACK, recent_low, STOP_BUFFER * 100)


def find_nearest_key_point(daily_df: pd.DataFrame, current: float) -> Tuple[float, Optional[float], str]:
    if len(daily_df) < RECENT_LOW_LOOKBACK + 1:
        return 0.0, None, "数据不足"
    recent_low = float(daily_df.tail(RECENT_LOW_LOOKBACK)["low"].min())
    if recent_low <= 0:
        return 0.0, None, "近期低点异常"
    candidates = [recent_low]
    db_ok, db_neck, _ = detect_double_bottom(daily_df)
    if db_ok and db_neck > 0:
        candidates.append(db_neck)
    nearest = min(candidates, key=lambda x: abs(x - current))
    dist = abs(nearest - current) / current * 100
    return nearest, dist, "关键点{:.2f}（距{:.2f}%）".format(nearest, dist)

def analyze_livermore(dl: DataLayer, code: str, daily_df: Optional[pd.DataFrame], profile: Dict) -> Tuple[Optional[Dict], str]:
    wdf = dl.fetch_weekly(code, n=120)
    if wdf is None or len(wdf) < WEEKLY_EMA_SLOW + 1:
        return None, "周线不足"
    w_closes = wdf["close"].tolist()
    w_e12 = calc_ema(w_closes, WEEKLY_EMA_FAST)
    w_e26 = calc_ema(w_closes, WEEKLY_EMA_SLOW)
    if w_e12[-1] <= w_e26[-1]:
        return None, "周线非金叉"
    if daily_df is None or len(daily_df) < DAILY_EMA_SLOW + 1:
        return None, "日线不足"
    d_closes = daily_df["close"].tolist()
    d_volumes = daily_df["volume"].tolist()
    current = d_closes[-1]
    if current != current or current <= 0:
        return None, "当前价异常"
    last_vol = d_volumes[-1]
    if last_vol != last_vol or last_vol < 0:
        return None, "成交量异常"
    turnover = current * last_vol
    if turnover < MIN_TURNOVER:
        return None, "成交额{:.2f}亿<{:.1f}亿".format(turnover / 1e8, MIN_TURNOVER / 1e8)
    d_e20 = calc_ema(d_closes, DAILY_EMA_FAST)
    d_e60 = calc_ema(d_closes, DAILY_EMA_SLOW)
    if d_e20[-1] <= d_e60[-1]:
        return None, "日线非金叉"
    if d_e20[-1] <= 0:
        return None, "EMA20异常"
    deviation = (current - d_e20[-1]) / d_e20[-1]
    if abs(deviation) > ENTRY_BAND:
        return None, "距EMA20 {:.2f}%超出±{:.0f}%".format(deviation * 100, ENTRY_BAND * 100)
    accel_ok, accel_msg = check_trend_acceleration(w_e12, d_e20)
    if not accel_ok:
        return None, "未加速 - " + accel_msg
    vol_ok, vol_ratio, vol_msg = check_volume_shrink(daily_df)
    if not vol_ok:
        return None, "未缩量 - " + vol_msg
    key_price, key_dist_pct, key_msg = find_nearest_key_point(daily_df, current)
    if key_dist_pct is None:
        return None, "关键点数据不足"
    if key_dist_pct > 5.0:
        return None, "距关键点{:.2f}%>5%".format(key_dist_pct)
    entry = round(current * 0.99, 2)
    if entry >= current or entry <= 0:
        return None, "入场价异常"
    stop_cap = profile.get("stop_cap", MAX_STOP_PCT)
    stop_floor = profile.get("stop_floor", STOP_PCT)
    struct_stop, struct_msg = find_structural_stop(daily_df)
    if struct_stop > 0:
        sd = abs(struct_stop - entry) / entry
        if sd > stop_cap: return None, "结构止损{:.2f}%>{:.1f}%".format(sd * 100, stop_cap * 100)
        if sd < MIN_STOP_PCT: return None, "结构止损{:.2f}%<2%".format(sd * 100)
        stop, stop_source = round(struct_stop, 2), struct_msg
    else:
        stop, stop_source = round(entry * (1 - stop_floor), 2), "保底-{:.0f}%".format(stop_floor * 100)
    if stop >= entry or stop <= 0:
        return None, "止损价异常"
    sd_pct = abs(stop - entry) / entry
    if sd_pct <= 0:
        return None, "止损距离异常"
    rr = FIRST_TP_PCT / sd_pct
    if rr < 1.33:
        return None, "盈亏比{:.2f}<1.33".format(rr)
    # 分档止盈：与引擎A 同口径（R/ATR 自适应），以 +8% / +15% 为下限，两档强制保留梯度
    atr_b = calc_atr_df(daily_df)
    first_tp, second_tp, tp_method = calc_two_tier_tp(
        entry, stop, atr_b, None,
        r1=TP_B_R1, r2=TP_B_R2, atr1=TP_B_ATR1, atr2=TP_B_ATR2,
        min_gain1=FIRST_TP_PCT, min_gain2=SECOND_TP_PCT)
    w_strength = (w_e12[-1] - w_e26[-1]) / w_e26[-1] if w_e26[-1] > 0 else 0
    d_strength = (d_e20[-1] - d_e60[-1]) / d_e60[-1] if d_e60[-1] > 0 else 0
    ema20_prox = 1 - abs(deviation) / ENTRY_BAND
    shrink_score = 1 - vol_ratio / VOLUME_SHRINK_MULT if vol_ratio < VOLUME_SHRINK_MULT else 0
    key_score = 1 - key_dist_pct / 5.0
    score = (w_strength * 2.0 + d_strength * 1.5 + ema20_prox * 1.5 + shrink_score * 1.0 + key_score * 1.0)
    return {"code": code, "current": current, "w_ema12": w_e12[-1], "w_ema26": w_e26[-1],
            "d_ema20": d_e20[-1], "d_ema60": d_e60[-1], "ema20_deviation_pct": deviation * 100,
            "turnover_yi": turnover / 1e8, "entry": entry, "stop": stop,
            "first_tp": first_tp, "second_tp": second_tp, "stop_pct": sd_pct * 100,
            "stop_source": stop_source, "first_tp_pct": (first_tp - entry) / entry * 100,
            "second_tp_pct": (second_tp - entry) / entry * 100, "tp_method": tp_method,
            "atr": atr_b, "key_price": key_price, "key_msg": key_msg,
            "key_dist_pct": key_dist_pct, "vol_ratio": vol_ratio, "vol_msg": vol_msg,
            "accel_msg": accel_msg, "rr": rr, "score": score,
            "w_trend_strength": w_strength * 100, "d_trend_strength": d_strength * 100,
            "macro_stop_cap": stop_cap, "macro_stop_floor": stop_floor}, "通过"


def build_core_plan(sm: Dict, price: float, profile: Dict) -> Dict:
    zone_low = profile.get("zone_low", 0.60)
    zone_high = profile.get("discount", 0.70)
    eps, fair_pe = sm.get("eps_ttm"), sm.get("fair_pe")
    iv = eps * fair_pe if (eps and eps > 0 and fair_pe and fair_pe > 0) else None
    buy_zone = [round(iv * zone_low, 2), round(iv * zone_high, 2)] if iv else None
    return {"intrinsic_value": _round2(iv), "buy_zone": buy_zone,
            "macro_discount": zone_high, "macro_zone_low": zone_low,
            "add_rule": "每跌10%且季报ROE未恶化，加一档（最多3档）",
            "sell_rules": ["ROE连续2年<10%", "毛利率连续2年下滑",
                           "PE>2×合理PE 或 安全边际<-50%", "护城河消失",
                           "发现更优质+更便宜的机会"]}


def build_satellite_plan(lv: Dict, price: float) -> Dict:
    safe_price = price if price and price > 0 else (lv.get("current") or 0.01)
    return {"entry": lv["entry"], "entry_dist_pct": abs(lv["entry"] - safe_price) / safe_price * 100,
            "stop": lv["stop"], "stop_pct": lv["stop_pct"], "stop_source": lv.get("stop_source", ""),
            "tp1": lv["first_tp"], "tp2": lv["second_tp"], "tp1_pct": lv["first_tp_pct"],
            "tp2_pct": lv["second_tp_pct"], "tp_method": lv.get("tp_method", ""),
            "trailing_pct": MOVE_TP_TRAILING_PCT * 100,
            "time_stop_days": TIME_STOP_DAYS, "rr": lv["rr"], "score": lv["score"],
            "w_trend_strength": lv["w_trend_strength"], "d_trend_strength": lv["d_trend_strength"],
            "vol_ratio": lv["vol_ratio"], "key_dist_pct": lv["key_dist_pct"],
            "accel_msg": lv["accel_msg"], "vol_msg": lv["vol_msg"], "key_msg": lv["key_msg"],
            "turnover_yi": lv["turnover_yi"]}


def _excluded_B(result: Dict, reason: str) -> Dict:
    return {**result, "status": "excluded", "price": result.get("price"), "reason": reason,
            "buffett_total": 0.0, "q_score": 0.0, "v_score": 0.0, "s_score": 0.0, "t_score": 0.0,
            "q_reasons": [], "v_reasons": [], "s_reasons": [], "t_reasons": [],
            "safety_margin": {"safety_margin": None}, "tech_info": {}, "veto_warnings": [],
            "value_gate": False, "quality_lock": False, "valuation_lock": False,
            "livermore": None, "livermore_reason": reason,
            "core_plan": {"intrinsic_value": None, "buy_zone": None, "add_rule": "", "sell_rules": []},
            "satellite_plan": None}


def analyze_B(dl: DataLayer, code: str, profile: Dict) -> Dict:
    result = {"code": code, "name": dl.name_of(code), "industry": dl.industry_of(code)}
    df = dl.fetch_daily(code, n=max(DAILY_LOOKBACK_DAYS + 60, 400), drop_today=True)
    if df is None or len(df) < MIN_KLINE:
        return _excluded_B(result, "K线不足{}".format(0 if df is None else len(df)))
    price = float(df["close"].iloc[-1])
    result["price"] = round(price, 2)
    if price < MIN_PRICE or price > MAX_PRICE:
        return _excluded_B(result, "价格{:.2f}超范围".format(price))
    nm = result["name"]
    if nm and ("ST" in nm.upper() or "退" in nm or "*" in nm):
        return _excluded_B(result, "ST/退市")
    fin = dl.fetch_financials(code)
    if not fin:
        return _excluded_B(result, "无财务数据")
    passed, veto_reasons = munger_veto_B(dl, code, fin, result["industry"])
    if not passed:
        return _excluded_B(result, "芒格否决：" + "；".join(veto_reasons))
    q_score, q_reasons = score_quality_B(fin)
    sm = calc_safety_margin(fin, price)
    v_score, v_reasons = score_valuation(sm)
    s_score, s_reasons = score_safety_B(sm)
    t_score, t_reasons, tech_info = score_technical_B(df)
    buffett_total = q_score + v_score + s_score + t_score
    quality_lock = q_score >= VALUE_QUALITY_LOCK
    safety_val = sm.get("safety_margin")
    if safety_val is None:
        valuation_lock = False
    elif safety_val >= VALUE_SAFETY_TOLERANCE:
        valuation_lock = True
    else:
        valuation_lock = v_score >= VALUE_VSCORE_LOCK
    value_gate = quality_lock and valuation_lock
    lv_result, lv_reason = analyze_livermore(dl, code, df, profile)
    has_lv_signal = lv_result is not None
    if has_lv_signal and value_gate:
        status = "buy"
    elif has_lv_signal and buffett_total >= SCORE_WATCH_B:
        status = "tech_only"
    elif buffett_total >= SCORE_BUY_B:
        status = "wait"
    elif buffett_total >= SCORE_WATCH_B:
        status = "watch"
    else:
        status = "excluded"
    return {**result, "status": status, "price": price,
            "buffett_total": round(buffett_total, 1),
            "q_score": round(q_score, 1), "v_score": round(v_score, 1),
            "s_score": round(s_score, 1), "t_score": round(t_score, 1),
            "q_reasons": q_reasons, "v_reasons": v_reasons,
            "s_reasons": s_reasons, "t_reasons": t_reasons,
            "safety_margin": sm, "tech_info": tech_info, "veto_warnings": veto_reasons,
            "value_gate": value_gate, "quality_lock": quality_lock,
            "valuation_lock": valuation_lock, "livermore": lv_result,
            "livermore_reason": lv_reason,
            "core_plan": build_core_plan(sm, price, profile),
            "satellite_plan": build_satellite_plan(lv_result, price) if lv_result else None}


def calc_combo_score(r: Dict) -> float:
    b = r["buffett_total"]
    sp = r.get("satellite_plan")
    if not sp:
        return b
    lv_norm = max(0.0, min(sp["score"] / 3.0 * 100.0, 100.0))
    rr = sp.get("rr", 0.0) or 0.0
    rr_bonus = max(0.0, min((rr - 1.33) / (5.0 - 1.33) * 10.0, 10.0))
    return round(b * 0.70 + lv_norm * 0.25 + rr_bonus, 1)


def pick_top3_B(buy_list, wait_list, tech_list, watch_list):
    if buy_list:
        for r in buy_list:
            r.setdefault("combo_score", calc_combo_score(r))
            r["_rank_type"] = "strong"
        return sorted(buy_list, key=lambda x: -x["combo_score"])[:3], "strong"
    fallback = []
    for lst, tag in [(wait_list, "wait"), (tech_list, "tech_only"), (watch_list, "watch")]:
        for r in lst:
            r.setdefault("combo_score", calc_combo_score(r) if r.get("satellite_plan") else float(r["buffett_total"]))
            r["_rank_type"] = tag
            fallback.append(r)
    if fallback:
        return sorted(fallback, key=lambda x: -x["combo_score"])[:3], "fallback"
    return [], "empty"


# =====================================================================
# 七、仓位层：固定分数 + 半凯利 + 半仓约束（脚本C）
# =====================================================================
def kelly(p: float, b: float) -> float:
    if b <= 0:
        return 0.0
    return max(p - (1.0 - p) / b, 0.0)


def calc_position(cash: float, buy: float, stop: Optional[float] = None, tp: Optional[float] = None, stop_pct: float = 5.0, tp_pct: float = 8.0, budget_pct: float = 4.0, risk_pct: float = 1.0, cash_ratio: float = 50.0, win: float = 0.5, lot: int = 100) -> Optional[Dict]:
    if cash is None or cash <= 0 or buy is None or buy <= 0:
        return None
    if stop is None:
        stop = buy * (1.0 - stop_pct / 100.0)
    if stop is None or stop <= 0 or stop >= buy:
        return None
    if tp is None:
        tp = buy * (1.0 + tp_pct / 100.0)
    stop_dist = buy - stop
    if stop_dist <= 0:
        return None
    budget = cash * budget_pct / 100.0
    risk_quota = cash * risk_pct / 100.0
    hold_cap = cash * cash_ratio / 100.0
    avail = hold_cap
    lots_budget = int(budget // (buy * lot))
    lots_risk = int(risk_quota // (stop_dist * lot))
    lots_cash = int(max(avail, 0.0) // (buy * lot))
    b = (tp - buy) / stop_dist
    f_star = kelly(win, b)
    lots_kelly = int((cash * f_star / 2.0) // (buy * lot))
    limits = {"资金上限": lots_budget, "风险上限": lots_risk,
              "半仓约束": lots_cash, "凯利上限": lots_kelly}
    lots = min(limits.values())
    return {"buy": buy, "stop": stop, "tp": tp, "stop_dist": stop_dist, "b": b,
            "breakeven": (1.0 / (1.0 + b)) if b > 0 else 1.0, "f_star": f_star,
            "limits": limits, "lots": lots, "shares": lots * lot,
            "cost": lots * lot * buy, "risk_amt": lots * lot * stop_dist}


# =====================================================================
# 八、融合层：两组 TOP3 -> 新 TOP3 + 新最优解
# =====================================================================
def fusion_score(a_res: Optional[Dict], b_res: Dict) -> float:
    a_norm = (a_res["total_score"] / 100.0) if a_res else 0.0
    b_raw = b_res.get("combo_score")
    if b_raw is None:
        b_raw = b_res.get("buffett_total", 0.0) or 0.0
    b_norm = min(b_raw / 100.0, 1.0)
    bonus = 0.05 if b_res.get("satellite_plan") else 0.0
    return round(0.5 * a_norm + 0.5 * b_norm + bonus, 4)


def fuse(A_results: List[Dict], B_all: List[Dict]) -> Dict:
    """A_results: 引擎A有效结果；B_all: 引擎B全部结果（含 excluded）。"""
    A_sorted = sorted(A_results, key=lambda x: (-x["total_score"], x["code"]))
    A_top3 = A_sorted[:3]
    A1 = A_top3[0] if A_top3 else None

    buy_list = [r for r in B_all if r["status"] == "buy"]
    wait_list = [r for r in B_all if r["status"] == "wait"]
    tech_list = [r for r in B_all if r["status"] == "tech_only"]
    watch_list = [r for r in B_all if r["status"] == "watch"]
    B_top3, b_mode = pick_top3_B(buy_list, wait_list, tech_list, watch_list)
    B1 = B_top3[0] if B_top3 else None

    a_by = {r["code"]: r for r in A_results}
    b_by = {r["code"]: r for r in B_all}

    def fusion_of(code: str) -> float:
        return fusion_score(a_by.get(code), b_by.get(code, {}))

    # 候选并集（两组 TOP3 去重）
    union_codes = []
    for r in (A_top3 + B_top3):
        if r["code"] not in union_codes:
            union_codes.append(r["code"])

    # 保留两份最优解
    selected = []
    for r in (A1, B1):
        if r and r["code"] not in [s["code"] for s in selected]:
            selected.append(r)
    selected_codes = {s["code"] for s in selected}

    # 第三支：从并集剩余里选融合分最高者
    rest = [c for c in union_codes if c not in selected_codes]
    rest_sorted = sorted(rest, key=lambda c: (-fusion_of(c), c))
    while len(selected) < 3 and rest_sorted:
        c = rest_sorted.pop(0)
        if c in selected_codes:
            continue
        selected.append(a_by.get(c) or b_by.get(c))
        selected_codes.add(c)

    # 新最优解 = 新 TOP3 中融合分最高者
    if selected:
        best = max(selected, key=lambda r: (fusion_of(r["code"]), r.get("code", "")))
    else:
        best = None
    return {"A_top3": A_top3, "B_top3": B_top3, "b_mode": b_mode,
            "new_top3": selected, "best": best,
            "a_by": a_by, "b_by": b_by, "fusion_of": fusion_of}

# =====================================================================
# 大盘预警层：杰西·利弗莫尔 × MACD(12,26) × EMA(12,26)（日线 / 周线共振）
# =====================================================================
def _macd_ema_frame(df: pd.DataFrame) -> Dict:
    """MACD(12,26,9) 与 EMA(12,26)：日线、周线同一口径计算。"""
    closes = df["close"].astype(float)
    ema_f = closes.ewm(span=MACD_FAST, adjust=False).mean()
    ema_s = closes.ewm(span=MACD_SLOW, adjust=False).mean()
    dif = ema_f - ema_s
    dea = dif.ewm(span=MACD_SIGNAL, adjust=False).mean()
    return {"close": closes,
            "ema12": closes.ewm(span=EMA_FAST, adjust=False).mean(),
            "ema26": closes.ewm(span=EMA_SLOW, adjust=False).mean(),
            "dif": dif, "dea": dea, "macd": (dif - dea) * 2.0,
            "ma20": closes.rolling(20).mean()}


def _macd_dead_cross_age(dif, dea, lookback: int = 60) -> Optional[int]:
    """MACD 最近一次「死叉」（DIF 自上而下穿越 DEA）距今多少根；未找到返回 None。"""
    n = len(dif)
    for k in range(1, min(lookback, n - 1) + 1):
        i = n - k
        if dif.iloc[i] < dea.iloc[i] and dif.iloc[i - 1] >= dea.iloc[i - 1]:
            return k - 1
    return None


def _lower_highs_lows(df: pd.DataFrame) -> Tuple[bool, str]:
    """利弗莫尔「高点降低 + 低点降低」：用 zigzag 枢轴判断下降趋势结构。"""
    if len(df) < 30:
        return False, "样本不足"
    pivots = find_pivots(df["high"].tolist(), df["low"].tolist())
    hs = [p for p in pivots if p[0] == "H"][-2:]
    ls = [p for p in pivots if p[0] == "L"][-2:]
    if len(hs) < 2 or len(ls) < 2:
        return False, "枢轴不足"
    desc = "高点 {:.2f}→{:.2f}，低点 {:.2f}→{:.2f}".format(hs[-2][1], hs[-1][1], ls[-2][1], ls[-1][1])
    return (hs[-1][1] < hs[-2][1] and ls[-1][1] < ls[-2][1]), desc


def _prior_low(df: Optional[pd.DataFrame], n: int) -> Optional[float]:
    """前 n 个交易日（**不含当日**）的最低价，作为利弗莫尔「关键点」支撑位。 必须排除当日：同一根 K 线上 low ≤ close，若把当日 low 也算进区间， 「今收 < 区间最低」就恒为假，关键点破位信号将永不触发（原实现的缺陷）。 """
    if df is None or len(df) < 2:
        return None
    end = len(df) - 1                      # 右端排除当日
    seg = df["low"].iloc[max(0, end - n):end]
    if len(seg) == 0:
        return None
    return float(seg.min())


def judge_market_frame(dfd: Optional[pd.DataFrame], dfw: Optional[pd.DataFrame] = None) -> Optional[Dict]:
    """大盘下跌判定（纯计算，便于离线自检）：返回信号明细与预警等级。 两条线索综合： · 杰西·利弗莫尔：关键点（阶段低点）破位、下降结构（高点/低点同步走低）、 距 52 周高点的大幅回撤、破位放量； · MACD(12,26,9) 与 EMA(12,26) 的【日线】与【周线】共振（死叉 / 空头排列）。 """
    if dfd is None or len(dfd) < MACD_SLOW + MACD_SIGNAL + 5:
        return None
    ind_d = _macd_ema_frame(dfd)
    ind_w = None
    if dfw is not None and len(dfw) >= MACD_SLOW + MACD_SIGNAL + 3:
        ind_w = _macd_ema_frame(dfw)
    price = float(dfd["close"].iloc[-1])
    prev = float(dfd["close"].iloc[-2]) if len(dfd) >= 2 else price
    signals: List[Tuple[int, str]] = []      # (权重, 依据说明)

    # ---- 日线 EMA(12,26) ----
    d_e12, d_e26 = float(ind_d["ema12"].iloc[-1]), float(ind_d["ema26"].iloc[-1])
    if d_e12 < d_e26:
        signals.append((2, "日线 EMA12({:.2f}) < EMA26({:.2f})，空头排列（{:.2f}%）".format(
            d_e12, d_e26, (d_e12 - d_e26) / d_e26 * 100)))
    # ---- 日线 MACD(12,26,9) ----
    d_dif, d_dea = float(ind_d["dif"].iloc[-1]), float(ind_d["dea"].iloc[-1])
    if d_dif < d_dea:
        w, extra = 2, ""
        age = _macd_dead_cross_age(ind_d["dif"], ind_d["dea"])
        if age is not None and age <= MARKET_DEAD_CROSS_DAYS:
            w += 1
            extra += "，{} 根内刚死叉".format(MARKET_DEAD_CROSS_DAYS)
        if d_dea > 0:
            w += 1
            extra += "，位于零轴上方（高位死叉）"
        signals.append((w, "日线 MACD 死叉：DIF({:.3f}) < DEA({:.3f})，柱值 {:.3f}{}".format(
            d_dif, d_dea, float(ind_d["macd"].iloc[-1]), extra)))
    # ---- 日线跌破 MA20 ----
    ma20 = ind_d["ma20"].iloc[-1]
    if pd.notna(ma20) and price < float(ma20):
        signals.append((1, "日线收盘 {:.2f} 跌破 MA20（{:.2f}）".format(price, float(ma20))))

    # ---- 周线 EMA(12,26) 与 MACD(12,26,9) ----
    if ind_w is not None:
        w_e12, w_e26 = float(ind_w["ema12"].iloc[-1]), float(ind_w["ema26"].iloc[-1])
        if w_e12 < w_e26:
            signals.append((2, "周线 EMA12({:.2f}) < EMA26({:.2f})，周线空头（{:.2f}%）".format(
                w_e12, w_e26, (w_e12 - w_e26) / w_e26 * 100)))
        w_dif, w_dea = float(ind_w["dif"].iloc[-1]), float(ind_w["dea"].iloc[-1])
        if w_dif < w_dea:
            w, extra = 2, ""
            if w_dea > 0:
                w += 1
                extra = "，位于零轴上方（周线高位死叉）"
            signals.append((w, "周线 MACD 死叉：DIF({:.3f}) < DEA({:.3f}){}".format(w_dif, w_dea, extra)))

    # ---- 利弗莫尔关键点：跌破阶段低点（以前 N 日、不含当日的低点为支撑位）----
    low20 = _prior_low(dfd, MARKET_LOOKBACK_LOW)
    low60 = _prior_low(dfd, MARKET_LOOKBACK_MID)
    if low60 is not None and price < low60:
        signals.append((4, "利弗莫尔关键点：收盘 {:.2f} 跌破近 {} 日低点 {:.2f}（创阶段新低）".format(
            price, MARKET_LOOKBACK_MID, low60)))
    elif low20 is not None and price < low20:
        signals.append((3, "利弗莫尔关键点：收盘 {:.2f} 跌破近 {} 日低点 {:.2f}".format(
            price, MARKET_LOOKBACK_LOW, low20)))
    # ---- 利弗莫尔下降结构 ----
    is_desc, desc_msg = _lower_highs_lows(dfd)
    if is_desc:
        signals.append((2, "利弗莫尔下降结构：{}".format(desc_msg)))
    # ---- 距 52 周高点回撤 ----
    h52 = float(dfd["high"].tail(250).max())
    if h52 > 0:
        dd = price / h52 - 1.0
        if dd <= -MARKET_DRAWDOWN_DEEP:
            signals.append((2, "距 52 周高点 {:.2f} 回撤 {:.1f}%，高位趋势破坏".format(h52, dd * 100)))
        elif dd <= -MARKET_DRAWDOWN_MID:
            signals.append((1, "距 52 周高点 {:.2f} 回撤 {:.1f}%，高位趋势受损".format(h52, dd * 100)))
    # ---- 破位放量（恐慌抛售）----
    if len(dfd) >= 23:
        v3 = float(dfd["volume"].tail(3).mean())
        v20 = float(dfd["volume"].tail(23).head(20).mean())
        if v20 > 0 and price < prev and v3 / v20 >= MARKET_VOL_SURGE:
            signals.append((2, "破位放量：近 3 日均量是前 20 日均量的 {:.2f} 倍".format(v3 / v20)))

    score = sum(w for w, _ in signals)
    daily_bear = (d_e12 < d_e26) or (d_dif < d_dea)
    weekly_bear = bool(ind_w is not None and (
        float(ind_w["ema12"].iloc[-1]) < float(ind_w["ema26"].iloc[-1])
        or float(ind_w["dif"].iloc[-1]) < float(ind_w["dea"].iloc[-1])))
    if score >= MARKET_SEVERE_SCORE and daily_bear and weekly_bear:
        level = "severe"
    elif score >= MARKET_ALERT_SCORE and daily_bear and weekly_bear:
        level = "alert"
    elif score >= MARKET_WARN_SCORE:
        level = "warn"
    else:
        level = "ok"
    return {"price": price, "score": score, "level": level,
            "daily_bear": daily_bear, "weekly_bear": weekly_bear, "signals": signals,
            "d_ema12": d_e12, "d_ema26": d_e26, "d_dif": d_dif, "d_dea": d_dea,
            "w_ema12": float(ind_w["ema12"].iloc[-1]) if ind_w is not None else None,
            "w_ema26": float(ind_w["ema26"].iloc[-1]) if ind_w is not None else None,
            "w_dif": float(ind_w["dif"].iloc[-1]) if ind_w is not None else None,
            "w_dea": float(ind_w["dea"].iloc[-1]) if ind_w is not None else None,
            "low20": low20, "low60": low60, "high_52w": h52, "bars": len(dfd),
            "has_weekly": ind_w is not None}


_MARKET_LEVEL_TAG = {"severe": "⛔", "alert": "⚠️", "warn": "·", "ok": "✓", "unknown": "?"}
_MARKET_LEVEL_CN = {"severe": "高度预警", "alert": "预警", "warn": "中度关注", "ok": "无预警",
                    "unknown": "数据缺失"}


def analyze_market_index(dl: DataLayer, name: str, symbol: str) -> Optional[Dict]:
    """取大盘指数日线/周线，调用 judge_market_frame 得到大盘判定。"""
    dfd = dl.fetch_index_kline(symbol, "day", MARKET_KLINE_N)
    if dfd is None:
        return None
    dfw = dl.fetch_index_kline(symbol, "week", 130)
    r = judge_market_frame(dfd, dfw)
    if r is None:
        return None
    r.update({"name": name, "symbol": symbol})
    return r


def build_market_alert(dl: DataLayer, verbose: bool = True) -> Dict:
    """汇总各大盘指数的判定：只要有一个处于「预警/高度预警」即视为即将大跌。"""
    details: List[Dict] = []
    for name, symbol in MARKET_INDEXES:
        try:
            r = analyze_market_index(dl, name, symbol)
        except Exception as e:
            r = None
            if verbose:
                print(" [大盘预警] {}（{}）判定异常：{}".format(name, symbol, e))
        if r:
            details.append(r)
        elif verbose:
            print(" [大盘预警] {}（{}）行情数据不足，跳过".format(name, symbol))
    if not details:
        ctx = {"alert": False, "severe": False, "level": "unknown", "score": 0, "details": []}
    else:
        rank = {"severe": 3, "alert": 2, "warn": 1, "ok": 0}
        worst = max(details, key=lambda x: (rank.get(x["level"], 0), x["score"]))
        ctx = {"alert": rank.get(worst["level"], 0) >= 2,
               "severe": worst["level"] == "severe",
               "level": worst["level"], "score": worst["score"], "details": details}
    if verbose:
        print("")
        print("=" * 76)
        print(" 【大盘预警】{}（利弗莫尔关键点 × MACD(12,26) × EMA(12,26) 日线/周线）".format(
            _MARKET_LEVEL_CN.get(ctx["level"], ctx["level"])))
        for r in ctx.get("details", []):
            print(" {} {} 收盘 {:.2f} 预警分 {}（触发线 {}；日线偏空 {} / 周线偏空 {}）".format(
                _MARKET_LEVEL_TAG.get(r["level"], "·"), r.get("name", "大盘"), r["price"], r["score"],
                MARKET_ALERT_SCORE, "是" if r["daily_bear"] else "否",
                "是" if r["weekly_bear"] else "否"))
            for w, msg in r["signals"]:
                print(" [+{}] {}".format(w, msg))
        print("=" * 76)
    return ctx


def market_alert_lines(ctx: Optional[Dict]) -> List[str]:
    """【空仓告警】区块文本（报告与控制台共用）：始终展示状态，命中时列出告警原因。"""
    out = [" " + "─" * 72]
    if not ctx or ctx.get("level") == "unknown":
        out.append(" 【空仓告警】? 大盘行情数据缺失，本次未做大跌判断（不影响其它结论）")
        out.append(" " + "─" * 72)
        return out
    alert = bool(ctx.get("alert"))
    sub = {"severe": "日线/周线下跌共振叠加关键点破位，临近大跌风险，建议空仓或大幅降低仓位",
           "alert": "临近大跌风险，建议降低仓位或空仓观望，等日/周线指标修复再介入",
           "warn": "大盘偏弱、尚未达到空仓线，请控制仓位并收紧止损",
           "ok": "未出现利弗莫尔关键点破位与 MACD/EMA 日周线的下跌共振"}.get(ctx.get("level"), "")
    out.append(" 【空仓告警】{} {}：{}".format(
        "⚠️ 已触发" if alert else "✓ 未触发", _MARKET_LEVEL_CN.get(ctx.get("level"), ""), sub))
    for r in ctx.get("details", []):
        out.append(" {} {} 收盘 {:.2f} 预警分 {} / 触发线 {} （日线偏空 {} / 周线偏空 {}）".format(
            _MARKET_LEVEL_TAG.get(r["level"], "·"), r.get("name", "大盘"), r["price"], r["score"],
            MARKET_ALERT_SCORE, "是" if r["daily_bear"] else "否", "是" if r["weekly_bear"] else "否"))
        for w, msg in r["signals"]:
            out.append(" [+{}] {}".format(w, msg))
        if not r["signals"]:
            out.append(" （各项指标均未触发下跌信号，预警分 0）")
    if alert:
        rank = {"severe": 3, "alert": 2, "warn": 1, "ok": 0}
        worst = max(ctx["details"], key=lambda x: (rank.get(x["level"], 0), x["score"]))
        out.append(" => 空仓告警原因：{} 触发——{}".format(
            worst.get("name", "大盘"), "；".join(msg for _w, msg in worst["signals"]) or "指标共振转空"))
    out.append(" " + "─" * 72)
    return out


def market_alert_text(ctx: Dict) -> Tuple[str, str]:
    """弹窗用（标题, 正文）：正文即【判断依据】逐条。"""
    if not ctx or ctx.get("level") == "unknown":
        return ("大盘预警：数据缺失", "大盘指数行情数据获取失败，本次未做大跌判断。")
    rank = {"severe": 3, "alert": 2, "warn": 1, "ok": 0}
    worst = max(ctx["details"], key=lambda x: (rank.get(x["level"], 0), x["score"]))
    head = {
        "severe": "高度预警：大盘临近大跌（下跌共振 + 关键点破位）",
        "alert": "预警：大盘临近大跌风险",
        "warn": "中度关注：大盘转弱，注意控制仓位",
        "ok": "暂无大跌预警",
    }.get(worst["level"], "大盘预警")
    lines = [head, "", "判断依据（{}）：".format(worst.get("name", "大盘"))]
    for w, msg in worst["signals"]:
        lines.append(" · {}".format(msg))
    if not worst["signals"]:
        lines.append(" · 各项指标均未触发下跌共振")
    lines += ["",
              "综合预警分 {}（触发线 {}）；日线偏空：{}，周线偏空：{}".format(
                  worst["score"], MARKET_ALERT_SCORE,
                  "是" if worst["daily_bear"] else "否", "是" if worst["weekly_bear"] else "否"),
              "指标口径：MACD(12,26,9) 与 EMA(12,26)，日线 + 周线；利弗莫尔关键点为阶段低点破位。"]
    if ctx.get("alert"):
        lines += ["", "建议：降低仓位或空仓观望，待日线/周线 EMA12 上穿 EMA26、MACD 转金叉再择机介入。"]
    return ("⚠️ 大盘大跌预警 · {}".format(worst.get("name", "大盘")), "\n".join(lines))


def show_market_popup(title: str, body: str, timeout: int = MARKET_POPUP_TIMEOUT) -> bool:
    """cmd 弹窗提示（Windows），timeout 秒后自动关闭。 Windows：写一个临时 VBScript，用 WScript.Shell.Popup 弹出提示框（第 2 个参数即自动关闭秒数）； 非 Windows：退化为控制台打印，不影响【结论】与其它显示。 """
    if os.name != "nt":
        print("")
        print(" [cmd 弹窗提示]（当前非 Windows 环境，改为控制台提示）")
        for line in body.splitlines():
            print(" " + line)
        return False
    try:
        stamp = str(int(time.time() * 1000))
        tmp = tempfile.gettempdir()
        body_path = os.path.join(tmp, "mkt_alert_body_{}.txt".format(stamp))
        vbs_path = os.path.join(tmp, "mkt_alert_popup_{}.vbs".format(stamp))
        with open(body_path, "w", encoding="utf-8") as f:
            f.write(body.replace("\n", "\r\n"))
        safe_title = str(title).replace('"', "'").replace("\r", " ").replace("\n", " ")
        crlf = chr(13) + chr(10)
        vbs = crlf.join([
            "Dim fso, st, s, sh",
            'Set fso = CreateObject("Scripting.FileSystemObject")',
            'Set st = CreateObject("ADODB.Stream")',
            "st.Type = 2",
            'st.Charset = "utf-8"',
            "st.Open",
            'st.LoadFromFile "' + body_path + '"',
            "s = st.ReadText",
            "st.Close",
            'Set sh = CreateObject("WScript.Shell")',
            "sh.Popup s, " + str(int(timeout)) + ', "' + safe_title + '", 48',
            "On Error Resume Next",
            'fso.DeleteFile "' + body_path + '", True',
        ]) + crlf
        with open(vbs_path, "w", encoding="utf-16") as f:
            f.write(vbs)
        subprocess.Popen(["wscript.exe", vbs_path])
        return True
    except Exception as e:
        print("")
        print(" [cmd 弹窗提示] 弹窗调用失败（{}），提示内容如下：".format(e))
        for line in body.splitlines():
            print(" " + line)
        return False

# =====================================================================
# 九、报告
# =====================================================================
def _fmt(v, nd=2):
    return "N/A" if v is None else ("{:." + str(nd) + "f}").format(v)


def _pct(v):
    return "N/A" if v is None else "{:+.1f}%".format(v * 100)


def _gain_pct(base, target):
    """止盈/目标相对买入价的涨幅（%）；缺值返回 N/A。"""
    if base and target and base > 0:
        return "+{:.1f}%".format((target - base) / base * 100)
    return "N/A"


def _bscore(b: Dict):
    """引擎B 展示分：有联合分用联合分，否则退回巴芒分。"""
    if not b:
        return None
    v = b.get("combo_score")
    return v if v is not None else b.get("buffett_total")


def _tag_src(r: Dict) -> str:
    return "✅ 双轨共振" if r.get("status") == "buy" else (
        "⏳ 等买点" if r.get("status") == "wait" else (
            "⚡ 仅技术" if r.get("status") == "tech_only" else (
                "· 观察" if r.get("status") == "watch" else "◌ 兜底")))


def _conclusion_levels(a, b):
    """结论用四价，与『仓位依据』同口径：引擎B卫星仓优先，否则引擎A。 返回 (买入, 止损, 止盈1, 止盈2, 来源标签)。"""
    sp = (b or {}).get("satellite_plan")
    if sp and sp.get("entry") and sp.get("stop"):
        return (sp.get("entry"), sp.get("stop"), sp.get("tp1"), sp.get("tp2"), "引擎B·卫星仓")
    lv = (a or {}).get("levels") or {}
    if lv.get("buy") and lv.get("stop"):
        return (lv.get("buy"), lv.get("stop"), lv.get("tp1"), lv.get("tp2"), "引擎A·价值择时")
    return (None, None, None, None, "-")


def build_report(dl: DataLayer, fusion: Dict, total_cnt: int, ok_cnt: int, macro: Dict, cash: float, a_errors: Optional[List[Tuple[str, str, str]]] = None, market: Optional[Dict] = None) -> str:
    lines = []
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    SEP = "=" * 76
    lines.append(SEP)
    lines.append(" 巴芒 × 三贤 · 双引擎融合选股报告 v3.1")
    lines.append(" 报告时间: {}".format(now))
    lines.append(" 候选池: {} 只 | 引擎A有效 {} 只".format(total_cnt, ok_cnt))
    lines.append(" 融合规则: 新TOP3 = [引擎A最优解, 引擎B最优解] + 融合评分最高的第三支")
    lines.append(" 数据源: {}".format(
        "baostock（前复权）" if dl.use_bs else "HTTP备用源（新浪日线 + 东财财务）"))
    lines.append(" 复权口径: {}".format(
        "前复权" if dl.use_bs else "新浪日线为不复权（除权日有跳空，指标供参考）"))
    lines.append(SEP)
    lines.append(" 【宏观闸门】{} 净分 {:+.0f}/范围 -6~+6".format(
        _tier_label(macro.get("tier", "NEUTRAL")), macro.get("score", 0)))
    for x in macro.get("votes", []):
        mark = {1: "[+]", 0: "[ ]", -1: "[-]"}.get(x.get("vote"), "[ ]")
        lines.append(" {} {:<16s} {}".format(mark, x.get("key", ""), x.get("detail", "")))
    pa, pb = macro.get("profile_A", {}), macro.get("profile_B", {})
    lines.append(" => 引擎A执行: 折扣{:g}折 / 止损{:.1f}×ATR或-{:.0f}% / 首批{:.0f}%".format(
        pa.get("discount", 0.7) * 10, pa.get("stop_atr", 1.5), (1 - pa.get("stop_ratio", 0.9)) * 100,
        pa.get("position", 40)))
    lines.append(" => 引擎B执行: 折扣{:g}折 / 止损上限{:.1f}% / 首批{:.0f}%".format(
        pb.get("discount", 0.7) * 10, pb.get("stop_cap", 0.06) * 100, pb.get("position", 20)))
    lines.append(SEP)

    # ---- 新 TOP3 ----
    lines.append("")
    lines.append("★" * 76)
    lines.append("★ 新 TOP3（融合结果） ★".center(76))
    lines.append("★" * 76)

    # 结论速览：一眼可见 买入 / 止损 / 两档止盈
    lines.append(" ── 结论速览（买入 / 止损 / 第一止盈 / 第二止盈）──")
    for i, r in enumerate(fusion["new_top3"], 1):
        code = r["code"]
        a = fusion["a_by"].get(code)
        b = fusion["b_by"].get(code, {})
        buy, stop, tp1, tp2, src = _conclusion_levels(a, b)
        star = " ★新最优解" if (fusion["best"] and fusion["best"]["code"] == code) else ""
        lines.append(" #{rank} {code} {name} 买入 {buy} | 止损 {stop} | "
                     "止盈1 {tp1}({g1}) | 止盈2 {tp2}({g2}) [{src}]{star}".format(
                         rank=i, code=code, name=r.get("name") or "?",
                         buy=_fmt(buy), stop=_fmt(stop), tp1=_fmt(tp1), tp2=_fmt(tp2),
                         g1=_gain_pct(buy, tp1), g2=_gain_pct(buy, tp2), src=src, star=star))
    lines.append("")

    # ---- 【空仓告警】（置于结论下方；不影响【结论】与其它显示）----
    lines.extend(market_alert_lines(market))
    lines.append("")

    for i, r in enumerate(fusion["new_top3"], 1):
        code = r["code"]
        a = fusion["a_by"].get(code)
        b = fusion["b_by"].get(code, {})
        fscore = fusion["fusion_of"](code)
        lines.append("")
        lines.append("─" * 76)
        lines.append(" 新#{rank} {code} {name} 【{ind}】 融合评分 {fs:.3f}".format(
            rank=i, code=code, name=r.get("name") or "?", ind=r.get("industry") or "?", fs=fscore))
        src_tags = []
        if fusion["A_top3"] and fusion["A_top3"][0]["code"] == code:
            src_tags.append("引擎A最优解")
        if fusion["B_top3"] and fusion["B_top3"][0]["code"] == code:
            src_tags.append("引擎B最优解")
        if src_tags:
            lines.append(" 来源：{}".format(" / ".join(src_tags)))
        if fusion["best"] and fusion["best"]["code"] == code:
            lines.append(" ★★★★★ 新最优解 ★★★★★")
        lines.append(" 引擎B状态: {} 引擎A总分: {} 引擎B联合分: {}".format(
            _tag_src(b), _fmt(a["total_score"]) if a else "N/A(未过A否决)",
            _fmt(_bscore(b))))
        lines.append("─" * 76)

        # 引擎A 视角
        lines.append(" [引擎A · 价值择时轨] 四维评分 质量{} / 估值{} / 安全{} / 技术{}".format(
            _fmt(a["quality_score"]) if a else "-", _fmt(a["valuation_score"]) if a else "-",
            _fmt(a["safety_score"]) if a else "-", _fmt(a["technical_score"]) if a else "-"))
        if a:
            lv = a["levels"]
            _b = lv.get("buy") or 0
            lines.append(" 建议买入 {:.2f}（{}） | 止损 {:.2f} | 止盈1 {:.2f}({}) / 止盈2 {:.2f}({})".format(
                _b, lv.get("buy_reason", ""), lv.get("stop") or 0,
                lv.get("tp1") or 0, _gain_pct(_b, lv.get("tp1")),
                lv.get("tp2") or 0, _gain_pct(_b, lv.get("tp2"))))
            lines.append(" 止盈口径 {} | 内在价值 {} | 安全边际 {}".format(
                lv.get("tp_method", ""), _fmt(lv.get("intrinsic_value")),
                _pct(a["safety_margin"].get("safety_margin"))))
            # 「亢龙有悔」：现价距52周高点过近时的关键点警示（原已算出，接回输出）
            if lv.get("key_point_warning"):
                lines.append(" {}".format(lv["key_point_warning"]))
            # 「履霜坚冰至」：未构成否决的芒格软性提示（原已算出，接回输出）
            if a.get("veto_warnings"):
                lines.append(" ⚠️ 芒格提示：{}".format("；".join(a["veto_warnings"])))
        else:
            lines.append(" 未通过引擎A（芒格否决/数据不足），仅按引擎B评估")

        # 引擎B 视角
        if b:
            lines.append(" [引擎B · 双轨共振轨] 巴芒 {}（质量{}/估值{}/安全{}/技术{}）".format(
                _fmt(b.get("buffett_total")), _fmt(b.get("q_score")), _fmt(b.get("v_score")),
                _fmt(b.get("s_score")), _fmt(b.get("t_score"))))
            sp = b.get("satellite_plan")
            if sp:
                lines.append(" 利弗莫尔 {}".format(sp.get("accel_msg", "")))
                lines.append(" 卫星仓买点 {:.2f}（距现价{:.2f}%） 止损 {:.2f}（-{:.2f}%） 盈亏比 {:.2f}".format(
                    sp.get("entry", 0), sp.get("entry_dist_pct", 0), sp.get("stop", 0),
                    sp.get("stop_pct", 0), sp.get("rr", 0)))
                lines.append(" 卫星仓止盈 {:.2f}(+{:.1f}%) / {:.2f}(+{:.1f}%) 口径 {}".format(
                    sp.get("tp1", 0), sp.get("tp1_pct", 0), sp.get("tp2", 0),
                    sp.get("tp2_pct", 0), sp.get("tp_method", "")))
            else:
                lines.append(" 利弗莫尔未触发: {}".format(b.get("livermore_reason", "")))
            cp = b.get("core_plan") or {}
            if cp.get("buy_zone"):
                lines.append(" 核心仓买区 {:.2f} ~ {:.2f}".format(cp["buy_zone"][0], cp["buy_zone"][1]))

        # 仓位（脚本C）
        entry = None
        stop = None
        tp = None
        if b and b.get("satellite_plan"):
            entry, stop, tp = b["satellite_plan"]["entry"], b["satellite_plan"]["stop"], b["satellite_plan"]["tp1"]
        elif a:
            entry, stop, tp = a["levels"].get("buy"), a["levels"].get("stop"), a["levels"].get("tp1")
        if entry and stop and tp:
            pos = calc_position(cash, entry, stop, tp)
            if pos and pos["lots"] > 0:
                lines.append(" [仓位] 依据买入 {:.2f} / 止损 {:.2f} / 止盈 {:.2f}：建议挂 {} 手（{}股，占用约 {:.0f} 元）".format(
                    entry, stop, tp, pos["lots"], pos["shares"], pos["cost"]))
                lines.append(" 四道上限(手) 资金{} / 风险{} / 半仓{} / 凯利{}；赔率{:.2f}，盈亏平衡胜率{:.1%}".format(
                    pos["limits"]["资金上限"], pos["limits"]["风险上限"], pos["limits"]["半仓约束"],
                    pos["limits"]["凯利上限"], pos["b"], pos["breakeven"]))
            else:
                lines.append(" [仓位] 按当前参数建议 0 手（资金/风险约束下不宜建仓）")

    # ---- 两引擎原始 TOP3 ----
    lines.append("")
    lines.append(SEP)
    lines.append(" 附：两引擎各自 TOP3（融合的数据来源）")
    lines.append(SEP)
    lines.append(" [引擎A · 价值择时轨] TOP3（按四维总分）")
    for i, r in enumerate(fusion["A_top3"], 1):
        lines.append(" A{} {} {} 总分 {:.1f}".format(
            i, r["code"], r.get("name") or "?", r["total_score"]))
    if not fusion["A_top3"]:
        lines.append(" （无有效标的）")
    lines.append(" [引擎B · 双轨共振轨] TOP3（模式 {}，按联合分）".format(fusion["b_mode"]))
    for i, r in enumerate(fusion["B_top3"], 1):
        lines.append(" B{} {} {} 巴芒 {:.1f} / 联合 {:.1f} {}".format(
            i, r["code"], r.get("name") or "?", r.get("buffett_total", 0),
            r.get("combo_score", 0), _tag_src(r)))
    if not fusion["B_top3"]:
        lines.append(" （无合格标的）")

    # ---- 引擎A剔除明细（承接原脚本的诊断摘要，异常不再被静默吞掉） ----
    if a_errors:
        cats: Dict[str, int] = {}
        for _c, _n, why in a_errors:
            key = str(why).split("：")[0].split("（")[0]
            cats[key] = cats.get(key, 0) + 1
        lines.append("")
        lines.append(SEP)
        lines.append(" 附：引擎A剔除明细（共 {} 只，未进入引擎A评分）".format(len(a_errors)))
        lines.append(" 分类: {}".format(" / ".join(
            "{} {}只".format(k, v) for k, v in sorted(cats.items(), key=lambda x: -x[1]))))
        for c_, n_, why in a_errors[:12]:
            lines.append(" {} {} {}".format(c_, n_ or "?", why))
        if len(a_errors) > 12:
            lines.append(" ……（其余 {} 只略）".format(len(a_errors) - 12))
        lines.append(SEP)

    lines.append("")
    lines.append(SEP)
    lines.append(" 【卖出纪律】")
    lines.append(" 核心仓（巴芒轨）: ROE连续2年<10% / 毛利率连续2年下滑 / 护城河消失 / PE>2×合理PE")
    lines.append(" 卫星仓（利弗莫尔轨）: 破结构止损离场 / 第一止盈(≥max(1.5R,1ATR,+8%))平33% / "
                 "第二止盈(≥max(3.5R,2.5ATR,+15%))平33% / 余仓移动3% / 10日时间止损")
    lines.append(" 两档止盈口径: 第一止盈 ≥ max(2R,1.5ATR,+5%)；第二止盈 ≥ max(3.5R,3ATR,+10%,1.6×第一档)，"
                 "且不越内在价值；")
    lines.append(" 两档间距 ≥ max(1ATR,3%×买入价)，同一标的两档止盈永不相等"
                 "（R=买入价-止损价）")
    lines.append(" ⚠️ 仅供学习参考，不构成投资建议；A股T+1，涨跌停与除权除息请自行核对。")
    lines.append(SEP)
    return "\n".join(lines)

# =====================================================================
# 十、离线自检（不联网）
# =====================================================================
def selftest() -> int:
    """离线自检：不联网，校验核心函数的不变量与边界，确保融合逻辑无退化。"""
    import random
    random.seed(20261213)
    fails: List[str] = []

    def chk(cond, msg):
        if cond:
            print(" ✅ {}".format(msg))
        else:
            print(" ❌ {}".format(msg))
            fails.append(msg)

    print("=" * 76)
    print(" 融合脚本离线自检（不联网）")
    print("=" * 76)

    # 1) 候选池与代码规范化
    chk(all(len(c) == 6 and c.isdigit() for c in ALL_CODES),
        "候选池 {} 只，代码均为 6 位数字".format(len(ALL_CODES)))
    chk(len(ALL_CODES) == len(set(ALL_CODES)), "候选池无重复代码")
    for raw, want in [("sh.600598", "600598"), ("600598", "600598"), ("sh600598", "600598"),
                      ("000001", "000001"), ("sz000001", "000001"), ("bj430047", "430047")]:
        chk(_normalize(raw) == want, "_normalize('{}') -> '{}'".format(raw, want))

    # 2) 引擎A：买 / 止损 / 止盈 不变量（3 档 × 300 组随机行情）
    bad = []
    for tier in ("RISK_ON", "NEUTRAL", "RISK_OFF"):
        prof = MACRO_PROFILE_A[tier]
        for _ in range(300):
            price = round(random.uniform(2, 300), 2)
            ind = {"close": price,
                   "atr": round(random.uniform(0.01, price * 0.08), 3),
                   "prev_low": round(price * random.uniform(0.85, 1.02), 2),
                   "ma10": round(price * random.uniform(0.80, 1.05), 2),
                   "ma20": round(price * random.uniform(0.78, 1.05), 2),
                   "boll_lower": round(price * random.uniform(0.80, 1.02), 2),
                   "recent_low": round(price * random.uniform(0.75, 1.00), 2),
                   "ema12": round(price * random.uniform(0.90, 1.10), 2),
                   "ema26": round(price * random.uniform(0.90, 1.10), 2),
                   "high_52w": round(price * random.uniform(1.00, 1.50), 2)}
            sm = {"eps_ttm": round(random.uniform(0.2, 5.0), 2),
                  "fair_pe": random.choice([6.0, 8.5, 15.0])}
            lv = calc_trade_levels_A(ind, sm, prof)
            b_, s_, t1, t2 = lv["buy"], lv["stop"], lv["tp1"], lv["tp2"]
            if not (b_ and 0 < b_ <= price * 0.99 + 1e-6):
                bad.append(("buy", tier, price, b_))
            if not (s_ and 0 < s_ < b_):
                bad.append(("stop", tier, price, s_, b_))
            if not (t1 and t2 and 0 < t1 < t2):
                bad.append(("tp", tier, price, t1, t2))
            elif (t2 - t1) < 0.02:
                bad.append(("tp_gap", tier, price, t1, t2))
    chk(not bad, "引擎A 900 组随机行情满足 buy≤现价99折、stop<buy、tp1<tp2 且两档间距≥0.02 元")

    # 2b) 分档止盈核心函数：两档永不相等、梯度充分、涨幅达标、内在价值封顶
    bad_tp = []
    for _ in range(4000):
        price = round(random.uniform(1.0, 3000), 2)
        atr = round(random.uniform(0.001, price * 0.15), 4)
        buy = round(price * random.uniform(0.85, 0.99), 2)
        stop = round(buy * random.uniform(0.85, 0.98), 2)
        iv = round(buy * random.uniform(0.5, 3.0), 2)
        for params in ((TP_R1, TP_R2, TP_ATR1, TP_ATR2, TP_MIN_GAIN1, TP_MIN_GAIN2),
                       (TP_B_R1, TP_B_R2, TP_B_ATR1, TP_B_ATR2, FIRST_TP_PCT, SECOND_TP_PCT)):
            t1, t2, _m = calc_two_tier_tp(buy, stop, atr, iv,
                                          r1=params[0], r2=params[1], atr1=params[2],
                                          atr2=params[3], min_gain1=params[4], min_gain2=params[5])
            u = max(atr, ATR_FALLBACK_PCT * buy)
            min_gap = max(TP_GAP_ATR * u, TP_GAP_PCT * buy)
            risk = buy - stop
            if not (t1 and t2 and 0 < t1 < t2):
                bad_tp.append(("两档相等或顺序错", buy, stop, atr, iv, t1, t2))
            elif (t2 - t1) < min_gap - 1e-9:                       # 梯度下限
                bad_tp.append(("间距不足", buy, stop, atr, iv, t1, t2, round(t2 - t1, 3)))
            elif (t1 - buy) < max(params[0] * risk, params[2] * u, params[4] * buy) - 0.01:
                bad_tp.append(("第一档未达标尺下限", buy, stop, atr, iv, t1))
            elif (t1 - buy) < params[0] * risk - 0.011:            # 盈亏比不得低于目标（留出一分钱的取整余量）
                bad_tp.append(("第一档盈亏比不足", buy, stop, atr, iv, t1, risk))
            elif iv > buy and (iv - buy) >= (t1 - buy) + min_gap and (t2 - iv) > 0.02:
                bad_tp.append(("未按内在价值封顶", buy, stop, atr, iv, t1, t2))
    chk(not bad_tp, "分档止盈 8000 组随机输入满足 tp1<tp2、梯度≥最小间距、标尺下限、盈亏比、内在价值封顶")

    # 2c) 内在价值封顶：给足上行空间时第二止盈不越过内在价值
    for _buy, _iv in [(10.0, 20.0), (10.0, 14.0), (100.0, 190.0), (2.0, 4.5)]:
        _t1, _t2, _m = calc_two_tier_tp(_buy, _buy * 0.9, _buy * 0.01, _iv)
        chk(_t2 <= _iv + 1e-9, "内在价值封顶：买入{} 内在价值{} -> 第二止盈 {} ≤ 内在价值".format(_buy, _iv, _t2))
    # 2d) 相同输入下两档必须不同（回归原缺陷：ATR 极小 + 高价股曾出现 tp1=tp2）
    for _buy, _stop, _atr in [(2516.46, 2264.82, 0.007), (232.17, 208.96, 0.003), (4.08, 3.67, 0.001),
                              (232.18, 209.0, 0.007), (2.4, 2.1, 0.002)]:
        _t1, _t2, _m = calc_two_tier_tp(_buy, _stop, _atr, None)
        chk(_t1 < _t2, "回归：买入{} ATR{} -> 止盈1 {} < 止盈2 {}".format(_buy, _atr, _t1, _t2))
    # 2e) 低价股取整边界：第一止盈必须严格高于买入价，第二档严格高于第一档
    for _buy in (0.01, 0.02, 0.05, 0.10, 0.20, 0.99):
        for _stop in (None, round(_buy * 0.9, 2)):
            _t1, _t2, _m = calc_two_tier_tp(_buy, _stop, 0.001, None)
            chk(_t1 > _buy and _t2 > _t1,
                "低价股：买入{} -> 止盈1 {} > 买入 且 止盈2 {} > 止盈1".format(_buy, _t1, _t2))

    # 3) 评分上界与边界
    fin = {"annual": [{"year": y, "roe": 20.0, "gp_margin": 45.0, "np_margin": 18.0,
                       "cfo_to_np": 1.2, "net_profit": 1e9, "liability": 40.0,
                       "yoy_ni": 8.0, "eps_ttm": 2.0} for y in range(2019, 2024)],
           "latest": {"year": 2024, "quarter": 4, "roe": 20.0, "gp_margin": 45.0,
                      "np_margin": 18.0, "eps_ttm": 2.0}}
    qa, _ = score_quality_A(fin)
    qb, _ = score_quality_B(fin)
    chk(0 <= qa <= W_QUALITY, "引擎A质量分 {} ∈ [0, {}]".format(qa, W_QUALITY))
    chk(0 <= qb <= 40, "引擎B质量分 {} ∈ [0, 40]".format(qb))
    chk(fusion_score(None, {}) == 0.0, "fusion_score(空,空) = 0")
    chk(fusion_score({"total_score": 100.0}, {"combo_score": 100.0}) <= 1.05,
        "fusion_score 上界 ≤ 1.05")

    # 4) 融合规则：A1/B1 必进新 TOP3，新 TOP3 不重复，最优解在内
    A = [{"code": "000001", "name": "平安银行", "total_score": 64.0},
         {"code": "600015", "name": "华夏银行", "total_score": 64.0},
         {"code": "600598", "name": "北大荒", "total_score": 60.0}]
    B = [{"code": "600015", "name": "华夏银行", "status": "wait", "buffett_total": 67.5},
         {"code": "601166", "name": "兴业银行", "status": "wait", "buffett_total": 60.5},
         {"code": "600598", "name": "北大荒", "status": "wait", "buffett_total": 56.0}]
    fz = fuse(A, B)
    got = [r["code"] for r in fz["new_top3"]]
    chk(1 <= len(got) <= 3, "新 TOP3 数量 {} ∈ [1, 3]".format(len(got)))
    chk(len(got) == len(set(got)), "新 TOP3 无重复：{}".format(got))
    chk(fz["A_top3"][0]["code"] in got, "引擎A最优解 {} 在新 TOP3 内".format(fz["A_top3"][0]["code"]))
    chk(fz["B_top3"][0]["code"] in got, "引擎B最优解 {} 在新 TOP3 内".format(fz["B_top3"][0]["code"]))
    chk(bool(fz["best"]) and fz["best"]["code"] in got, "新最优解在新 TOP3 内")

    # 5) 仓位层：四道上限与手数关系
    pos = calc_position(200000.0, 12.0, 11.0, 13.5)
    chk(pos is not None, "仓位函数在合法参数下返回结果")
    if pos:
        chk(pos["lots"] >= 0, "手数非负（{} 手）".format(pos["lots"]))
        chk(pos["shares"] == pos["lots"] * 100, "股数 = 手数 × 100")
        chk(pos["cost"] <= 200000.0 + 1e-6, "占用资金不超总资金")
        chk(pos["lots"] <= min(pos["limits"].values()), "手数不超过四道上限")
        chk(0.0 <= pos["breakeven"] <= 1.0, "盈亏平衡胜率 ∈ [0,1]")

    # 6) 大盘预警：合成行情（单边上扬 / 见顶回落 / 中度回落）校验判定方向
    def _synth_df(closes, vols=None):
        idx = pd.date_range("2024-01-01", periods=len(closes), freq="B")
        return pd.DataFrame({"date": idx, "open": closes,
                             "high": [c * 1.006 for c in closes],
                             "low": [c * 0.994 for c in closes],
                             "close": closes,
                             "volume": vols or [1.0e9] * len(closes)})

    _up = [3000.0 + 8.0 * i for i in range(160)]
    _fall = _up + [_up[-1] - 12.0 * i for i in range(1, 71)]
    _mid = _up + [_up[-1] + 8.0 - 6.0 * i for i in range(1, 41)]
    # 高位滞涨后再放量破位：回归旧「死代码」缺陷，验证关键点破位信号确实会触发
    _base = [3000.0 + 5.0 * i for i in range(120)]        # 24 周缓涨
    _osc = [3580.0 + (10.0 if i % 2 == 0 else -10.0) for i in range(60)]   # 12 周高位滞涨
    _brk = _base + _osc + [_osc[-1] - 45.0 * i for i in range(1, 16)]      # 大斜率破位
    _df_up, _df_fall, _df_mid = _synth_df(_up), _synth_df(_fall), _synth_df(_mid)
    _df_brk = _synth_df(_brk)
    _r_up = judge_market_frame(_df_up, DataLayer._to_weekly(_df_up))
    _r_fall = judge_market_frame(_df_fall, DataLayer._to_weekly(_df_fall))
    _r_mid = judge_market_frame(_df_mid, DataLayer._to_weekly(_df_mid))
    _r_brk = judge_market_frame(_df_brk, DataLayer._to_weekly(_df_brk))
    chk(_r_up is not None and _r_up["level"] == "ok",
        "大盘预警：单边上扬不触发大跌（预警分 {}）".format(_r_up["score"] if _r_up else "?"))
    chk(_r_fall is not None and _r_fall["level"] in ("alert", "severe"),
        "大盘预警：见顶回落触发预警（预警分 {}，等级 {}）".format(
            _r_fall["score"] if _r_fall else "?", _r_fall["level"] if _r_fall else "?"))
    chk(_r_mid is not None and _r_mid["level"] in ("warn", "alert", "severe"),
        "大盘预警：中度回落进入关注/预警档（预警分 {}，等级 {}）".format(
            _r_mid["score"] if _r_mid else "?", _r_mid["level"] if _r_mid else "?"))
    _pl20, _all20 = _prior_low(_df_brk, 20), float(_df_brk["low"].tail(20).min())
    chk(_pl20 is not None and _pl20 > _all20,
        "_prior_low 排除当日最低价（{} > 含当日的 {}）".format(_pl20, _all20))
    chk(_r_brk is not None and any("关键点" in msg for _w, msg in _r_brk["signals"]),
        "大盘预警：横盘后破位触发利弗莫尔关键点信号（预警分 {}）".format(
            _r_brk["score"] if _r_brk else "?"))
    chk(_r_brk is not None and _r_brk["level"] in ("alert", "severe"),
        "大盘预警：关键点破位进入预警档（等级 {}）".format(
            _r_brk["level"] if _r_brk else "?"))
    _mt = market_alert_text({"alert": True, "severe": False, "level": "alert", "score": 12,
                             "details": [_r_fall]})[1]
    chk("判断依据" in _mt and "建议" in _mt, "弹窗/告警文本包含判断依据与处置建议")
    _ml = market_alert_lines({"alert": False, "severe": False, "level": "ok", "score": 1,
                              "details": [_r_up]})
    chk(any("【空仓告警】" in _x for _x in _ml), "【空仓告警】区块可正常生成")

    print("-" * 76)
    if fails:
        print(" 自检失败 {} 项：".format(len(fails)))
        for f in fails:
            print(" - {}".format(f))
        return 1
    print(" 自检全部通过 ✅")
    return 0


# =====================================================================
# 十一、主流程
# =====================================================================
def main(argv=None):
    parser = argparse.ArgumentParser(description="巴芒 × 三贤 · 双引擎融合选股脚本 v3.1")
    parser.add_argument("--limit", type=int, default=0, help="只扫描前 N 只（快速验证）")
    parser.add_argument("--no-macro", action="store_true", help="关闭宏观抓取（直接中性档）")
    parser.add_argument("--no-sleep", action="store_true", help="跳过节流")
    parser.add_argument("--use-baostock", action="store_true",
                        help="改用 baostock 数据源（默认使用更快的 HTTP 备用源）")
    parser.add_argument("--cash", type=float, default=200000.0, help="仓位计算用总资金（默认 20 万）")
    parser.add_argument("--out", default="", help="报告输出文件名")
    parser.add_argument("--selftest", action="store_true",
                        help="离线自检：校验核心函数不变量与边界（不联网）")
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()

    sleep_sec = 0 if args.no_sleep else 0.12
    codes = ALL_CODES[:args.limit] if args.limit and args.limit > 0 else ALL_CODES

    print("=" * 76)
    print(" 巴芒 × 三贤 · 双引擎融合选股脚本 v3.1")
    print(" 引擎A(价值择时) + 引擎B(双轨共振) 各自出 TOP3 → 融合成新 TOP3 + 新最优解")
    print(" 候选池: {} 只 | 剔除当日: 是".format(len(codes)))
    print("=" * 76)

    if args.no_macro:
        global MACRO_ENABLE
        MACRO_ENABLE = False
    macro = build_macro_layer(verbose=not args.no_macro)

    dl = DataLayer(prefer_baostock=args.use_baostock)
    dl.load_meta(codes)

    # 并发预取行情与财务（两引擎随后直接读缓存，避免逐只串行等待）
    workers = 1 if dl.use_bs else 8   # baostock 全局单连接，必须串行
    print("[预取] 并发拉取 {} 只的日线/周线/财务 ...".format(len(codes)), flush=True)

    def _prefetch(c: str):
        if sleep_sec:
            time.sleep(sleep_sec)
        try:
            dl.fetch_daily(c, 400, drop_today=False)
            dl.fetch_weekly(c, 120)
            dl.fetch_financials(c)
        except Exception:
            pass

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(_prefetch, codes))
    print("[预取] 完成", flush=True)

    A_results: List[Dict] = []
    B_all: List[Dict] = []
    a_errors: List[Tuple[str, str, str]] = []
    prof_a, prof_b = macro["profile_A"], macro["profile_B"]
    for i, code in enumerate(codes, 1):
        nm = dl.name_of(code) or "?"
        print("[{:>3}/{}] {} {} ...".format(i, len(codes), code, nm), end=" ", flush=True)
        a_res, a_err = None, "未通过（未返回原因）"
        try:
            a_res, a_err = analyze_A(dl, code, prof_a, drop_today=True)
        except Exception as e:
            a_res, a_err = None, "A异常：{}".format(e)
        try:
            b_res = analyze_B(dl, code, prof_b)
        except Exception as e:
            b_res = _excluded_B({"code": code, "name": nm, "industry": dl.industry_of(code)},
                                "B异常：{}".format(e))
        if a_res:
            A_results.append(a_res)
        else:
            a_errors.append((code, nm, a_err or "未通过"))
        B_all.append(b_res)
        a_tag = "A✓{:.1f}".format(a_res["total_score"]) if a_res else "A×"
        b_tag = "B[{}]{:.1f}".format(b_res.get("status", "?")[:5], b_res.get("buffett_total", 0))
        print("{} {}".format(a_tag, b_tag))
        if a_err and str(a_err).startswith("A异常"):
            print(" ↳ {}".format(a_err))

    fusion = fuse(A_results, B_all)
    market = build_market_alert(dl, verbose=True)
    report = build_report(dl, fusion, len(codes), len(A_results), macro, args.cash, a_errors, market)

    out = args.out or "双引擎融合选股报告_{}.txt".format(datetime.now().strftime("%Y%m%d_%H%M%S"))
    try:
        with open(out, "w", encoding="utf-8") as f:
            f.write(report)
        print("\n[报告已保存] {}".format(os.path.abspath(out)))
    except Exception as e:
        print("\n[报告写入失败] {}".format(e))

    print("\n" + report)

    # 控制台结论：新 TOP3（含买入 / 止损 / 两档止盈）
    print("\n" + "=" * 76)
    print(" 结论：新 TOP3（买入 / 止损 / 第一止盈 / 第二止盈）")
    for i, r in enumerate(fusion["new_top3"], 1):
        code = r["code"]
        a = fusion["a_by"].get(code)
        b = fusion["b_by"].get(code, {})
        buy, stop, tp1, tp2, src = _conclusion_levels(a, b)
        tag = " ★新最优解" if (fusion["best"] and fusion["best"]["code"] == code) else ""
        print(" #{rank} {code} {name} 买入 {buy} | 止损 {stop} | "
              "止盈1 {tp1}({g1}) | 止盈2 {tp2}({g2}) 融合评分 {fs:.3f} [{src}]{tag}".format(
                  rank=i, code=code, name=r.get("name") or "?",
                  buy=_fmt(buy), stop=_fmt(stop), tp1=_fmt(tp1), tp2=_fmt(tp2),
                  g1=_gain_pct(buy, tp1), g2=_gain_pct(buy, tp2),
                  fs=fusion["fusion_of"](code), src=src, tag=tag))
    print("=" * 76)

    # ---- 【空仓告警】置于结论下方（不影响上方【结论】与其它显示）----
    print("")
    for line in market_alert_lines(market):
        print(line)

    # 判定大盘即将大跌时，弹出 cmd 提示（20 秒后自动关闭）
    if market.get("alert"):
        title, body = market_alert_text(market)
        show_market_popup(title, body, MARKET_POPUP_TIMEOUT)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n已中断。")
    except Exception as e:
        print("\n运行出错: {}".format(e))
        import traceback
        traceback.print_exc()
