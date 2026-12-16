# -*- coding: utf-8 -*-
# ============================================================
# 注册链接（点击即可打开）
# https://www.mitkzrhvxpw.net/join/XS5YSQKP
# https://partner.bitget.store/bg/VZWAS7
# ============================================================
""" A 股「分批解套 + 技术位止盈出局 + 技术位止损」辅助工具 V1.5 适配环境：Python 3.8 / Windows 7 行情源：baostock（主）；baostock 不可用时自动回退新浪公开日线（备用） V1.5 改动（新增技术位止损；止盈与资金分配算法口径不变）： 1) 新增「技术位止损出局」模块：基于历史日线识别现价下方的技术支撑位， 输出第一止损、第二止损两档【每股卖出价】，跌破即挂单离场，并附建议 动作（减仓 / 清仓）、对应股数、预计回款以及相对成本的预计盈亏； 2) 新增按成本口径的「硬止损位」（成本下方 10%，跌破无条件离场）； 现价已低于该位时明确提示该纪律其实早已触发，请复核持仓； 3) 无技术支撑时自动回退为「按现价 -5% / -10%」递推；支撑位距现价不足 3% 时给出「可能被波动误触」提示，任何情况下都至少给出两档止损价； 4) 输入校验提示补充号段说明：同一 6 位号码在不同交易所含义不同—— sh.000001 是上证指数，而 000001 在深市是个股平安银行（sz.000001）。 V1.4 改动（稳定性修订，不改变止盈算法口径）： 1) 修正「持平」盈亏文字多输出一个百分号的问题； 2) 修正建议卖出股数被整手取整而少卖的问题——A 股卖出允许零股， 如持仓 300 股、减仓 30% 现按 90 股给出，不再变成 0 股； 3) 新增沪深指数代码识别：误填 sh.000001 / sz.399001 等指数代码时直接 拒绝并提示，不再拿指数点位当股价算出「浮盈百分之几万」的失真结果； 4) 股票代码自动忽略大小写与首尾空格，持仓股数要求为整数（小数直接报错）； 5) 新浪备用行情源增加非标准 JSON 容错解析； 6) 演示行情（--demo）改为震荡走势，可真实展示技术压力位止盈分支。 V1.3 改动：止盈档位直接输出【每股卖出价】（元/股），并附建议卖出股数与 预计卖出金额，无需再自行用总价除以股数；成本与现价量级异常时给出提示。 相比 V1.1 新增「技术压力位止盈出局」模块： 无论当前持仓是否已经解套，都基于历史日线识别技术压力位， 输出第一止盈位、第二止盈位，以及配套的减仓（出局）建议。 止盈位判定口径（技术压力位）： 1) 区间高点：近 20 / 60 / 120 / 250 个交易日的最高价 2) 均线：MA20 / MA60 / MA120 末端值（动态压力） 3) 摆动高点：左右各 K 根 K 线都不超过的局部高点 4) 筹码密集区：按成交量在价格上的分布找出的密集峰 以上候选价格做邻近合并、按「被测试次数 + 成交量密集度 + 距现价」打分， 取当前价上方、成本之上的最近两个位置作为第一 / 第二止盈位。 止损位判定口径（技术支撑位，V1.5 新增）： 与压力位对称，取区间低点、均线、摆动低点、筹码密集峰作为候选， 同样做邻近合并与强度打分，取当前价下方、距现价 3% 之外的最近两个 位置作为第一 / 第二止损位（跌破即离场）；无有效支撑时按现价 -5% / -10% 递推；另给一条按成本口径的「硬止损位」（成本下方 10%）。 使用方式： 1) pip install baostock==0.8.8 （不装也能跑：会自动回退新浪源） 2) python stock_recover_exit_tool_v15.py 3) 按提示输入解套总资金、持仓字符串 也可直接用命令行参数（便于批量 / 非交互）： python stock_recover_exit_tool_v15.py --fund 100000 \ --holdings "sh.600000,8.0,2000,sz.000001,15.0,1000" 离线演示（不联网，用合成行情看输出格式）： python stock_recover_exit_tool_v15.py --demo 修订（V1.2）：修正止盈出局的边界显示问题——仅识别到第一止盈时也会完整输出， 并补齐「按幅度递推 / 减亏参考」说明与历史数据不足提示；核心算法口径不变。 免责声明：本工具仅为资金与价位测算工具，不构成任何投资建议，股市有风险，盈亏自负。 """

import os
import sys
import json
import math
import re
import time
import threading
import urllib.request
from datetime import datetime, timedelta

# ============================================================
# 策略配置常量（可按需修改）
# ============================================================
# --- 解套 / 加仓配置（沿用 V1.1）---
SINGLE_MAX_RATIO = 0.30      # 单只标的占用本次解套资金上限比例
BATCH_LEVEL = 3              # 加仓档位数量：3 档金字塔加仓
LOSS_1 = 0.08                # 浮亏 < 8%：轻仓补
LOSS_2 = 0.20                # 8% <= 浮亏 < 20%：中等补仓
LOSS_3 = 0.35                # 20% <= 浮亏 <= 35%：极谨慎补仓
LOSS_FORBID = 0.35           # 浮亏 > 35%：禁止分配加仓资金，只跟踪
PRICE_DROP_STEP = 0.05       # 每档加仓触发价相对【当前价】下跌幅度
BATCH_WEIGHT = [0.30, 0.35, 0.35]   # 同一标的内部三档资金占比

# --- 止盈出局配置（V1.2 新增）---
HISTORY_DAYS = 500           # baostock：向前回溯自然日数（约 330 交易日）
SINA_BARS = 300              # 新浪源：请求的日线条数
HISTORY_MIN_BARS = 60        # 计算压力位所需最少 K 线，不足则跳过止盈测算
EXIT_MIN_GAP = 0.03          # 止盈位相对当前价的最小安全距离（3%）
EXIT_LEVELS = 2              # 止盈档位数：第一止盈、第二止盈（当前固定输出两档）
PROFILE_BINS = 60            # 筹码分布分档数
SWING_K = 5                  # 摆动高点左右比较窗口（根）
MA_WINDOWS = (20, 60, 120)   # 参与判压的均线周期
RANGE_WINDOWS = (20, 60, 120, 250)   # 参与判压的区间高点周期
CONSOLIDATE_GAP = 0.02       # 邻近压力位合并阈值（相对差 2%）
OUT_1_RATIO = 0.40           # 第一止盈建议减仓比例
OUT_2_RATIO = 0.30           # 第二止盈建议减仓比例
MIN_SCORE = 1.0              # 压力位最低强度分，低于该值视为噪声剔除

# --- 止损出局配置（V1.5 新增）---
STOP_LEVELS = 2              # 止损档位数：第一止损、第二止损（固定输出两档）
STOP_MIN_GAP = 0.03          # 止损位相对现价的最小安全距离（3%），避免贴价误触
HARD_STOP_RATIO = 0.10       # 硬止损：相对成本的浮亏比例（成本下方 10% 处离场）
STOP_OUT_1_RATIO = 0.50      # 第一止损建议减仓比例
STOP_OUT_2_RATIO = 1.00      # 第二止损建议离场比例（1.00 表示清仓）
STOP_FALLBACK_1 = 0.05       # 无技术支撑时：第一止损按现价 -5% 递推
STOP_FALLBACK_2 = 0.10       # 无技术支撑时：第二止损按现价 -10% 递推

# --- --demo 内置示例参数（V1.5：不带参数也能直接看输出格式）---
DEMO_FUND = 7184.29
DEMO_HOLDINGS = "sz.000001,11.974,600"

# --- 网络超时保护（秒）---
LOGIN_TIMEOUT = 15
QUERY_TIMEOUT = 20
LOGOUT_TIMEOUT = 10
HTTP_TIMEOUT = 20
QUERY_SLEEP = 0.6            # 行情请求间隔，避免限流


# ============================================================
# 模块 1：输入解析与校验
# ============================================================
def parse_stock_input(stock_input_str):
    """ 解析持仓字符串，返回结构化列表。 单条格式：股票代码,成本价,持仓股数；多条用逗号隔开，总段数须为 3 的倍数。 解析失败抛出 ValueError，由调用方捕获后安全退出。 """
    raw = (stock_input_str or "").replace("，", ",").strip()
    if not raw:
        raise ValueError("持仓字符串为空，请按 代码,成本价,股数 格式输入。")

    parts = [p.strip() for p in raw.split(",")]
    if len(parts) % 3 != 0:
        raise ValueError(
            "持仓字符串格式错误：按逗号分割后共 %d 段，不是 3 的倍数。"
            "示例：sh.600000,8.5,2000,sz.000001,10.2,1000" % len(parts)
        )

    holdings = []
    for i in range(0, len(parts), 3):
        code = parts[i].strip().lower()
        cost_str = parts[i + 1]
        shares_str = parts[i + 2]
        seq = i // 3 + 1

        if not code:
            raise ValueError("第 %d 组：股票代码为空。" % seq)
        if not (code.startswith("sh.") or code.startswith("sz.")):
            raise ValueError(
                "第 %d 组：股票代码 [%s] 不符合规范，"
                "需带前缀，如 sh.600000 / sz.000001。" % (seq, code)
            )
        num_part = code[3:]
        if len(num_part) != 6 or not num_part.isdigit():
            raise ValueError(
                "第 %d 组：股票代码 [%s] 格式错误，前缀后应为 6 位数字。" % (seq, code)
            )
        # 指数代码识别：沪深指数不是个股，若拿来当持仓算，会拿指数点位当股价，
        # 得出「浮盈百分之几万」这类失真结果（典型如上证指数 sh.000001）。
        if code.startswith("sh.000") or code.startswith("sz.399"):
            raise ValueError(
                "第 %d 组：代码 [%s] 是沪深指数（上证指数 sh.000001、"
                "深证成指 sz.399001 等），不是个股，不能作为持仓标的。"
                "个股请填 sh.60xxxx / sh.68xxxx / sz.00xxxx / sz.30xxxx。"
                "注意：同一 6 位号码在不同交易所含义不同——000001 在深市是"
                "个股平安银行（sz.000001），在沪市才是上证指数（sh.000001），"
                "别把深市的 sz 写成沪市的 sh。" % (seq, code)
            )

        try:
            cost = float(cost_str)
        except (TypeError, ValueError):
            raise ValueError("第 %d 组：成本价 [%s] 不是合法数字。" % (seq, cost_str))
        if cost <= 0:
            raise ValueError("第 %d 组：成本价必须大于 0，当前为 %s。" % (seq, cost_str))

        try:
            shares_f = float(shares_str)
        except (TypeError, ValueError):
            raise ValueError("第 %d 组：持仓股数 [%s] 不是合法整数。" % (seq, shares_str))
        if shares_f != int(shares_f):
            raise ValueError(
                "第 %d 组：持仓股数 [%s] 必须为整数（A 股以股为单位）。"
                % (seq, shares_str)
            )
        shares = int(shares_f)
        if shares <= 0:
            raise ValueError("第 %d 组：持仓股数必须大于 0，当前为 %s。" % (seq, shares_str))

        holdings.append({"code": code, "cost": cost, "shares": shares})

    return holdings


def read_total_fund():
    """读取并校验解套总资金。"""
    s = input("请输入本次用于解套的总资金（元）：").strip()
    try:
        fund = float(s)
    except (TypeError, ValueError):
        raise ValueError("总资金 [%s] 不是合法数字。" % s)
    if fund <= 0:
        raise ValueError("总资金必须大于 0，当前为 %s。" % s)
    return fund


def parse_cmd_args(argv):
    """解析命令行参数，便于非交互 / 批量运行。"""
    args = {"fund": None, "holdings": None, "demo": False}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--fund" and i + 1 < len(argv):
            args["fund"] = argv[i + 1]
            i += 2
            continue
        if a == "--holdings" and i + 1 < len(argv):
            args["holdings"] = argv[i + 1]
            i += 2
            continue
        if a == "--demo":
            args["demo"] = True
            i += 1
            continue
        i += 1
    return args


# ============================================================
# 模块 2：行情获取（baostock 主 + 新浪备用）
# ============================================================
def call_with_timeout(func, timeout_sec):
    """ 在子线程中执行无参函数，超时即放弃等待。 返回 (是否完成, 返回值)；函数内部抛出的异常会在主线程重新抛出。 用途：baostock 是远程阻塞式调用，网络不通时会一直等待，需做超时兜底。 """
    box = {"done": False, "value": None, "exc": None}

    def _worker():
        try:
            box["value"] = func()
        except Exception as e:
            box["exc"] = e
        finally:
            box["done"] = True

    t = threading.Thread(target=_worker)
    t.daemon = True
    t.start()
    t.join(timeout_sec)

    if not box["done"]:
        return False, None
    if box["exc"] is not None:
        raise box["exc"]
    return True, box["value"]


def _query_one_baostock(bs, code, start_date, end_date):
    """执行单只标的的日线查询，返回统一 rows 结构（供超时包装调用）。"""
    rs = bs.query_history_k_data_plus(
        code,
        "date,open,high,low,close,volume,amount",
        start_date=start_date,
        end_date=end_date,
        frequency="d",
        adjustflag="3",   # 不复权，与持仓成本口径一致
    )
    if rs.error_code != "0":
        return {"status": "err", "code": rs.error_code, "msg": rs.error_msg}

    rows = []
    while rs.next():
        rows.append(rs.get_row_data())

    if not rows:
        return {"status": "empty"}

    out = []
    for r in rows:
        try:
            out.append({
                "date": r[0],
                "open": float(r[1]) if r[1] not in ("", None) else None,
                "high": float(r[2]),
                "low": float(r[3]),
                "close": float(r[4]),
                "volume": float(r[5]) if r[5] not in ("", None) else 0.0,
                "amount": float(r[6]) if r[6] not in ("", None) else 0.0,
            })
        except (TypeError, ValueError, IndexError):
            continue

    if not out:
        return {"status": "empty"}
    return {"status": "ok", "rows": out}


def fetch_one_sina(code, datalen=SINA_BARS):
    """新浪公开日线接口（不复权），作为 baostock 不可用时的备用源。"""
    sym = code.replace(".", "")
    url = ("http://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
           "CN_MarketData.getKLineData?symbol=%s&scale=240&ma=no&datalen=%d"
           % (sym, datalen))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            raw = resp.read()
    except Exception as e:
        return {"status": "err", "msg": "请求失败 %s" % e}

    text = None
    for enc in ("utf-8", "gbk"):
        try:
            text = raw.decode(enc)
            break
        except Exception:
            text = None
    if not text:
        return {"status": "err", "msg": "解码失败"}

    text = text.strip()
    if not text or text == "null":
        return {"status": "empty"}

    try:
        data = json.loads(text)
    except Exception:
        # 兼容键名未加引号的非标准 JSON（该接口历史上曾这样返回）
        try:
            fixed = re.sub(r'([{,])\s*([A-Za-z_][A-Za-z0-9_]*)\s*:', r'\1"\2":', text)
            data = json.loads(fixed)
        except Exception as e:
            return {"status": "err", "msg": "JSON 解析失败 %s" % e}

    rows = []
    for it in data:
        try:
            rows.append({
                "date": it.get("day", ""),
                "open": float(it["open"]),
                "high": float(it["high"]),
                "low": float(it["low"]),
                "close": float(it["close"]),
                "volume": float(it.get("volume") or 0.0),
                "amount": 0.0,
            })
        except (TypeError, ValueError, KeyError):
            continue

    if not rows:
        return {"status": "empty"}
    return {"status": "ok", "rows": rows}


def _LCG(seed):
    """确定性伪随机数生成器，仅用于 --demo 合成行情。"""
    state = [seed & 0x7fffffff]

    def nxt():
        state[0] = (1103515245 * state[0] + 12345) & 0x7fffffff
        return state[0] / 0x7fffffff

    return nxt


def _demo_rows(code, n=HISTORY_MIN_BARS + 60):
    """合成一段行情，用于无网络时的流程演示（非真实数据）。"""
    rnd = _LCG(sum(ord(c) for c in code))
    price = 10.0
    rows = []
    day = datetime.now() - timedelta(days=n)
    for i in range(n):
        # 震荡走势：先扬后抑，保证「现价上方」存在历史压力位，
        # 使 --demo 能真实演示技术压力位止盈分支（合成数据，非真实行情）。
        wave = (0.0026 * math.sin(i / 17.0)
                + 0.0011 * math.sin(i / 6.0 + 1.3)
                - 0.0012)
        price = price * (1 + wave + (rnd() - 0.5) * 0.022)
        hi = price * (1 + 0.006 + rnd() * 0.010)
        lo = price * (1 - 0.006 - rnd() * 0.010)
        op = lo + (hi - lo) * rnd()
        rows.append({
            "date": day.strftime("%Y-%m-%d"),
            "open": round(op, 3), "high": round(hi, 3),
            "low": round(lo, 3), "close": round(price, 3),
            "volume": round(1e6 * (0.4 + rnd()), 0), "amount": 0.0,
        })
        day += timedelta(days=1)
    return {"status": "ok", "rows": rows}


def fetch_market(holdings, demo=False):
    """ 批量获取历史日线。返回 {code: {"rows": [...], "source": "baostock"/"sina"/"demo"}}。 单只失败仅跳过该标的，不中断整体流程；所有远程调用均带超时保护。 """
    market = {}
    for h in holdings:
        market[h["code"]] = {"rows": None, "source": "none"}

    if demo:
        for h in holdings:
            market[h["code"]] = _demo_rows(h["code"])
            market[h["code"]]["source"] = "demo"
        print("[信息] 演示模式：使用合成行情（非真实数据）。")
        return market

    # 1) 优先 baostock
    bs = None
    login_ok = False
    try:
        import baostock as bs_mod
        bs = bs_mod
    except ImportError:
        print("[提示] 未安装 baostock，跳过该源，改用新浪备用源。")
        bs = None

    if bs is not None:
        try:
            done, lg = call_with_timeout(bs.login, LOGIN_TIMEOUT)
            if done and lg.error_code == "0":
                login_ok = True
                print("[信息] baostock 登录成功，开始拉取行情……")
            else:
                print("[提示] baostock 不可用（%s），改用新浪备用源。"
                      % (lg.error_msg if done else "登录超时"))
        except Exception as e:
            print("[提示] baostock 登录异常（%s），改用新浪备用源。" % e)

    if login_ok:
        end_date = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=HISTORY_DAYS)).strftime("%Y-%m-%d")
        for h in holdings:
            code = h["code"]
            try:
                done, res = call_with_timeout(
                    lambda c=code: _query_one_baostock(bs, c, start_date, end_date),
                    QUERY_TIMEOUT,
                )
                if done and res.get("status") == "ok" and len(res["rows"]) >= HISTORY_MIN_BARS:
                    market[code] = {"rows": res["rows"], "source": "baostock"}
                    print("[信息] %s 取到 %d 根日线（baostock）。" % (code, len(res["rows"])))
                else:
                    print("[提示] %s baostock 数据不足，尝试新浪备用源。" % code)
            except Exception as e:
                print("[提示] %s baostock 拉取异常（%s）。" % (code, e))
            time.sleep(QUERY_SLEEP)

        try:
            call_with_timeout(bs.logout, LOGOUT_TIMEOUT)
        except Exception:
            pass

    # 2) 失败标的回退新浪
    for h in holdings:
        code = h["code"]
        if market[code]["rows"]:
            continue
        res = fetch_one_sina(code)
        if res.get("status") == "ok" and len(res["rows"]) >= HISTORY_MIN_BARS:
            market[code] = {"rows": res["rows"], "source": "sina"}
            print("[信息] %s 取到 %d 根日线（新浪）。" % (code, len(res["rows"])))
        else:
            print("[警告] %s 行情获取失败（%s），该标的跳过。"
                  % (code, res.get("msg", res.get("status"))))
    return market


# ============================================================
# 模块 3：技术压力位识别（V1.2 新增）
# ============================================================
def _ma(rows, window, field="close"):
    if len(rows) < window:
        return None
    return sum(r[field] for r in rows[-window:]) / window


def _swing_highs(rows, k=SWING_K):
    """左右各 k 根都不超过的局部高点（严格的摆动高点）。"""
    res = []
    n = len(rows)
    if n < 2 * k + 1:
        return res
    for i in range(k, n - k):
        h = rows[i]["high"]
        left = all(rows[j]["high"] <= h for j in range(i - k, i))
        right = all(rows[j]["high"] < h for j in range(i + 1, i + k + 1))
        if left and right:
            res.append(h)
    return res


def _volume_profile(rows, bins=PROFILE_BINS):
    """价格-成交量分布：把每根 K 线成交量按 [low, high] 均匀摊到各价格档。"""
    lo = min(r["low"] for r in rows)
    hi = max(r["high"] for r in rows)
    if hi <= lo:
        return None
    step = (hi - lo) / bins
    prof = [0.0] * bins
    for r in rows:
        a = max(r["low"], lo)
        b = min(r["high"], hi)
        if b <= a:
            b = a + step * 0.5
        i0 = int((a - lo) / step)
        i1 = int((b - lo) / step)
        i0 = max(0, min(bins - 1, i0))
        i1 = max(0, min(bins - 1, i1))
        span = i1 - i0 + 1
        v = r.get("volume") or 0.0
        for i in range(i0, i1 + 1):
            prof[i] += v / span
    return (lo, step, prof)


def _profile_peaks(vp, top=8):
    """取价格-成交量分布的局部极大（筹码密集峰）对应的价位。"""
    lo, step, prof = vp
    peaks = []
    for i in range(1, len(prof) - 1):
        if prof[i] >= prof[i - 1] and prof[i] > prof[i + 1]:
            peaks.append((prof[i], lo + step * (i + 0.5)))
    peaks.sort(key=lambda x: x[0], reverse=True)
    return [p for _, p in peaks[:top]]


def _score_level(price, rows, cur):
    """压力位强度分：被测试次数 + 成交量密集度 - 距现价惩罚。"""
    band = 0.02
    touch = 0
    vol_near = 0.0
    for r in rows:
        if abs(r["high"] - price) <= price * band:
            touch += 1
        if (abs(r["high"] - price) <= price * band
                or abs(r["low"] - price) <= price * band):
            vol_near += (r.get("volume") or 0.0)
    total = sum((r.get("volume") or 0.0) for r in rows) or 1.0
    vol_share = vol_near / total
    score = min(touch, 8) * 1.2 + vol_share * 25.0 - abs(price / cur - 1) * 4.0
    return score, touch, vol_share


def _merge_candidates(cands, rows, cur, score_func):
    """ 价格候选的邻近合并 + 强度打分（压力位与支撑位共用同一套口径）。 返回按价格升序的 list：price / labels / score / touch / vol_share """
    if not cands:
        return []

    ordered = sorted(cands, key=lambda x: x["price"])
    groups = []
    for c in ordered:
        if groups and abs(c["price"] - groups[-1]["price_hi"]) / groups[-1]["price_hi"] <= CONSOLIDATE_GAP:
            g = groups[-1]
            g["items"].append(c)
            g["price_lo"] = min(g["price_lo"], c["price"])
            g["price_hi"] = max(g["price_hi"], c["price"])
        else:
            groups.append({"items": [c], "price_lo": c["price"], "price_hi": c["price"]})

    levels = []
    for g in groups:
        prices = [it["price"] for it in g["items"]]
        price = sum(prices) / len(prices)
        labels = sorted(set(it["label"] for it in g["items"]))
        s, touch, vol_share = score_func(price, rows, cur)
        levels.append({
            "price": price, "labels": labels,
            "score": s, "touch": touch, "vol_share": vol_share,
        })
    levels.sort(key=lambda x: x["price"])
    return levels


def build_pressure_levels(rows, cur):
    """ 汇总技术压力位候选并去重合并。 返回按价格升序的 list：price / labels / score / touch / vol_share """
    cands = []

    def add(price, label):
        if price and price > 0:
            cands.append({"price": float(price), "label": label})

    highs = [r["high"] for r in rows]
    # (1) 区间高点
    for w in RANGE_WINDOWS:
        if len(highs) >= w:
            add(max(highs[-w:]), "近%d日高点" % w)
    # (2) 均线
    for w in MA_WINDOWS:
        m = _ma(rows, w)
        if m:
            add(m, "MA%d" % w)
    # (3) 摆动高点（最多回看 250 根）
    seg = rows[-250:] if len(rows) > 250 else rows
    for h in _swing_highs(seg):
        add(h, "摆动高点")
    # (4) 筹码密集区
    vp = _volume_profile(rows)
    if vp:
        for p in _profile_peaks(vp):
            add(p, "筹码密集区")

    return _merge_candidates(cands, rows, cur, _score_level)


def _swing_lows(rows, k=SWING_K):
    """左右各 k 根都不低于的局部低点（严格的摆动低点，用于识别支撑位）。"""
    res = []
    n = len(rows)
    if n < 2 * k + 1:
        return res
    for i in range(k, n - k):
        low = rows[i]["low"]
        left = all(rows[j]["low"] >= low for j in range(i - k, i))
        right = all(rows[j]["low"] > low for j in range(i + 1, i + k + 1))
        if left and right:
            res.append(low)
    return res


def _score_support_level(price, rows, cur):
    """支撑位强度分：被测试次数 + 成交量密集度 - 距现价惩罚（口径同压力位，触价改用最低价）。"""
    band = 0.02
    touch = 0
    vol_near = 0.0
    for r in rows:
        if abs(r["low"] - price) <= price * band:
            touch += 1
        if (abs(r["low"] - price) <= price * band
                or abs(r["high"] - price) <= price * band):
            vol_near += (r.get("volume") or 0.0)
    total = sum((r.get("volume") or 0.0) for r in rows) or 1.0
    vol_share = vol_near / total
    score = min(touch, 8) * 1.2 + vol_share * 25.0 - abs(price / cur - 1) * 4.0
    return score, touch, vol_share


def build_support_levels(rows, cur):
    """ 与技术压力位对称的支撑位识别：区间低点 + 均线 + 摆动低点 + 筹码密集区。 返回按价格升序的 list：price / labels / score / touch / vol_share """
    cands = []

    def add(price, label):
        if price and price > 0:
            cands.append({"price": float(price), "label": label})

    lows = [r["low"] for r in rows]
    # (1) 区间低点
    for w in RANGE_WINDOWS:
        if len(lows) >= w:
            add(min(lows[-w:]), "近%d日低点" % w)
    # (2) 均线（动态支撑）
    for w in MA_WINDOWS:
        m = _ma(rows, w)
        if m:
            add(m, "MA%d" % w)
    # (3) 摆动低点（最多回看 250 根）
    seg = rows[-250:] if len(rows) > 250 else rows
    for low in _swing_lows(seg):
        add(low, "摆动低点")
    # (4) 筹码密集区
    vp = _volume_profile(rows)
    if vp:
        for p in _profile_peaks(vp):
            add(p, "筹码密集区")

    return _merge_candidates(cands, rows, cur, _score_support_level)


def calc_stop_plan(rows, cur, cost, dil_cost=None):
    """ 基于技术支撑位生成第一 / 第二止损（跌破即离场）方案，价位均为【每股卖出价】。 返回 dict：first / second / hard / mode / note / levels - first、second：dict(price, labels, score, touch, gap_from_cur, ret_from_cost, tag) - hard：按成本口径的硬止损位 dict(price, ratio, gap_from_cost, note) - mode：support（有技术支撑）/ fallback（无支撑改为幅度递推）/ nodata """
    if not rows or len(rows) < HISTORY_MIN_BARS:
        return {"first": None, "second": None, "hard": None, "mode": "nodata",
                "note": "历史日线不足，无法识别技术支撑位，止损测算跳过。",
                "levels": []}

    levels = build_support_levels(rows, cur)
    sup = [l for l in levels if l["price"] < cur and l["score"] >= MIN_SCORE]
    sup.sort(key=lambda x: x["price"], reverse=True)   # 由近（高）到远（低）

    plan = {"first": None, "second": None, "hard": None, "mode": "",
            "note": "", "levels": levels}

    def wrap(lv, tag):
        return {
            "price": lv["price"],
            "labels": lv["labels"],
            "score": lv.get("score", 0.0),
            "touch": lv.get("touch", 0),
            "gap_from_cur": lv["price"] / cur - 1.0,
            "ret_from_cost": lv["price"] / cost - 1.0,
            "tag": tag,
        }

    # 距现价 3% 之外、强度达标的最近支撑
    strict = [l for l in sup if l["price"] <= cur * (1 - STOP_MIN_GAP)]
    hard_price = cost * (1 - HARD_STOP_RATIO)

    if strict:
        plan["first"] = wrap(strict[0], "")
        rest = [l for l in sup if l["price"] < strict[0]["price"]]
        if rest:
            plan["second"] = wrap(rest[0], "")
        elif hard_price > 0 and hard_price < strict[0]["price"]:
            plan["second"] = wrap(
                {"price": hard_price,
                 "labels": ["按成本 -%.0f%% 的硬止损" % (HARD_STOP_RATIO * 100)],
                 "score": 0.0, "touch": 0}, "")
        else:
            fake = {"price": strict[0]["price"] * (1 - STOP_FALLBACK_1),
                    "labels": ["现价下方无更远技术支撑"], "score": 0.0, "touch": 0}
            plan["second"] = wrap(fake, "按 -%.0f%% 递推" % (STOP_FALLBACK_1 * 100))
        plan["mode"] = "support"
    elif sup:
        # 有支撑位但离现价太近：仍给出，并提示可能被日常波动误触
        plan["first"] = wrap(
            sup[0], "距现价不足 %.0f%%，止损位较近，注意波动误触"
            % (STOP_MIN_GAP * 100))
        rest = [l for l in sup if l["price"] < sup[0]["price"]]
        if rest:
            plan["second"] = wrap(rest[0], "")
        else:
            fake = {"price": sup[0]["price"] * (1 - STOP_FALLBACK_1),
                    "labels": ["现价下方无更远技术支撑"], "score": 0.0, "touch": 0}
            plan["second"] = wrap(fake, "按 -%.0f%% 递推" % (STOP_FALLBACK_1 * 100))
        plan["mode"] = "support"
    else:
        fake1 = {"price": cur * (1 - STOP_FALLBACK_1),
                 "labels": ["现价下方无技术支撑"], "score": 0.0, "touch": 0}
        fake2 = {"price": cur * (1 - STOP_FALLBACK_2),
                 "labels": ["现价下方无技术支撑"], "score": 0.0, "touch": 0}
        plan["first"] = wrap(fake1, "按 -%.0f%% 递推" % (STOP_FALLBACK_1 * 100))
        plan["second"] = wrap(fake2, "按 -%.0f%% 递推" % (STOP_FALLBACK_2 * 100))
        plan["mode"] = "fallback"
        plan["note"] = "现价下方无有效技术支撑，止损位改为按现价幅度递推。"

    # 硬止损位（成本口径）：与上面两档技术止损同时展示，作为一条独立纪律线
    if hard_price > 0:
        hard = {
            "price": hard_price,
            "ratio": HARD_STOP_RATIO,
            "gap_from_cost": hard_price / cost - 1.0,
            "note": "",
        }
        notes = []
        if cur < hard_price:
            notes.append("当前价 %.3f 已低于硬止损位，若执行该纪律理应早已离场，"
                         "请复核持仓与成本填写是否正确。" % cur)
        else:
            # 硬止损位比技术止损位更浅时，价格下行会先触发硬止损，需说明先后关系
            above_stops = []
            for key, cname in (("first", "第一止损位"), ("second", "第二止损位")):
                lv = plan.get(key)
                if lv and hard_price > lv["price"]:
                    above_stops.append("%s（%.3f 元）" % (cname, lv["price"]))
            if above_stops:
                notes.append("硬止损位高于%s，价格下行时先触发，"
                             "实际执行以先到者为准。" % "、".join(above_stops))
        hard["note"] = " ".join(notes)
        plan["hard"] = hard

    if dil_cost and dil_cost > 0 and plan["first"]:
        plan["first"]["ret_from_dil"] = plan["first"]["price"] / dil_cost - 1.0
        if plan["second"]:
            plan["second"]["ret_from_dil"] = plan["second"]["price"] / dil_cost - 1.0

    plan["sug_out_1"] = STOP_OUT_1_RATIO
    plan["sug_out_2"] = STOP_OUT_2_RATIO
    return plan


def calc_exit_plan(rows, cur, cost, dil_cost=None):
    """ 基于技术压力位生成第一 / 第二止盈方案。 返回 dict：first / second / mode / note / levels - first、second：dict(price, labels, score, gap_from_cur, ret_from_cost, tag) - mode：profit(双止盈均在成本上方) / partial / loss / no_pressure """
    if not rows or len(rows) < HISTORY_MIN_BARS:
        return {"first": None, "second": None, "mode": "nodata",
                "note": "历史日线不足，无法识别技术压力位。", "levels": []}

    levels = build_pressure_levels(rows, cur)
    above = [l for l in levels
             if l["price"] > cur * (1 + EXIT_MIN_GAP) and l["score"] >= MIN_SCORE]
    above.sort(key=lambda x: x["price"])

    def wrap(lv, tag):
        return {
            "price": lv["price"],
            "labels": lv["labels"],
            "score": lv["score"],
            "touch": lv["touch"],
            "gap_from_cur": lv["price"] / cur - 1.0,
            "ret_from_cost": lv["price"] / cost - 1.0,
            "tag": tag,
        }

    plan = {"first": None, "second": None, "mode": "", "note": "", "levels": levels}

    profit = [l for l in above if l["price"] >= cost]

    if len(profit) >= 2:
        plan["first"] = wrap(profit[0], "")
        plan["second"] = wrap(profit[1], "")
        plan["mode"] = "profit"
    elif len(profit) == 1:
        plan["first"] = wrap(profit[0], "")
        rest = [l for l in above if l["price"] > profit[0]["price"]]
        if rest:
            plan["second"] = wrap(rest[0], "")
        else:
            fake = {"price": profit[0]["price"] * (1 + 0.05),
                    "labels": ["成本上方无更高技术位"], "score": 0.0, "touch": 0}
            plan["second"] = wrap(fake, "按 +5% 递推")
        plan["mode"] = "partial"
    else:
        if len(above) >= 1:
            plan["first"] = wrap(above[0], "减亏参考位（在成本下方）")
            rest = [l for l in above if l["price"] > plan["first"]["price"]]
            if rest:
                plan["second"] = wrap(rest[0], "减亏参考位（在成本下方）")
            plan["mode"] = "loss"
            plan["note"] = "成本高于全部技术压力位，暂无可盈利止盈位，仅给减亏参考。"
        else:
            fake1 = {"price": cur * (1 + 0.05), "labels": ["现价上方无技术压力"],
                     "score": 0.0, "touch": 0}
            fake2 = {"price": cur * (1 + 0.10), "labels": ["现价上方无技术压力"],
                     "score": 0.0, "touch": 0}
            plan["first"] = wrap(fake1, "按 +5% 递推")
            plan["second"] = wrap(fake2, "按 +10% 递推")
            plan["mode"] = "no_pressure"
            plan["note"] = "当前价已处历史高位、上方无技术压力，止盈位改为幅度递推。"

    # 若已执行摊薄，补充摊薄口径收益率
    if dil_cost and dil_cost > 0 and plan["first"]:
        plan["first"]["ret_from_dil"] = plan["first"]["price"] / dil_cost - 1.0
        if plan["second"]:
            plan["second"]["ret_from_dil"] = plan["second"]["price"] / dil_cost - 1.0
    plan["sug_out_1"] = OUT_1_RATIO
    plan["sug_out_2"] = OUT_2_RATIO
    return plan


# ============================================================
# 模块 4：资金分配 + 加仓测算（沿用 V1.1）
# ============================================================
def classify_loss(loss_ratio):
    """按浮亏比例返回（分类标签, 基础权重）。"""
    if loss_ratio < LOSS_1:
        return "轻仓补", 1.0
    if loss_ratio < LOSS_2:
        return "中等补仓", 2.0
    if loss_ratio <= LOSS_3:
        return "极谨慎补仓", 0.5
    return "浮亏过高，禁止加仓", 0.0


def calc_batches(budget, cur_price):
    """按预算与当前价计算三档加仓计划。"""
    plans = []
    for idx in range(BATCH_LEVEL):
        level = idx + 1
        trigger_price = cur_price * (1 - PRICE_DROP_STEP * level)
        amount = budget * BATCH_WEIGHT[idx]

        if trigger_price <= 0:
            plans.append({"level": level, "trigger_price": trigger_price,
                          "amount": amount, "shares": 0, "note": "触发价异常，跳过"})
            continue

        shares = int((amount / trigger_price) // 100) * 100
        if shares < 100:
            plans.append({"level": level, "trigger_price": trigger_price,
                          "amount": amount, "shares": 0, "note": "资金不足，无法加仓"})
        else:
            plans.append({"level": level, "trigger_price": trigger_price,
                          "amount": amount, "shares": shares, "note": ""})
    return plans


def calc_new_cost(old_shares, old_cost, add_shares, add_price):
    """计算加仓后的摊薄成本（即回本价）。"""
    total_shares = old_shares + add_shares
    if total_shares <= 0:
        return None
    return (old_shares * old_cost + add_shares * add_price) / total_shares


def build_analysis(holdings, market, total_fund):
    """ 核心测算：分类 -> 权重分配 -> 单只封顶 -> 总额归一 -> 三档计划 -> 止盈。 返回 (results, summary) """
    results = []

    # 第一步：逐只计算现价、浮亏与分类
    for h in holdings:
        code = h["code"]
        cost = h["cost"]
        shares = h["shares"]
        m = market.get(code) or {}
        rows = m.get("rows")
        cur_price = rows[-1]["close"] if rows else None

        item = {
            "code": code, "cost": cost, "shares": shares,
            "cur_price": cur_price, "rows": rows, "source": m.get("source", "none"),
            "loss_ratio": None, "status": "", "weight": 0.0, "budget": 0.0,
            "plans": [], "exit": None, "stop": None, "error": "", "warn": "",
        }

        if cur_price is None:
            item["status"] = "行情获取失败，跳过测算"
            item["error"] = "无有效收盘价"
            results.append(item)
            continue

        loss_ratio = (cost - cur_price) / cost
        item["loss_ratio"] = loss_ratio

        # 现价与成本量级异常（常见于误填指数代码），给出提示
        if cur_price >= cost * 5 or cur_price <= cost * 0.2:
            item["warn"] = ("现价 %.3f 与成本 %.3f 量级差异过大，"
                            "请确认代码 %s 是该个股，而非指数或同类代码。"
                            % (cur_price, cost, code))

        if cur_price >= cost:
            item["status"] = "已回本，不再分配加仓预算"
            item["weight"] = 0.0
        elif loss_ratio > LOSS_FORBID:
            item["status"] = "浮亏过高，禁止加仓，仅跟踪"
            item["weight"] = 0.0
        else:
            label, weight = classify_loss(loss_ratio)
            item["status"] = label
            item["weight"] = weight

        results.append(item)

    # 第二步：按权重分配初始预算，并做单只封顶
    effective = [r for r in results if r["weight"] > 0]
    cap_per_stock = total_fund * SINGLE_MAX_RATIO

    if effective:
        total_weight = sum(r["weight"] for r in effective)
        for r in effective:
            raw_budget = total_fund * (r["weight"] / total_weight)
            r["budget"] = min(raw_budget, cap_per_stock)

        total_budget = sum(r["budget"] for r in effective)
        if total_budget > total_fund and total_budget > 0:
            scale = total_fund / total_budget
            for r in effective:
                r["budget"] = r["budget"] * scale

    # 第三步：逐只生成三档加仓计划 + 摊薄成本 + 止盈计划
    for r in results:
        if r["cur_price"] is None or r["rows"] is None:
            continue

        dil_cost = None
        if r["budget"] > 0:
            plans = calc_batches(r["budget"], r["cur_price"])
            for p in plans:
                if p["shares"] >= 100:
                    p["new_cost"] = calc_new_cost(
                        r["shares"], r["cost"], p["shares"], p["trigger_price"])
                    dil_cost = p["new_cost"]   # 以最深一档摊薄成本为口径
            r["plans"] = plans

        r["exit"] = calc_exit_plan(
            r["rows"], r["cur_price"], r["cost"], dil_cost=dil_cost)
        r["stop"] = calc_stop_plan(
            r["rows"], r["cur_price"], r["cost"], dil_cost=dil_cost)

    summary = {
        "total_fund": total_fund,
        "total_stocks": len(results),
        "effective_count": len(effective),
        "allocated_budget": sum(r["budget"] for r in effective),
        "cap_per_stock": cap_per_stock,
    }
    return results, summary


# ============================================================
# 模块 5：报告输出
# ============================================================
def format_loss(v):
    """盈亏比例展示：正数为浮亏，负数为浮盈，0 为持平。"""
    if v is None:
        return "—"
    if v > 0:
        return "浮亏 %.2f%%" % (v * 100)
    if v < 0:
        return "浮盈 %.2f%%" % (-v * 100)
    return "持平（0.00%）"


def _sell_lots(shares, ratio):
    """ 按减仓比例换算建议卖出股数。 A 股卖出不要求整手（允许卖零股），因此不做整手向下取整——否则会出现 「持仓 300 股、减仓 30% 却建议卖 0 股」的少卖问题。 返回 int 股数，取值区间 0 ~ 持仓股数。 """
    try:
        n = int(shares * ratio)
    except (TypeError, ValueError):
        return 0
    return max(0, min(int(shares), n))


def print_console(results, summary):
    """控制台输出（解套 + 止盈）。"""
    print("")
    print("=" * 70)
    print(" A 股分批解套 + 技术位止盈出局 + 技术位止损工具 V1.5 —— 测算结果")
    print(" （止盈价与止损价均为【每股卖出价】元/股，可直接挂单）")
    print("=" * 70)
    print(" 解套总资金：%.2f 元" % summary["total_fund"])
    print(" 标的数量：%d 只，其中可分配资金：%d 只"
          % (summary["total_stocks"], summary["effective_count"]))
    print(" 已分配预算：%.2f 元（单只上限 %.2f 元）"
          % (summary["allocated_budget"], summary["cap_per_stock"]))
    print("-" * 70)

    for r in results:
        print("【%s】成本 %.3f / 持仓 %d 股" % (r["code"], r["cost"], r["shares"]))
        if r["cur_price"] is None:
            print(" 状态：%s" % r["status"])
            print("")
            continue
        print(" 现价 %.3f | %s | 状态：%s"
              % (r["cur_price"], format_loss(r["loss_ratio"]), r["status"]))
        if r.get("warn"):
            print(" [提示] %s" % r["warn"])

        if r["budget"] > 0:
            print(" 分配预算：%.2f 元" % r["budget"])
            for p in r["plans"]:
                if p["shares"] >= 100:
                    print(" 第%d档 触发价 %.3f | 买入 %d 股 | 花费约 %.2f 元 | 摊薄成本 %.3f"
                          % (p["level"], p["trigger_price"], p["shares"],
                             p["shares"] * p["trigger_price"], p["new_cost"]))
                else:
                    print(" 第%d档 触发价 %.3f | %s"
                          % (p["level"], p["trigger_price"], p["note"]))

        ex = r["exit"]
        if ex and ex["first"]:
            print(" --- 止盈出局：以下为【每股卖出价】，可直接挂单 ---")
            for key, name, ratio in (("first", "第一止盈", OUT_1_RATIO),
                                     ("second", "第二止盈", OUT_2_RATIO)):
                lv = ex.get(key)
                if not lv:
                    continue
                tip = " / ".join(lv["labels"])
                px = lv["price"]
                lots = _sell_lots(r["shares"], ratio)
                if lots > 0:
                    print(" %s：每股卖出价 %.3f 元/股"
                          "（减仓 %.0f%% ≈ %d 股，预计回款约 %.2f 元）"
                          % (name, px, ratio * 100, lots, px * lots))
                else:
                    print(" %s：每股卖出价 %.3f 元/股"
                          "（减仓 %.0f%%，不足 1 股，忽略）"
                          % (name, px, ratio * 100))
                line = (" 距现价 +%.2f%% | 对成本 %+.2f%% | 依据：%s"
                        % (lv["gap_from_cur"] * 100, lv["ret_from_cost"] * 100, tip))
                if lv.get("tag"):
                    line += " | 说明：%s" % lv["tag"]
                print(line)
                if "ret_from_dil" in lv:
                    print(" 对摊薄成本 %+.2f%%" % (lv["ret_from_dil"] * 100))
            if ex.get("second"):
                print(" 建议：第一止盈减仓 %.0f%%，第二止盈再减 %.0f%%，剩余择机处理。"
                      % (OUT_1_RATIO * 100, OUT_2_RATIO * 100))
            else:
                print(" 建议：第一止盈减仓 %.0f%%，其余仓位视后续技术位再定。"
                      % (OUT_1_RATIO * 100))
            if ex.get("note"):
                print(" 备注：%s" % ex["note"])
        elif r["cur_price"] is not None and ex and ex.get("mode") == "nodata":
            print(" 止盈：%s" % ex["note"])

        st = r["stop"]
        if st and st["first"]:
            print(" --- 止损出局：跌破以下【每股卖出价】即挂单离场 ---")
            for key, name, ratio in (("first", "第一止损", STOP_OUT_1_RATIO),
                                     ("second", "第二止损", STOP_OUT_2_RATIO)):
                lv = st.get(key)
                if not lv:
                    continue
                tip = " / ".join(lv["labels"])
                px = lv["price"]
                lots = _sell_lots(r["shares"], ratio)
                act = "清仓" if ratio >= 1.0 else "减仓 %.0f%%" % (ratio * 100)
                if lots > 0:
                    diff = (r["cost"] - px) * lots
                    if diff >= 0:
                        diff_txt = "相对成本预计亏损约 %.2f 元" % diff
                    else:
                        diff_txt = "相对成本预计盈利约 %.2f 元" % (-diff)
                    print(" %s：每股卖出价 %.3f 元/股（%s ≈ %d 股，"
                          "预计回款约 %.2f 元，%s）"
                          % (name, px, act, lots, px * lots, diff_txt))
                else:
                    print(" %s：每股卖出价 %.3f 元/股（%s，不足 1 股，忽略）"
                          % (name, px, act))
                line = (" 距现价 %.2f%% | 对成本 %+.2f%% | 依据：%s"
                        % (lv["gap_from_cur"] * 100, lv["ret_from_cost"] * 100, tip))
                if lv.get("tag"):
                    line += " | 说明：%s" % lv["tag"]
                print(line)
                if "ret_from_dil" in lv:
                    print(" 对摊薄成本 %+.2f%%" % (lv["ret_from_dil"] * 100))
            if st.get("hard"):
                h = st["hard"]
                print(" 硬止损位：每股卖出价 %.3f 元/股（对成本 %.2f%%，跌破无条件离场）"
                      % (h["price"], h["gap_from_cost"] * 100))
                if h.get("note"):
                    print(" %s" % h["note"])
            if st.get("note"):
                print(" 备注：%s" % st["note"])
        elif r["cur_price"] is not None and st and st.get("mode") == "nodata":
            print(" 止损：%s" % st["note"])
        print("")

    print("=" * 70)
    print(" 风险提示：本结果仅为数学测算，不含佣金 / 印花税 / 过户费，不构成投资建议。")
    print("=" * 70)


def write_report(results, summary, outdir="."):
    """写出 UTF-8 文本报告，返回文件路径。"""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = "stock_recover_exit_report_%s" % ts
    filename = os.path.join(outdir, base + ".txt")
    idx = 1
    while os.path.exists(filename):
        filename = os.path.join(outdir, "%s_%d.txt" % (base, idx))
        idx += 1

    lines = []
    lines.append("A 股分批解套 + 技术位止盈出局 + 技术位止损辅助工具 V1.5 —— 测算报告")
    lines.append("（止盈价与止损价均为【每股卖出价】元/股，可直接作为挂单价格）")
    lines.append("生成时间：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    lines.append("免责声明：本工具仅为资金与价位测算工具，不构成任何投资建议，"
                 "股市有风险，盈亏自负。")
    lines.append("=" * 74)
    lines.append("")
    lines.append("【汇总信息】")
    lines.append("解套总资金：%.2f 元" % summary["total_fund"])
    lines.append("标的数量：%d 只" % summary["total_stocks"])
    lines.append("可分配资金标的：%d 只" % summary["effective_count"])
    lines.append("已分配预算合计：%.2f 元" % summary["allocated_budget"])
    lines.append("单只标的预算上限：%.2f 元（总资金 × %.0f%%）"
                 % (summary["cap_per_stock"], SINGLE_MAX_RATIO * 100))
    lines.append("")
    lines.append("【止盈位判定口径】")
    lines.append("技术压力位来源：区间高点(近20/60/120/250日) + 均线(MA20/60/120)")
    lines.append(" + 摆动高点 + 筹码密集峰；邻近合并后按强度排序。")
    lines.append("止盈档位：第一止盈、第二止盈；建议减仓 %.0f%% / %.0f%%。"
                 % (OUT_1_RATIO * 100, OUT_2_RATIO * 100))
    lines.append("说明：止盈价均为【每股卖出价】（元/股），可直接作为挂单价格，"
                 "无需再按股数换算。")
    lines.append("")
    lines.append("【止损位判定口径】")
    lines.append("技术支撑位来源：区间低点(近20/60/120/250日) + 均线(MA20/60/120)")
    lines.append(" + 摆动低点 + 筹码密集峰；邻近合并后按强度排序。")
    lines.append("止损档位：第一止损、第二止损；建议动作为 %.0f%% 减仓 / 清仓，"
                 "跌破即挂单离场。" % (STOP_OUT_1_RATIO * 100))
    lines.append("硬止损位：成本下方 %.0f%%，跌破无条件离场（与两档技术止损并用）。"
                 % (HARD_STOP_RATIO * 100))
    lines.append("说明：止损价同样为【每股卖出价】（元/股）；现价下方无有效技术支撑时"
                 "按现价 -%.0f%% / -%.0f%% 递推。"
                 % (STOP_FALLBACK_1 * 100, STOP_FALLBACK_2 * 100))
    lines.append("")
    lines.append("=" * 74)
    lines.append("")

    for r in results:
        lines.append("【%s】" % r["code"])
        lines.append(" 行情源：%s" % r["source"])
        lines.append(" 原始成本价：%.3f 元" % r["cost"])
        lines.append(" 持仓股数：%d 股" % r["shares"])
        lines.append(" 原始持仓成本金额：%.2f 元" % (r["cost"] * r["shares"]))

        if r["cur_price"] is None:
            lines.append(" 当前收盘价：—")
            lines.append(" 状态：%s" % r["status"])
            lines.append("")
            continue

        lines.append(" 当前收盘价：%.3f 元" % r["cur_price"])
        pl_amount = (r["cost"] - r["cur_price"]) * r["shares"]
        lines.append(" 盈亏比例：%s" % format_loss(r["loss_ratio"]))
        if pl_amount >= 0:
            lines.append(" 当前持仓浮亏金额：%.2f 元" % pl_amount)
        else:
            lines.append(" 当前持仓浮盈金额：%.2f 元" % (-pl_amount))
        lines.append(" 状态：%s" % r["status"])
        if r.get("warn"):
            lines.append(" 提示：%s" % r["warn"])
        lines.append(" 分配加仓预算：%.2f 元" % r["budget"])

        if r["budget"] > 0:
            lines.append(" --- 三档加仓计划 ---")
            for p in r["plans"]:
                lines.append(" 第%d档：" % p["level"])
                lines.append(" 触发价：%.3f 元" % p["trigger_price"])
                lines.append(" 计划投入：%.2f 元" % p["amount"])
                if p["shares"] >= 100:
                    lines.append(" 可买股数：%d 股（100 股整数倍对齐）" % p["shares"])
                    lines.append(" 实际花费：%.2f 元" % (p["shares"] * p["trigger_price"]))
                    lines.append(" 加仓后总股数：%d 股" % (r["shares"] + p["shares"]))
                    lines.append(" 摊薄成本 / 回本价：%.3f 元" % p["new_cost"])
                else:
                    lines.append(" 可买股数：不足 100 股，%s" % p["note"])

        ex = r["exit"]
        if ex and ex["first"]:
            lines.append(" --- 止盈出局计划：以下均直接给出【每股卖出价】，无需再换算 ---")
            for key, name, ratio in (("first", "第一止盈", OUT_1_RATIO),
                                     ("second", "第二止盈", OUT_2_RATIO)):
                lv = ex.get(key)
                if not lv:
                    continue
                px = lv["price"]
                lots = _sell_lots(r["shares"], ratio)
                lines.append(" %s：每股卖出价 %.3f 元/股" % (name, px))
                lines.append(" 建议减仓比例：%.0f%%" % (ratio * 100))
                if lots > 0:
                    lines.append(" 对应卖出股数：约 %d 股" % lots)
                    lines.append(" 预计卖出金额：约 %.2f 元（%.3f 元/股 × %d 股）"
                                 % (px * lots, px, lots))
                else:
                    lines.append(" 对应卖出股数：不足 1 股，忽略")
                lines.append(" 技术依据：%s" % " / ".join(lv["labels"]))
                lines.append(" 距当前价：+%.2f%%" % (lv["gap_from_cur"] * 100))
                lines.append(" 对原成本收益率：%+.2f%%" % (lv["ret_from_cost"] * 100))
                if "ret_from_dil" in lv:
                    lines.append(" 对摊薄成本收益率：%+.2f%%" % (lv["ret_from_dil"] * 100))
                if lv.get("tag"):
                    lines.append(" 说明：%s" % lv["tag"])
                lines.append(" 强度分：%.2f（历史测试 %d 次）" % (lv["score"], lv.get("touch", 0)))
            if ex.get("second"):
                lines.append(" 减仓建议：第一止盈减仓 %.0f%%，第二止盈再减 %.0f%%。"
                             % (OUT_1_RATIO * 100, OUT_2_RATIO * 100))
            else:
                lines.append(" 减仓建议：第一止盈减仓 %.0f%%，其余仓位视后续技术位再定。"
                             % (OUT_1_RATIO * 100))
            if ex.get("note"):
                lines.append(" 备注：%s" % ex["note"])
        elif r["cur_price"] is not None and ex and ex.get("mode") == "nodata":
            lines.append(" 止盈：%s" % ex["note"])

        st = r["stop"]
        if st and st["first"]:
            lines.append(" --- 止损出局计划：跌破以下【每股卖出价】即离场，无需再换算 ---")
            for key, name, ratio in (("first", "第一止损", STOP_OUT_1_RATIO),
                                     ("second", "第二止损", STOP_OUT_2_RATIO)):
                lv = st.get(key)
                if not lv:
                    continue
                px = lv["price"]
                lots = _sell_lots(r["shares"], ratio)
                lines.append(" %s：每股卖出价 %.3f 元/股" % (name, px))
                if ratio >= 1.0:
                    lines.append(" 建议动作：跌破即清仓")
                else:
                    lines.append(" 建议动作：跌破即减仓 %.0f%%" % (ratio * 100))
                if lots > 0:
                    lines.append(" 对应卖出股数：约 %d 股" % lots)
                    lines.append(" 预计回款金额：约 %.2f 元（%.3f 元/股 × %d 股）"
                                 % (px * lots, px, lots))
                    d = (r["cost"] - px) * lots
                    if d >= 0:
                        lines.append(" 相对成本预计亏损：约 %.2f 元" % d)
                    else:
                        lines.append(" 相对成本预计盈利：约 %.2f 元" % (-d))
                else:
                    lines.append(" 对应卖出股数：不足 1 股，忽略")
                lines.append(" 技术依据：%s" % " / ".join(lv["labels"]))
                lines.append(" 距当前价：%.2f%%" % (lv["gap_from_cur"] * 100))
                lines.append(" 对原成本收益率：%+.2f%%" % (lv["ret_from_cost"] * 100))
                if "ret_from_dil" in lv:
                    lines.append(" 对摊薄成本收益率：%+.2f%%" % (lv["ret_from_dil"] * 100))
                if lv.get("tag"):
                    lines.append(" 说明：%s" % lv["tag"])
                lines.append(" 强度分：%.2f（历史测试 %d 次）"
                             % (lv["score"], lv.get("touch", 0)))
            if st.get("hard"):
                h = st["hard"]
                lines.append(" 硬止损位：每股卖出价 %.3f 元/股（对成本 %.2f%%，跌破无条件离场）"
                             % (h["price"], h["gap_from_cost"] * 100))
                if h.get("note"):
                    lines.append(" 说明：%s" % h["note"])
            if st.get("note"):
                lines.append(" 止损备注：%s" % st["note"])
        elif r["cur_price"] is not None and st and st.get("mode") == "nodata":
            lines.append(" 止损：%s" % st["note"])
        lines.append("")

    lines.append("=" * 74)
    lines.append("【风险提示汇总】")
    lines.append("1. 行情源（baostock / 新浪）存在延迟、停牌缺失、接口维护不可用风险。")
    lines.append("2. 本测算不含佣金、印花税、过户费，实际收益率略低于理论值。")
    lines.append("3. 压力位是历史统计结果，未来可能被突破，止盈后价格可能继续上涨。")
    lines.append("4. 加仓档位需价格跌到目标位置才可能成交，反弹则计划不成交。")
    lines.append("5. 浮亏超阈值禁止加仓是风控策略，不代表标的后续不会反弹。")
    lines.append("6. 止损位为历史支撑统计结果，可能被向下突破或假突破，"
                 "止损离场后价格也可能反弹。")
    lines.append("7. 本方案为经典分批摊薄 + 技术位止盈 / 止损思路，不保证解套或盈利。")
    lines.append("")
    lines.append("免责声明：本工具仅为资金与价位测算工具，不构成任何投资建议，"
                 "股市有风险，盈亏自负。")

    content = "\n".join(lines)
    with open(filename, "w", encoding="utf-8") as f:
        f.write(content)
    return filename


# ============================================================
# 主流程
# ============================================================
def main():
    args = parse_cmd_args(sys.argv[1:])

    print("=" * 70)
    print(" A 股分批解套 + 技术位止盈出局 + 技术位止损工具 V1.5")
    print(" 免责声明：仅为数学测算工具，不构成投资建议，盈亏自负。")
    print("=" * 70)

    # 演示模式下未给参数时，用内置示例直接跑通，方便只看输出格式
    if args["demo"]:
        if args["fund"] is None:
            args["fund"] = DEMO_FUND
        if not args["holdings"]:
            args["holdings"] = DEMO_HOLDINGS
        print("[信息] 演示模式：使用内置示例参数（总资金 %.2f 元，持仓 %s）。"
              % (DEMO_FUND, DEMO_HOLDINGS))

    try:
        if args["fund"] is not None:
            try:
                total_fund = float(args["fund"])
            except (TypeError, ValueError):
                raise ValueError("--fund 参数 [%s] 不是合法数字。" % args["fund"])
        else:
            total_fund = read_total_fund()

        if args["holdings"]:
            holdings = parse_stock_input(args["holdings"])
        else:
            stock_input_str = input(
                "请输入持仓（格式：代码,成本价,股数，多条用逗号隔开）：\n"
                " 示例：sh.600000,8.5,2000,sz.000001,10.2,1000\n> ").strip()
            holdings = parse_stock_input(stock_input_str)
    except ValueError as e:
        print("[输入错误] %s" % e)
        print("程序已安全退出。")
        return
    except (KeyboardInterrupt, EOFError):
        print("\n[提示] 输入被中断，程序退出。")
        return

    if total_fund <= 0:
        print("[输入错误] 总资金必须大于 0。程序已安全退出。")
        return

    print("[信息] 解析成功，共 %d 只标的。" % len(holdings))

    market = fetch_market(holdings, demo=args["demo"])
    results, summary = build_analysis(holdings, market, total_fund)

    print_console(results, summary)

    try:
        report_path = write_report(results, summary, outdir=os.path.dirname(os.path.abspath(__file__)))
        print("[信息] 报告已生成：%s" % report_path)
    except Exception as e:
        print("[警告] 报告写出失败：%s" % e)

    print("[信息] 测算完成。")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[提示] 用户中断，程序退出。")
    except Exception as e:
        print("[异常] 程序运行出现未捕获异常：%s" % e)
        print("请检查输入格式与 baostock 安装情况。")
