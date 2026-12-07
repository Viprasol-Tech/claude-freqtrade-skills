---
name: freqai
description: Set up and debug FreqAI, Freqtrade's machine-learning module (2026.11) - the freqai config block (identifier, train_period_days, backtest_period_days, live_retrain_hours, feature_parameters with include_timeframes, include_corr_pairlist, label_period_candles, indicator_periods_candles), the strategy methods (feature_engineering_expand_all / expand_basic / standard, set_freqai_targets, self.freqai.start in populate_indicators), % feature and & target prefixes, do_predict and DI_values, outlier removal, --freqaimodel and the built-in LightGBM / XGBoost / PyTorch / reinforcement-learning models (CatBoost removed), backtesting data needs, hyperopt limits, and the safety rules (no untrusted model files, no dynamic VolumePairList). Use when someone builds an ML strategy with FreqAI, gets FreqAI errors, or asks why FreqAI backtests and live runs differ.
---

# FreqAI

FreqAI trains a model per pair on your features and labels, predicts on each
new candle, and retrains on a sliding window while the bot runs. It is a
framework for experiments, not a profitable model: the bundled example
strategy is "not designed to be run in production". Facts checked 7 December
2026 against the Freqtrade 2026.11 docs and source; sources in
`reference.md`.

## Install and run

```bash
docker pull freqtradeorg/freqtrade:stable_freqai        # _freqaitorch (PyTorch), _freqairl (RL)
# native: pip install -e .[freqai]   (RL: .[freqai_rl], not on Intel macOS)
freqtrade trade --config config.json --strategy MyFreqaiStrategy --freqaimodel LightGBMRegressor
```

Built-in models (`--freqaimodel`): LightGBMRegressor, LightGBMClassifier,
LightGBMRegressorMultiTarget, LightGBMClassifierMultiTarget, XGBoostRegressor,
XGBoostClassifier, XGBoostRFRegressor, XGBoostRFClassifier,
XGBoostRegressorMultiTarget, SKLearnRandomForestClassifier,
PyTorchMLPRegressor, PyTorchMLPClassifier, PyTorchTransformerRegressor,
ReinforcementLearner, ReinforcementLearner_multiproc. CatBoost models were
removed in 2025.12. Your own models go in `user_data/freqaimodels/`.

## Config

```json
"freqai": {
  "enabled": true,
  "identifier": "lgbm-v1",
  "purge_old_models": 2,
  "train_period_days": 30,
  "backtest_period_days": 7,
  "live_retrain_hours": 0,
  "feature_parameters": {
    "include_timeframes": ["5m", "15m", "1h"],
    "include_corr_pairlist": ["BTC/USDT", "ETH/USDT"],
    "label_period_candles": 24,
    "include_shifted_candles": 2,
    "indicator_periods_candles": [10, 20],
    "DI_threshold": 0.9
  },
  "data_split_parameters": {"test_size": 0.25}
}
```

- Required: `enabled`, `identifier`, `train_period_days`, `backtest_period_days`.
- Same `identifier` = reuse saved models (fast restarts and backtests);
  change it when features or labels change.
- `live_retrain_hours: 0` retrains as often as possible.

## Strategy

```python
class MyFreqaiStrategy(IStrategy):
    timeframe = "5m"
    startup_candle_count = 40          # TA-Lib may need ~2x the longest period

    def feature_engineering_expand_all(self, dataframe, period, metadata, **kwargs):
        dataframe["%-rsi-period"] = ta.RSI(dataframe, timeperiod=period)
        dataframe["%-roc-period"] = ta.ROC(dataframe, timeperiod=period)
        return dataframe               # repeated per period, timeframe, shift and corr pair

    def feature_engineering_expand_basic(self, dataframe, metadata, **kwargs):
        dataframe["%-pct-change"] = dataframe["close"].pct_change()
        return dataframe               # per timeframe, shift and corr pair (no periods)

    def feature_engineering_standard(self, dataframe, metadata, **kwargs):
        dataframe["%-hour_of_day"] = dataframe["date"].dt.hour
        return dataframe               # once, on the base timeframe

    def set_freqai_targets(self, dataframe, metadata, **kwargs):
        n = self.freqai_info["feature_parameters"]["label_period_candles"]
        dataframe["&-s_close"] = dataframe["close"].shift(-n).rolling(n).mean() / dataframe["close"] - 1
        return dataframe               # labels may look ahead: that is what they predict

    def populate_indicators(self, dataframe, metadata):
        return self.freqai.start(dataframe, metadata, self)   # only here

    def populate_entry_trend(self, df, metadata):
        df.loc[(df["do_predict"] == 1) & (df["&-s_close"] > 0.01), ["enter_long", "enter_tag"]] = (1, "ml_long")
        return df

    def populate_exit_trend(self, df, metadata):
        df.loc[(df["do_predict"] == 1) & (df["&-s_close"] < 0), "exit_long"] = 1
        return df
```

- `%` marks features (`%%` also returns the column to the strategy for
  plotting); `&` marks targets. Features created in `populate_indicators`
  instead of the `feature_engineering_*` methods break dry and live runs.
- **Features must not look ahead**; only `set_freqai_targets` may. In
  backtests features are computed once over the whole range, so a
  `shift(-1)` feature inflates results exactly like in a normal strategy.
  lookahead-analysis flags FreqAI targets as biased: that one is a false
  positive.
- Classifier targets must be strings (`"up"`, `"down"`).

## Prediction columns

| Column | Meaning |
|---|---|
| `&-s_close` (your target names) | prediction; `&*_mean` / `&*_std` give the training label statistics |
| `do_predict` | 1 = usable; each outlier detector that flags the candle (DI, SVM, DBSCAN) subtracts 1, so 0, -1 or -2; 2 = model expired (`expiration_hours`) |
| `DI_values` | how far the candle is from the training data (with `DI_threshold` > 0) |

Always gate entries on `do_predict == 1`. Outlier tools: `DI_threshold`,
`use_SVM_to_remove_outliers`, `use_DBSCAN_to_remove_outliers`,
`principal_component_analysis`, `noise_standard_deviation`. The default
pipeline scales features to -1..1 and drops constant ones.

## Backtesting and hyperopt

- Download data that covers `train_period_days` plus startup **before** your
  `--timerange` start (for 30 training days, start the download a month
  earlier).
- The backtest trains a new model every `backtest_period_days`, which is slow;
  keep the identifier to reuse models, or use
  `--freqai-backtest-live-models` to replay the predictions saved during a
  dry-run.
- Hyperopt can tune entry and exit thresholds (for example a DI or
  prediction cut-off), not features or targets, and does not support
  `--analyze-per-epoch`.

## Pitfalls

- Do not combine with a dynamic VolumePairList: pairs added later have no
  model. A fixed list, ShufflePairList or a constant-size VolumePairList works.
- Loading model files from anyone else is unsafe (PyTorch models load with
  `weights_only=False`, which can run code).
- `continual_learning` retrains from the last model and overfits easily.
- Reinforcement learning (`ReinforcementLearner`, `rl_config`, your own
  `calculate_reward()`) trains in an environment much simpler than the
  backtester; judge it only by backtests and dry-run.
