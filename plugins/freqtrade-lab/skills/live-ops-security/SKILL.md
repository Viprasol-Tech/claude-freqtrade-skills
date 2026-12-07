---
name: live-ops-security
description: Take a Freqtrade 2026.11 bot from dry-run to live and run it safely - the dry-run simulation rules, a fresh live database, exchange API keys (trade-only, no withdrawals, IP-bound; Binance, Bybit, OKX expiry rules; Hyperliquid API wallets), the REST API and FreqUI (127.0.0.1 or 127.0.0.1:8080:8080 in Docker, random password and 32+ character jwt_secret_key, SSH tunnel, no example tokens), Telegram (authorized_users, /stopentry, /forceexit, /stop), open orders left after /stop (cancel_open_orders_on_exit), exchange notes (Binance one-way and single-asset futures, BNB fees, Bybit and Kraken limits), webhooks, the SQLite database and SQL cheatsheet rules, producer/consumer mode, and updating. Use when someone goes live, exposes FreqUI, sets up Telegram, rotates keys, sees exchange permission or position-mode errors, or asks how to stop a bot safely.
---

# Live operations and security

A live Freqtrade bot holds exchange keys and places real orders, and its
REST API can open and close trades. Most losses outside the strategy come
from exposed APIs, keys with too many rights, and stops that only exist
while the bot runs. Facts checked 7 December 2026 against the Freqtrade
2026.11 docs and exchange help pages; sources in `reference.md`.

Run the config checker from `freqtrade-setup` before every start:
`python <freqtrade-setup>/scripts/ft_config_check.py config.json config-private.json`.

## Dry-run, then live

The docs' order: backtest, lookahead and recursive analysis, dry-run "for a
while", then live. In dry-run only read-only exchange calls happen; limit
orders fill when the price trades through them, market orders fill from the
order book with up to 5% slippage, and stops on exchange are assumed to fill
at the stop. Compare a few weeks of dry-run with a backtest of the same
period before risking money.

Going live:

1. `"dry_run": false`, keys only in a private config or `FREQTRADE__EXCHANGE__*`
   variables, never committed and never pasted into a chat.
2. A **fresh database**: without other settings dry-run uses
   `tradesv3.dryrun.sqlite` and live `tradesv3.sqlite`. The Docker compose file
   passes `--db-url sqlite:////freqtrade/user_data/tradesv3.sqlite` for both,
   and a command-line `--db-url` overrides `db_url` in the config, so change
   it (or move the dry-run file away) before going live; the docs warn that
   dry-run trades in a live database can act on real money.
3. `order_types.stoploss_on_exchange: true` where the exchange supports it
   (`callbacks-risk`).
4. A dedicated (sub)account per bot: Freqtrade assumes it owns the balance,
   and manual trades on its pairs confuse it. One leveraged bot per account.
5. `initial_state: "running"` if it should trade after a restart (unset =
   stopped until `/start`).

## Exchange keys

- Trading permission only; **withdrawals off**; bind the key to your server's
  IP.
- Binance: new keys are read-only until you enable spot (and futures)
  trading; IP restriction is strongly encouraged and required for
  withdrawals. Futures accounts must use Position Mode "One-way" and Asset
  Mode "Single-Asset" (checked at startup), and need
  `entry_pricing.use_order_book: true`. Blacklist `BNB/<stake>` unless you keep
  BNB for fees on purpose. Binance blocks API access from some countries
  (for example the US, Canada, the Netherlands).
- Bybit: keys without a bound IP expire after 90 days; futures keys need
  read-write contract orders and positions. Freqtrade sets one-way mode for
  the whole (sub)account.
- OKX, Kucoin, Bitget: the passphrase goes in `exchange.password`. OKX deletes
  non-IP-bound keys with trade rights after 14 days of inactivity; EEA accounts
  use the exchange id `myokx`.
- Hyperliquid: `walletAddress` is your main wallet; `privateKey` is an **API
  wallet** key that can trade but not withdraw. Never put the main wallet's
  private key on a server.
- Persistent `InvalidNonce` or "outside the recvWindow" errors: sync the clock
  (NTP); regenerate the key if it persists.

## REST API and FreqUI

```json
"api_server": {
  "enabled": true,
  "listen_ip_address": "127.0.0.1",
  "listen_port": 8080,
  "username": "your-user",
  "password": "<long random password>",
  "jwt_secret_key": "<python -c \"import secrets; print(secrets.token_hex(32))\">",
  "ws_token": "<another random value>",
  "CORS_origins": []
}
```

- Never expose it to the internet. Reach it with an SSH tunnel
  (`ssh -L 8080:127.0.0.1:8080 user@server`) or a VPN; FreqUI has no HTTPS of
  its own.
- In Docker, `listen_ip_address` is `0.0.0.0` inside the container, but the
  port mapping must be `"127.0.0.1:8080:8080"`; `"8080:8080"` publishes it to
  everyone.
- Never reuse the example password, `jwt_secret_key` or `ws_token` from the
  docs. Leaving `jwt_secret_key` out is just as bad: Freqtrade then fills in
  the public schema default, so anyone can forge a login token. It logs a
  security warning for a public listen address, an empty password or the
  default JWT key; the schema requires 32+ characters.
- Only `/api/v1/ping` is unauthenticated. `freqtrade install-ui` installs or
  updates FreqUI.

## Telegram

`telegram.enabled`, `token` (from @BotFather, better as
`FREQTRADE__TELEGRAM__TOKEN`), `chat_id`, and `authorized_users` (a list of
user ids; an empty list means nobody can control the bot). Useful commands:
`/status`, `/profit`, `/balance`, `/daily`, `/stopentry` (no new entries, not
kept after a restart), `/forceexit <id|all>` (`/fx`), `/reload_config`,
`/stop`. `/forcelong` and `/forceshort` need `force_entry_enable`.

## Stopping safely

1. `/stopentry` so no new trades open.
2. Close what you want closed: `/forceexit all`, or let exits run.
3. `/stop`. Open (unfilled) orders **stay on the exchange** unless
   `cancel_open_orders_on_exit: true`; positions are never closed by
   stopping.
4. Check the exchange itself for leftover orders and positions.

Use `docker compose up -d` (not `docker compose run`) for the trading
container, so it restarts with the server.

## Database

- SQLite by default; PostgreSQL (`postgresql+psycopg://...`) and MariaDB are
  supported, one database per bot.
- Back up before any manual query, and never run writing SQL
  (`update`/`insert`/`delete`) while a bot is connected. Prefer `/delete <id>`
  and `/forceexit`. Trades you close by hand on the exchange are not detected.
- Several bots on one machine need separate databases, Telegram bots and API
  ports.

## Webhooks, producer/consumer, updates

- `webhook` sends `entry`, `entry_fill`, `exit`, `exit_fill`... messages to a
  URL (`form`, `json` or `raw`), with a `discord` shortcut.
- Producer/consumer mode lets bots share analysed dataframes over the API
  websocket; give the producer a random `ws_token` and keep it on the private
  network.
- Update with `docker compose pull && docker compose up -d` after reading the
  release notes; only the latest release is supported, and exchange APIs
  change, so stay current.
- Nobody from the Freqtrade project will ask for your keys, and there is no
  Freqtrade token: offers of one are scams.
