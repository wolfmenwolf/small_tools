# -*- coding: utf-8 -*-
# ============================================================
# 注册链接（点击直达）：
# https://www.mitkzrhvxpw.net/join/XS5YSQKP
# https://partner.bitget.store/bg/VZWAS7
# ============================================================
""" 美股巴芒双轨 · 价值择时扫描器 v1.2 ============================================================= Buffett-Munger Dual-Track Value Scanner (US Edition) v1.1 修复（相比 v1.0）： 1. calc_safety_margin 中 eps 死代码 → 真降级逻辑 2. fetch_daily 时区处理 → 保留 UTC 日期，美东小时判断收盘 3. annual_roe 取最新非 None 值 4. 删除 numpy / _pct 死代码 5. Adjustment.SPLIT → Adjustment.ALL（前复权） 6. pytz 支持夏令时 7. eps 从 net_profit/shares 降级计算 8. 过滤 annual 中全空无效记录 9. total_liab 增加 "Total Liab" 兼容旧版 yfinance v1.2 变更（相比 v1.1）： 1. 放宽兜底：财务缺失/未过芒格清单不再直接淘汰，改为"放宽兜底"标的参与排序 2. 必有 TOP3：严格合格标的优先；不足 3 只时用兜底标的补足，确保榜单恒有 3 条 3. TOP3 第 1 名恒标注"最优解" 4. 报告/控制台新增"严格合格 / 放宽兜底 / 无法评估"三分类统计 融合五套体系： ① 巴菲特：能力圈 + 护城河 + 安全边际 + 长期持有 ② 芒格 ：反向清单 + 少而精 ③ 健辉双轨1：MA/MACD/RSI/布林/量比/ATR/近20日低 ④ 健辉双轨2：EMA纠缠、offset位置倍数、前日低埋单、步长向下取整 ⑤ 利弗莫尔：趋势过滤 + 止损刚性 + 不摊平 + 关键点警示 输出：控制台 TOP3 摘要 + txt 完整报告 权重：护城河35 + 估值30 + 安全15 + 技术20 = 100 ⚠️ 仅供学习参考，不构成投资建议。 """

import sys
import math
import time
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

if sys.version_info < (3, 8):
    print("需要 Python 3.8+，当前 {}.{}.{}".format(
        sys.version_info.major, sys.version_info.minor, sys.version_info.micro))
    sys.exit(1)

try:
    import pandas as pd
except ImportError as e:
    print("缺少依赖: {}".format(e))
    print(" python -m pip install pandas")
    sys.exit(1)

try:
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from alpaca.data.enums import Adjustment, DataFeed
except ImportError as e:
    print("缺少依赖: {}".format(e))
    print(" python -m pip install alpaca-py")
    sys.exit(1)

try:
    import yfinance as yf
except ImportError as e:
    print("缺少依赖: {}".format(e))
    print(" python -m pip install yfinance")
    sys.exit(1)

# pytz 是 yfinance 的依赖，通常会随 yfinance 一起装；缺失时降级为 UTC-5
try:
    import pytz
    EASTERN = pytz.timezone("America/New_York")
    _TZ_HAS_DST = True
except ImportError:
    EASTERN = timezone(timedelta(hours=-5))
    _TZ_HAS_DST = False


# ============================================================
# 一、配置
# ============================================================
ALPACA_API_KEY = "PKD6WJSTMG2YOIT5CAJZZC4XPB"
ALPACA_SECRET_KEY = "2gFRvFi1LE4SbR1trWSRfzdxuQSCmWK5sWo5UDVrgtmY"

if not ALPACA_API_KEY or not ALPACA_SECRET_KEY:
    print("请设置环境变量 ALPACA_API_KEY / ALPACA_SECRET_KEY")
    sys.exit(1)

STOCK_POOL = [
    # 科技（7）
    "AAPL", "MSFT", "NVDA", "GOOGL", "META", "AMD", "NFLX",
    # 消费/零售（4）
    "TSLA", "AMZN", "WMT", "COST",
    # 金融（3）
    "JPM", "V", "BAC",
    # 医药（3）
    "JNJ", "UNH", "PFE",
    # 能源（2）
    "XOM", "CVX",
    # 消费必需品（3）
    "KO", "PEP", "PG",
    # 工业（2）
    "CAT", "HON",
]
# 说明：QQQ / SPY 为 ETF 无财报，已从候选池移除

# ---- 财务/价值阈值 ----
FINANCIAL_YEARS = 4
MIN_ROE = 12.0
EXCELLENT_ROE = 15.0
MIN_GROSS_MARGIN = 20.0
MAX_LIABILITY = 65.0
MIN_CFO_TO_NP = 0.8
MIN_LISTED_YEARS = 5
MIN_SAFETY_MARGIN = 0.30
MIN_PRICE = 0.5
MAX_PRICE = 5000.0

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
MIN_KLINE = 60
MARKET_CLOSE_HOUR = 16       # 美东收盘时间 16:00

# ---- 利弗莫尔参数 ----
LIVERMORE_KEY_POINT_RATIO = 0.95

# ---- 打分权重 ----
W_QUALITY = 35
W_VALUATION = 30
W_SAFETY = 15
W_TECHNICAL = 20

SCORE_STRONG_BUY = 75
SCORE_BUY = 60
SCORE_WATCH = 50

BEIJING = timezone(timedelta(hours=8))


# ============================================================
# 二、基础工具
# ============================================================
_NAME_MAP: Dict[str, str] = {}
_INDUSTRY_MAP: Dict[str, str] = {}
_INFO_CACHE: Dict[str, Dict] = {}
_FIN_CACHE: Dict[str, Optional[Dict]] = {}
_BARS_CACHE: Dict[Tuple, Optional[pd.DataFrame]] = {}

_client = StockHistoricalDataClient(ALPACA_API_KEY, ALPACA_SECRET_KEY)


def _pf(v) -> Optional[float]:
    if v is None or v == "" or v == "None":
        return None
    try:
        f = float(v)
        if f != f:  # NaN
            return None
        return f
    except (TypeError, ValueError):
        return None


def _round2(v: Optional[float]) -> Optional[float]:
    if v is None or v != v:
        return None
    return round(float(v), 2)


def _floor_step(v: float, step: float = STEP) -> float:
    """多单挂单价向下取整到步长（双轨2纪律）"""
    if v is None or v <= 0:
        return v
    ratio = v / step
    n = math.floor(ratio + 1e-9)
    return round(n * step, 4)


def _yf_pick(df, col, names):
    """ 从 yfinance 的 DataFrame 中取第一匹配行的值。 df : DataFrame（行=科目，列=年份） col : 列标识（Timestamp 或字符串） names: 候选行名列表（按优先级） """
    if df is None:
        return None
    try:
        if col not in df.columns:
            return None
    except (TypeError, AttributeError):
        return None
    for name in names:
        if name in df.index:
            try:
                v = df.loc[name, col]
                if pd.notna(v):
                    return float(v)
            except (TypeError, ValueError, KeyError):
                continue
    return None


def get_info(symbol: str) -> Dict:
    """获取并缓存 yfinance info（.info 是 lazy 请求，1 次/股）"""
    if symbol in _INFO_CACHE:
        return _INFO_CACHE[symbol]
    try:
        info = yf.Ticker(symbol).info
        if not isinstance(info, dict):
            info = {}
    except Exception:
        info = {}
    _INFO_CACHE[symbol] = info

    if info.get("longName"):
        _NAME_MAP[symbol] = info["longName"]
    elif info.get("shortName"):
        _NAME_MAP[symbol] = info["shortName"]

    sector = info.get("sector") or ""
    industry = info.get("industry") or ""
    if sector and industry:
        _INDUSTRY_MAP[symbol] = "{} / {}".format(sector, industry)
    elif sector:
        _INDUSTRY_MAP[symbol] = sector
    return info


def name_of(symbol: str) -> str:
    if symbol not in _NAME_MAP:
        get_info(symbol)
    return _NAME_MAP.get(symbol, "")


def industry_of(symbol: str) -> str:
    if symbol not in _INDUSTRY_MAP:
        get_info(symbol)
    return _INDUSTRY_MAP.get(symbol, "")


def years_since_ipo(symbol: str, info: Dict) -> Optional[int]:
    try:
        ts = info.get("firstTradeDateEpochUtc")
        if ts:
            d = datetime.fromtimestamp(int(ts), tz=timezone.utc)
            return (datetime.now(timezone.utc) - d).days // 365
    except Exception:
        pass
    return None


# ============================================================
# 三、数据获取
# ============================================================
def fetch_daily(symbol: str, days: int = 400, drop_today: bool = True) -> Optional[pd.DataFrame]:
    """ Alpaca IEX 日线，Adjustment.ALL（前复权：含拆股+分红）。 时区处理（关键）： Alpaca 日线 timestamp 是"交易日当天 00:00 UTC"。 若转美东会变前一天（UTC 00:00 → 美东前一天 19:00），导致 drop_today 失效。 → 保留 UTC 日期作为"交易日"，用美东小时判断是否收盘。 """
    cache_key = (symbol, days, drop_today)
    if cache_key in _BARS_CACHE:
        return _BARS_CACHE[cache_key]

    try:
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=days * 2)
        req = StockBarsRequest(
            symbol_or_symbols=symbol,
            timeframe=TimeFrame.Day,
            start=start,
            end=end,
            limit=1000,
            adjustment=Adjustment.ALL,
            feed=DataFeed.IEX,
        )
        bars = _client.get_stock_bars(req)
        if symbol not in bars.data:
            _BARS_CACHE[cache_key] = None
            return None
        data = bars.data[symbol]
        if not data:
            _BARS_CACHE[cache_key] = None
            return None

        rows = []
        for b in data:
            rows.append({
                "date": b.timestamp,
                "open": float(b.open),
                "high": float(b.high),
                "low": float(b.low),
                "close": float(b.close),
                "volume": float(b.volume) if b.volume else 0.0,
            })
        df = pd.DataFrame(rows)
        df["date"] = pd.to_datetime(df["date"])
        # 保留 UTC 日期（不转美东），去掉 tz 信息
        if getattr(df["date"].dt, "tz", None) is not None:
            df["date"] = df["date"].dt.tz_localize(None)
        df = df.dropna(subset=["open", "high", "low", "close"])
        df = df.sort_values("date").reset_index(drop=True)

        # 剔除当日未收盘 bar
        if drop_today and not df.empty:
            now_east = datetime.now(EASTERN)
            now_utc_date = datetime.now(timezone.utc).date()
            last_date = df["date"].iloc[-1].date()
            if last_date == now_utc_date and now_east.hour < MARKET_CLOSE_HOUR:
                df = df.iloc[:-1].reset_index(drop=True)

        if df.empty:
            _BARS_CACHE[cache_key] = None
            return None
        _BARS_CACHE[cache_key] = df
        return df
    except Exception:
        _BARS_CACHE[cache_key] = None
        return None


def _load_stmt(ticker, primary: str, fallback: str):
    """yfinance 新旧版本兼容：优先 primary 属性，回退 fallback"""
    for attr in (primary, fallback):
        try:
            df = getattr(ticker, attr, None)
            if df is not None and not getattr(df, "empty", True):
                return df
        except Exception:
            continue
    return None


def fetch_financials(symbol: str) -> Optional[Dict]:
    if symbol in _FIN_CACHE:
        return _FIN_CACHE[symbol]

    info = get_info(symbol)
    try:
        ticker = yf.Ticker(symbol)
    except Exception:
        _FIN_CACHE[symbol] = None
        return None

    income = _load_stmt(ticker, "income_stmt", "financials")
    balance = _load_stmt(ticker, "balance_sheet", "balance_sheet")
    cashflow = _load_stmt(ticker, "cashflow", "cashflow")

    annual: List[Dict] = []
    if income is not None:
        for col in income.columns:
            try:
                year = col.year if hasattr(col, "year") else int(str(col)[:4])
            except Exception:
                continue

            revenue = _yf_pick(income, col, [
                "Total Revenue", "TotalRevenue", "Operating Revenue",
            ])
            gross = _yf_pick(income, col, ["Gross Profit", "GrossProfit"])
            net_inc = _yf_pick(income, col, [
                "Net Income", "NetIncome",
                "Net Income Common Stockholders",
                "Net Income Applicable To Common Shares",
            ])
            total_assets = _yf_pick(balance, col, ["Total Assets", "TotalAssets"]) if balance is not None else None
            total_liab = _yf_pick(balance, col, [
                "Total Liabilities Net Minority Interest",
                "Total Liabilities",
                "Total Liab",                    # 旧版兼容
            ]) if balance is not None else None
            equity = _yf_pick(balance, col, [
                "Stockholders Equity", "Total Stockholder Equity",
                "Common Stock Equity",
            ]) if balance is not None else None
            cfo = _yf_pick(cashflow, col, [
                "Operating Cash Flow",
                "Total Cash From Operating Activities",
            ]) if cashflow is not None else None

            roe = (net_inc / equity * 100) if (net_inc is not None and equity and equity > 0) else None
            gp_margin = (gross / revenue * 100) if (gross is not None and revenue and revenue > 0) else None
            np_margin = (net_inc / revenue * 100) if (net_inc is not None and revenue and revenue > 0) else None
            liab_ratio = (total_liab / total_assets * 100) if (
                total_liab is not None and total_assets and total_assets > 0) else None
            cfo_np = (cfo / net_inc) if (cfo is not None and net_inc and net_inc > 0) else None

            rec = {
                "year": year, "roe": roe, "gp_margin": gp_margin,
                "np_margin": np_margin, "liability": liab_ratio,
                "cfo_to_np": cfo_np, "net_profit": net_inc, "revenue": revenue,
            }
            # 过滤全空的无效年度，避免占位干扰 recent3
            if rec["net_profit"] is None and rec["roe"] is None and rec["gp_margin"] is None:
                continue
            annual.append(rec)

    annual.sort(key=lambda x: x["year"])

    # latest：优先 info 的当前值
    roe_cur = _pf(info.get("returnOnEquity"))
    roe_cur = roe_cur * 100 if roe_cur is not None else None
    gm_cur = _pf(info.get("grossMargins"))
    gm_cur = gm_cur * 100 if gm_cur is not None else None
    nm_cur = _pf(info.get("profitMargins"))
    nm_cur = nm_cur * 100 if nm_cur is not None else None

    latest = {
        "year": datetime.now().year,
        "roe": roe_cur,
        "gp_margin": gm_cur,
        "np_margin": nm_cur,
        "eps_ttm": _pf(info.get("trailingEps")),
        "current_pe": _pf(info.get("trailingPE")),
        "current_pb": _pf(info.get("priceToBook")),
    }

    if not annual and latest["eps_ttm"] is None:
        _FIN_CACHE[symbol] = None
        return None

    result = {"annual": annual, "latest": latest, "info": info}
    _FIN_CACHE[symbol] = result
    return result


# ============================================================
# 四、技术指标（与 A 股版一致）
# ============================================================
def calc_indicators(df: pd.DataFrame) -> Dict[str, Optional[float]]:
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
        else:
            out["pct_change"] = None
            out["amplitude"] = None
        out["prev_high"] = _pf(highs.iloc[-2])
        out["prev_low"] = _pf(lows.iloc[-2])

    if n >= 2:
        v_t, v_p = volumes.iloc[-1], volumes.iloc[-2]
        out["volume_ratio"] = _pf(v_t / v_p) if (pd.notna(v_p) and v_p > 0) else None

    if n >= MACD_SLOW:
        ema_f = closes.ewm(span=MACD_FAST, adjust=False).mean()
        ema_s = closes.ewm(span=MACD_SLOW, adjust=False).mean()
        dif = ema_f - ema_s
        dea = dif.ewm(span=MACD_SIGNAL, adjust=False).mean()
        out["dif"] = _pf(dif.iloc[-1])
        out["dea"] = _pf(dea.iloc[-1])
        out["macd"] = _pf((dif - dea).iloc[-1] * 2)

    if n >= RSI_PERIOD + 1:
        delta = closes.diff()
        gain = delta.where(delta > 0, 0.0)
        loss = -delta.where(delta < 0, 0.0)
        avg_gain = gain.rolling(RSI_PERIOD).mean().iloc[-1]
        avg_loss = loss.rolling(RSI_PERIOD).mean().iloc[-1]
        if pd.notna(avg_gain) and pd.notna(avg_loss):
            out["rsi"] = 100.0 if avg_loss == 0 else _pf(100 - 100 / (1 + avg_gain / avg_loss))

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


# ============================================================
# 五、芒格否决清单
# ============================================================
def munger_veto_check(symbol: str, fin: Dict) -> Tuple[bool, List[str]]:
    reasons: List[str] = []
    passed = True
    info = fin.get("info", {})

    # 硬否决①：上市年限
    yrs = years_since_ipo(symbol, info)
    if yrs is not None and yrs < MIN_LISTED_YEARS:
        reasons.append("❌ 上市仅 {} 年（<{} 年），经营历史不足以判断护城河".format(
            yrs, MIN_LISTED_YEARS))
        passed = False

    # 硬否决②：有效年报数
    annual = fin.get("annual", [])
    if len(annual) < 3:
        reasons.append("❌ 有效年报仅 {} 年（<3 年），无法评估连续性".format(len(annual)))
        return False, reasons

    recent3 = annual[-3:]

    # 硬否决③：经营现金流连续为负
    cfo_list = [a.get("cfo_to_np") for a in recent3 if a.get("cfo_to_np") is not None]
    if cfo_list and all(c < 0 for c in cfo_list):
        reasons.append("❌ 近 3 年经营现金流/净利润连续为负，警惕利润真实性")
        passed = False

    # 硬否决④：ROE 最高 < 5%
    roes = [a.get("roe") for a in recent3 if a.get("roe") is not None]
    if roes and max(roes) < 5:
        reasons.append("❌ 近 3 年 ROE 最高仅 {:.1f}%，盈利能力极弱".format(max(roes)))
        passed = False

    # ===== 软警告 =====
    loss_years = [str(a["year"]) for a in recent3
                  if a.get("net_profit") is not None and a["net_profit"] <= 0]
    if loss_years:
        reasons.append("⚠️ {} 年净利润 ≤0（周期性亏损，需留意）".format("、".join(loss_years)))

    latest_liab = recent3[-1].get("liability")
    if latest_liab is not None and latest_liab > 70:
        reasons.append("⚠️ 资产负债率 {:.1f}% > 70%，财务风险需关注".format(latest_liab))
    elif latest_liab is not None and latest_liab > MAX_LIABILITY:
        reasons.append("⚠️ 资产负债率 {:.1f}% 偏高".format(latest_liab))

    if roes and max(roes) < 8:
        reasons.append("⚠️ 近 3 年 ROE 最高仅 {:.1f}%，盈利能力偏弱".format(max(roes)))

    gp_list = [a.get("gp_margin") for a in recent3 if a.get("gp_margin") is not None]
    if gp_list and max(gp_list) < 10:
        reasons.append("⚠️ 近 3 年毛利率最高仅 {:.1f}%，定价权弱".format(max(gp_list)))

    if len(gp_list) >= 3 and gp_list[-1] < gp_list[0] * 0.8:
        reasons.append("⚠️ 毛利率较 3 年前下滑超 20%，警惕竞争加剧")

    return passed, reasons


# ============================================================
# 六、五维评分
# ============================================================
def score_quality(fin: Dict) -> Tuple[float, List[str]]:
    score, reasons = 0.0, []
    annual = fin.get("annual", [])

    roes = [a.get("roe") for a in annual if a.get("roe") is not None]
    if roes:
        avg_roe = sum(roes) / len(roes)
        min_roe = min(roes)
        if min_roe >= EXCELLENT_ROE and len(roes) >= FINANCIAL_YEARS:
            score += 13
            reasons.append("✅ 护城河强：连续 {} 年 ROE≥{:.0f}%（均值 {:.1f}%）".format(
                len(roes), EXCELLENT_ROE, avg_roe))
        elif min_roe >= MIN_ROE:
            score += 10
            reasons.append("✅ ROE 稳定：最差 {:.1f}%，均值 {:.1f}%".format(min_roe, avg_roe))
        elif avg_roe >= MIN_ROE:
            score += 6
            reasons.append("⚠️ ROE 均值 {:.1f}% 达标，但最差仅 {:.1f}%".format(avg_roe, min_roe))
        elif avg_roe >= 8:
            score += 3
            reasons.append("⚠️ ROE 均值仅 {:.1f}%".format(avg_roe))
        else:
            reasons.append("❌ ROE 均值 {:.1f}%，盈利能力弱".format(avg_roe))

    gps = [a.get("gp_margin") for a in annual if a.get("gp_margin") is not None]
    if gps:
        avg = sum(gps) / len(gps)
        if avg >= 40:
            score += 9; reasons.append("✅ 毛利率均值 {:.1f}%，强定价权".format(avg))
        elif avg >= 25:
            score += 6; reasons.append("⚠️ 毛利率均值 {:.1f}%".format(avg))
        elif avg >= 15:
            score += 3; reasons.append("⚠️ 毛利率均值 {:.1f}% 偏低".format(avg))
        else:
            reasons.append("❌ 毛利率均值 {:.1f}%，弱定价权".format(avg))

    nps = [a.get("np_margin") for a in annual if a.get("np_margin") is not None]
    if nps:
        avg = sum(nps) / len(nps)
        if avg >= 15:
            score += 7; reasons.append("✅ 净利率均值 {:.1f}%".format(avg))
        elif avg >= 8:
            score += 5; reasons.append("⚠️ 净利率均值 {:.1f}%".format(avg))
        elif avg >= 3:
            score += 2; reasons.append("⚠️ 净利率均值 {:.1f}% 偏低".format(avg))
        else:
            reasons.append("❌ 净利率均值 {:.1f}%".format(avg))

    cfos = [a.get("cfo_to_np") for a in annual if a.get("cfo_to_np") is not None]
    if cfos:
        avg = sum(cfos) / len(cfos)
        if avg >= 1.0:
            score += 6; reasons.append("✅ CFO/NP 均值 {:.2f}，利润含金量高".format(avg))
        elif avg >= MIN_CFO_TO_NP:
            score += 4; reasons.append("⚠️ CFO/NP 均值 {:.2f}".format(avg))
        elif avg > 0:
            score += 1; reasons.append("⚠️ CFO/NP 均值 {:.2f} 偏低".format(avg))
        else:
            reasons.append("❌ CFO/NP 均值 {:.2f}，现金流恶化".format(avg))

    return score, reasons


def calc_safety_margin(fin: Dict, price: float) -> Dict:
    annual = fin.get("annual", [])
    latest = fin.get("latest", {})
    info = fin.get("info", {})

    # EPS：优先 info 的 TTM；缺失时用最新年报净利润 / 流通股数降级估算
    eps = latest.get("eps_ttm")
    if eps is None and annual:
        shares = _pf(info.get("sharesOutstanding"))
        last_np = annual[-1].get("net_profit")
        if shares and last_np and shares > 0:
            eps = last_np / shares

    # 展示用 ROE：优先 info，回退到最新年报
    display_roe = latest.get("roe")
    if display_roe is None and annual:
        for a in reversed(annual):
            if a.get("roe") is not None:
                display_roe = a["roe"]
                break

    # PB 用 ROE：取最新的非 None 年报 ROE
    annual_roe = None
    for a in reversed(annual):
        if a.get("roe") is not None:
            annual_roe = a["roe"]
            break

    # 成长率（净利润 CAGR，上限 15%）
    ni_data = [(a["year"], a["net_profit"]) for a in annual
               if a.get("net_profit") is not None and a["net_profit"] > 0]
    g = 0.0
    if len(ni_data) >= 3:
        span = ni_data[-1][0] - ni_data[0][0]
        if span > 0:
            try:
                g = ((ni_data[-1][1] / ni_data[0][1]) ** (1.0 / span) - 1) * 100
            except (ZeroDivisionError, OverflowError, ValueError):
                g = 0.0
    g = max(0.0, min(g, 15.0))

    # 格雷厄姆成长公式合理 PE
    fair_pe = min(8.5 + 2 * g, 15.0)
    current_pe = latest.get("current_pe")
    if current_pe is None and eps is not None and eps > 0:
        current_pe = price / eps
    pe_margin = (fair_pe - current_pe) / fair_pe if current_pe else None

    # PB 模型
    fair_pb = current_pb = pb_margin = None
    yf_pb = latest.get("current_pb")
    if yf_pb is not None and annual_roe and annual_roe > 0:
        current_pb = yf_pb
        fair_pb = min(annual_roe / 12.0, 5.0)
        pb_margin = (fair_pb - current_pb) / fair_pb if fair_pb > 0 else None
    elif annual_roe and annual_roe > 0 and eps is not None and eps > 0:
        bvps = eps / (annual_roe / 100.0)
        if bvps > 0:
            fair_pb = min(annual_roe / 12.0, 5.0)
            current_pb = price / bvps
            pb_margin = (fair_pb - current_pb) / fair_pb if fair_pb > 0 else None

    margins = [m for m in [pe_margin, pb_margin] if m is not None]
    safety = min(margins) if margins else None

    return {
        "safety_margin": safety, "pe_margin": pe_margin, "pb_margin": pb_margin,
        "fair_pe": fair_pe, "current_pe": current_pe,
        "fair_pb": fair_pb, "current_pb": current_pb,
        "growth_rate": g, "eps_ttm": eps,
        "roe": display_roe, "annual_roe": annual_roe,
    }


def score_valuation(sm: Dict) -> Tuple[float, List[str]]:
    s = sm.get("safety_margin")
    reasons = []
    if sm.get("current_pe") and sm.get("fair_pe"):
        reasons.append("当前 PE={:.1f} 合理 PE={:.1f}".format(sm["current_pe"], sm["fair_pe"]))
    if sm.get("current_pb") and sm.get("fair_pb"):
        reasons.append("当前 PB={:.2f} 合理 PB={:.2f}".format(sm["current_pb"], sm["fair_pb"]))

    if s is None:
        reasons.append("⚠️ 估值数据缺失，按中性给 15 分")
        return 15.0, reasons
    if s >= 0.50:
        reasons.append("✅ 安全边际 {:.1f}%，极度低估".format(s * 100)); return 30.0, reasons
    if s >= MIN_SAFETY_MARGIN:
        reasons.append("✅ 安全边际 {:.1f}%，明显低估".format(s * 100)); return 24.0, reasons
    if s >= 0.10:
        reasons.append("⚠️ 安全边际 {:.1f}%，接近合理".format(s * 100)); return 15.0, reasons
    if s >= 0:
        reasons.append("⚠️ 安全边际 {:.1f}%，估值合理".format(s * 100)); return 8.0, reasons
    reasons.append("❌ 价格高于内在价值 {:.1f}%，无安全边际".format(-s * 100))
    return 0.0, reasons


def score_safety_margin(sm: Dict) -> Tuple[float, List[str]]:
    s = sm.get("safety_margin")
    if s is None:
        return 8.0, ["⚠️ 安全边际数据缺失，按中性给 8 分"]
    if s >= 0.30:
        return 15.0, ["✅ 安全边际 {:.1f}%，充分（巴菲特要求≥30%）".format(s * 100)]
    if s >= 0.20:
        return 11.0, ["⚠️ 安全边际 {:.1f}%，一般".format(s * 100)]
    if s >= 0.10:
        return 7.0, ["⚠️ 安全边际 {:.1f}%，勉强".format(s * 100)]
    if s >= 0:
        return 3.0, ["⚠️ 安全边际 {:.1f}%，极薄".format(s * 100)]
    return 0.0, ["❌ 高估 {:.1f}%".format(-s * 100)]


def score_technical(ind: Dict) -> Tuple[float, List[str]]:
    score, reasons = 0.0, []
    price = ind.get("close")
    if price is None or price <= 0:
        return 0.0, ["❌ 价格缺失"]

    ma5, ma10, ma20 = ind.get("ma5"), ind.get("ma10"), ind.get("ma20")
    if all(x is not None and x > 0 for x in (ma5, ma10, ma20)):
        if price > ma5 > ma10 > ma20:
            score += 3; reasons.append("✅ MA 多头排列（+3）")
        elif price < ma5 < ma10 < ma20:
            reasons.append("❌ MA 空头排列（0）")
        else:
            score += 1; reasons.append("⚠️ MA 震荡纠缠（+1）")

    dif, dea, macd = ind.get("dif"), ind.get("dea"), ind.get("macd")
    if dif is not None and dea is not None and macd is not None:
        if dif > dea and macd > 0:
            score += 3; reasons.append("✅ MACD 金叉红柱（+3）")
        elif dif < dea and macd < 0:
            reasons.append("❌ MACD 死叉绿柱（0）")
        else:
            score += 1; reasons.append("⚠️ MACD 方向不明（+1）")

    vr = ind.get("volume_ratio")
    if vr is not None:
        if 1.0 <= vr <= 2.5:
            score += 2; reasons.append("✅ 量比 {:.2f}，温和放量（+2）".format(vr))
        elif 0.7 <= vr < 1.0 or 2.5 < vr <= 4.0:
            score += 1; reasons.append("⚠️ 量比 {:.2f}（+1）".format(vr))
        else:
            reasons.append("❌ 量比 {:.2f}，异常（0）".format(vr))

    rsi = ind.get("rsi")
    if rsi is not None:
        if rsi <= 30:
            score += 3; reasons.append("✅ RSI {:.1f} 超卖（+3）".format(rsi))
        elif rsi <= 50:
            score += 2; reasons.append("⚠️ RSI {:.1f} 偏弱（+2）".format(rsi))
        elif rsi <= 70:
            score += 1; reasons.append("RSI {:.1f} 中性（+1）".format(rsi))
        else:
            reasons.append("❌ RSI {:.1f} 超买（0）".format(rsi))

    bl, bu = ind.get("boll_lower"), ind.get("boll_upper")
    if bl is not None and bu is not None:
        if price <= bl:
            score += 2; reasons.append("✅ 触及布林下轨（+2）")
        elif price >= bu:
            reasons.append("❌ 触及布林上轨（0）")
        else:
            score += 1; reasons.append("⚠️ 布林通道内（+1）")

    h52 = ind.get("high_52w")
    if h52 is not None and h52 > 0:
        dd = (price - h52) / h52
        if dd <= -0.30:
            score += 3; reasons.append("✅ 距 52 周高点回撤 {:.1f}%（+3）".format(dd * 100))
        elif dd <= -0.15:
            score += 2; reasons.append("⚠️ 回撤 {:.1f}%（+2）".format(dd * 100))
        else:
            reasons.append("❌ 距高点仅回撤 {:.1f}%（0）".format(dd * 100))

    e12, e26 = ind.get("ema12"), ind.get("ema26")
    if e12 is not None and e26 is not None:
        if abs(e12 - e26) / price < ENTANGLE_THRESHOLD:
            score += 1; reasons.append("⚠️ EMA 纠缠（+1）")
        elif e12 > e26:
            score += 2; reasons.append("✅ EMA 多头（+2）")
        else:
            reasons.append("❌ EMA 空头（0）")

    supports = [x for x in (ind.get("ma20"), ind.get("recent_low"))
                if x is not None and 0 < x <= price]
    if supports:
        nearest = max(supports)
        dist = (price - nearest) / price
        if dist <= 0.03:
            score += 2; reasons.append("✅ 紧贴支撑（距 {:.1f}%，+2）".format(dist * 100))
        elif dist <= 0.08:
            score += 1; reasons.append("⚠️ 距支撑 {:.1f}%（+1）".format(dist * 100))
        else:
            reasons.append("❌ 距支撑 {:.1f}% 偏远（0）".format(dist * 100))

    return score, reasons


# ============================================================
# 七、交易价位
# ============================================================
def calc_trade_levels(ind: Dict, sm: Dict) -> Dict:
    price = ind.get("close")
    if price is None or price <= 0:
        return {"buy": None, "buy_reason": "价格缺失", "stop": None,
                "tp1": None, "tp2": None, "intrinsic_value": None,
                "tp_method": "", "key_point_warning": None}

    atr = ind.get("atr")
    prev_low = ind.get("prev_low")
    ema12, ema26 = ind.get("ema12"), ind.get("ema26")
    h52 = ind.get("high_52w")
    eps, fair_pe = sm.get("eps_ttm"), sm.get("fair_pe")

    iv = eps * fair_pe if (eps is not None and eps > 0 and fair_pe is not None) else None
    margin_buy = iv * 0.70 if iv is not None else None

    key_point_warning = None
    if h52 is not None and h52 > 0 and price / h52 >= LIVERMORE_KEY_POINT_RATIO:
        key_point_warning = (
            "⚠️ 利弗莫尔警示：距 52 周高点仅 {:.1f}%，已到关键点，"
            "价值派应观望（安全边际缩小），投机派可关注突破".format((price / h52) * 100))

    candidates: List[Tuple[float, str, int]] = []

    if margin_buy is not None and 0 < margin_buy < price * 0.99:
        candidates.append((margin_buy, "【巴菲特】内在价值 7 折", 1))

    # 双轨2：前日低 - offset 位置倍数
    if prev_low is not None and 0 < prev_low < price:
        off = 0
        if ema12 is not None and ema26 is not None:
            lo = min(ema12, ema26) - 0.5 * STEP
            hi = max(ema12, ema26) + 0.5 * STEP
            if price > hi:
                off = 0
            elif price >= lo:
                off = 1
            else:
                off = 2
        plan_b_buy = prev_low - 0.5 * STEP - off * STEP
        if plan_b_buy > 0 and plan_b_buy < price * 0.99:
            candidates.append(
                (plan_b_buy, "【双轨2】前日低-位置偏移(off={})".format(off), 2))

    # 双轨1：均线/布林/近低回踩
    for key, label in [("ma10", "MA10 回踩"), ("ma20", "MA20 回踩"),
                       ("boll_lower", "布林下轨"), ("recent_low", "近 20 日低")]:
        v = ind.get(key)
        if v is not None and 0 < v < price * 0.99:
            candidates.append((v, "【双轨1】" + label, 3))

    if candidates:
        candidates.sort(key=lambda x: (x[2], price - x[0]))
        buy, tag, _ = candidates[0]
    else:
        buy = price * 0.96
        tag = "【兜底】现价 -4% 试探"

    # 步长向下取整 + 上下边界
    lo_limit = price * 0.90
    buy = _floor_step(buy)
    buy = max(buy, lo_limit)
    buy = min(buy, price * 0.99)
    if buy <= 0:
        buy = price * 0.95

    # 止损：1.5×ATR 或 -10% 取更宽
    stop_pct = buy * 0.90
    if atr is not None and atr > 0:
        stop_atr = buy - 1.5 * atr
        stop = min(stop_atr, stop_pct)
    else:
        stop = stop_pct
    if stop <= 0:
        stop = buy * 0.85

    # 止盈：内在价值分档 或 ATR 倍数 或 兜底
    if iv is not None and iv > buy * 1.05:
        tp1 = buy + (iv - buy) * 0.65
        tp2 = iv
        tp_method = "内在价值分档兑现（tp1=65% 分位，tp2=IV）"
    elif atr is not None and atr > 0:
        tp1 = buy + 2.0 * atr
        tp2 = buy + 3.0 * atr
        tp_method = "ATR×2 / ATR×3（双轨 1）"
    else:
        tp1 = buy * 1.15
        tp2 = buy * 1.30
        tp_method = "兜底 +15% / +30%"

    if tp2 <= tp1:
        tp2 = tp1 * 1.15

    return {
        "buy": _round2(buy), "buy_reason": tag,
        "stop": _round2(stop),
        "tp1": _round2(tp1), "tp2": _round2(tp2),
        "intrinsic_value": _round2(iv),
        "tp_method": tp_method,
        "key_point_warning": key_point_warning,
    }


# ============================================================
# 八、单股分析
# ============================================================
def analyze_one(symbol: str, drop_today: bool) -> Tuple[Optional[Dict], Optional[str]]:
    """单股分析。 返回 (结果, None) —— 结果含 qualified 字段： - qualified=True ：通过芒格清单 + 财务筛选（严格合格） - qualified=False：未过严格筛选，但行情可用，作为"放宽兜底"标的参与排序 返回 (None, 原因) —— 连行情都无法取得，无法评估 """
    try:
        df = fetch_daily(symbol, days=400, drop_today=drop_today)
    except Exception as e:
        return None, "日线拉取失败: {}".format(e)
    if df is None or len(df) < MIN_KLINE:
        return None, "K 线不足（{}<{}）".format(0 if df is None else len(df), MIN_KLINE)

    try:
        ind = calc_indicators(df)
    except Exception as e:
        return None, "指标计算失败: {}".format(e)

    price = ind.get("close")
    if price is None or price < MIN_PRICE or price > MAX_PRICE:
        return None, "价格 {} 超出范围".format(price)

    # ---- 财务数据：失败不再直接淘汰，降级为"放宽兜底" ----
    degrade_reasons: List[str] = []
    fin: Optional[Dict] = None
    try:
        fin = fetch_financials(symbol)
    except Exception as e:
        degrade_reasons.append("财务数据接口异常（{}）".format(e))
    if not fin:
        degrade_reasons.append("财务数据缺失，无法做价值筛选（按技术面放宽评估）")

    veto: List[str] = []
    qualified = False
    if fin:
        passed, veto = munger_veto_check(symbol, fin)
        if passed:
            qualified = True
        else:
            degrade_reasons.append("未过芒格清单：" + "；".join(veto))

    # ---- 五维评分：财务缺失时价值维度不计分，避免"缺失当利好" ----
    if fin:
        q_score, q_reasons = score_quality(fin)
        sm = calc_safety_margin(fin, price)
        v_score, v_reasons = score_valuation(sm)
        s_score, s_reasons = score_safety_margin(sm)
    else:
        q_score, q_reasons = 0.0, ["❌ 无财务数据，护城河维度不计分（放宽兜底）"]
        sm = calc_safety_margin({}, price)
        v_score, v_reasons = 0.0, ["❌ 无财务数据，估值维度不计分（放宽兜底）"]
        s_score, s_reasons = 0.0, ["❌ 无财务数据，安全边际维度不计分（放宽兜底）"]

    t_score, t_reasons = score_technical(ind)
    total = q_score + v_score + s_score + t_score

    e12, e26 = ind.get("ema12"), ind.get("ema26")
    livermore_warning = None
    if e12 is not None and e26 is not None and e12 <= e26:
        livermore_warning = (
            "⚠️ 利弗莫尔警示：EMA12({:.2f})≤EMA26({:.2f})，趋势向下。"
            "价值派可继续观察，但建仓需更严格的分批+止损纪律，不接飞刀".format(e12, e26))

    if qualified:
        if total >= SCORE_STRONG_BUY and (sm["safety_margin"] or 0) >= MIN_SAFETY_MARGIN:
            if livermore_warning:
                conclusion = "✓ 值得关注（趋势向下，暂缓建仓）"
            else:
                conclusion = "★ 强烈关注（巴芒标准）"
        elif total >= SCORE_BUY:
            conclusion = "✓ 值得关注（趋势向下）" if livermore_warning else "✓ 值得关注"
        elif total >= SCORE_WATCH:
            conclusion = "· 观察名单"
        else:
            conclusion = "× 暂不推荐"
    else:
        if total >= SCORE_WATCH:
            conclusion = "· 放宽兜底（未过严格筛选，仅供观察）"
        else:
            conclusion = "× 放宽兜底（未过严格筛选，谨慎参考）"

    levels = calc_trade_levels(ind, sm)

    return {
        "code": symbol, "name": name_of(symbol), "industry": industry_of(symbol),
        "kline_cnt": len(df), "price": price,
        "ind": ind, "financials": fin, "veto_warnings": veto,
        "qualified": qualified, "degrade_reasons": degrade_reasons,
        "quality_score": round(q_score, 1), "quality_reasons": q_reasons,
        "valuation_score": round(v_score, 1), "valuation_reasons": v_reasons,
        "safety_score": round(s_score, 1), "safety_reasons": s_reasons,
        "technical_score": round(t_score, 1), "technical_reasons": t_reasons,
        "total_score": round(total, 1), "conclusion": conclusion,
        "safety_margin": sm, "levels": levels,
        "livermore_warning": livermore_warning,
    }, None


# ============================================================
# 九、报告格式化
# ============================================================
def _sort_key(r: Dict) -> Tuple:
    """排序键：严格合格标的恒排在放宽兜底之前，其次按总分降序、代码升序。"""
    return (0 if r.get("qualified") else 1, -r["total_score"], r["code"])


def fmt_num(v, nd=2):
    if v is None:
        return "N/A"
    return ("{:." + str(nd) + "f}").format(v)


def fmt_pct(v):
    if v is None:
        return "N/A"
    return "{:+.2f}%".format(v)


def _append_detail(lines: List[str], r: Dict, rank: int, detailed: bool = True):
    ind = r["ind"]
    lv = r["levels"]

    lines.append("")
    lines.append("═" * 72)
    lines.append(" #{} {} {} 【{}】".format(
        rank, r["code"], r["name"] or "?", r["industry"] or "?"))
    lines.append(" 当前价: {:.2f} USD 综合得分: {:.1f}/100 → {}".format(
        r["price"], r["total_score"], r["conclusion"]))
    lines.append("═" * 72)

    if r["veto_warnings"]:
        lines.append(" 【芒格提示（通过但需留意）】")
        for w in r["veto_warnings"]:
            lines.append(" " + w)

    if r.get("livermore_warning"):
        lines.append(" 【利弗莫尔警示】")
        lines.append(" " + r["livermore_warning"])

    lines.append("")
    lines.append(" 【一、护城河评估 · 质量分 {:.1f}/35】".format(r["quality_score"]))
    for x in r["quality_reasons"]:
        lines.append(" " + x)

    lines.append("")
    lines.append(" 【二、估值判断 · 得分 {:.1f}/30】".format(r["valuation_score"]))
    for x in r["valuation_reasons"]:
        lines.append(" " + x)

    lines.append("")
    lines.append(" 【三、安全边际 · 得分 {:.1f}/15】".format(r["safety_score"]))
    for x in r["safety_reasons"]:
        lines.append(" " + x)
    if lv.get("intrinsic_value") is not None:
        lines.append(" 内在价值 V={} USD | 当前价 P={:.2f} USD".format(
            fmt_num(lv["intrinsic_value"]), r["price"]))

    if detailed:
        lines.append("")
        lines.append(" 【四、技术辅助 · 得分 {:.1f}/20】（双轨1+双轨2，仅用于择时）".format(
            r["technical_score"]))
        for x in r["technical_reasons"]:
            lines.append(" " + x)
        lines.append(" --- 原始指标 ---")
        lines.append(" MA5/10/20 : {} / {} / {}".format(
            fmt_num(ind.get("ma5")), fmt_num(ind.get("ma10")), fmt_num(ind.get("ma20"))))
        lines.append(" 涨跌幅/振幅 : {} / {}".format(
            fmt_pct(ind.get("pct_change")), fmt_pct(ind.get("amplitude"))))
        lines.append(" 量比 : {}".format(fmt_num(ind.get("volume_ratio"))))
        lines.append(" MACD : DIF={} DEA={} 柱={}".format(
            fmt_num(ind.get("dif"), 4), fmt_num(ind.get("dea"), 4), fmt_num(ind.get("macd"), 4)))
        lines.append(" RSI14 : {}".format(fmt_num(ind.get("rsi"))))
        lines.append(" 布林带 : 上={} 中={} 下={}".format(
            fmt_num(ind.get("boll_upper")), fmt_num(ind.get("boll_mid")),
            fmt_num(ind.get("boll_lower"))))
        lines.append(" ATR14 : {} | EMA12/26: {} / {}".format(
            fmt_num(ind.get("atr"), 3), fmt_num(ind.get("ema12")), fmt_num(ind.get("ema26"))))
        lines.append(" 近20日低/52周高 : {} / {}".format(
            fmt_num(ind.get("recent_low")), fmt_num(ind.get("high_52w"))))

    lines.append("")
    lines.append(" 【五、交易计划（低吸，不追涨）】")
    buy_val = lv.get("buy") or 0.0
    lines.append(" 建议买入价 : {:.2f} USD".format(buy_val))
    lines.append(" 依据 : {}".format(lv.get("buy_reason", "")))
    if lv.get("key_point_warning"):
        lines.append(" " + lv["key_point_warning"])
    lines.append(" 1 股成本 : {:.2f} USD（美股可买零股）".format(buy_val))
    lines.append(" 100 股成本 : {:.0f} USD".format(buy_val * 100))
    lines.append(" 止损价 : {:.2f} USD（-1.5×ATR 或 -10%，取更宽）".format(
        lv.get("stop") or 0))
    lines.append(" 止盈1 : {:.2f} USD（减仓 50%）".format(lv.get("tp1") or 0))
    lines.append(" 止盈2 : {:.2f} USD（清仓剩余）".format(lv.get("tp2") or 0))
    lines.append(" 止盈方法 : {}".format(lv.get("tp_method", "")))

    lines.append("")
    lines.append(" 【六、持有纪律（巴芒+利弗莫尔融合）】")
    lines.append(" ① 巴菲特：买入即承诺持有≥3年；只在基本面恶化/极度高估时卖出")
    lines.append(" ② 芒格：分批建仓（3~5 次），每次建仓前重新确认护城河未变")
    lines.append(" ③ 利弗莫尔：趋势向下（EMA12≤EMA26）时不重仓，等反转信号再加大")
    lines.append(" ④ 利弗莫尔：收盘跌破止损价 → 离场，绝不扛单")
    lines.append(" ⑤ 利弗莫尔：分批建仓 ≠ 越跌越买（摊平），每次加仓必须独立判断")
    lines.append(" ⑥ 美股 T+0：当日可买卖（但本策略倡导长期持有，避免过度交易）")
    lines.append(" ⑦ 两档止盈全部平完，不留移动止盈（双轨2纪律）")


def build_report(results: List[Dict], errors: List[Tuple[str, str]], drop_today: bool) -> str:
    lines = []
    qual = [r for r in results if r.get("qualified")]
    degrade = [r for r in results if not r.get("qualified")]
    now = datetime.now(BEIJING).strftime("%Y-%m-%d %H:%M:%S")
    lines.append("=" * 72)
    lines.append(" 美股巴芒双轨 · 价值择时扫描报告 v1.2")
    lines.append(" 报告时间: {}（北京时间）".format(now))
    lines.append(" 数据源 : Alpaca IEX 日线 + yfinance 季频财务")
    lines.append(" 候选池 : {} 只 | 严格合格 {} 只 / 放宽兜底 {} 只 / 无法评估 {} 只".format(
        len(STOCK_POOL), len(qual), len(degrade), len(errors)))
    lines.append(" 当日K线 : {}".format("已剔除未收盘K线" if drop_today else "保留"))
    if not _TZ_HAS_DST:
        lines.append(" ⚠️ 未安装 pytz，时区判断回退 UTC-5（夏令时差 1 小时）")
    lines.append("=" * 72)
    lines.append("")
    lines.append(" 『如果我知道我会死在哪里，我就永远不去那个地方。』——芒格")
    lines.append(" 『在别人贪婪时恐惧，在别人恐惧时贪婪。』——巴菲特")
    lines.append("")
    lines.append(" 融合：价值筛选（巴/芒）+ 技术择时（双轨1/双轨2）+ 纪律（利弗莫尔）")
    lines.append(" 权重：护城河35 + 估值30 + 安全15 + 技术20 = 100")
    lines.append(" 规则：严格合格标的优先；不足 3 只时用「放宽兜底」标的补足，确保必有 TOP3")

    sorted_r = sorted(results, key=_sort_key)
    if not sorted_r:
        lines.append("")
        lines.append("-" * 72)
        lines.append(" 【无任何可评估标的】候选池内所有标的均无法取得行情数据")
        lines.append(" → 请检查网络 / Alpaca API Key；详见下方异常清单")
        lines.append("-" * 72)
    else:
        best = sorted_r[0]
        lines.append("")
        lines.append("★" * 72)
        lines.append("★ 最优解 / 首选标的 ★".center(72))
        lines.append("★" * 72)
        _append_detail(lines, best, 1, detailed=True)

        top23 = sorted_r[1:3]
        if top23:
            lines.append("")
            lines.append("-" * 72)
            lines.append("TOP3 备选（第 2、3 名）")
            lines.append("-" * 72)
            for rank, r in enumerate(top23, 2):
                _append_detail(lines, r, rank, detailed=True)
        else:
            lines.append("")
            lines.append("-" * 72)
            lines.append(" 【提示】可评估标的仅 {} 只，不足 3 只".format(len(sorted_r)))
            lines.append("-" * 72)

        others = sorted_r[3:]
        if others:
            lines.append("")
            lines.append("-" * 72)
            lines.append("其余可评估标的（共 {} 只，按得分降序，不展开）".format(len(others)))
            lines.append("-" * 72)
            lines.append(" 排名 代码 名称 得分 类型 结论")
            for rank, r in enumerate(others, 4):
                kind = "合格" if r.get("qualified") else "兜底"
                lines.append(" {:>2}. {:6s} {:18s} {:>5.1f} {:4s} {}".format(
                    rank, r["code"], (r["name"] or "?")[:18],
                    r["total_score"], kind, r["conclusion"]))

    if degrade:
        lines.append("")
        lines.append("-" * 72)
        lines.append(" 放宽兜底标的（未过严格筛选，共 {} 只，按得分降序）".format(len(degrade)))
        lines.append("-" * 72)
        for r in sorted(degrade, key=lambda x: -x["total_score"]):
            reason = "；".join(r.get("degrade_reasons", [])) or "未过严格筛选"
            lines.append(" {} 得分 {:.1f} → {}".format(
                r["code"], r["total_score"], reason))

    if errors:
        lines.append("")
        lines.append("-" * 72)
        lines.append(" 无法评估标的（行情/数据不可用，共 {} 只）".format(len(errors)))
        lines.append("-" * 72)
        for code, msg in errors:
            lines.append(" {} → {}".format(code, msg))

    # 诊断摘要
    lines.append("")
    lines.append("=" * 72)
    lines.append(" 【诊断摘要】")
    lines.append(" 候选池 : {} 只".format(len(STOCK_POOL)))
    lines.append(" 严格合格 : {} 只".format(len(qual)))
    lines.append(" 放宽兜底 : {} 只".format(len(degrade)))
    lines.append(" 无法评估 : {} 只".format(len(errors)))

    if errors:
        reason_counts: Counter = Counter()
        for _code, msg in errors:
            if "芒格否决" in msg:
                reason_counts["芒格一票否决"] += 1
            elif "无财务数据" in msg:
                reason_counts["无财务数据（yfinance 返回空）"] += 1
            elif "K 线不足" in msg:
                reason_counts["K 线不足"] += 1
            elif "价格" in msg:
                reason_counts["价格超范围"] += 1
            elif "日线拉取失败" in msg:
                reason_counts["日线拉取失败"] += 1
            elif "财务数据失败" in msg:
                reason_counts["财务数据接口异常"] += 1
            else:
                reason_counts["其他"] += 1
        lines.append(" 异常原因分类:")
        for reason, cnt in reason_counts.most_common():
            lines.append(" - {}: {} 只".format(reason, cnt))

    lines.append("")
    lines.append("=" * 72)
    lines.append(" 【卖出触发条件（'何时说再见'）】")
    lines.append(" 1. 基本面恶化：ROE 连续 2 年 <10% 或 毛利率连续 2 年下滑")
    lines.append(" 2. 逻辑破坏：护城河消失（政策/竞争/技术颠覆）")
    lines.append(" 3. 极度高估：PE > 合理 PE×2 或 安全边际 < -50%")
    lines.append(" 4. 更好机会：出现更优质+更便宜的标的（机会成本）")
    lines.append(" 5. 【利弗莫尔】止损触发：收盘价跌破止损价 → 离场")
    lines.append("")
    lines.append(" ⚠️ 风险提示：")
    lines.append(" · 美股 T+0：当日可买卖，但本策略倡导长期持有")
    lines.append(" · 无涨跌停限制，但极端行情下可能触发熔断")
    lines.append(" · 内在价值为简化估算（格雷厄姆成长公式+PB 模型），可能因行业差异存在偏差")
    lines.append(" · 巴菲特的成功靠'几十年持续'与'精选少数'，而非本脚本的分数")
    lines.append(" · 请独立判断，自负风险。不构成任何投资建议。")
    lines.append("=" * 72)
    return "\n".join(lines)


def build_console_top3(results: List[Dict], errors: List[Tuple[str, str]], report_path: str) -> str:
    lines = []
    lines.append("")
    lines.append("=" * 72)
    lines.append(" TOP3 扫描结果（放宽兜底 · 必有榜单）")
    lines.append("=" * 72)

    if not results:
        lines.append("")
        lines.append(" ⚠️ 候选池内 {} 只标的均无法取得行情数据，暂无可评估标的".format(len(errors)))
        lines.append(" → 详细诊断见报告文件")
    else:
        sorted_r = sorted(results, key=_sort_key)
        top3 = sorted_r[:3]
        qual_cnt = sum(1 for r in sorted_r if r.get("qualified"))

        for rank, r in enumerate(top3, 1):
            lv = r["levels"]
            tag = "" if r.get("qualified") else " [放宽兜底]"
            lines.append("")
            if rank == 1:
                lines.append(" " + "─" * 68)
                lines.append(" ★ #1 {} {} 得分 {:.1f}{}".format(
                    r["code"], r["name"] or "", r["total_score"], tag))
                lines.append(" 结论: {}".format(r["conclusion"]))
                lines.append(" ★★★★★ 最优解 ★★★★★")
            else:
                lines.append(" #{} {} {} 得分 {:.1f}{}".format(
                    rank, r["code"], r["name"] or "", r["total_score"], tag))
                lines.append(" 结论: {}".format(r["conclusion"]))

            lines.append(" 现价 {:.2f} | 买点 {:.2f} | 止损 {:.2f}".format(
                r["price"], lv.get("buy") or 0, lv.get("stop") or 0))
            lines.append(" 止盈1 {:.2f} | 止盈2 {:.2f}".format(
                lv.get("tp1") or 0, lv.get("tp2") or 0))
            if rank == 1:
                lines.append(" " + "─" * 68)

        lines.append("")
        if len(sorted_r) < 3:
            lines.append(" 注：可评估标的仅 {} 只（严格合格 {} 只 + 放宽兜底 {} 只），不足 3 只".format(
                len(sorted_r), qual_cnt, len(sorted_r) - qual_cnt))
        else:
            lines.append(" 注：严格合格 {} 只；不足 3 只时已用放宽兜底标的补足，榜单已凑齐 TOP3".format(
                qual_cnt))

    lines.append("")
    lines.append("=" * 72)
    lines.append(" 完整分析（护城河/估值/安全边际/技术/交易计划/纪律）已保存至:")
    lines.append(" {}".format(report_path))
    lines.append("=" * 72)
    return "\n".join(lines)


def save_report(text: str) -> Optional[str]:
    try:
        fname = "美股巴芒双轨报告_{}.txt".format(datetime.now(BEIJING).strftime("%Y%m%d"))
        with open(fname, "w", encoding="utf-8") as f:
            f.write(text)
        return fname
    except Exception as e:
        print("[警告] 报告写入失败: {}".format(e))
        return None


# ============================================================
# 十、主流程
# ============================================================
def main():
    parser = argparse.ArgumentParser(description="美股巴芒双轨 · 价值择时扫描器 v1.2")
    parser.add_argument("--keep-today", action="store_true",
                        help="保留当日未收盘 K 线（默认剔除）")
    parser.add_argument("--no-sleep", action="store_true", help="跳过节流")
    args = parser.parse_args()
    drop_today = not args.keep_today
    sleep_sec = 0 if args.no_sleep else 0.5

    print("=" * 72)
    print(" 美股巴芒双轨 · 价值择时扫描器 v1.2")
    print(" 价值轨（巴/芒）决定选不选 | 技术轨（双轨1/2）决定何时买")
    print(" 纪律轨（利弗莫尔）决定止损与不摊平")
    print(" 候选池: {} 只（美股）| 财务回溯: {} 年 | 节流: {:.1f}s | 剔除当日: {}".format(
        len(STOCK_POOL), FINANCIAL_YEARS, sleep_sec, "是" if drop_today else "否"))
    print(" 数据源: Alpaca IEX + yfinance" +
          ("" if _TZ_HAS_DST else " ⚠️ 未装 pytz，夏令时差 1h"))
    print(" 权重: 护城河35 + 估值30 + 安全15 + 技术20 = 100")
    print(" 放宽兜底: 严格合格优先；不足 3 只时用兜底标的补足，确保必有 TOP3")
    print("=" * 72)

    # 预取名称（仅用于进度打印）
    for s in STOCK_POOL:
        get_info(s)

    results, errors = [], []
    try:
        for i, symbol in enumerate(STOCK_POOL, 1):
            print("[{:>2}/{}] {} {} ...".format(
                i, len(STOCK_POOL), symbol, name_of(symbol)), end=" ", flush=True)
            res, err = analyze_one(symbol, drop_today)
            if res:
                results.append(res)
                mark = "" if res.get("qualified") else " [放宽兜底]"
                print("✓ {:.1f} 分{} → {}".format(
                    res["total_score"], mark, res["conclusion"]))
            else:
                errors.append((symbol, err or "未知原因"))
                print("× {}".format(err))
            if sleep_sec and i < len(STOCK_POOL):
                time.sleep(sleep_sec)
    except KeyboardInterrupt:
        print("\n[中断] 用户终止，输出已完成部分的结果")
    except Exception as e:
        print("\n[异常] {}".format(e))
        errors.append(("(主流程)", "运行异常: {}".format(e)))

    try:
        report_text = build_report(results, errors, drop_today)
    except Exception as e:
        print("[警告] 报告生成失败: {}".format(e))
        report_text = None

    report_path = save_report(report_text) if report_text else None

    print(build_console_top3(results, errors, report_path or "(报告未生成)"))

    return 0


if __name__ == "__main__":
    sys.exit(main())
