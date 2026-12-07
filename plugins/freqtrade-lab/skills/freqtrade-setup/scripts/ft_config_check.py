#!/usr/bin/env python3
"""Check a Freqtrade config for settings Freqtrade rejects and for unsafe live setups.

Part of claude-freqtrade-skills by Viprasol Tech Private Limited.

Usage:
  python ft_config_check.py user_data/config.json
  python ft_config_check.py config.json config-private.json    # merged like repeated --config
  python ft_config_check.py config.json --no-env               # ignore FREQTRADE__* variables
  python ft_config_check.py --self-test

Reads the files like Freqtrade 2026.11 does: `//` and `/* */` comments and
trailing commas are allowed, `add_config_files` are merged (the including
file wins), later files override earlier ones, and FREQTRADE__SECTION__KEY
environment variables override everything. Secret values are never printed:
only the names of the settings that hold them.

ERROR lines are settings Freqtrade refuses to start with or that expose the
bot; WARN lines are risky choices. Exit code: 0 clean or warnings only,
1 errors, 2 unreadable input. The checks mirror freqtrade/configuration/
config_validation.py and deprecated_settings.py plus the security notes in
rest-api.md, configuration.md and exchanges.md.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

DOC_SAMPLE_SECRETS = {"SuperSecret1!", "somethingRandomSomethingRandom123", "sercet_Ws_t0ken",
                      "hZ-y58LXyX_HZ8O1cJzVyN6ePWrLpNQv4Q", "Freqtrader"}
_CCXT_KEYS = ("apiKey", "api_key", "secret", "uid", "accountId", "account_id", "login", "password", "twofa",
              "privateKey", "private_key", "walletAddress", "wallet_address", "token")
SENSITIVE = [  # mirrors _SENSITIVE_KEYS in freqtrade/configuration/config_secrets.py (chat_id left out)
    *(f"exchange.{k}" for k in ("key", "api_key", "apiKey", "secret", "password", "uid", "account_id", "accountId",
                                "wallet_address", "walletAddress", "private_key", "privateKey")),
    "telegram.token", "discord.webhook_url", "webhook.url", "coingecko.api_key",
    *(f"exchange.{s}.{k}" for s in ("ccxt_config", "ccxt_sync_config", "ccxt_async_config") for k in _CCXT_KEYS),
]
EXCHANGE_KEY_NAMES = ("key", "api_key", "apiKey", "private_key", "privateKey")
ISOLATED_ONLY = {"bybit", "bitget", "gate", "krakenfutures", "okx", "myokx", "okxus"}    # exchange-features.md
# exchanges whose Freqtrade class enables stoploss_on_exchange (freqtrade/exchange/*.py _ft_has);
# anything else makes Freqtrade refuse to start with stoploss_on_exchange: true
SPOT_STOP = {"binance", "binanceus", "bingx", "bitget", "gate", "gateeu", "htx", "kraken", "kucoin", "okx", "myokx",
             "okxus"}
FUTURES_STOP = {"binance", "binanceusdm", "bitget", "bybit", "gate", "hyperliquid", "krakenfutures", "okx", "myokx",
                "okxus"}
MAX_INCLUDE_DEPTH = 5                                    # load_config.py: deeper add_config_files -> "Config loop"
REQUIRED_ORDER_TYPES = ("entry", "exit", "stoploss", "stoploss_on_exchange")
OLD_ORDER_TYPES = {"buy": "entry", "sell": "exit", "emergencysell": "emergency_exit", "forcesell": "force_exit",
                   "forcebuy": "force_entry", "emergencyexit": "emergency_exit", "forceexit": "force_exit",
                   "forceentry": "force_entry"}
ROOT_RENAMES = {"use_sell_signal": "use_exit_signal", "sell_profit_only": "exit_profit_only",
                "sell_profit_offset": "exit_profit_offset", "ignore_roi_if_buy_signal": "ignore_roi_if_entry_signal",
                "forcebuy_enable": "force_entry_enable"}


def strip_jsonc(text: str) -> str:
    """Remove // and /* */ comments outside strings and trailing commas before } or ]."""
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
        elif c == '"':
            in_str = True
            out.append(c)
            i += 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            if j < 0:
                raise ValueError("unterminated /* comment")
            i = j + 2
        else:
            out.append(c)
            i += 1
    s = "".join(out)
    res, in_str, k = [], False, 0
    while k < len(s):                                    # drop commas followed only by whitespace then } or ]
        c = s[k]
        if in_str:
            res.append(c)
            if c == "\\" and k + 1 < len(s):
                res.append(s[k + 1])
                k += 2
                continue
            in_str = c != '"'
        elif c == '"':
            in_str = True
            res.append(c)
        elif c == ",":
            j = k + 1
            while j < len(s) and s[j] in " \t\r\n":
                j += 1
            if j < len(s) and s[j] in "}]":
                k += 1
                continue
            res.append(c)
        else:
            res.append(c)
        k += 1
    return "".join(res)


def deep_merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_file(path: Path, seen: tuple = ()) -> dict:
    rp = path.resolve()
    if rp in seen or len(seen) > MAX_INCLUDE_DEPTH:
        raise ValueError(f"add_config_files loop or nesting deeper than {MAX_INCLUDE_DEPTH} at {path} "
                         "(Freqtrade: 'Config loop detected')")
    cfg = json.loads(strip_jsonc(path.read_text(encoding="utf-8-sig")))
    if not isinstance(cfg, dict):
        raise TypeError(f"{path}: top level must be a JSON object")
    extra = cfg.pop("add_config_files", []) or []
    if not isinstance(extra, list):
        raise TypeError(f"{path}: add_config_files must be a list")
    merged: dict = {}
    for name in extra:
        merged = deep_merge(merged, load_file(path.parent / str(name), (*seen, rp)))
    return deep_merge(merged, cfg)                       # the including file wins


def env_typed(val: str):
    """Freqtrade's _get_var_typed: int, float, t/true/f/false (any case), a JSON list, else the string."""
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        pass
    if val.lower() in ("t", "true"):
        return True
    if val.lower() in ("f", "false"):
        return False
    try:
        parsed = json.loads(val)
    except ValueError:
        return val
    return parsed if isinstance(parsed, list) else val


def env_overlay(env: dict) -> tuple[dict, list]:
    """FREQTRADE__SECTION__KEY -> nested dict, as freqtrade/configuration/environment_vars.py builds it."""
    over: dict = {}
    names = []
    for name, raw in sorted(env.items()):
        if not name.startswith("FREQTRADE__"):          # case-sensitive prefix, like Freqtrade
            continue
        parts = name[len("FREQTRADE__"):].split("__")
        lower = [x.lower() for x in parts]
        keep_case = lower[0] == "exchange" and any(c in lower for c in ("ccxt_config", "ccxt_sync_config",
                                                                        "ccxt_async_config"))
        last = parts[-1]
        value = raw if last in ("CHAT_ID", "PASSWORD") else env_typed(raw)
        node: dict = {(last if keep_case else last.lower()): value}
        for k in reversed(lower[:-1]):
            node = {k: node}
        over = deep_merge(over, node)
        names.append(name)
    return over, names


def real_secret(v) -> bool:
    """A filled-in value, not empty or a docs placeholder such as your_exchange_key / <token>."""
    if not isinstance(v, str) or not v.strip():
        return bool(v) and not isinstance(v, str)
    s = v.strip().lower()
    return not (s.startswith(("your", "<", "change", "xxx")) or s in ("key", "secret", "token", "none", "null"))


def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def dig(cfg: dict, path: str):
    node = cfg
    for part in path.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(part)
    return node


def mask_db(url: str) -> str:
    """Hide the password in a database URL, like freqtrade.misc.parse_db_uri_for_logging."""
    try:
        parts = urlsplit(url)
        if parts.password is None:
            return url
        return url.replace(f":{parts.password}@", ":***@", 1)
    except ValueError:
        return "<db_url>"


def check(cfg: dict, env_names: list | None = None, file_cfg: dict | None = None) -> tuple[list, list, list]:
    errors, warns, info = [], [], []
    env_names = env_names or []
    ex = cfg.get("exchange") if isinstance(cfg.get("exchange"), dict) else {}
    if "exchange" in cfg and not isinstance(cfg["exchange"], dict):
        errors.append('exchange must be an object, e.g. {"name": "binance", ...}')
    futures = cfg.get("trading_mode", "spot") != "spot"
    dry = cfg.get("dry_run", True) is not False
    mode_word = "futures" if futures else "spot"

    # renamed / removed settings (deprecated_settings.py, config_validation.py)
    if "protections" in cfg:
        errors.append("protections: no longer allowed in the config; define them in the strategy "
                      "(a `protections` property)")
    if "ticker_interval" in cfg:
        errors.append("ticker_interval: renamed to timeframe")
    expm = cfg.get("experimental") if isinstance(cfg.get("experimental"), dict) else {}
    for old in ("use_sell_signal", "sell_profit_only", "ignore_roi_if_buy_signal"):
        if old in expm:
            errors.append(f"experimental.{old}: removed; use the top-level {ROOT_RENAMES[old]}")
    for old, new in (("bid_strategy", "entry_pricing"), ("ask_strategy", "exit_pricing")):
        if old in cfg:
            (errors if futures else warns).append(f"{old}: renamed to {new}" + ("" if futures else " (spot still loads it)"))
    for old, new in ROOT_RENAMES.items():
        if old in cfg:
            warns.append(f"{old}: renamed to {new}")
    for section, mapping in (("order_types", OLD_ORDER_TYPES), ("unfilledtimeout", {"buy": "entry", "sell": "exit"}),
                             ("order_time_in_force", {"buy": "entry", "sell": "exit"})):
        sec = cfg.get(section) if isinstance(cfg.get(section), dict) else {}
        for old, new in mapping.items():
            if old in sec:
                (errors if futures else warns).append(
                    f"{section}.{old}: renamed to {section}.{new}" + (" (required for futures)" if futures else ""))

    # stake and trade count
    stake, mot = cfg.get("stake_amount"), cfg.get("max_open_trades")
    if stake == "unlimited" and mot in (-1, float("inf")):
        errors.append("stake_amount 'unlimited' and max_open_trades -1 cannot both be unlimited")
    if stake is not None and stake != "unlimited" and not (num(stake) and stake > 0):
        errors.append(f"stake_amount must be a positive number or \"unlimited\", got {stake!r}")
    wallet, ratio = num(cfg.get("dry_run_wallet", 1000)), num(cfg.get("tradable_balance_ratio", 0.99))
    if dry and num(stake) and num(mot) and mot > 0 and wallet and ratio and stake * mot > wallet * ratio:
        warns.append(f"stake_amount {stake} x max_open_trades {mot} = {stake * mot:g} is more than the "
                     f"tradable dry-run wallet ({wallet:g} x {ratio:g}); later trades will be refused or smaller")

    # stoploss / trailing (config values override the strategy)
    sl = cfg.get("stoploss")
    if sl is not None and (num(sl) is None or sl >= 0):
        errors.append(f"stoploss {sl!r}: must be negative, e.g. -0.10 (0 is refused)")
    if cfg.get("trailing_stop") is True:
        tpos, toff = num(cfg.get("trailing_stop_positive", 0)) or 0, num(cfg.get("trailing_stop_positive_offset", 0)) or 0
        if cfg.get("trailing_only_offset_is_reached") and tpos == 0:
            errors.append("trailing_only_offset_is_reached needs trailing_stop_positive (and an offset above it)")
        if tpos > 0 and 0 < toff <= tpos:
            errors.append("trailing_stop_positive_offset must be greater than trailing_stop_positive")
        if "trailing_stop_positive" in cfg and tpos == 0:
            errors.append("trailing_stop_positive must not be 0")

    # pricing with market orders
    ot = cfg.get("order_types") if isinstance(cfg.get("order_types"), dict) else {}
    ep = cfg.get("entry_pricing") if isinstance(cfg.get("entry_pricing"), dict) else {}
    xp = cfg.get("exit_pricing") if isinstance(cfg.get("exit_pricing"), dict) else {}
    if ot.get("entry") == "market" and ep.get("price_side") not in ("ask", "other"):
        errors.append('order_types.entry is "market": entry_pricing.price_side must be "other"')
    if ot.get("exit") == "market" and xp.get("price_side") not in ("bid", "other"):
        errors.append('order_types.exit is "market": exit_pricing.price_side must be "other"')

    # pairs
    pls = cfg.get("pairlists") if isinstance(cfg.get("pairlists"), list) else [{"method": "StaticPairList"}]
    wl = ex.get("pair_whitelist") or []
    if any(isinstance(p, dict) and p.get("method") == "StaticPairList" for p in pls) and not wl:
        errors.append("StaticPairList needs exchange.pair_whitelist")
    for pair in wl if isinstance(wl, list) else []:
        if not isinstance(pair, str) or "/" not in pair:
            errors.append(f"pair {pair!r}: use BASE/QUOTE, e.g. BTC/USDT")
        elif futures and ":" not in pair and not any(ch in pair for ch in "*.[("):
            errors.append(f"pair {pair}: futures pairs are BASE/QUOTE:SETTLE, e.g. {pair}:{pair.split('/')[1]}")
        elif not futures and ":" in pair:
            errors.append(f"pair {pair}: ':SETTLE' pairs are futures; set trading_mode futures or drop the suffix")

    if ot:
        missing = [k for k in REQUIRED_ORDER_TYPES if k not in ot]
        if missing:
            errors.append(f"order_types replaces the whole default dict and must include {', '.join(missing)}")
    name = str(ex.get("name", "")).lower()
    if futures and cfg.get("margin_mode") == "cross" and name in ISOLATED_ONLY:
        errors.append(f"{name} futures support isolated margin only in Freqtrade")
    if futures and name == "binance" and ep.get("use_order_book") is False:
        errors.append("binance futures has no ticker: entry_pricing.use_order_book must stay true")
    if futures and name == "kraken":
        errors.append("the kraken exchange is spot only in Freqtrade; Kraken futures uses the name krakenfutures")
    stop_ok = name in (FUTURES_STOP if futures else SPOT_STOP)
    if ot.get("stoploss_on_exchange") is True and name and not stop_ok:
        errors.append(f"stoploss_on_exchange is not supported for {name} {mode_word} in Freqtrade: "
                      "it refuses to start (set it to false; the stop then only runs while the bot runs)")

    # futures
    if futures and cfg.get("margin_mode") not in ("isolated", "cross"):
        errors.append(f"trading_mode {cfg.get('trading_mode')}: set margin_mode to \"isolated\" or \"cross\"")
    if ex.get("demo_trading") is True and dry:
        errors.append("exchange.demo_trading cannot be combined with dry_run")

    # secrets in files (file_cfg = before environment overrides)
    for path in SENSITIVE:
        if not real_secret(dig(file_cfg if file_cfg is not None else cfg, path)):
            continue
        var = "FREQTRADE__" + path.replace(".", "__").upper()
        if path.startswith(("api_server.", "webhook.", "discord.")):
            continue                                     # api_server checked below; URLs are often meant to be in config
        also = " (also set in the environment, which wins: delete the file copy)" if var in env_names else ""
        warns.append(f"{path} is stored in the config file{also}: use {var} or a private config kept out of git")

    # REST API / FreqUI
    api = cfg.get("api_server") if isinstance(cfg.get("api_server"), dict) else {}
    if api.get("enabled"):
        ip = api.get("listen_ip_address", "127.0.0.1")
        for field in ("password", "jwt_secret_key", "ws_token"):
            val = api.get(field)
            if isinstance(val, str) and val in DOC_SAMPLE_SECRETS:
                errors.append(f"api_server.{field} is the example value from the docs: replace it with a random secret")
        if not api.get("password"):
            errors.append("api_server is enabled without a password")
        elif isinstance(api.get("password"), str) and len(api["password"]) < 12:
            warns.append("api_server.password is shorter than 12 characters")
        jwt = api.get("jwt_secret_key")
        if not jwt:
            errors.append("api_server.jwt_secret_key is not set: Freqtrade then uses the public schema default, so "
                          "anyone can forge login tokens; set 32+ random characters")
        elif isinstance(jwt, str) and len(jwt) < 32:
            errors.append("api_server.jwt_secret_key is short: use 32+ random characters "
                         "(python -c \"import secrets; print(secrets.token_hex(32))\")")
        if ip not in ("127.0.0.1", "localhost", "::1"):
            warns.append(f"api_server.listen_ip_address is {ip}: outside Docker, bind 127.0.0.1 and reach it through "
                         "an SSH tunnel or VPN; in Docker publish the port as \"127.0.0.1:8080:8080\"")
        cors = api.get("CORS_origins") or []
        if not isinstance(cors, list):
            errors.append("api_server.CORS_origins must be a list of origins")
        elif "*" in cors:
            warns.append("api_server.CORS_origins contains \"*\": list your FreqUI origin instead")
        if api.get("enable_openapi") and ip not in ("127.0.0.1", "localhost", "::1"):
            warns.append("api_server.enable_openapi is on while listening on a public interface")

    # live trading
    if not dry:
        info.append(f"LIVE {mode_word} trading: orders use real money")
        if not any(real_secret(ex.get(k)) for k in EXCHANGE_KEY_NAMES):
            warns.append("dry_run is false but no exchange key is set in the files or FREQTRADE__EXCHANGE__* variables")
        if not stop_ok:
            pass
        elif ot and ot.get("stoploss_on_exchange") is not True:
            warns.append("order_types.stoploss_on_exchange is not true: while the bot is down nothing protects open "
                         "trades (supported on most exchanges, see exchanges.md)")
        elif not ot:
            warns.append("no order_types: stoploss_on_exchange defaults to false; stops only fire while the bot runs")
        db = str(cfg.get("db_url", ""))
        if "dryrun" in db:
            warns.append(f"db_url {mask_db(db)!r} looks like a dry-run database: keep live and dry-run trades apart")
        info.append("a --db-url on the command line (the Docker compose file sets one) overrides db_url: "
                    "give live and dry-run different files")
        if cfg.get("initial_state") is None:
            warns.append("initial_state is not set: the bot starts stopped until /start (new-config writes \"running\")")
        if num(stake) and num(mot) and mot > 0:
            info.append(f"maximum committed stake: {stake * mot:g} {cfg.get('stake_currency', '')}".rstrip())
        if futures and cfg.get("margin_mode") == "cross":
            warns.append("margin_mode cross: one liquidation can take the whole futures balance; most Freqtrade "
                         "exchanges support isolated (see leverage.md)")
    elif "db_url" in cfg and "dryrun" not in str(cfg["db_url"]) and "memory" not in str(cfg["db_url"]):
        warns.append(f"dry_run is true but db_url {mask_db(str(cfg['db_url']))!r} looks like a live database")
    return errors, warns, info


GOOD = """{
  // comments and trailing commas are allowed, like Freqtrade
  "max_open_trades": 3,
  "stake_currency": "USDT",
  "stake_amount": 100,
  "dry_run": true,
  "dry_run_wallet": 1000,
  "trading_mode": "futures",
  "margin_mode": "isolated",
  "timeframe": "5m",
  "exchange": {"name": "binance", "key": "", "secret": "", "pair_whitelist": ["BTC/USDT:USDT", "ETH/USDT:USDT",]},
  "pairlists": [{"method": "StaticPairList"}],
  "order_types": {"entry": "limit", "exit": "limit", "stoploss": "market", "stoploss_on_exchange": true},
  /* api on localhost only */
  "api_server": {"enabled": true, "listen_ip_address": "127.0.0.1", "listen_port": 8080,
                 "username": "me", "password": "a-long-random-pass-91",
                 "jwt_secret_key": "8f1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c0d1e2f3a", "CORS_origins": []},
}"""

BAD = {
    "max_open_trades": -1, "stake_amount": "unlimited", "dry_run": False, "trading_mode": "futures",
    "stoploss": 0, "protections": [{"method": "CooldownPeriod"}], "ask_strategy": {"price_side": "bid"},
    "use_sell_signal": True, "order_types": {"buy": "market", "sell": "limit", "entry": "market"},
    "entry_pricing": {"price_side": "same"},
    "exchange": {"name": "binance", "key": "Kq7Zx9Wv", "secret": "Sz8Lm2Rt", "pair_whitelist": ["BTC/USDT"]},
    "pairlists": [{"method": "StaticPairList"}],
    "telegram": {"enabled": True, "token": "123:abc", "chat_id": "1"},
    "api_server": {"enabled": True, "listen_ip_address": "0.0.0.0", "password": "SuperSecret1!",
                   "jwt_secret_key": "somethingRandomSomethingRandom123", "CORS_origins": ["*"]},
    "trailing_stop": True, "trailing_stop_positive": 0.02, "trailing_stop_positive_offset": 0.01,
}


def self_test() -> None:
    import tempfile

    cfg = json.loads(strip_jsonc(GOOD))
    assert cfg["exchange"]["pair_whitelist"][1] == "ETH/USDT:USDT"
    assert strip_jsonc('{"u": "http://x//y", "s": "a /* b */ c"}') == '{"u": "http://x//y", "s": "a /* b */ c"}'
    assert json.loads(strip_jsonc('{"a": "x\\\\", // c\n "b": [1,]}')) == {"a": "x\\", "b": [1]}
    e, w, i = check(cfg)
    assert not e and not w, (e, w)
    e, w, i = check(BAD)
    text = "\n".join(e + w + i)
    for needle in ("cannot both be unlimited", "stoploss 0", "protections:", "ask_strategy: renamed",
                   "order_types.buy: renamed", "price_side must be \"other\"", "futures pairs are BASE/QUOTE:SETTLE",
                   "margin_mode", "api_server.password is the example", "api_server.jwt_secret_key is the example",
                   "trailing_stop_positive_offset must be greater", "LIVE futures"):
        assert any(needle in x for x in e + i), needle
    for needle in ("exchange.key is stored", "telegram.token is stored", "listen_ip_address is 0.0.0.0",
                   "CORS_origins", "use_sell_signal: renamed", "stoploss_on_exchange"):
        assert any(needle in x for x in w), needle
    e5, _, _ = check({"dry_run": True, "trading_mode": "futures", "margin_mode": "cross",
                        "exchange": {"name": "okx", "pair_whitelist": ["BTC/USDT:USDT"]}, "order_types": {"entry": "limit"},
                        "api_server": {"enabled": True, "password": "long-enough-pass-1", "jwt_secret_key": "short"}})
    for needle in ("isolated margin only", "must include exit, stoploss, stoploss_on_exchange", "jwt_secret_key is short"):
        assert any(needle in x for x in e5), (needle, e5)
    _, w6, _ = check({"dry_run": False, "initial_state": "running", "exchange": {"name": "bybit", "api_key": "Q7w"},
                        "order_types": {"entry": "limit", "exit": "limit", "stoploss": "market", "stoploss_on_exchange": False}})
    assert not any("stoploss_on_exchange" in x or "no exchange key" in x for x in w6), w6
    assert any("exchange.api_key is stored" in x for x in w6)
    assert not real_secret("your_exchange_key") and not real_secret("") and real_secret("a8F3k")
    assert "Kq7Zx9Wv" not in text and "Sz8Lm2Rt" not in text and "123:abc" not in text   # never echoed
    spot = check({"dry_run": True, "order_types": {"buy": "limit"}, "exchange": {"pair_whitelist": ["BTC/USDT:USDT"]}})
    assert any("order_types.buy" in x for x in spot[1]) and any("are futures" in x for x in spot[0])
    # environment variables are typed exactly like freqtrade/configuration/environment_vars.py
    over, names = env_overlay({"FREQTRADE__EXCHANGE__KEY": "k", "FREQTRADE__DRY_RUN": "False", "PATH": "x",
                               "FREQTRADE__STAKE_AMOUNT": "200", "FREQTRADE__TELEGRAM__CHAT_ID": "0042",
                               "FREQTRADE__EXCHANGE__PAIR_WHITELIST": '["BTC/USDT"]', "freqtrade__x": "1",
                               "FREQTRADE__TRADABLE_BALANCE_RATIO": "0.5", "FREQTRADE__API_SERVER__ENABLED": "t",
                               "FREQTRADE__EXCHANGE__CCXT_CONFIG__apiKey": "c", "FREQTRADE__WEBHOOK__X": '{"a": 1}'})
    assert over["dry_run"] is False and over["stake_amount"] == 200 and over["tradable_balance_ratio"] == 0.5
    assert over["telegram"]["chat_id"] == "0042" and over["api_server"]["enabled"] is True
    assert over["exchange"]["pair_whitelist"] == ["BTC/USDT"] and over["exchange"]["ccxt_config"] == {"apiKey": "c"}
    assert over["webhook"]["x"] == '{"a": 1}' and "x" not in over and "freqtrade__x" not in names
    assert env_overlay({"FREQTRADE__DRY_RUN": "f"})[0] == {"dry_run": False}
    merged = deep_merge(cfg, over)
    e, w, i = check(merged, names, cfg)                  # key only in the environment: not "stored in file"
    assert not any("exchange.key is stored" in x for x in w) and any("LIVE" in x for x in i)
    e, w, i = check(merged, names, deep_merge(cfg, {"exchange": {"key": "Kz9"}}))
    assert any("exchange.key is stored in the config file (also set" in x for x in w), w
    # review fixes: jwt default, db password, exchange stop support, kraken futures, trailing, CORS, experimental
    e, w, i = check({"dry_run": True, "api_server": {"enabled": True, "password": "long-enough-pass-1",
                                                      "CORS_origins": 5}, "experimental": {"block_bad_exchanges": True},
                     "db_url": "postgresql+psycopg://ft:Hunter2Pw@db:5432/ft", "trailing_stop": True,
                     "trailing_stop_positive": 0.01})
    joined = "\n".join(e + w + i)
    assert "Hunter2Pw" not in joined and ":***@" in joined, joined
    assert any("jwt_secret_key is not set" in x for x in e) and any("CORS_origins must be a list" in x for x in e)
    assert not any("experimental" in x or "trailing" in x for x in e + w), (e, w)
    e, _, _ = check({"dry_run": True, "exchange": {"name": "bybit"}, "trailing_stop": True,
                     "trailing_only_offset_is_reached": True,
                     "order_types": {"entry": "limit", "exit": "limit", "stoploss": "limit", "stoploss_on_exchange": True}})
    assert any("not supported for bybit spot" in x for x in e) and any("trailing_only_offset" in x for x in e), e
    e, _, _ = check({"dry_run": True, "trading_mode": "futures", "margin_mode": "isolated",
                     "exchange": {"name": "kraken", "pair_whitelist": ["BTC/USD:USD"]}})
    assert any("krakenfutures" in x for x in e), e
    e, _, _ = check({"dry_run": True, "trading_mode": "futures", "margin_mode": "isolated",
                     "exchange": {"name": "bybit", "pair_whitelist": ["BTC/USDT:USDT"]},
                     "order_types": {"entry": "limit", "exit": "limit", "stoploss": "market", "stoploss_on_exchange": True}})
    assert not any("not supported" in x for x in e), e
    # add_config_files: the including file wins; imported files merge in order
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / "base.json").write_text('{"stake_amount": 10, "max_open_trades": 1, "exchange": {"name": "kraken"}}')
        (p / "priv.json").write_text('{"exchange": {"key": "zzz"}, "max_open_trades": 2}')
        (p / "main.json").write_text('{"add_config_files": ["base.json", "priv.json"], "stake_amount": 20,}')
        m = load_file(p / "main.json")
        assert m == {"stake_amount": 20, "max_open_trades": 2, "exchange": {"name": "kraken", "key": "zzz"}}, m
        (p / "loop.json").write_text('{"add_config_files": ["loop.json"]}')
        try:
            load_file(p / "loop.json")
        except ValueError:
            pass
        else:
            raise AssertionError("include loop not detected")
        for k in range(8):                                 # Freqtrade stops after 5 nested levels
            (p / f"n{k}.json").write_text(f'{{"add_config_files": ["n{k + 1}.json"]}}')
        (p / "n8.json").write_text("{}")
        try:
            load_file(p / "n0.json")
        except ValueError:
            pass
        else:
            raise AssertionError("deep nesting not refused")
    print("ft_config_check self-test passed")


def main() -> int:
    ap = argparse.ArgumentParser(description="Check Freqtrade config files (merged in order, like --config)")
    ap.add_argument("files", nargs="*", help="config files; later ones override earlier ones")
    ap.add_argument("--no-env", action="store_true", help="ignore FREQTRADE__* environment variables")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not a.files:
        ap.error("give one or more config files, or --self-test")
    try:
        cfg: dict = {}
        for f in a.files:
            cfg = deep_merge(cfg, load_file(Path(f)))
    except (OSError, UnicodeDecodeError, ValueError, TypeError, RecursionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    names: list = []
    file_cfg = cfg
    if not a.no_env:
        over, names = env_overlay(dict(os.environ))
        cfg = deep_merge(cfg, over)
        if names:
            print("using environment overrides: " + ", ".join(names))
    errors, warns, info = check(cfg, names, file_cfg)
    for m in info:
        print(f"INFO  {m}")
    for m in errors:
        print(f"ERROR {m}")
    for m in warns:
        print(f"WARN  {m}")
    if errors:
        print(f"{len(errors)} error(s), {len(warns)} warning(s)")
        return 1
    print(f"no errors, {len(warns)} warning(s). Confirm with: freqtrade show-config")
    return 0


if __name__ == "__main__":
    sys.exit(main())
