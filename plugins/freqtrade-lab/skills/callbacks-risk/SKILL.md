---
name: callbacks-risk
description: Use Freqtrade 2026.11 strategy callbacks and risk controls correctly - custom_stoploss (distance from the current price, sign ignored, only tightens, None = no change, after_fill), stoploss_from_open / stoploss_from_absolute, custom_exit, custom_roi, custom_stake_amount, custom_entry_price / custom_exit_price, confirm_trade_entry / confirm_trade_exit, adjust_trade_position for DCA and partial exits, adjust_order_price, leverage, order_filled, stoploss on exchange, protections in the strategy (StoplossGuard, MaxDrawdown, LowProfitPairs, CooldownPeriod), and futures risk (isolated vs cross, liquidation buffer, stoploss is leveraged risk, funding fees, BTC/USDT:USDT pairs). Use when someone writes a trailing or dynamic stop, DCA or position sizing, sets leverage, adds protections, or asks why a callback never runs or behaves differently live.
---

# Callbacks and risk

Callbacks run per trade, not per dataframe: every ~5 seconds live, but once
per candle (or per `--timeframe-detail` candle) in backtesting. Logic that
depends on being called often behaves differently in a backtest. Facts
checked 7 December 2026 against the Freqtrade 2026.11 docs and
`freqtrade/strategy/interface.py`; sources in `reference.md`.

Rules for every callback: keep `**kwargs` in the signature, use the
`current_time` argument (never `datetime.now()`), and read indicators with
`self.dp.get_analyzed_dataframe(pair, self.timeframe)[0].iloc[-1]` (absolute
`iloc` is fine here, unlike in `populate_*`).

## custom_stoploss

```python
from freqtrade.strategy import stoploss_from_open

use_custom_stoploss = True
stoploss = -0.10                      # still the hard floor

def custom_stoploss(self, pair, trade, current_time, current_rate, current_profit,
                    after_fill, **kwargs):
    if current_profit > 0.04:
        # lock in 2% above the open price once 4% up
        return stoploss_from_open(0.02, current_profit, is_short=trade.is_short,
                                  leverage=trade.leverage) or 1
    return None                       # None = keep the current stop
```

- The return value is the distance **from the current price** as a ratio; the
  sign is ignored (`0.05` and `-0.05` are the same).
- The stop only moves in the trade's favour. Looser values are ignored,
  except on calls with `after_fill=True` (only made if `after_fill` is in your
  signature), for example after a DCA fill.
- `None` (or NaN) means "no change"; returning the old value is not the same.
- Do not combine with `trailing_stop`. Exits are labelled `trailing_stop_loss`.
- `stoploss_from_open()` returns 0 when the wanted stop is above the current
  price; the `or 1` idiom then keeps the current stop. `stoploss_from_absolute(rate, current_rate, is_short, leverage)` converts a price.

## Other callbacks

| Callback | Use | Watch out |
|---|---|---|
| `custom_exit(...) -> str \| bool \| None` | exit on any rule; a string (max 64 chars) becomes the exit reason | not a stoploss replacement; ignores `exit_profit_only`; skipped if `use_exit_signal = False` |
| `custom_roi(...)` | dynamic take-profit (`use_custom_roi = True`) | the lower of `minimal_roi` and this triggers |
| `custom_stake_amount(..., proposed_stake, min_stake, max_stake, leverage, entry_tag, side)` | position sizing | result is clamped to min/max; 0 or None skips the trade; an exception falls back to `proposed_stake` |
| `custom_entry_price` / `custom_exit_price` | limit price | clamped to `custom_price_max_distance_ratio` (0.02) |
| `confirm_trade_entry` / `confirm_trade_exit` | last veto | `confirm_trade_exit` can block **stoploss** exits: never do that by accident; not called for liquidations |
| `adjust_order_price` | re-price unfilled orders, once per candle | do not also implement `adjust_entry_price` / `adjust_exit_price` (startup error) |
| `leverage(..., proposed_leverage, max_leverage, entry_tag, side)` | futures leverage, default 1.0 | clamped to the exchange maximum |
| `order_filled(pair, trade, order, current_time)` | bookkeeping after any fill | runs for every order type |
| `bot_start`, `bot_loop_start(current_time)` | load data once / per loop | keep fast |

Live loop order: exits (stoploss, ROI, exit signal, `custom_exit`,
`custom_stoploss`) -> `adjust_trade_position` -> free-slot check -> entries
(`custom_entry_price` -> `leverage` -> `custom_stake_amount` ->
`confirm_trade_entry`).

## DCA and partial exits: adjust_trade_position

```python
position_adjustment_enable = True
max_entry_position_adjustment = 2          # extra entries; -1 = unlimited

def adjust_trade_position(self, trade, current_time, current_rate, current_profit,
                          min_stake, max_stake, current_entry_rate, current_exit_rate,
                          current_entry_profit, current_exit_profit, **kwargs):
    if trade.has_open_orders:
        return None
    if current_profit > 0.05 and trade.nr_of_successful_exits == 0:
        return -(trade.stake_amount / 2), "half_tp"          # sell half
    filled = trade.nr_of_successful_entries
    if current_profit < -0.05 * filled and filled <= self.max_entry_position_adjustment:
        return trade.stake_amount, f"dca_{filled}"           # add the same stake again
    return None
```

- Positive = add stake, negative = reduce, `-trade.stake_amount` = close.
  Stake is before leverage. Above `max_stake` the request is ignored.
- It runs every ~5 s live: conditions must be "edge" conditions (count fills,
  check open orders) or it fires again and again.
- Extra entries do not use extra `max_open_trades` slots. With
  `stake_amount: "unlimited"` you also need `custom_stake_amount` to leave room
  for later entries.
- The docs state the stoploss is still calculated from the initial opening
  price, not the averaged price; to re-base it after a DCA fill, use
  `custom_stoploss` with `after_fill` and `trade.open_rate` (the average).

## Stoploss on exchange

`order_types.stoploss_on_exchange: true` places the stop at the exchange right
after the entry fills, so it works while the bot is down. The interval
defaults to 60 s; a manually cancelled stop is re-created. Prefer stop-market
(`"stoploss": "market"`) where supported; limit stops use
`stoploss_on_exchange_limit_ratio` (0.99). A very wide stop (e.g. -1) can be
rejected, which triggers an emergency market exit. Bybit, Hyperliquid and
Bitvavo spot (and any exchange without its own Freqtrade class) have no
exchange stop: with `stoploss_on_exchange: true` there, Freqtrade refuses to
start. Futures can choose
`stoploss_price_type` `last`, `mark` or `index`.

## Protections (strategy only)

Protections moved out of the config (removed there in 2024.10):

```python
@property
def protections(self):
    return [
        {"method": "CooldownPeriod", "stop_duration_candles": 4},
        {"method": "StoplossGuard", "lookback_period_candles": 24, "trade_limit": 3,
         "stop_duration_candles": 12, "only_per_pair": False},
        {"method": "MaxDrawdown", "lookback_period_candles": 48, "trade_limit": 20,
         "stop_duration_candles": 12, "max_allowed_drawdown": 0.15, "calculation_mode": "equity"},
        {"method": "LowProfitPairs", "lookback_period_candles": 288, "trade_limit": 4,
         "stop_duration_candles": 60, "required_profit": 0.0},
    ]
```

Backtests ignore them unless you pass `--enable-protections`. Durations
accept `_candles` or minutes; locks end at the next candle boundary.
`calculation_mode: "equity"` is the recommended MaxDrawdown mode for new
setups (`"ratios"` is the legacy default). Manual `self.lock_pair()` locks do
not work in backtesting.

## Futures risk

- Shorts need `trading_mode: "futures"`, `margin_mode`, and `can_short = True`.
- `stoploss` is risk on your margin: -0.10 at 10x leverage triggers on a 1%
  price move.
- Isolated margin limits a liquidation to one position; cross shares
  collateral and is not fully simulated in dry-run or backtesting.
- `liquidation_buffer` (default 0.05) makes Freqtrade's own stop fire before
  the exchange liquidates; do not set it to 0.
- Funding fees are booked on the trade; backtests need downloaded
  `funding_rate` data (1h since 2025.12; from 2026.8 a `funding_rate` column
  that must be merged by date with `merge_informative_pair`).
- One leveraged bot per account: liquidation maths assumes it is alone. The
  docs advise against leverage above 1 until a strategy has made money live
  on spot.
