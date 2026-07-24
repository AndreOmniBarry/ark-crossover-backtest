"""
Investor-facing visualisation of the crossover strategy.

Three panels per timeframe:
  1. Price with MAs + shaded regions showing when the strategy was in the market
  2. Equity curve: strategy vs buy & hold, log scale (so multi-year growth
     doesn't collapse the early part of the chart)
  3. Drawdown underwater chart — this is usually what actually matters to
     someone deciding whether to run a strategy with real money
"""

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd
import numpy as np


def plot_strategy(df: pd.DataFrame, label: str, out_path: str):
    fig, axes = plt.subplots(3, 1, figsize=(14, 12), sharex=True,
                              gridspec_kw={"height_ratios": [2, 2, 1]})

    ax_price, ax_equity, ax_dd = axes

    # --- Panel 1: price + MAs + in-market shading ---
    ax_price.plot(df["open_time"], df["close"], color="#333333", lw=0.8, label="Close price")
    ax_price.plot(df["open_time"], df["ma_fast"], color="#2f80ed", lw=1, label="Fast MA")
    ax_price.plot(df["open_time"], df["ma_slow"], color="#eb5757", lw=1, label="Slow MA")

    in_market = df["position"].values
    t = df["open_time"].values
    start = None
    for i in range(len(in_market)):
        if in_market[i] == 1 and start is None:
            start = t[i]
        elif in_market[i] == 0 and start is not None:
            ax_price.axvspan(start, t[i], color="#2f80ed", alpha=0.08)
            start = None
    if start is not None:
        ax_price.axvspan(start, t[-1], color="#2f80ed", alpha=0.08)

    ax_price.set_title(f"BTC/USDT ({label}) — Price, Moving Averages & Position", fontsize=12, fontweight="bold")
    ax_price.legend(loc="upper left", fontsize=9)
    ax_price.set_ylabel("Price (USDT)")

    # --- Panel 2: equity curve ---
    ax_equity.plot(df["open_time"], df["strategy_equity"], color="#2f80ed", lw=1.3, label="Strategy")
    ax_equity.plot(df["open_time"], df["buy_hold_equity"], color="#999999", lw=1.3, label="Buy & Hold")
    ax_equity.set_yscale("log")
    ax_equity.set_title("Equity Growth (log scale, starting value = 1)", fontsize=12, fontweight="bold")
    ax_equity.legend(loc="upper left", fontsize=9)
    ax_equity.set_ylabel("Equity (x initial)")

    # --- Panel 3: drawdown ---
    strat_dd = df["strategy_equity"] / df["strategy_equity"].cummax() - 1
    hold_dd = df["buy_hold_equity"] / df["buy_hold_equity"].cummax() - 1
    ax_dd.fill_between(df["open_time"], strat_dd * 100, 0, color="#2f80ed", alpha=0.4, label="Strategy")
    ax_dd.fill_between(df["open_time"], hold_dd * 100, 0, color="#999999", alpha=0.3, label="Buy & Hold")
    ax_dd.set_title("Drawdown from Peak (%)", fontsize=12, fontweight="bold")
    ax_dd.legend(loc="lower left", fontsize=9)
    ax_dd.set_ylabel("Drawdown (%)")
    ax_dd.set_xlabel("Date")

    ax_dd.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    fig.autofmt_xdate()

    plt.tight_layout()
    plt.savefig(out_path, dpi=140)
    plt.close(fig)
    print(f"Saved {out_path}")


if __name__ == "__main__":
    df_1h = pd.read_pickle("output/df_1h.pkl")
    df_4h = pd.read_pickle("output/df_4h.pkl")

    plot_strategy(df_1h, "1h", "output/strategy_1h.png")
    plot_strategy(df_4h, "4h", "output/strategy_4h.png")
