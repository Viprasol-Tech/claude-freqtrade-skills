# Security policy

## Reporting a vulnerability

Please report security problems privately through
[GitHub security advisories](https://github.com/Viprasol-Tech/claude-freqtrade-skills/security/advisories/new)
or by email to [support@viprasol.com](mailto:support@viprasol.com). Do not open a public issue.
We aim to reply within 3 working days. Vulnerabilities in Freqtrade itself go to the
[Freqtrade project](https://github.com/freqtrade/freqtrade/security).

## Scope

- The bundled scripts (`ft_strategy_lint.py`, `ft_config_check.py`) read files you
  pass in and make no network calls. The linter parses strategy code and never imports
  or runs it. The config checker reads `FREQTRADE__*` environment variables but prints
  only their names, never secret values.
- Skill instructions that could lead an assistant to leak exchange keys, expose the
  REST API or FreqUI to the internet, or place live orders without the user's say-so.

## Keep secrets out of chats

These skills never need your credentials. Never paste exchange API keys, a Telegram
bot token, the API server password or JWT secret into an issue, pull request or chat.
If one has been exposed, revoke it at the exchange or with @BotFather and replace it.
