---
name: freqtrade-setup
description: Install and configure Freqtrade 2026.11 correctly - Docker compose or a Python 3.12+ install, create-userdir / new-config / new-strategy, the config essentials (stake_amount and "unlimited", max_open_trades, tradable_balance_ratio, dry_run and dry_run_wallet, timeframe, trading_mode and margin_mode, pricing, order_types, pairlists), comments and trailing commas in config files, merging several files with --config and add_config_files, FREQTRADE__SECTION__KEY environment variables for secrets, futures pair names (BTC/USDT:USDT), the officially supported spot and futures exchanges, and the settings that were renamed or removed (protections in the config, ticker_interval, ask_strategy...). Includes a tested config checker. Use when someone installs Freqtrade, writes or debugs config.json, moves to futures, or gets a configuration error at startup.
allowed-tools: Bash(python ${CLAUDE_SKILL_DIR}/scripts/ft_config_check.py *)
---

# Freqtrade setup and configuration

Most failed first runs are configuration problems: a renamed key, a spot pair
name in futures mode, or a secret committed with the config. Facts checked
7 December 2026 against the Freqtrade 2026.11 docs and source; sources in
`reference.md`.

## Tool

```bash
python ${CLAUDE_SKILL_DIR}/scripts/ft_config_check.py user_data/config.json
python ${CLAUDE_SKILL_DIR}/scripts/ft_config_check.py config.json config-private.json
```

It reads files the way Freqtrade does (comments, trailing commas,
`add_config_files`, later files override earlier ones, `FREQTRADE__*`
variables override everything) and prints only setting **names**, never
secret values. ERROR lines are settings Freqtrade refuses or that expose the
bot; WARN lines are risky. Confirm the final result with
`freqtrade show-config`, which prints the merged config.

## Install

```bash
mkdir ft_userdata && cd ft_userdata
curl https://raw.githubusercontent.com/freqtrade/freqtrade/stable/docker-compose.yml -o docker-compose.yml
docker compose pull
docker compose run --rm freqtrade create-userdir --userdir user_data
docker compose run --rm freqtrade new-config --config user_data/config.json
docker compose up -d
```

Trading runs with `docker compose up -d` (restarts with the machine); every
other command uses `docker compose run --rm`. Without Docker: Python 3.12 to
3.14, `git clone`, then `./setup.sh -i`; `pip install freqtrade` needs TA-Lib
preinstalled and is not the recommended path. Hyperopt and FreqAI need extras
(`pip install -e .[hyperopt]`, `.[freqai]`); the Docker image includes
hyperopt. Keep the system clock NTP-synced.

`new-config` writes a **VolumePairList** (not backtestable: switch to
`StaticPairList` for backtests) and `"initial_state": "running"`; without
that key the bot starts stopped and waits for `/start`.

## Config essentials

| Key | Notes |
|---|---|
| `stake_currency`, `stake_amount` | amount per trade, or `"unlimited"` (wallet split across free slots) |
| `max_open_trades` | `-1` = no limit; cannot be combined with `stake_amount: "unlimited"` |
| `tradable_balance_ratio` | share of the balance the bot may use (default 0.99) |
| `dry_run`, `dry_run_wallet` | start with `true`; the simulated wallet defaults to 1000 |
| `timeframe` | overrides the strategy's value |
| `trading_mode`, `margin_mode` | `"spot"` (default) or `"futures"` with `"isolated"` or `"cross"` |
| `entry_pricing`, `exit_pricing` | `price_side` must be `"other"` when that order type is market |
| `order_types` | replaces the whole default: `entry`, `exit`, `stoploss`, `stoploss_on_exchange` must all be present |
| `exchange.pair_whitelist` + `pairlists` | `StaticPairList` needs a whitelist; dynamic lists (VolumePairList...) build it |

Values in the config **override** the strategy (stoploss, minimal_roi,
trailing, order_types, timeframe...). That is useful for tests and dangerous
when forgotten.

## Futures

```json
"trading_mode": "futures",
"margin_mode": "isolated",
"exchange": {"name": "binance", "pair_whitelist": ["BTC/USDT:USDT", "ETH/USDT:USDT"]}
```

Futures pairs follow ccxt naming `BASE/QUOTE:SETTLE`; `BTC/USDT` is the spot
market. Futures also require the v3 strategy names (`strategy-development`)
and, for shorts, `can_short = True`. Leverage, liquidation and funding are in
`callbacks-risk`.

## Several files and secrets

- Comments (`//`, `/* */`) and trailing commas are allowed.
- `freqtrade trade --config config.json --config config-private.json`: later
  files override earlier ones.
- `"add_config_files": ["config-private.json"]` inside a config does the same
  for every command; paths are relative to that file, and the including file
  wins on conflicts.
- Order of precedence: command-line arguments > environment variables >
  config files (last wins) > strategy values.
- Environment variables override files: `FREQTRADE__EXCHANGE__KEY` (or
  `__API_KEY`; the exchange key may be named `key` or `api_key`),
  `FREQTRADE__EXCHANGE__SECRET`, `FREQTRADE__TELEGRAM__TOKEN`. The prefix is
  upper case; values become an int, a float, a boolean (`t`, `true`, `f`,
  `false` in any case) or a JSON **list**
  (`FREQTRADE__EXCHANGE__PAIR_WHITELIST='["BTC/USDT"]'`), otherwise a string.
  So `FREQTRADE__DRY_RUN=false` really switches the bot to live trading.
  `CHAT_ID` and `PASSWORD` values always stay strings.
- Keep the private file out of git (`.gitignore`) and out of chats with an
  assistant.

## Exchanges

Officially supported (2026.11): spot on Binance, BingX, Bitget, Bybit,
Bybit EU, Gate, Gate EU, HTX, Hyperliquid, Kraken, OKX and MyOKX (OKX EEA);
futures on Binance, Bitget, Bybit, Gate, Hyperliquid, Kraken and OKX. Other
ccxt exchanges may work but are not guaranteed. Futures margin: Bybit,
Bitget, Gate, Kraken and OKX are isolated-only; Binance and Hyperliquid also
offer cross. Exchange ids matter: `binanceus`, `myokx` (EEA accounts),
`krakenfutures`. Read the exchange notes before going live
(`live-ops-security`). Bybit has a demo mode
(`exchange.demo_trading: true`), which cannot be combined with `dry_run`.

## Renamed or removed settings

| Old | Now |
|---|---|
| `protections` in the config | removed in 2024.10: define `protections` in the strategy |
| hdf5 data, Edge, CatBoost FreqAI models | removed (2025.1, 2025.6, 2025.12): use feather data |
| `ticker_interval` | refused: `timeframe` |
| `experimental` section, `ask_strategy.use_sell_signal` etc. | refused: top-level `use_exit_signal`, `exit_profit_only`, `ignore_roi_if_entry_signal` |
| `bid_strategy` / `ask_strategy` | `entry_pricing` / `exit_pricing` (spot warns, futures refuses) |
| `order_types` / `unfilledtimeout` / `order_time_in_force` `buy`, `sell` | `entry`, `exit` (spot warns, futures refuses) |
| `use_sell_signal`, `sell_profit_only`, `forcebuy_enable` (top level) | `use_exit_signal`, `exit_profit_only`, `force_entry_enable` |
