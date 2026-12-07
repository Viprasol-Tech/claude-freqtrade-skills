# Sources (Freqtrade 2026.11, checked 7 December 2026)

- Strategy callbacks (every signature, custom_stoploss rules, DCA, order price adjustment, leverage): https://www.freqtrade.io/en/stable/strategy-callbacks/
- Stoploss and stoploss on exchange, stoploss and leverage: https://www.freqtrade.io/en/stable/stoploss/
- Bot execution logic (callback order, backtest vs live frequency): https://www.freqtrade.io/en/stable/bot-basics/
- Protections (plugins): https://www.freqtrade.io/en/stable/plugins/#protections
- Leverage and futures (isolated/cross, liquidation buffer, funding): https://www.freqtrade.io/en/stable/leverage/
- Exchange-specific stoploss support: https://www.freqtrade.io/en/stable/exchanges/
- Deprecated (protections in config removed 2024.10; funding-rate data changes 2025.12 and 2026.8): https://www.freqtrade.io/en/stable/deprecated/
- Source: `freqtrade/strategy/interface.py` (signatures and defaults), `freqtrade/strategy/strategy_helper.py` (`stoploss_from_open`, `stoploss_from_absolute`), `freqtrade/persistence/trade_model.py`: https://github.com/freqtrade/freqtrade/tree/2026.11

The DCA example is illustrative, not a recommendation; backtest and dry-run it
before trusting it.
