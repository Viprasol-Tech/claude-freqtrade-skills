# Contributing

Thanks for helping Freqtrade users build strategies that hold up outside a backtest. Fixes, new skills, better
checklists and corrections are all welcome.

## Ways to help

- **Fix a fact.** Freqtrade releases monthly; link the freqtrade.io docs page or the source file for every fact.
  If a setting, command or default is out of date, open a PR with a link to the official source.
- **Improve a skill.** Each skill is a folder in `plugins/freqtrade-lab/skills/`
  with a `SKILL.md` (YAML frontmatter `name` + `description`, then instructions).
- **Add a skill.** Same layout. Keep `SKILL.md` under 500 lines; put long
  reference material in a separate file linked from it.
- **Improve the scripts** in `strategy-development/scripts` and `freqtrade-setup/scripts`.
  They must stay standard-library only, never import or run the code they check, and keep `--self-test` passing.

## Before you open a PR

```bash
python tests/validate_repo.py
python plugins/freqtrade-lab/skills/strategy-development/scripts/ft_strategy_lint.py --self-test
python plugins/freqtrade-lab/skills/freqtrade-setup/scripts/ft_config_check.py --self-test
```

Strategy code must run as written in `freqtrade backtesting` or dry-run (say so if an example was not run);
never include exchange keys, Telegram tokens or account data.

## Ground rules

- Accuracy over volume: cite the Freqtrade docs or source for every fact.
- Nothing here is financial advice; no profit claims for any strategy.
- Never include personal data, account ids or keys.
