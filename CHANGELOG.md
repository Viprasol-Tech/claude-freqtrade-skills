# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-07

### Added
- `freqtrade-lab` Claude Code plugin with 6 skills: `freqtrade-setup`,
  `strategy-development`, `callbacks-risk`, `backtest-hyperopt`, `freqai`,
  `live-ops-security`, written against Freqtrade 2026.11.
- `ft_strategy_lint.py`: parses a strategy (never runs it) and reports
  lookahead patterns, v2 names, short startup periods, trailing-stop errors and
  callbacks that never run.
- `ft_config_check.py`: reads configs like Freqtrade (comments, merged files,
  `FREQTRADE__` variables) and reports refused settings, futures pair names,
  secrets in files and an exposed REST API.
