# Sources (Freqtrade 2026.11, checked 7 December 2026)

- Strategy customization (template, startup candles, informative pairs, common mistakes, colliding signals): https://www.freqtrade.io/en/stable/strategy-customization/
- Strategy quickstart: https://www.freqtrade.io/en/stable/strategy-101/
- Migrating from interface v2 to v3: https://www.freqtrade.io/en/stable/strategy_migration/
- Backtesting assumptions (fills, evaluation order): https://www.freqtrade.io/en/stable/backtesting/#assumptions-made-by-backtesting
- Lookahead analysis: https://www.freqtrade.io/en/stable/lookahead-analysis/
- Recursive analysis (startup candles): https://www.freqtrade.io/en/stable/recursive-analysis/
- Source: `freqtrade/resolvers/strategy_resolver.py` (v2 names refused outside spot; `can_short` refused on spot), `freqtrade/strategy/strategy_helper.py` (`merge_informative_pair`), `freqtrade/strategy/informative_decorator.py`: https://github.com/freqtrade/freqtrade/tree/2026.11

Linter notes: `bfill` and peak finders (`argrelextrema`, `find_peaks`) are not on
Freqtrade's own list; they are flagged because they copy or confirm values with
later candles. The 4x startup rule for recursive indicators comes from the docs'
EMA100 -> 400 example; recursive-analysis gives the real number for your strategy.
