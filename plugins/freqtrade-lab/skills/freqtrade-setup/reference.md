# Sources (Freqtrade 2026.11, checked 7 December 2026)

- Installation (Python 3.12+, setup.sh, extras): https://www.freqtrade.io/en/stable/installation/
- Docker quickstart (compose file, `up -d` vs `run --rm`): https://www.freqtrade.io/en/stable/docker_quickstart/
- Configuration (parameters, comments, multiple files, add_config_files, environment variables, precedence, dry-run): https://www.freqtrade.io/en/stable/configuration/
- Utility commands (create-userdir, new-config, new-strategy, show-config): https://www.freqtrade.io/en/stable/utils/
- Supported exchanges: https://www.freqtrade.io/en/stable/#supported-exchange-marketplaces
- Exchange notes (Binance, Bybit, OKX, Kraken, Hyperliquid...): https://www.freqtrade.io/en/stable/exchanges/
- Leverage and futures pair names: https://www.freqtrade.io/en/stable/leverage/
- Deprecated and removed settings: https://www.freqtrade.io/en/stable/deprecated/
- Source: `freqtrade/configuration/config_validation.py`, `deprecated_settings.py`, `load_config.py`, `freqtrade/config_schema/config_schema.py`, `freqtrade/templates/base_config.json.j2`: https://github.com/freqtrade/freqtrade/tree/2026.11

The checker's secret, API-server and exchange checks are additions based on the
security notes in rest-api.md, configuration.md and exchanges.md; Freqtrade
itself only logs warnings for most of them.
