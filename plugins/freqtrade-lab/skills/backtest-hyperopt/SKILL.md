---
name: backtest-hyperopt
description: Backtest and optimise Freqtrade 2026.11 strategies without fooling yourself - download-data (feather, --timerange, --prepend, futures mark and funding candles, Kraken --dl-trades, Hyperliquid limits), backtesting flags (--timeframe-detail, --enable-protections, --breakdown, --cache none, --export), the documented fill assumptions, lookahead-analysis (real flag --allow-limit-orders) and recursive-analysis, hyperopt with Optuna (NSGAIIISampler, 30 random start points, --hyperopt-loss is required, the 12 built-in losses, spaces, Int/Decimal/Real/Categorical/BooleanParameter), out-of-sample checks and overfitting. Use when someone downloads data, runs or reads a backtest, optimises parameters, or asks why live results are worse than the backtest.
---

# Backtesting and hyperopt

A backtest is an estimate under stated assumptions; hyperopt makes it
optimistic by searching for the best past. The workflow below is the
Freqtrade docs' order: data, backtest, bias checks, optimise on one period,
validate on another, then dry-run. Facts checked 7 December 2026 against the
Freqtrade 2026.11 docs and source; sources in `reference.md`.

## 1. Data

```bash
freqtrade download-data --exchange binance --pairs BTC/USDT ETH/USDT \
  --timeframes 5m 1h --timerange 20240101-
freqtrade download-data --trading-mode futures --timeframes 5m 1h --days 400
```

- Defaults: `1m 5m`, last 30 days, pairs from the config whitelist. Data goes
  to `user_data/data/<exchange>` in **feather** (hdf5 was removed).
- Existing files are extended to now; use `--prepend` with a start-end range
  to add older data, or `--erase` to start over.
- Futures downloads include `mark` and `funding_rate` candles automatically.
- `download-data` ignores `startup_candle_count`: download extra days before
  your backtest start.
- Kraken serves only 720 candles: use `--dl-trades`. Hyperliquid has no
  history download (5,000 candles). OKX mark candles go back about 3 months.

## 2. Backtest

```bash
freqtrade backtesting --config config.json --strategy MyStrategy \
  --timerange 20240101-20250101 --timeframe-detail 1m \
  --enable-protections --breakdown month --cache none
```

| Flag | Why |
|---|---|
| `--timeframe-detail 1m` | simulates inside each candle (callbacks, stops, slots) |
| `--enable-protections` | protections are off in backtests otherwise |
| `--cache none` | the default reuses a result less than a day old and does not notice changes in imported modules |
| `--breakdown month` | shows whether profit comes from one lucky month |
| `--strategy-list A B` | compare on identical data |

Use a **StaticPairList**: VolumePairList and other dynamic lists cannot be
reproduced (generate a static list with `freqtrade test-pairlist`).
Position stacking (`--eps`) is never what live trading does.

### What the simulator assumes

- Entries and exit-signal exits fill at the candle open, with no slippage
  while the price is inside the candle's range.
- Stoploss exits happen exactly at the stop price even if the low was lower
  (loss = stop + 2x fees); within a candle the low is assumed before the high.
- Order within a candle: exit signal, stoploss, ROI, trailing stop. Stoploss
  is checked before ROI, so backtests show more `stop_loss` exits than live.
- Current exchange limits and precision are used, not historic ones.

In the docs' words, backtesting will **never** replace running a strategy in dry-run.

## 3. Bias checks

```bash
freqtrade lookahead-analysis --config config.json --strategy MyStrategy \
  --timerange 20240101-20240401
freqtrade recursive-analysis --config config.json --strategy MyStrategy \
  -p BTC/USDT --timerange 20230101-20240101
```

- **lookahead-analysis** runs a baseline, then per-signal backtests, and
  reports `has_bias`, biased entry/exit signals and indicators. It forces
  market orders unless you pass `--allow-limit-orders` (the docs' prose says
  `--lookahead-allow-limit-orders`; the CLI flag is `--allow-limit-orders`).
  Fix biased entries first. It only checks signals that fired, and FreqAI
  targets and cross-pair rankings give false positives.
- **recursive-analysis** compares indicator values with different startup
  lengths (default 199, 399, 499, 999, 1999). Use one pair and at least 5,000
  candles. Raise `startup_candle_count` until the variance is near 0%.
- The `strategy-development` linter catches the common patterns before you
  spend time on these runs.

## 4. Hyperopt

```python
from freqtrade.strategy import IntParameter, DecimalParameter, CategoricalParameter

class MyStrategy(IStrategy):
    buy_rsi = IntParameter(10, 40, default=30, space="buy")
    buy_trend = CategoricalParameter([True, False], default=True, space="buy")
    sell_rsi = IntParameter(60, 90, default=70, space="sell")
    # in populate_entry_trend: dataframe["rsi"] < self.buy_rsi.value
```

```bash
freqtrade hyperopt --config config.json --strategy MyStrategy \
  --hyperopt-loss SharpeHyperOptLossDaily --spaces buy sell roi stoploss \
  --timerange 20240101-20240901 -e 500 --min-trades 50 --random-state 42
```

- `--hyperopt-loss` is **required** (no default). Built-ins:
  ShortTradeDurHyperOptLoss, OnlyProfitHyperOptLoss, SharpeHyperOptLoss,
  SharpeHyperOptLossDaily, SortinoHyperOptLoss, SortinoHyperOptLossDaily,
  MaxDrawDownHyperOptLoss, MaxDrawDownRelativeHyperOptLoss,
  MaxDrawDownPerPairHyperOptLoss, CalmarHyperOptLoss,
  ProfitDrawDownHyperOptLoss, MultiMetricHyperOptLoss.
- Optuna with the NSGAIIISampler; the first 30 epochs are random (marked
  `*`). Override `generate_estimator()` in a HyperOpt class to pick another
  sampler. Results rarely improve after 500-1,000 epochs.
- Spaces: `buy`/`enter`, `sell`/`exit`, `roi`, `stoploss`, `trailing`,
  `trades`, `protection`, `all`, `default` (all except trailing, trades,
  protection). Parameters are assigned by name prefix or `space=`.
- Parameter values used in `populate_indicators` are computed **once**: loop
  over `.range` there, or pass `--analyze-per-epoch`.
- Results are written to `MyStrategy.json` next to the strategy and loaded
  automatically. Precedence: config > that file > strategy defaults, so a
  stoploss in the config silently overrides the optimised one.
- Install the extras natively (`pip install -e .[hyperopt]`); the Docker
  image has them. No GPU support.

## 5. Validate, don't trust

1. Optimise on one period, then backtest the result on a later period it never
   saw (with the same config). Expect worse numbers.
2. Prefer parameter regions where neighbours also work over one sharp peak.
3. Check `--breakdown month`, trade count per pair, and drawdown, not only
   total profit. Picking only the pairs that won "can lead to an overfitted
   strategy".
4. Dry-run for weeks and compare with a backtest of the same period
   (`live-ops-security`).
