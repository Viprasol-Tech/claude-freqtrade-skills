# Sources (Freqtrade 2026.11 and exchange help pages, checked 7 December 2026)

- Dry-run behaviour and switching to production: https://www.freqtrade.io/en/stable/configuration/#using-dry-run-mode
- REST API and FreqUI security, Docker port mapping: https://www.freqtrade.io/en/stable/rest-api/
- FreqUI: https://www.freqtrade.io/en/stable/freq-ui/
- Telegram setup and commands: https://www.freqtrade.io/en/stable/telegram-usage/
- Webhooks: https://www.freqtrade.io/en/stable/webhook-config/
- Exchange notes (Binance futures modes and BNB, Bybit, OKX, Kraken, Hyperliquid, nonce errors): https://www.freqtrade.io/en/stable/exchanges/
- Databases and several bots: https://www.freqtrade.io/en/stable/advanced-setup/
- SQL cheatsheet (backups, no writes while running): https://www.freqtrade.io/en/stable/sql_cheatsheet/
- Producer/consumer: https://www.freqtrade.io/en/stable/producer-consumer/
- Updating: https://www.freqtrade.io/en/stable/updating/
- FAQ (support policy, no token, official channels): https://www.freqtrade.io/en/stable/faq/
- Binance API key permissions and IP restriction: https://www.binance.com/en/academy/articles/what-are-api-keys-and-security-types
- Bybit API keys (90-day expiry without IP binding): https://www.bybit.com/en/help-center/article/How-to-Create-your-API-key
- OKX API FAQ (IP binding, inactivity deletion, passphrase): https://www.okx.com/en-us/help/api-faq

Not stated in the docs, so not claimed here: whether stoploss-on-exchange
orders are cancelled when the bot stops (check the exchange after `/stop`), and
a built-in backup command (stop the bot and copy the database file).
