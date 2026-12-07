---
name: strategy-development
description: Write and review Freqtrade strategies on the current interface (INTERFACE_VERSION 3, Freqtrade 2026.11) - the populate_indicators / populate_entry_trend / populate_exit_trend template, enter_long / exit_long / enter_short / exit_short columns and tags, minimal_roi, stoploss and trailing settings, startup_candle_count (EMA100 needs about 400 candles), informative timeframes with @informative and merge_informative_pair, colliding signals, the v2 to v3 renames (buy -> enter_long, populate_buy_trend, use_sell_signal...), and the lookahead mistakes that make backtests lie (shift(-1), whole-column mean/max, resample without label='right', iloc in populate_*, merge, backfill, peak finders). Includes a tested lookahead linter that parses the file without running it. Use when someone writes, ports, debugs or reviews a Freqtrade strategy, or asks why a backtest is far better than dry-run.
allowed-tools: Bash(python ${CLAUDE_SKILL_DIR}/scripts/ft_strategy_lint.py *)
---

# Strategy development

A Freqtrade strategy is a class with three dataframe methods. Backtesting runs
them **once over the whole history**, while dry-run and live run them on a
window that ends at the latest closed candle, so anything that peeks at later
rows makes the backtest look better than the bot can ever trade. Facts
checked 7 December 2026 against the Freqtrade 2026.11 docs and source; sources
in `reference.md`.

## Tool

```bash
python ${CLAUDE_SKILL_DIR}/scripts/ft_strategy_lint.py user_data/strategies/MyStrategy.py
python ${CLAUDE_SKILL_DIR}/scripts/ft_strategy_lint.py MyStrategy.py --futures
```

It parses the file and never imports or runs it. ERROR lines are lookahead
bias or settings Freqtrade refuses; WARN lines are likely mistakes (v2 names,
too few startup candles, callbacks that never run). `--futures` (or
`can_short = True`) turns v2 method and setting names into errors, because
futures mode refuses them. It also checks `@informative` methods and
module-level helpers that the signal methods call. A clean result is not proof: also run
`freqtrade lookahead-analysis` and `freqtrade recursive-analysis`
(`backtest-hyperopt` skill).

## Template (interface v3)

```python
from pandas import DataFrame
import talib.abstract as ta
from freqtrade.strategy import IStrategy, informative


class MyStrategy(IStrategy):
    INTERFACE_VERSION = 3            # the default; v2 names are refused in futures mode
    timeframe = "15m"
    can_short = False                # True only with trading_mode futures
    minimal_roi = {"0": 0.06, "60": 0.03, "180": 0}   # minutes since entry -> take-profit ratio
    stoploss = -0.08                 # negative ratio of the stake; 0 is refused
    trailing_stop = False
    startup_candle_count = 400       # EMA100 needs ~400 candles (Freqtrade docs)
    process_only_new_candles = True  # default: compute once per new candle

    @informative("1h")               # columns arrive as rsi_1h, ema100_1h; no lookahead
    def populate_indicators_1h(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["rsi"] = ta.RSI(dataframe, timeperiod=14)
        dataframe["ema100"] = ta.EMA(dataframe, timeperiod=100)
        return dataframe

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["rsi"] = ta.RSI(dataframe, timeperiod=14)
        dataframe["vol_avg"] = dataframe["volume"].rolling(30).mean()   # rolling, never .mean()
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[
            (dataframe["rsi"] < 30)
            & (dataframe["close"] > dataframe["ema100_1h"])
            & (dataframe["volume"] > dataframe["vol_avg"]),
            ["enter_long", "enter_tag"],
        ] = (1, "rsi_dip")
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[dataframe["rsi"] > 70, ["exit_long", "exit_tag"]] = (1, "rsi_high")
        return dataframe
```

Create one with `freqtrade new-strategy --strategy MyStrategy` and put it in
`user_data/strategies/`. Settings in the config (stoploss, minimal_roi,
timeframe, trailing, order_types...) **override** the strategy's values.

## Lookahead: the mistakes that make backtests lie

From the docs' "Common mistakes" list, plus two the linter adds:

| Don't (in `populate_*`) | Why | Do |
|---|---|---|
| `shift(-1)` or any negative shift | reads the next candle | `shift(1)` for the previous candle |
| `df["volume"].mean()`, `.max()`, `.std()` on a whole column | every row sees the future average | `.rolling(n).mean()` or `.expanding().mean()` |
| `.iloc[-1]` or any absolute row | the "last row" is different in backtest and live | vectorised columns; `iloc` is fine in callbacks |
| `.resample("1h")` | labels each bar by its open, moving data back | `resample("1h", label="right")` or `@informative` |
| `.merge()` of a higher timeframe | `date` is the open time: the hour's close leaks | `merge_informative_pair()` / `@informative` |
| `bfill()` / `fillna(method="bfill")` | copies later values into earlier rows | `ffill()` or leave NaN |
| `argrelextrema` / `find_peaks` | a peak is only known after later candles | shift by the confirmation window |

Signals are computed on **closed** candles (the last row is the latest closed
candle). In backtesting, entries and exit-signal exits fill at the next
candle's open with no slippage; stoploss is checked before ROI inside a candle.

## Startup candles

Indicators are wrong until they have enough history. `startup_candle_count`
tells Freqtrade how many extra candles to load and discard. The docs'
example: EMA100 needs about 400. Recursive indicators (EMA, RSI, ATR, ADX,
MACD) need several times their period; check with
`freqtrade recursive-analysis` until the variance is near 0%. In dry-run and live
it must stay below `ohlcv_candle_limit * 5` (500 x 5 on most exchanges).

## Signals and tags

- Columns: `enter_long`, `exit_long`, `enter_short`, `exit_short` (1 = signal),
  plus `enter_tag` / `exit_tag` (strings shown in reports and callbacks).
- Shorts need `can_short = True` **and** `trading_mode: futures`; on spot the
  strategy fails to load with `can_short = True`.
- Colliding signals are ignored: an `enter_long` on the same candle as
  `exit_long` or `enter_short` does nothing.
- Return the dataframe from every method; do not drop or reorder rows.

## Migrating a v2 strategy

| v2 | v3 |
|---|---|
| `populate_buy_trend` / `populate_sell_trend` | `populate_entry_trend` / `populate_exit_trend` |
| columns `buy` / `sell` / `buy_tag` | `enter_long` / `exit_long` / `enter_tag` |
| `custom_sell`, `check_buy_timeout`, `check_sell_timeout` | `custom_exit`, `check_entry_timeout`, `check_exit_timeout` |
| `use_sell_signal`, `sell_profit_only`, `sell_profit_offset`, `ignore_roi_if_buy_signal` | `use_exit_signal`, `exit_profit_only`, `exit_profit_offset`, `ignore_roi_if_entry_signal` |
| `order_types` / `unfilledtimeout` / `order_time_in_force` keys `buy`, `sell` | `entry`, `exit` |
| `trade.sell_reason`, `nr_of_successful_buys` | `trade.exit_reason`, `nr_of_successful_entries` |
| `ticker_interval` | `timeframe` |

Spot still loads v2 names with deprecation warnings. Futures mode refuses
the v2 method and setting names; the old `buy` / `sell` / `buy_tag` columns are
still converted in every mode, but write the new ones. Callbacks without a trade object gained a `side` argument, and
`stoploss_from_open` / `stoploss_from_absolute` take `is_short`.

## Review checklist

1. Linter clean; `lookahead-analysis` and `recursive-analysis` clean.
2. `startup_candle_count` set from recursive-analysis, not guessed.
3. Volume filter (`volume > 0`) so empty candles do not trigger entries.
4. The same signal logic in backtest and live (no `dp.runmode` branches that
   change signals).
5. Stoploss and ROI make sense for the timeframe; config does not silently
   override them (`freqtrade show-config`).
6. Out-of-sample backtest and weeks of dry-run before money
   (`backtest-hyperopt`, `live-ops-security`).
