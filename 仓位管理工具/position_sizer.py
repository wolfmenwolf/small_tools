
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 注册链接:
#   https://www.mitkzrhvxpw.net/join/XS5YSQKP
#   https://partner.bitget.store/bg/VZWAS7
"""
仓位计算器 position_sizer.py  v1.2

目标: 在一半资金上限内, 用「固定分数 + 凯利封顶」算出单只股票该挂多少手。

四道上限取最小:
    1. 资金上限 : 单笔预算 = 总资金 x budget_pct%
    2. 风险上限 : 单笔最大亏损 = 总资金 x risk_pct%
    3. 半仓约束 : 总持仓市值 <= 总资金 x cash_ratio%
    4. 凯利上限 : 半凯利 (f*/2), 由胜率与赔率决定

数学依据:
    凯利公式   f* = p - (1-p)/b
    盈亏平衡胜率 p_be = 1/(1+b)
    其中 b = (止盈价-买入价)/(买入价-止损价)

用法:
    python position_sizer.py -c 201002.17 -b 11.95
    python position_sizer.py -c 201002.17 -b 11.95,12.30,10.50   # 一组买入价
    python position_sizer.py -c 201002.17 -b 11.95 -m 4848 --code 000001 --stop 11.35
    python position_sizer.py            # 不带参数 -> 交互式问答

v1.2 变更:
    - 买入价改为「一组以逗号间隔的字符串」, 可一次测算多个价位
    - 每个价位各出一份报告, 多价位时末尾附汇总表
    - 交互式买入价默认 10.0, 也可输入 11.95,12.30 这样的多值
    - 兼容中文逗号「，」, 自动忽略空片段与首尾空格
    - 数值稳健性: 拒绝 nan/inf 等非有限值, 避免内部整数转换报错
    - 止损/止盈价保留完整精度, 修复低价股因 3 位截断导致的赔率失真

作者备注: 默认值都调好了, 懒人只传 -c 和 -b 即可。
"""

import argparse
import math
import sys

# ---------------------------------------------------------------- 工具函数


def money(x):
    return f"{x:,.2f}"


def parse_prices(text):
    """把一组以逗号间隔的字符串解析成价格列表。

    例: "11.95,12.30,10.50" -> [11.95, 12.30, 10.50]
    兼容单个数值与中文逗号「，」, 自动忽略空片段和首尾空格。
    """
    raw = str(text).replace("，", ",")
    prices = []
    for piece in raw.split(","):
        piece = piece.strip()
        if piece == "":
            continue
        try:
            value = float(piece)
        except ValueError:
            raise ValueError(f"买入价 {piece!r} 不是有效数字")
        if not math.isfinite(value):          # 拒绝 nan / inf
            raise ValueError(f"买入价 {piece!r} 不是有效数字")
        prices.append(value)
    if not prices:
        raise ValueError(f"买入价不能为空: {text!r}")
    for p in prices:
        if p <= 0:
            raise ValueError(f"买入价必须大于 0 (当前 {p})")
    return prices


def ask(prompt, default=None):
    """交互式提问; 直接回车走默认值; 遇 EOF(Ctrl-D) 也回默认值。"""
    tip = f"（默认 {default}）" if default is not None else ""
    try:
        raw = input(f"{prompt}{tip}: ").strip()
    except EOFError:
        print()
        return default
    if raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        print(f"  输入无效, 用默认值 {default}")
        return default


def ask_prices(prompt="买入价", default="10.0"):
    """交互式读取一组买入价 (以逗号间隔); 直接回车或 EOF 走默认值。"""
    try:
        raw = input(f"{prompt}（默认 {default}）: ").strip()
    except EOFError:
        print()
        return parse_prices(default)
    if raw == "":
        return parse_prices(default)
    try:
        return parse_prices(raw)
    except ValueError as e:
        print(f"  输入无效 ({e}), 用默认值 {default}")
        return parse_prices(default)


def kelly(p, b):
    """凯利最优下注比例, 无优势时返回 0。"""
    if b <= 0:
        return 0.0
    return max(p - (1.0 - p) / b, 0.0)


# ---------------------------------------------------------------- 核心计算


def compute(cash, buy, market_value=0.0, stop=None, stop_pct=5.0,
            tp_pct=8.0, budget_pct=4.0, risk_pct=1.0, cash_ratio=50.0,
            win=0.5, lot=100):
    """返回一次建仓的全部计算结果。"""
    # --- 有限性校验: 拦截 inf / nan, 避免后续整数转换抛内部错误 ---
    for _name, _val in (("总资金", cash), ("买入价", buy),
                        ("已占用市值", market_value), ("止损百分比", stop_pct),
                        ("止盈百分比", tp_pct), ("单笔预算占比", budget_pct),
                        ("单笔风险占比", risk_pct), ("最大持仓占比", cash_ratio),
                        ("胜率", win)):
        if _val is not None and not math.isfinite(_val):
            raise ValueError(f"{_name}必须是有限数值 (当前 {_val})")
    # --- 参数校验: 防止除零或输出无意义的结果 ---
    if cash is None or cash <= 0:
        raise ValueError(f"总资金必须大于 0 (当前 {cash})")
    if buy is None or buy <= 0:
        raise ValueError(f"买入价必须大于 0 (当前 {buy})")
    if lot is None or lot <= 0:
        raise ValueError(f"每手股数必须大于 0 (当前 {lot})")
    if market_value is None or market_value < 0:
        raise ValueError(f"已占用市值不能为负 (当前 {market_value})")
    if not (0.0 <= win <= 1.0):
        raise ValueError(f"胜率必须在 0~1 之间 (当前 {win})")
    if not (0.0 < stop_pct < 100.0):
        raise ValueError(f"止损百分比必须在 0~100 之间 (当前 {stop_pct})")
    if tp_pct <= 0:
        raise ValueError(f"止盈百分比必须大于 0 (当前 {tp_pct})")
    if budget_pct <= 0 or risk_pct <= 0 or cash_ratio <= 0:
        raise ValueError("单笔预算 / 单笔风险 / 最大持仓占比都必须大于 0")

    if stop is None:
        # 保留完整精度, 避免低价股因 3 位截断导致止损距离/赔率失真
        stop = buy * (1.0 - stop_pct / 100.0)
    if not math.isfinite(stop):
        raise ValueError(f"止损价必须是有限数值 (当前 {stop})")
    if stop <= 0:
        raise ValueError(f"止损价必须大于 0 (当前 {stop})")
    if stop >= buy:
        raise ValueError(f"止损价 {stop} 必须低于买入价 {buy}")

    stop_dist = buy - stop                       # 每股止损距离
    take_profit = buy * (1.0 + tp_pct / 100.0)

    budget = cash * budget_pct / 100.0           # 单笔预算
    risk_quota = cash * risk_pct / 100.0         # 单笔最大亏损
    hold_cap = cash * cash_ratio / 100.0         # 总持仓上限
    avail = hold_cap - market_value              # 半仓约束下还能用多少

    lots_budget = int(budget // (buy * lot))
    lots_risk = int(risk_quota // (stop_dist * lot))
    lots_cash = int(max(avail, 0.0) // (buy * lot))

    # 凯利: 半凯利仓位 -> 手数
    b = (take_profit - buy) / stop_dist
    f_star = kelly(win, b)
    lots_kelly = int((cash * f_star / 2.0) // (buy * lot))

    limits = {
        "资金上限": lots_budget,
        "风险上限": lots_risk,
        "半仓约束": lots_cash,
        "凯利上限": lots_kelly,
    }
    lots = min(limits.values())
    cost = lots * lot * buy

    return {
        "cash": cash,
        "buy": buy,
        "stop": stop,
        "tp": take_profit,
        "stop_dist": stop_dist,
        "b": b,
        "breakeven": (1.0 / (1.0 + b)) if b > 0 else 1.0,
        "f_star": f_star,
        "limits": limits,
        "lots": lots,
        "shares": lots * lot,
        "cost": cost,
        "risk_amt": lots * lot * stop_dist,
        "post_value": market_value + cost,
        "market_value": market_value,
        "hold_cap": hold_cap,
        "avail": avail,
    }


# ---------------------------------------------------------------- 输出


def report(r, code="", budget_pct=4.0, risk_pct=1.0, cash_ratio=50.0,
           win=0.5, lot=100):
    line = "=" * 52
    print(line)
    print("            仓位计算器 position_sizer v1.2")
    print(line)
    if code:
        print(f"  股票代码     : {code}")
    print(f"  总资金       : {money(r['cash'])}")
    print(f"  已占用市值   : {money(r['market_value'])}")
    print(f"  买入价       : {r['buy']:.3f}")
    print(f"  止损价       : {r['stop']:.3f}  "
          f"(距离 {r['stop_dist']:.3f} / 股)")
    print(f"  止盈价       : {r['tp']:.3f}")
    print(f"  每手股数     : {lot}")
    print("-" * 52)
    print(f"  赔率 b       : {r['b']:.3f}")
    print(f"  盈亏平衡胜率 : {r['breakeven']:.1%}   "
          f"(胜率低于此值, 数学上不该出手)")
    print(f"  凯利 f*      : {r['f_star']:.2%}   "
          f"(半凯利仓位 {r['f_star']/2:.2%})")
    print("-" * 52)
    print("  四道上限 (手):")
    for name, n in r["limits"].items():
        print(f"    {name:<8}: {n:>4}")
    print("-" * 52)
    print(f"  建议挂单     : {r['lots']} 手 "
          f"({r['shares']} 股)")
    print(f"  占用资金     : {money(r['cost'])}  "
          f"({r['cost']/r['cash']:.2%} 总资金)")
    print(f"  止损触发亏损 : {money(r['risk_amt'])}  "
          f"({r['risk_amt']/r['cash']:.2%} 总资金)")
    print("-" * 52)
    print(f"  挂单后总持仓 : {money(r['post_value'])}  "
          f"({r['post_value']/r['cash']:.2%})")
    print(f"  半仓线       : {money(r['hold_cap'])}  "
          f"({cash_ratio:.0f}% 上限)")
    if r["avail"] >= 0:
        print(f"  半仓剩余空间 : {money(r['avail'])}  -> 未触及半仓线 ✓")
    else:
        print("  已超半仓! 请先减仓")
    print(line)
    if r["lots"] == 0:
        print("  [!] 结果为 0 手: 资金已近半仓, 或止损距离过大, 本次不建仓")
    else:
        print(f"  [>] 执行: 买入价 {r['buy']:.3f} 挂 {r['lots']} 手, "
              f"同时挂止损 {r['stop']:.3f}")
        if r["lots"] >= 2:
            a = r["lots"] // 2
            print(f"      分两笔可拆为 {a} + {r['lots'] - a} 手")
    print(line)


def print_summary(results):
    """多价位时的汇总: 每个买入价单独测算的结果一览。"""
    line = "=" * 52
    print(line)
    print("  多价位汇总 (每档买入价单独测算)")
    print("-" * 52)
    for i, r in enumerate(results, 1):
        print(f"  [{i}] 买入 {r['buy']:.3f}  止损 {r['stop']:.3f}  "
              f"建议 {r['lots']} 手")
        print(f"      占用 {money(r['cost'])}  "
              f"止损亏 {money(r['risk_amt'])}  "
              f"({r['risk_amt']/r['cash']:.2%} 总资金)")
    print(line)


# ---------------------------------------------------------------- 主流程


def build_parser():
    p = argparse.ArgumentParser(
        description="仓位计算器: 固定分数 + 凯利封顶 + 半仓约束")
    p.add_argument("-c", "--cash", type=float, help="总资金")
    p.add_argument("-b", "--buy",
                   help="股票买入价, 一组以逗号间隔的字符串, 如 11.95,12.30,10.50")
    p.add_argument("-m", "--market-value", type=float, default=0.0,
                   help="已占用市值 (默认 0)")
    p.add_argument("--code", default="", help="股票代码 (仅用于显示)")
    p.add_argument("--stop", type=float, default=None,
                   help="止损价 (不给则按止损百分比自动算)")
    p.add_argument("--stop-pct", type=float, default=5.0,
                   help="止损百分比 (默认 5.0)")
    p.add_argument("--tp-pct", type=float, default=8.0,
                   help="止盈百分比 (默认 8.0)")
    p.add_argument("--budget", type=float, default=4.0,
                   help="单笔预算占比%% (默认 4.0)")
    p.add_argument("--risk", type=float, default=1.0,
                   help="单笔风险占比%% (默认 1.0)")
    p.add_argument("--cash-ratio", type=float, default=50.0,
                   help="最大持仓占比%% (默认 50.0)")
    p.add_argument("--win", type=float, default=0.5,
                   help="预估胜率 0~1 (默认 0.5)")
    p.add_argument("--lot", type=int, default=100,
                   help="每手股数 (默认 100)")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)

    cash = args.cash
    market_value = args.market_value

    # 命令行给的买入价 -> 解析成一组
    buy_prices = None
    if args.buy is not None:
        try:
            buy_prices = parse_prices(args.buy)
        except ValueError as e:
            print(f"错误: {e}", file=sys.stderr)
            return 1

    # 参数不全 -> 交互式补全 (懒人模式)
    if cash is None or buy_prices is None:
        print("=== 交互式输入 (直接回车用默认值) ===")
        if cash is None:
            cash = ask("总资金", 200000.0)
        if buy_prices is None:
            buy_prices = ask_prices("买入价", "10.0")
        market_value = ask("已占用市值", market_value)

    results = []
    for buy in buy_prices:
        try:
            r = compute(
                cash=cash, buy=buy, market_value=market_value,
                stop=args.stop, stop_pct=args.stop_pct, tp_pct=args.tp_pct,
                budget_pct=args.budget, risk_pct=args.risk,
                cash_ratio=args.cash_ratio, win=args.win, lot=args.lot,
            )
        except ValueError as e:
            print(f"错误 (买入价 {buy:g}): {e}", file=sys.stderr)
            continue
        results.append(r)

    if not results:
        return 1

    for r in results:
        if len(results) > 1:
            print(f"\n>>> 买入价 {r['buy']:.3f} <<<")
        report(r, code=args.code, budget_pct=args.budget, risk_pct=args.risk,
               cash_ratio=args.cash_ratio, win=args.win, lot=args.lot)

    if len(results) > 1:
        print_summary(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
