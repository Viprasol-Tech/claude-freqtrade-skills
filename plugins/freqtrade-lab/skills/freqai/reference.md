# Sources (Freqtrade 2026.11, checked 7 December 2026)

- FreqAI introduction, install, pitfalls (pairlists): https://www.freqtrade.io/en/stable/freqai/
- Configuration and strategy methods, prediction columns (`do_predict`, `&*_mean/std`), startup candles, model loading security: https://www.freqtrade.io/en/stable/freqai-configuration/
- Parameter table: https://www.freqtrade.io/en/stable/freqai-parameter-table/
- Feature engineering and outlier detection (DI, SVM, DBSCAN, pipeline): https://www.freqtrade.io/en/stable/freqai-feature-engineering/
- Running, backtesting data needs, hyperopt limits, live models: https://www.freqtrade.io/en/stable/freqai-running/
- Reinforcement learning: https://www.freqtrade.io/en/stable/freqai-reinforcement-learning/
- Deprecated (CatBoost removed 2025.12): https://www.freqtrade.io/en/stable/deprecated/
- Source: `freqtrade/templates/FreqaiExampleStrategy.py`, `freqtrade/freqai/prediction_models/`: https://github.com/freqtrade/freqtrade/tree/2026.11

freqai.md still mentions CatBoost install notes; the models themselves are gone
from 2025.12.
