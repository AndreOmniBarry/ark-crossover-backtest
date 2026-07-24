# BTC/USDT MA Crossover Backtest — Ark take-home

## How to run
```
pip install pandas numpy matplotlib
python run_all.py
```
Outputs land in `output/`: two charts (`strategy_1h.png`, `strategy_4h.png`),
two trade logs (`trade_log_1h.csv`, `trade_log_4h.csv`), two event logs
(`events_1h.csv`, `events_4h.csv`), and a `comparison_summary.csv`.

## Approach

**Signal.** Simple MA crossover: long when the fast MA (20) is above the
slow MA (50), flat otherwise. I used the same lengths on both timeframes
on purpose, rather than re-tuning per dataset — the point of the exercise
is to see how the *same* strategy behaves differently on 1h vs 4h, and
re-tuning would muddy that comparison.

**No lookahead.** Signals are computed from a candle's close, but the
resulting position only takes effect from the *next* candle onward
(`shift(1)`). You can't have acted on a signal before you could have
known it — this is the single easiest place to accidentally cheat in a
backtest, so it gets its own explicit step in `generate_signals`.

**Baseline.** Buy-and-hold BTC over the same period, computed the same
way (cumulative product of returns) so the comparison is apples-to-apples.

**Risk.** Max drawdown and annualised volatility, both for the strategy
and the buy-and-hold baseline, plus Sharpe ratio. Return alone is
meaningless without knowing what it cost to sit through — a strategy that
matches buy-and-hold's return with half the drawdown is doing something
useful even if the headline number looks similar.

**Timeframe contrast.** Made explicit in `run_all.py`'s printed summary
rather than left for the reader to infer from two separate CSVs — the
brief asks to "surface that difference explicitly," so I did that
literally, with a short explanation of the mechanism (same MA length =
very different real-time window depending on candle size).

## Trade log
One row per entry→exit round trip: entry/exit time & price, bars held,
return %, and a win/loss flag. Kept it flat and CSV-exportable rather than
richer/nested, because "easy to inspect and share" was the explicit ask —
a flat table opens cleanly in Excel/Sheets for a non-technical reviewer.

## Notification system
`notifications.py` — a `Notifier` class with a single `emit()` seam.
Right now that seam prints/appends to a log; swapping in a real Slack
webhook is a one-line change inside `emit()`, which was the design intent
("as if you were going to wire it up to Slack tomorrow").

Four event types, each picked because they answer a different question a
human overseeing this strategy would ask:
- `SIGNAL_CHANGE` (info) — "did the position just change?"
- `TRADE_COMPLETE` (info) — "how did that last trade do?"
- `DRAWDOWN_BREACH` (critical) — "is this actually losing more than
  expected right now?" — edge-triggered so it doesn't spam on every
  candle while still in a drawdown.
- `VOL_SPIKE` (warning) — "has the market regime changed under the
  strategy's feet?" — an early warning that trend-following assumptions
  may currently be violated, before that shows up in returns.

Severity levels exist so a real integration could route info-level noise
to a quiet channel and reserve pings/pages for warning/critical.

## Known tradeoffs / what I'd do differently with more time
- **No transaction costs or slippage.** Real crossover strategies churn
  fees, especially on 1h — the reported 1h "edge" over buy-and-hold is
  almost certainly smaller (or negative) once realistic fees are applied.
  I'd add a per-trade cost parameter next.
- **Fixed (20, 50) MA lengths** were a judgment call, not the result of
  parameter search — I deliberately didn't grid-search/optimize them,
  since doing so on the same data you evaluate on is a good way to
  overfit and get a number that won't hold up live.
- **No position sizing** — this is fully in-or-out, not scaled by
  confidence or volatility. A vol-scaled position size would likely
  smooth the drawdowns further at the cost of returns.
- **Volatility spike detection** uses a rolling/baseline ratio that's a
  reasonable first pass but not rigorously validated — I'd want to
  backtest the alert threshold itself against known volatile periods if
  this were going further than a simulation.

## Note on the data
`data/BTCUSDT_1h.csv` and `data/BTCUSDT_4h.csv` are the provided Binance
exports (Jan 1 – Jul 16 2026, 4,728 hourly / 1,182 4-hourly candles).
Standard Binance kline schema: `open_time, open, high, low, close, volume,
close_time, quote_volume, trades, taker_buy_base_volume,
taker_buy_quote_volume, ignore` — only the first six columns are used;
the rest (trade count, taker buy volumes) weren't needed for a
price-based MA crossover, but are left in the raw files in case future
iterations want to condition signals on volume/order-flow, e.g. requiring
a minimum trade count or taker-buy ratio before acting on a crossover.

Over this period BTC drew down materially (buy & hold ≈ -27% by Jul 16
2026 across both timeframes). The 1h strategy actually finished slightly
positive (+2.3%) with a much shallower max drawdown (-12% vs -40% for
holding) — in this window, sitting out of the market during the worst of
the decline mattered more than capturing the earlier upside. The 4h
version reduced drawdown too (-20% vs -40%) but didn't quite get back to
breakeven, consistent with it reacting more slowly to the initial top.
