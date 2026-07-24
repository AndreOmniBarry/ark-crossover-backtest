"""
Ark Capital take-home — MA crossover backtest on BTC/USDT.

Design notes (why things are structured this way):
- Signals are computed strictly on data available *up to and including* the
  current closed candle, then acted on at the *next* candle's open. This
  avoids lookahead bias: you can't trade on a signal using the close price
  of the same candle that generated it.
- Risk is measured via max drawdown and annualised volatility, not just
  total return, because two strategies with the same return can carry very
  different pain to hold.
- Everything here is timeframe-agnostic (works on 1h and 4h alike) so the
  same code produces the "macro vs micro" comparison the brief asks for.
"""

import pandas as pd
import numpy as np


def load_candles(path: str) -> pd.DataFrame:
    """Load a Binance-style OHLCV export and normalise it."""
    df = pd.read_csv(path, parse_dates=["open_time"])
    df = df.sort_values("open_time").reset_index(drop=True)
    df = df[["open_time", "open", "high", "low", "close", "volume"]]
    return df


def add_moving_averages(df: pd.DataFrame, fast: int, slow: int) -> pd.DataFrame:
    df = df.copy()
    df["ma_fast"] = df["close"].rolling(fast).mean()
    df["ma_slow"] = df["close"].rolling(slow).mean()
    return df


def generate_signals(df: pd.DataFrame) -> pd.DataFrame:
    """
    Position of 1 = long, 0 = flat. Signal is decided using this candle's
    close (once both MAs are formed), but only takes effect starting next
    candle — that's the lookahead guard.
    """
    df = df.copy()
    raw_signal = (df["ma_fast"] > df["ma_slow"]).astype(int)
    # can't have a real signal until both MAs exist
    raw_signal[df["ma_slow"].isna()] = 0
    df["signal"] = raw_signal
    df["position"] = df["signal"].shift(1).fillna(0)  # act next candle
    return df


def compute_returns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["market_return"] = df["close"].pct_change().fillna(0)
    df["strategy_return"] = df["market_return"] * df["position"]

    df["buy_hold_equity"] = (1 + df["market_return"]).cumprod()
    df["strategy_equity"] = (1 + df["strategy_return"]).cumprod()
    return df


def extract_trades(df: pd.DataFrame) -> pd.DataFrame:
    """Build a trade log: one row per (entry -> exit) round trip."""
    trades = []
    in_position = False
    entry_idx = None

    pos = df["position"].values
    for i in range(1, len(df)):
        if pos[i] == 1 and pos[i - 1] == 0:
            in_position = True
            entry_idx = i
        elif pos[i] == 0 and pos[i - 1] == 1 and in_position:
            entry_row = df.iloc[entry_idx]
            exit_row = df.iloc[i]
            ret = exit_row["close"] / entry_row["close"] - 1
            bars_held = i - entry_idx
            trades.append({
                "entry_time": entry_row["open_time"],
                "exit_time": exit_row["open_time"],
                "entry_price": entry_row["close"],
                "exit_price": exit_row["close"],
                "bars_held": bars_held,
                "return_pct": ret * 100,
                "win": ret > 0,
            })
            in_position = False

    # close out an open trade at the end of the data for reporting purposes
    if in_position:
        entry_row = df.iloc[entry_idx]
        exit_row = df.iloc[-1]
        ret = exit_row["close"] / entry_row["close"] - 1
        trades.append({
            "entry_time": entry_row["open_time"],
            "exit_time": exit_row["open_time"],
            "entry_price": entry_row["close"],
            "exit_price": exit_row["close"],
            "bars_held": len(df) - 1 - entry_idx,
            "return_pct": ret * 100,
            "win": ret > 0,
            "still_open": True,
        })

    return pd.DataFrame(trades)


def max_drawdown(equity: pd.Series) -> float:
    running_max = equity.cummax()
    drawdown = equity / running_max - 1
    return drawdown.min()


def annualised_vol(returns: pd.Series, periods_per_year: int) -> float:
    return returns.std() * np.sqrt(periods_per_year)


def sharpe_ratio(returns: pd.Series, periods_per_year: int, rf: float = 0.0) -> float:
    excess = returns - rf / periods_per_year
    if excess.std() == 0:
        return 0.0
    return (excess.mean() / excess.std()) * np.sqrt(periods_per_year)


def summarise(df: pd.DataFrame, periods_per_year: int, label: str) -> dict:
    strat_total_return = df["strategy_equity"].iloc[-1] - 1
    hold_total_return = df["buy_hold_equity"].iloc[-1] - 1

    return {
        "timeframe": label,
        "strategy_total_return_pct": strat_total_return * 100,
        "buy_hold_total_return_pct": hold_total_return * 100,
        "strategy_max_drawdown_pct": max_drawdown(df["strategy_equity"]) * 100,
        "buy_hold_max_drawdown_pct": max_drawdown(df["buy_hold_equity"]) * 100,
        "strategy_ann_vol_pct": annualised_vol(df["strategy_return"], periods_per_year) * 100,
        "buy_hold_ann_vol_pct": annualised_vol(df["market_return"], periods_per_year) * 100,
        "strategy_sharpe": sharpe_ratio(df["strategy_return"], periods_per_year),
        "buy_hold_sharpe": sharpe_ratio(df["market_return"], periods_per_year),
        "pct_time_in_market": df["position"].mean() * 100,
    }


def run_backtest(path: str, fast: int, slow: int, periods_per_year: int, label: str):
    df = load_candles(path)
    df = add_moving_averages(df, fast, slow)
    df = generate_signals(df)
    df = compute_returns(df)
    trades = extract_trades(df)
    summary = summarise(df, periods_per_year, label)
    return df, trades, summary


if __name__ == "__main__":
    # 1h: fast=20, slow=50 (roughly ~1 day vs ~2 days of hourly candles)
    # 4h: fast=20, slow=50 too, but now spans ~3.3 days vs ~8.3 days —
    # same parameter choice, deliberately, so the timeframe contrast is
    # about the timeframe itself, not us re-tuning parameters per dataset.
    df_1h, trades_1h, summary_1h = run_backtest(
        "data/BTCUSDT_1h.csv", fast=20, slow=50, periods_per_year=24 * 365, label="1h"
    )
    df_4h, trades_4h, summary_4h = run_backtest(
        "data/BTCUSDT_4h.csv", fast=20, slow=50, periods_per_year=6 * 365, label="4h"
    )

    print("=== 1h Summary ===")
    for k, v in summary_1h.items():
        print(f"  {k}: {v}")
    print(f"  trades: {len(trades_1h)}")

    print("\n=== 4h Summary ===")
    for k, v in summary_4h.items():
        print(f"  {k}: {v}")
    print(f"  trades: {len(trades_4h)}")

    trades_1h.to_csv("output/trade_log_1h.csv", index=False)
    trades_4h.to_csv("output/trade_log_4h.csv", index=False)
    df_1h.to_pickle("output/df_1h.pkl")
    df_4h.to_pickle("output/df_4h.pkl")
