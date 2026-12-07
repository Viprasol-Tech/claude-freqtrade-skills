# Sources (Freqtrade 2026.11, checked 7 December 2026)

- Data download (defaults, feather, prepend, futures candle types, startup note): https://www.freqtrade.io/en/stable/data-download/
- Backtesting (flags, cache, assumptions, dynamic pairlists): https://www.freqtrade.io/en/stable/backtesting/
- Lookahead analysis: https://www.freqtrade.io/en/stable/lookahead-analysis/
- Recursive analysis: https://www.freqtrade.io/en/stable/recursive-analysis/
- Hyperopt (losses, spaces, parameter types, results file, validation): https://www.freqtrade.io/en/stable/hyperopt/
- Advanced hyperopt (samplers, custom loss): https://www.freqtrade.io/en/stable/advanced-hyperopt/
- Exchange data limits (Kraken, Hyperliquid, OKX): https://www.freqtrade.io/en/stable/exchanges/
- Source: `freqtrade/commands/cli_options.py` (`--allow-limit-orders`), `freqtrade/resolvers/hyperopt_resolver.py` (no default loss), `freqtrade/optimize/hyperopt/hyperopt_optimizer.py` (30 initial points), `freqtrade/optimize/hyperopt_interface.py` (NSGAIIISampler), `freqtrade/optimize/analysis/recursive.py` (default startup candles): https://github.com/freqtrade/freqtrade/tree/2026.11

Doc inconsistencies handled here: lookahead-analysis.md prose names
`--lookahead-allow-limit-orders`, but the command-line flag is
`--allow-limit-orders`; hyperopt.md calls ShortTradeDurHyperOptLoss the
default, but the source raises an error when no loss is given.
