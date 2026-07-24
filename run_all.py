"""
Entry point: runs the backtest, generates charts, trade logs, and
notification events for both timeframes, then prints a side-by-side
comparison — this is the "timeframe contrast" the brief explicitly asks
for, made explicit rather than left implicit in two separate reports.
"""

import pandas as pd
from backtest import run_backtest
from visualize import plot_strategy
from notifications import run_notification_pass

FAST, SLOW = 20, 50

def main():
    df_1h, trades_1h, summary_1h = run_backtest(
        "data/BTCUSDT_1h.csv", fast=FAST, slow=SLOW, periods_per_year=24 * 365, label="1h"
    )
    df_4h, trades_4h, summary_4h = run_backtest(
        "data/BTCUSDT_4h.csv", fast=FAST, slow=SLOW, periods_per_year=6 * 365, label="4h"
    )

    trades_1h.to_csv("output/trade_log_1h.csv", index=False)
    trades_4h.to_csv("output/trade_log_4h.csv", index=False)

    plot_strategy(df_1h, "1h", "output/strategy_1h.png")
    plot_strategy(df_4h, "4h", "output/strategy_4h.png")

    notifier_1h = run_notification_pass(df_1h, "1h")
    notifier_4h = run_notification_pass(df_4h, "4h")
    notifier_1h.to_dataframe().to_csv("output/events_1h.csv", index=False)
    notifier_4h.to_dataframe().to_csv("output/events_4h.csv", index=False)

    comparison = pd.DataFrame([summary_1h, summary_4h]).set_index("timeframe")
    comparison.to_csv("output/comparison_summary.csv")

    print("=" * 70)
    print("TIMEFRAME COMPARISON")
    print("=" * 70)
    print(comparison.T.to_string())

    print("\n--- What's driving the difference ---")
    print(f"""
1h trades: {len(trades_1h)}   |   4h trades: {len(trades_4h)}

The same (20, 50) MA lengths span very different amounts of *real time*
depending on timeframe: on 1h candles that's ~20-50 hours; on 4h candles
it's ~3.3-8.3 days. So the 1h version reacts to much shorter-lived price
moves — more trades, more whipsaw in choppy/ranging periods, higher
sensitivity to noise. The 4h version filters out that noise but reacts
slower to genuine trend changes, giving up some of the move before
confirming it.

Net effect to expect: 1h should show more trades and (usually) a lower
per-trade edge because more of its signals are noise-driven; 4h should
show fewer, larger, more "real" trend-following trades with less
whipsaw, at the cost of slower reaction and giving back more of each
move before exiting.
""")

if __name__ == "__main__":
    main()
