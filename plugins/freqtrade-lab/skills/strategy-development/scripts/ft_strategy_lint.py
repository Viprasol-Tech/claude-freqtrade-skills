#!/usr/bin/env python3
"""Lint a Freqtrade strategy file for lookahead bias and outdated interface code.

Part of claude-freqtrade-skills by Viprasol Tech Private Limited.

Usage:
  python ft_strategy_lint.py user_data/strategies/MyStrategy.py
  python ft_strategy_lint.py MyStrategy.py --futures      # V2 names become errors
  python ft_strategy_lint.py --self-test

The file is parsed, never imported or run, so it is safe on untrusted code and
needs no Freqtrade install. Rules follow Freqtrade 2026.11 (docs:
strategy-customization.md "Common mistakes", strategy_migration.md,
strategy-callbacks.md, stoploss.md). ERROR lines are lookahead bias or code
Freqtrade refuses; WARN lines are likely mistakes. Exit code: 0 clean or
warnings only, 1 errors, 2 unreadable input. A clean result does not prove the
strategy is free of bias: also run `freqtrade lookahead-analysis` and
`freqtrade recursive-analysis`.
"""
from __future__ import annotations

import argparse
import ast
import sys

SIGNAL_METHODS = {"populate_indicators", "populate_entry_trend", "populate_exit_trend",
                  "populate_buy_trend", "populate_sell_trend"}
FREQAI_FEATURES = {"feature_engineering_expand_all", "feature_engineering_expand_basic",
                   "feature_engineering_standard"}     # set_freqai_targets may look ahead: labels are future values
RENAMED_METHODS = {"populate_buy_trend": "populate_entry_trend", "populate_sell_trend": "populate_exit_trend",
                   "custom_sell": "custom_exit", "check_buy_timeout": "check_entry_timeout",
                   "check_sell_timeout": "check_exit_timeout"}
RENAMED_ATTRS = {"use_sell_signal": "use_exit_signal", "sell_profit_only": "exit_profit_only",
                 "sell_profit_offset": "exit_profit_offset", "ignore_roi_if_buy_signal": "ignore_roi_if_entry_signal",
                 "ticker_interval": "timeframe"}
RENAMED_COLUMNS = {"buy": "enter_long", "sell": "exit_long", "buy_tag": "enter_tag"}
WHOLE_COLUMN = {"mean", "max", "min", "sum", "std", "median", "quantile", "var", "idxmax", "idxmin",
                "rank", "nlargest", "nsmallest", "describe", "mode", "sem", "skew", "kurt"}
WINDOWED = {"rolling", "expanding", "ewm", "groupby", "resample"}
FUTURE_PEAKS = {"argrelextrema", "argrelmax", "argrelmin", "find_peaks", "find_peaks_cwt"}
RECURSIVE = {"EMA", "DEMA", "TEMA", "T3", "KAMA", "RSI", "ATR", "NATR", "ADX", "ADXR", "DX", "PLUS_DI", "MINUS_DI",
             "MACD", "MACDEXT", "STOCHRSI", "MFI", "ema", "rsi", "atr", "adx", "macd"}
RECURSIVE_FACTOR = 4          # docs (strategy-customization.md): EMA100 needs 400 startup candles
LIVE_CANDLE_CAP = 2500        # docs: startup must stay below ohlcv_candle_limit * 5 (500 * 5 on most exchanges)
PERIOD_KW = {"timeperiod", "window", "period", "length", "span", "slowperiod", "signalperiod", "fastperiod"}


def const(node, names: dict | None = None):
    """Literal value of a node: -1, -1 * 2, or a local name assigned a literal in the same function."""
    if isinstance(node, ast.Name) and names and node.id in names:
        return names[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mult, ast.Add, ast.Sub)):
        a, b = const(node.left, names), const(node.right, names)
        if is_number(a) and is_number(b):
            return a * b if isinstance(node.op, ast.Mult) else a + b if isinstance(node.op, ast.Add) else a - b
        return None
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant):
        v = node.operand.value
        return -v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    return None


def chain_has(node, names) -> bool:
    """True if the receiver chain of an attribute call goes through one of `names`, e.g. x.rolling(5).mean()."""
    cur = node
    while True:
        if isinstance(cur, ast.Call):
            cur = cur.func
        elif isinstance(cur, ast.Attribute):
            if cur.attr in names:
                return True
            cur = cur.value
        elif isinstance(cur, ast.Subscript):
            cur = cur.value
        else:
            return False


def kw(call: ast.Call, name: str):
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return None


def is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def class_attrs(cls: ast.ClassDef) -> dict:
    out = {}
    for st in cls.body:
        targets = st.targets if isinstance(st, ast.Assign) else [st.target] if isinstance(st, ast.AnnAssign) and st.value else []
        for t in targets:
            if isinstance(t, ast.Name):
                out[t.id] = (st.value, st.lineno)
    return out


def find_strategies(tree: ast.Module) -> list[tuple[ast.ClassDef, bool]]:
    """(class, direct) pairs. direct = derives from IStrategy itself; subclasses of another strategy
    inherit attributes and methods we cannot see, so 'missing' checks are skipped for them."""
    found, names = [], set()
    for n in tree.body:
        if not isinstance(n, ast.ClassDef):
            continue
        bases = {b.attr if isinstance(b, ast.Attribute) else getattr(b, "id", "") for b in n.bases}
        methods = {m.name for m in n.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))}
        direct = "IStrategy" in bases
        if direct or bases & names or any("Strategy" in b for b in bases) or methods & SIGNAL_METHODS:
            found.append((n, direct or not (bases - {"object"})))
            names.add(n.name)
    return found


def check_signal_body(fn, errors, warns) -> None:
    """Lookahead patterns from Freqtrade's 'Common mistakes' list, inside populate_* / feature engineering."""
    where = fn.name
    local = {tg.id: const(n.value) for n in ast.walk(fn) if isinstance(n, ast.Assign)
             for tg in n.targets if isinstance(tg, ast.Name) and is_number(const(n.value))}
    nested = {id(n) for inner in ast.walk(fn) if inner is not fn and isinstance(inner, (ast.Lambda, ast.FunctionDef))
              for n in ast.walk(inner)}            # bodies of lambdas / local defs see one window, not the column
    for node in ast.walk(fn):
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "iloc":
            idx = node.slice
            first = idx.elts[0] if isinstance(idx, ast.Tuple) and idx.elts else idx
            if is_number(const(first)):
                errors.append((node.lineno, (f"{where}: .iloc[{const(first)}] is an absolute row: in backtesting it is a "
                                            "different candle than live; use vectorised columns (iloc is fine in callbacks)")))
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
        if name in ("shift", "diff", "pct_change"):
            n = const(node.args[0], local) if node.args else const(kw(node, "periods"), local)
            if is_number(n) and n < 0:
                errors.append((node.lineno, f"{where}: {name}({n}) reads future candles (lookahead)"))
        elif (name in WHOLE_COLUMN and isinstance(f, ast.Attribute) and not chain_has(f.value, WINDOWED)
              and id(node) not in nested):
            axis = kw(node, "axis")
            if axis is None and node.args and name not in ("quantile", "nlargest", "nsmallest"):
                axis = node.args[0]
            if const(axis) in (1, "columns"):
                continue                                   # row-wise across columns: no lookahead
            errors.append((node.lineno, (f"{where}: .{name}() over the whole column includes future rows in backtesting; "
                                        f"use .rolling(<window>).{name}() or .expanding().{name}()")))
        elif name == "resample" and const(kw(node, "label")) != "right":
            errors.append((node.lineno, (f"{where}: resample() without label='right' labels each bar by its open, "
                                        "moving data back in time; use label='right' or the informative helpers")))
        elif name == "rolling" and const(kw(node, "center")) is True:
            errors.append((node.lineno, f"{where}: rolling(center=True) uses future rows"))
        elif name == "merge" and isinstance(f, ast.Attribute):
            warns.append((node.lineno, (f"{where}: .merge() of another timeframe can leak the open-date candle; "
                                       "use merge_informative_pair() or the @informative decorator")))
        elif name in ("bfill", "backfill") or (name == "fillna" and const(kw(node, "method")) in ("bfill", "backfill")):
            warns.append((node.lineno, (f"{where}: backfill copies later values into earlier rows (lookahead); "
                                       "use ffill or leave NaN")))
        elif name == "MACD" and (const(kw(node, "signalperiod")) == 1
                                 or (len(node.args) >= 4 and const(node.args[3]) == 1)):
            errors.append((node.lineno, (f"{where}: MACD with signalperiod 1 introduces lookahead bias "
                                        "(Freqtrade lookahead-analysis docs)")))
        elif name in FUTURE_PEAKS:
            errors.append((node.lineno, (f"{where}: {name}() confirms a peak with candles after it (lookahead) "
                                        "unless you shift the result by the confirmation window")))


def max_period(fn) -> tuple[int, str]:
    """Candles the indicators need: the period itself, or ~4x it for recursive (EMA-style) indicators."""
    best, why = 0, ""
    for node in ast.walk(fn):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        fname = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
        recursive = fname in RECURSIVE or fname == "ewm"
        periods = [int(const(k.value)) for k in node.keywords if k.arg in PERIOD_KW and is_number(const(k.value))]
        if fname in ("rolling", "ewm") and node.args and is_number(const(node.args[0])):
            periods.append(int(const(node.args[0])))
        for p in periods:
            need = p * RECURSIVE_FACTOR if recursive else p
            if need > best:
                best = need
                why = (f"{fname}({p}) is recursive and needs about {RECURSIVE_FACTOR}x its period"
                       if recursive else f"{fname}() uses a period of {p}")
    return best, why


def assigned_columns(fn) -> dict[str, int]:
    """Column names assigned in df['x'] = ... or df.loc[cond, 'x'] = ... / ['x', 'tag']."""
    cols = {}
    for node in ast.walk(fn):
        if not isinstance(node, (ast.Assign, ast.AugAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for t in targets:
            if not isinstance(t, ast.Subscript):
                continue
            s = t.slice
            if isinstance(t.value, ast.Attribute) and t.value.attr == "loc" and isinstance(s, ast.Tuple) and len(s.elts) == 2:
                s = s.elts[1]
            for e in (s.elts if isinstance(s, (ast.List, ast.Tuple)) else [s]):
                if isinstance(const(e), str):
                    cols.setdefault(const(e), t.lineno)
    return cols


def is_informative(fn) -> bool:
    for d in fn.decorator_list:
        target = d.func if isinstance(d, ast.Call) else d
        if (target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")) == "informative":
            return True
    return False


def lint_class(cls: ast.ClassDef, futures: bool, direct: bool = True, helpers: dict | None = None) -> tuple[list, list]:
    errors, warns = [], []
    attrs = class_attrs(cls)
    methods = {m.name: m for m in cls.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))}
    can_short = const(attrs.get("can_short", (None, 0))[0]) is True
    strict = futures or can_short
    old = errors if strict else warns
    tail = " (required for futures / shorting)" if not strict else ""

    iv = attrs.get("INTERFACE_VERSION")
    if iv is not None and const(iv[0]) != 3:                    # IStrategy defaults to 3; only a wrong value matters
        warns.append((iv[1], f"INTERFACE_VERSION = {const(iv[0])}: use 3 (current strategy interface)"))
    for old_name, new in RENAMED_METHODS.items():
        if old_name in methods:
            old.append((methods[old_name].lineno, f"{old_name}() was renamed to {new}() in interface v3{tail}"))
    for old_name, new in RENAMED_ATTRS.items():
        if old_name in attrs:
            target = errors if old_name == "ticker_interval" else old
            target.append((attrs[old_name][1], f"{old_name} was renamed to {new}"))
    for need in ("populate_indicators",) if direct else ():
        if need not in methods:
            errors.append((cls.lineno, f"{cls.name}: {need}() is required"))
    if direct and "populate_entry_trend" not in methods and "populate_buy_trend" not in methods:
        errors.append((cls.lineno, f"{cls.name}: populate_entry_trend() is required"))
    if direct and "populate_exit_trend" not in methods and "populate_sell_trend" not in methods:
        errors.append((cls.lineno, f"{cls.name}: populate_exit_trend() is required (it may just return the dataframe)"))

    # stoploss / roi / timeframe
    sl = attrs.get("stoploss")
    if sl is None:
        if direct:
            warns.append((cls.lineno, "no stoploss attribute: it must then come from the config"))
    elif is_number(const(sl[0])) and const(sl[0]) >= 0:
        errors.append((sl[1], f"stoploss = {const(sl[0])}: must be negative, e.g. -0.10 for 10%"))
    elif is_number(const(sl[0])) and const(sl[0]) <= -1:
        warns.append((sl[1], f"stoploss = {const(sl[0])}: -1 or lower never triggers (100% loss)"))
    if direct and "minimal_roi" not in attrs:
        warns.append((cls.lineno, "no minimal_roi: it must come from the config (use {\"0\": 100} to disable ROI exits)"))
    if direct and "timeframe" not in attrs and "ticker_interval" not in attrs:
        warns.append((cls.lineno, "no timeframe attribute: it must come from the config"))

    # trailing stop rules (Freqtrade raises on these)
    tpos = const(attrs.get("trailing_stop_positive", (None, 0))[0])
    toff = const(attrs.get("trailing_stop_positive_offset", (None, 0))[0])
    tonly = const(attrs.get("trailing_only_offset_is_reached", (None, 0))[0])
    if const(attrs.get("trailing_stop", (None, 0))[0]) is True:
        line = attrs["trailing_stop"][1]
        if tonly is True and not (is_number(tpos) and tpos > 0):
            errors.append((line, ("trailing_only_offset_is_reached needs trailing_stop_positive "
                                 "(and an offset above it)")))
        if is_number(tpos) and is_number(toff) and tpos > 0 and 0 < toff <= tpos:
            errors.append((line, "trailing_stop_positive_offset must be greater than trailing_stop_positive"))
        if "trailing_stop_positive" in attrs and is_number(tpos) and tpos == 0:
            errors.append((line, "trailing_stop_positive must not be 0"))

    # callbacks that are silently ignored without their switch
    pairs = [("use_custom_stoploss", "custom_stoploss"), ("position_adjustment_enable", "adjust_trade_position")]
    for flag, meth in pairs:
        on = const(attrs.get(flag, (None, 0))[0]) is True
        if meth in methods and not on and direct:
            warns.append((methods[meth].lineno, (f"{meth}() is only called when {flag} = True "
                                                "(in the strategy or the config)")))
        if on and meth not in methods and direct:
            warns.append((attrs[flag][1], f"{flag} = True but {meth}() is not defined"))

    if const(attrs.get("process_only_new_candles", (None, 0))[0]) is False:
        warns.append((attrs["process_only_new_candles"][1],
                      "process_only_new_candles = False recalculates every loop: heavy, rarely needed"))

    # callbacks: wall-clock time differs between backtest and live
    for name, fn in methods.items():
        if name in SIGNAL_METHODS or name in FREQAI_FEATURES:
            continue
        for node in ast.walk(fn):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ("now", "utcnow")):
                warns.append((node.lineno, (f"{name}: datetime.now() is the wall clock, wrong in backtesting; "
                                           "use the current_time argument")))

    # hyperopt parameters are evaluated once in populate_indicators
    params = {k for k, (v, _) in attrs.items() if isinstance(v, ast.Call)
              and getattr(v.func, "id", getattr(v.func, "attr", "")).endswith("Parameter")
              and const(kw(v, "optimize")) is not False}
    if params and "populate_indicators" in methods:
        for node in ast.walk(methods["populate_indicators"]):
            if (isinstance(node, ast.Attribute) and node.attr == "value" and isinstance(node.value, ast.Attribute)
                    and node.value.attr in params):
                warns.append((node.lineno, (f"populate_indicators: {node.value.attr}.value is computed once per "
                                           "hyperopt run; loop over .range or use --analyze-per-epoch")))

    # signal bodies: lookahead, columns, startup candles
    cols = {}
    signal_fns = [fn for name, fn in methods.items()
                  if name in SIGNAL_METHODS or name in FREQAI_FEATURES or is_informative(fn)]
    called = set()
    for fn in signal_fns:
        check_signal_body(fn, errors, warns)
        cols.update(assigned_columns(fn))
        called |= {n.func.id for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    for hname in sorted(called & set(helpers or {})):
        check_signal_body(helpers[hname], errors, warns)
    for c, new in RENAMED_COLUMNS.items():
        if c in cols:
            warns.append((cols[c], (f"column '{c}' was renamed to '{new}' in interface v3 "
                                   "(still converted, but write the new name)")))
    if "enter_short" in cols and not can_short and futures and direct:
        warns.append((cols["enter_short"], "enter_short is set but can_short is not True: short signals are ignored"))
    if can_short and "enter_short" not in cols and direct:
        warns.append((attrs["can_short"][1], "can_short = True but no enter_short signal is set"))
    if "populate_indicators" in methods and direct:
        need, why = max_period(methods["populate_indicators"])
        sc = const(attrs.get("startup_candle_count", (None, 0))[0])
        have = sc if is_number(sc) else 0
        line = attrs["startup_candle_count"][1] if "startup_candle_count" in attrs else cls.lineno
        if need and have < need:
            warns.append((line, (f"startup_candle_count is {have} but {why}: set it to about {need} "
                                 "and confirm with freqtrade recursive-analysis (variance near 0%)")))
        if have > LIVE_CANDLE_CAP:
            warns.append((line, (f"startup_candle_count {have} is above ~{LIVE_CANDLE_CAP} "
                                 "(ohlcv_candle_limit x 5 on most exchanges): live and dry-run cannot load that much")))
    return errors, warns


def lint_source(src: str, futures: bool = False) -> tuple[list, list]:
    tree = ast.parse(src)
    classes = find_strategies(tree)
    if not classes:
        return [(1, "no strategy class found (a class deriving from IStrategy)")], []
    errors, warns = [], []
    helpers = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    for cls, direct in classes:
        e, w = lint_class(cls, futures, direct, helpers)
        errors += e
        warns += w
    return sorted(set(errors)), sorted(set(warns))


GOOD = '''
from freqtrade.strategy import IStrategy, merge_informative_pair
import talib.abstract as ta

class Good(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "5m"
    can_short = False
    minimal_roi = {"0": 0.04}
    stoploss = -0.10
    trailing_stop = True
    trailing_stop_positive = 0.01
    trailing_stop_positive_offset = 0.02
    trailing_only_offset_is_reached = True
    startup_candle_count = 200
    use_custom_stoploss = True

    def populate_indicators(self, dataframe, metadata):
        dataframe["rsi"] = ta.RSI(dataframe, timeperiod=14)
        dataframe["ema"] = ta.EMA(dataframe, timeperiod=50)
        dataframe["vol_mean"] = dataframe["volume"].rolling(30).mean()
        dataframe["hi"] = dataframe[["open", "close"]].max(axis=1)
        dataframe["prev"] = dataframe["close"].shift(1)
        return dataframe

    def populate_entry_trend(self, dataframe, metadata):
        dataframe.loc[(dataframe["rsi"] < 30) & (dataframe["volume"] > 0), ["enter_long", "enter_tag"]] = (1, "rsi")
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        dataframe.loc[dataframe["rsi"] > 70, "exit_long"] = 1
        return dataframe

    def custom_stoploss(self, pair, trade, current_time, current_rate, current_profit, after_fill, **kwargs):
        last = self.dp.get_analyzed_dataframe(pair, self.timeframe)[0].iloc[-1]
        return None

    def set_freqai_targets(self, dataframe, metadata, **kwargs):
        dataframe["&-target"] = dataframe["close"].shift(-12) / dataframe["close"] - 1
        return dataframe
'''

BAD = '''
from freqtrade.strategy import IStrategy
from scipy.signal import argrelextrema

class Bad(IStrategy):
    timeframe = "5m"
    stoploss = 0.05
    use_sell_signal = True
    trailing_stop = True
    trailing_stop_positive = 0.02
    trailing_stop_positive_offset = 0.01

    def populate_indicators(self, dataframe, metadata):
        dataframe["next"] = dataframe["close"].shift(-1)
        dataframe["mv"] = dataframe["volume"].mean()
        dataframe["h"] = dataframe.resample("1h").last()
        dataframe["last"] = dataframe["close"].iloc[-1]
        dataframe["sma"] = dataframe["close"].rolling(100).mean()
        dataframe = dataframe.bfill()
        dataframe["peak"] = argrelextrema(dataframe["close"].values, None, order=5)[0]
        return dataframe

    def populate_buy_trend(self, dataframe, metadata):
        dataframe.loc[dataframe["next"] > dataframe["close"], "buy"] = 1
        dataframe.loc[dataframe["next"] < dataframe["close"], "enter_short"] = 1
        return dataframe

    def populate_sell_trend(self, dataframe, metadata):
        return dataframe

    def custom_stoploss(self, pair, trade, current_time, current_rate, current_profit, **kwargs):
        return -0.05
'''


TRICKY = '''
from freqtrade.strategy import IStrategy, informative


def helper(df):
    return df["close"].diff(-3)


class Tricky(IStrategy):
    timeframe = "5m"
    minimal_roi = {"0": 0.04}
    stoploss = -0.10

    def populate_indicators(self, dataframe, metadata):
        dataframe["rng"] = dataframe["close"].rolling(20).apply(lambda w: w.max() - w.min())
        dataframe["rm"] = dataframe[["open", "close"]].max(1)
        n = -2
        dataframe["a"] = dataframe["close"].shift(n)
        dataframe["b"] = dataframe["close"].shift(-1 * 2)
        dataframe["c"] = dataframe["close"].pct_change(-1)
        dataframe["d"] = helper(dataframe)
        return dataframe

    @informative("1h")
    def populate_indicators_1h(self, dataframe, metadata):
        dataframe["x"] = dataframe["close"].shift(-1)
        return dataframe

    def populate_entry_trend(self, dataframe, metadata):
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        return dataframe
'''

SUBCLASS = '''
class Child(Good):
    stoploss = 0.1

    def populate_indicators(self, dataframe, metadata):
        dataframe["x"] = dataframe["close"].shift(-2)
        return dataframe
'''


def self_test() -> None:
    e, w = lint_source(GOOD)
    assert not e, e
    assert not w, w
    e, w = lint_source(BAD)
    text = "\n".join(m for _, m in e + w)
    for needle in ("shift(-1)", ".mean() over the whole column", "label='right'", ".iloc[-1]",
                   "stoploss = 0.05", "trailing_stop_positive_offset must be greater", "argrelextrema"):
        assert needle in text, needle
    for needle in ("use_sell_signal", "populate_buy_trend", "column 'buy'", "backfill",
                   "startup_candle_count is 0", "only called when use_custom_stoploss"):
        assert needle in text, needle
    assert not any("populate_buy_trend" in m for _, m in e)         # spot: deprecated, not fatal
    e2, w2 = lint_source(BAD, futures=True)
    assert any("populate_buy_trend" in m for _, m in e2) and any("column 'buy'" in m for _, m in w2)
    assert any("enter_short is set" in m for _, m in w2)
    sub = SUBCLASS
    es, ws = lint_source(GOOD + sub)
    assert any("shift(-2)" in m for _, m in es) and any("stoploss = 0.1" in m for _, m in es), es
    assert not any("required" in m for _, m in es) and not ws, (es, ws)
    extra = GOOD.replace('dataframe["prev"] = dataframe["close"].shift(1)',
                         'dataframe["m"] = ta.MACD(dataframe, 12, 26, 1)["macd"]\n'
                         '        dataframe["p"] = ta.RSI(dataframe, timeperiod=self.buy_rsi.value)')
    extra = extra.replace("    use_custom_stoploss = True", "    use_custom_stoploss = True\n"
                          "    buy_rsi = IntParameter(10, 40, default=30, space='buy')")
    extra = extra.replace("        return None\n", "        if datetime.now() > trade.open_date_utc:\n            pass\n"
                          "        return None\n", 1)
    ex_e, ex_w = lint_source(extra)
    assert any("MACD with signalperiod 1" in m for _, m in ex_e), ex_e
    assert any("buy_rsi.value" in m for _, m in ex_w) and any("datetime.now()" in m for _, m in ex_w), ex_w
    big = GOOD.replace("startup_candle_count = 200", "startup_candle_count = 3000")
    assert any("above ~2500" in m for _, m in lint_source(big)[1])
    ema = GOOD.replace("timeperiod=50", "timeperiod=100")
    assert any("about 400" in m for _, m in lint_source(ema)[1])       # the docs' EMA100 -> 400 example
    es, _ = lint_source("class X(SomeBaseStrategy):\n    pass\n")
    te, _ = lint_source(TRICKY)
    msgs = " | ".join(m for _, m in te)
    for needle in ("pct_change(-1)", "helper: diff(-3)", "populate_indicators_1h: shift(-1)"):
        assert needle in msgs, (needle, msgs)
    assert "over the whole column" not in msgs, msgs
    assert sum("shift(-2)" in m for _, m in te) == 2, msgs
    assert not es, es
    # rolling chain is not flagged as whole-column; row-wise max(axis=1) is fine
    assert not any("'sma'" in m or "rolling(100)" in m for _, m in e)
    e3, _ = lint_source("x = 1\n")
    assert e3 and "no strategy class" in e3[0][1]
    try:
        lint_source("class (:\n")
    except SyntaxError:
        pass
    else:
        raise AssertionError("syntax error not raised")
    print("ft_strategy_lint self-test passed")


def main() -> int:
    ap = argparse.ArgumentParser(description="Lint a Freqtrade strategy for lookahead bias and v2 leftovers")
    ap.add_argument("file", nargs="?", help="strategy .py file (parsed, never executed)")
    ap.add_argument("--futures", action="store_true", help="treat v2 names as errors (futures needs interface v3)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not a.file:
        ap.error("give a strategy file or --self-test")
    try:
        with open(a.file, encoding="utf-8-sig") as fh:
            src = fh.read()
        errors, warns = lint_source(src, a.futures)
    except (OSError, UnicodeDecodeError, SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for line, msg in errors:
        print(f"ERROR line {line}: {msg}")
    for line, msg in warns:
        print(f"WARN  line {line}: {msg}")
    if errors:
        print(f"{len(errors)} error(s), {len(warns)} warning(s)")
        return 1
    print(f"no errors, {len(warns)} warning(s). Still run: freqtrade lookahead-analysis and recursive-analysis")
    return 0


if __name__ == "__main__":
    sys.exit(main())
