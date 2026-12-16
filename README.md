<div align="center">

<img src=".github/social-preview.png" alt="Claude Freqtrade Skills: Freqtrade strategies that survive live trading." width="100%">

# Claude Freqtrade Skills: Strategies, Hyperopt and FreqAI

Claude Code skills for Freqtrade 2026.11 bot builders.

**Setup and safe configs · interface v3 strategies without lookahead bias · callbacks, DCA and protections · backtesting, bias checks and hyperopt · FreqAI · running a live bot securely**<br>
A backtest that reads tomorrow's candle looks brilliant and loses money live. These skills catch that before your exchange does.

[![Stars](https://img.shields.io/github/stars/Viprasol-Tech/claude-freqtrade-skills?style=for-the-badge&logo=github&color=d9ae58)](https://github.com/Viprasol-Tech/claude-freqtrade-skills/stargazers)
[![License: MIT](https://img.shields.io/badge/license-MIT-25342f?style=for-the-badge)](LICENSE)
[![Claude Code](https://img.shields.io/badge/Claude_Code-skills_%2B_plugin-d97757?style=for-the-badge)](https://code.claude.com/docs/en/skills)
[![Skills](https://img.shields.io/badge/skills-6-765820?style=for-the-badge)](#-whats-inside)
[![CI](https://img.shields.io/github/actions/workflow/status/Viprasol-Tech/claude-freqtrade-skills/ci.yml?branch=main&style=for-the-badge&label=tests)](https://github.com/Viprasol-Tech/claude-freqtrade-skills/actions/workflows/ci.yml)

[Quick start](#-quick-start) · [What's inside](#-whats-inside) · [Examples](#-just-ask) · [Scripts](#-bundled-scripts) · [Questions](#-questions-people-ask) · [Changelog](CHANGELOG.md)

</div>

---

## 💬 Just ask

Install once, then talk to Claude Code normally. The right skill loads by itself.

```text
> My backtest shows +400% but dry-run loses money. Check MyStrategy.py for lookahead.
> Port this old strategy with populate_buy_trend to interface v3 and futures.
> Write a custom_stoploss that locks in 2% once the trade is 4% up.
> Add DCA: up to 2 extra entries, and sell half at +5%.
> Is my config safe to go live? FreqUI should be reachable from my laptop only.
> Set up FreqAI with LightGBM on 5m candles and explain do_predict.
```

## 📦 What's inside

| Skill | What it does |
| --- | --- |
| ⚙️ **`freqtrade-setup`** | Docker or Python 3.12+ install, config essentials, **merged configs and `FREQTRADE__` variables**, futures pair names, supported exchanges, renamed and removed settings. Ships a **config checker**. |
| 📈 **`strategy-development`** | The **interface v3** template, signals and tags, **startup candles** (EMA100 needs ~400), informative timeframes, the **v2 to v3 renames**, and the **lookahead mistakes** that make backtests lie. Ships a **lookahead linter**. |
| 🛡️ **`callbacks-risk`** | **`custom_stoploss`** rules, custom exits and ROI, stake sizing, **DCA and partial exits**, leverage, stoploss on exchange, **protections in the strategy**, futures liquidation and funding. |
| 🧪 **`backtest-hyperopt`** | Data download, backtest flags and the simulator's **fill assumptions**, **lookahead-analysis and recursive-analysis**, hyperopt (required loss, samplers, spaces), out-of-sample validation. |
| 🤖 **`freqai`** | Config, feature and target methods, `%` and `&` prefixes, **`do_predict`**, outlier removal, built-in models, backtesting data needs and safety rules. |
| 🔐 **`live-ops-security`** | Dry-run to live, **exchange key permissions**, a **locked-down REST API and FreqUI**, Telegram, stopping safely, the database, updates. |

Facts come from the Freqtrade 2026.11 documentation and source code, plus
exchange help pages for API keys (checked 7 December 2026), and are linked in
every skill's `reference.md`. Not financial advice.

## ⚡ Quick start

**Option A: Claude Code plugin (recommended)**

```bash
claude plugin marketplace add Viprasol-Tech/claude-freqtrade-skills
claude plugin install freqtrade-lab@claude-freqtrade-skills
```

Skills are then available as `/freqtrade-lab:<skill>` and load
automatically when your request matches.

Want every Viprasol plugin? Add the [Viprasol marketplace](https://github.com/Viprasol-Tech/claude-plugins) once:
`claude plugin marketplace add Viprasol-Tech/claude-plugins`, then
`claude plugin install <plugin>@viprasol`.

**Option B: the open `skills` installer** ([skills.sh](https://skills.sh), needs Node.js)

```bash
npx skills add Viprasol-Tech/claude-freqtrade-skills --agent claude-code
```

Choose all skills when it asks: some of them share a script.

**Option C: installer** (copies the skills to `~/.claude/skills`, replacing
any existing skills with the same names)

```bash
git clone https://github.com/Viprasol-Tech/claude-freqtrade-skills
cd claude-freqtrade-skills
bash install.sh                                        # macOS / Linux
powershell -ExecutionPolicy Bypass -File install.ps1   # Windows
```

The scripts need only Python 3.10+ and do not need Freqtrade installed.

## 🧰 Bundled scripts

**`ft_strategy_lint.py`** - find lookahead bias and v2 leftovers. It parses the
strategy and never runs it. Given this strategy:

```python
import talib.abstract as ta
from freqtrade.strategy import IStrategy


class MyStrategy(IStrategy):
    timeframe = "15m"
    minimal_roi = {"0": 0.05}
    stoploss = -0.08
    use_sell_signal = True

    def populate_indicators(self, dataframe, metadata):
        dataframe["ema200"] = ta.EMA(dataframe, timeperiod=200)
        dataframe["rsi"] = ta.RSI(dataframe, timeperiod=14)
        dataframe["avg_vol"] = dataframe["volume"].mean()
        dataframe["next_close"] = dataframe["close"].shift(-1)
        return dataframe

    def populate_buy_trend(self, dataframe, metadata):
        dataframe.loc[
            (dataframe["close"] > dataframe["ema200"])
            & (dataframe["rsi"] < 30)
            & (dataframe["volume"] > dataframe["avg_vol"]),
            "buy",
        ] = 1
        return dataframe

    def populate_sell_trend(self, dataframe, metadata):
        dataframe.loc[dataframe["rsi"] > 70, "sell"] = 1
        return dataframe
```

```text
$ python ft_strategy_lint.py MyStrategy.py
ERROR line 14: populate_indicators: .mean() over the whole column includes future rows in backtesting; use .rolling(<window>).mean() or .expanding().mean()
ERROR line 15: populate_indicators: shift(-1) reads future candles (lookahead)
WARN  line 5: startup_candle_count is 0 but EMA(200) is recursive and needs about 4x its period: set it to about 800 and confirm with freqtrade recursive-analysis (variance near 0%)
WARN  line 9: use_sell_signal was renamed to use_exit_signal
WARN  line 18: populate_buy_trend() was renamed to populate_entry_trend() in interface v3 (required for futures / shorting)
WARN  line 19: column 'buy' was renamed to 'enter_long' in interface v3 (still converted, but write the new name)
WARN  line 27: populate_sell_trend() was renamed to populate_exit_trend() in interface v3 (required for futures / shorting)
WARN  line 28: column 'sell' was renamed to 'exit_long' in interface v3 (still converted, but write the new name)
2 error(s), 6 warning(s)
```

Both errors make the backtest see the future: `shift(-1)` is the next
candle's close, and `volume.mean()` averages the whole history, including
candles that have not happened yet.

**`ft_config_check.py`** - check a config before the bot starts. It reads
comments, merged files and `FREQTRADE__` variables like Freqtrade does, and
never prints secret values:

```text
$ python ft_config_check.py config.json
INFO  LIVE futures trading: orders use real money
INFO  a --db-url on the command line (the Docker compose file sets one) overrides db_url: give live and dry-run different files
INFO  maximum committed stake: 1200 USDT
ERROR protections: no longer allowed in the config; define them in the strategy (a `protections` property)
ERROR pair BTC/USDT: futures pairs are BASE/QUOTE:SETTLE, e.g. BTC/USDT:USDT
ERROR api_server.password is the example value from the docs: replace it with a random secret
ERROR api_server.jwt_secret_key is the example value from the docs: replace it with a random secret
WARN  exchange.key is stored in the config file: use FREQTRADE__EXCHANGE__KEY or a private config kept out of git
WARN  exchange.secret is stored in the config file: use FREQTRADE__EXCHANGE__SECRET or a private config kept out of git
WARN  api_server.listen_ip_address is 0.0.0.0: outside Docker, bind 127.0.0.1 and reach it through an SSH tunnel or VPN; in Docker publish the port as "127.0.0.1:8080:8080"
WARN  order_types.stoploss_on_exchange is not true: while the bot is down nothing protects open trades (supported on most exchanges, see exchanges.md)
WARN  initial_state is not set: the bot starts stopped until /start (new-config writes "running")
4 error(s), 5 warning(s)
```

Neither tool replaces `freqtrade lookahead-analysis`, `recursive-analysis` or
`show-config`; they catch the common mistakes in seconds, before those runs.

## ❓ Questions people ask

### Why does my Freqtrade backtest show more stop_loss exits than live?

Freqtrade's backtest checks stoploss before ROI inside a candle, so it shows more `stop_loss` exits than live trading. The simulated order within a candle is exit signal, stoploss, ROI, trailing stop. Stoploss exits also happen exactly at the stop price, even if the low was lower.
[More on this](plugins/freqtrade-lab/skills/backtest-hyperopt/SKILL.md)

### Where do I put Freqtrade protections now that the config no longer supports them?

Protections were removed from the Freqtrade config in 2024.10, so define `protections` in the strategy instead. It is a property that returns a list of methods such as CooldownPeriod, StoplossGuard, MaxDrawdown and LowProfitPairs. Backtests ignore them unless you pass `--enable-protections`.
[More on this](plugins/freqtrade-lab/skills/callbacks-risk/SKILL.md)

### Why does Freqtrade refuse to start with stoploss_on_exchange on Bybit?

Bybit, Hyperliquid and Bitvavo spot, plus any exchange without its own Freqtrade class, have no exchange stop. With `stoploss_on_exchange: true` there, Freqtrade refuses to start. Where it is supported, the option places the stop at the exchange right after the entry fills, so it works while the bot is down.
[More on this](plugins/freqtrade-lab/skills/callbacks-risk/SKILL.md)

### Can Freqtrade dry-run trades end up in my live database?

Yes, if you do not change the database. Without other settings dry-run uses `tradesv3.dryrun.sqlite` and live uses `tradesv3.sqlite`, but the Docker compose file passes the same `--db-url` for both. Use a fresh database before going live, because the docs warn that dry-run trades in a live database can act on real money.
[More on this](plugins/freqtrade-lab/skills/live-ops-security/SKILL.md)

Answers come from the linked skills, checked in November and December 2026. Rules, fees and limits change, so confirm one before you rely on it.

## 🗂️ Repository layout

```text
.claude-plugin/marketplace.json          marketplace manifest
plugins/freqtrade-lab/
  .claude-plugin/plugin.json             plugin manifest
  skills/<skill>/SKILL.md                one folder per skill
  skills/<skill>/reference.md            sources
  skills/strategy-development/scripts/ft_strategy_lint.py
  skills/freqtrade-setup/scripts/ft_config_check.py
tests/validate_repo.py                   CI: manifests, frontmatter, links, scripts
```

## ⚠️ Disclaimer

Trading crypto, especially with leverage, can lose all of your money. Nothing
here is financial advice or a promise that any strategy is profitable: backtest,
check for bias, dry-run for weeks, and only then trade money you can afford to
lose. [Freqtrade](https://github.com/freqtrade/freqtrade) is a separate
GPL-3.0 project; Viprasol Tech is not affiliated with it or with any exchange.

## 🤝 Contributing

Corrections that link the Freqtrade docs or source are the most valuable
contribution: Freqtrade releases every month. See
[CONTRIBUTING.md](CONTRIBUTING.md) and run `python tests/validate_repo.py`
before opening a PR. More free Claude Code packs from Viprasol:
[claude-youtube-analytics-skills](https://github.com/Viprasol-Tech/claude-youtube-analytics-skills) ·
[claude-mt5-skills](https://github.com/Viprasol-Tech/claude-mt5-skills) ·
[claude-trading-risk-skills](https://github.com/Viprasol-Tech/claude-trading-risk-skills) ·
[claude-execution-tca-skills](https://github.com/Viprasol-Tech/claude-execution-tca-skills) ·
[claude-discord-bot-skills](https://github.com/Viprasol-Tech/claude-discord-bot-skills) ·
[claude-crypto-bot-skills](https://github.com/Viprasol-Tech/claude-crypto-bot-skills) ·
[claude-backtesting-skills](https://github.com/Viprasol-Tech/claude-backtesting-skills) ·
[claude-trading-skills](https://github.com/Viprasol-Tech/claude-trading-skills) ·
[claude-tradingview-automation-skills](https://github.com/Viprasol-Tech/claude-tradingview-automation-skills) ·
[claude-ai-trading-agent-skills](https://github.com/Viprasol-Tech/claude-ai-trading-agent-skills) ·
[claude-ml-trading-skills](https://github.com/Viprasol-Tech/claude-ml-trading-skills) ·
[claude-market-data-skills](https://github.com/Viprasol-Tech/claude-market-data-skills) ·
[claude-broker-api-skills](https://github.com/Viprasol-Tech/claude-broker-api-skills) ·
[claude-prediction-market-skills](https://github.com/Viprasol-Tech/claude-prediction-market-skills) ·
[claude-options-trading-skills](https://github.com/Viprasol-Tech/claude-options-trading-skills) ·
[claude-prop-firm-skills](https://github.com/Viprasol-Tech/claude-prop-firm-skills) ·
[claude-fintech-skills](https://github.com/Viprasol-Tech/claude-fintech-skills) ·
[claude-india-stack-skills](https://github.com/Viprasol-Tech/claude-india-stack-skills) ·
[claude-voice-agent-skills](https://github.com/Viprasol-Tech/claude-voice-agent-skills) ·
[claude-telegram-bot-skills](https://github.com/Viprasol-Tech/claude-telegram-bot-skills) ·
[claude-whatsapp-business-skills](https://github.com/Viprasol-Tech/claude-whatsapp-business-skills) ·
[claude-video-editing-skills](https://github.com/Viprasol-Tech/claude-video-editing-skills) ·
[claude-audio-editing-skills](https://github.com/Viprasol-Tech/claude-audio-editing-skills).

## 📬 Contact — Viprasol Tech Private Limited

Need a trading bot, a strategy audit or an exchange integration built? We build them.

- 🌐 Website: [viprasol.com](https://viprasol.com)
- ✉️ Email: [support@viprasol.com](mailto:support@viprasol.com)
- 💬 Telegram: [t.me/viprasol_help](https://t.me/viprasol_help) · 📱 WhatsApp: +91 96336 52112
- 🐙 GitHub: [@Viprasol-Tech](https://github.com/Viprasol-Tech) · 💼 [LinkedIn](https://www.linkedin.com/in/viprasol/) · 𝕏 [@viprasol](https://twitter.com/viprasol)

## License

[MIT](LICENSE) © 2026 Viprasol Tech Private Limited
