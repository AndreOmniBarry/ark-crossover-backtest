"""
Simulated notification system for the crossover strategy.

Design intent: this is written as if a Slack webhook was one line away.
`Notifier.emit()` is the single seam — swap its body for a real
`requests.post(webhook_url, json=payload)` and everything upstream is
unchanged. Events are structured dicts, not free-text strings, because a
real system needs to route/filter/alert on event *type* and *severity*,
not parse English.

What counts as a "meaningful event" (and why):
  - SIGNAL_CHANGE   — the strategy flips position. This is the thing a
                       human overseeing the bot most needs to know about
                       in real time, since it's the moment risk exposure
                       changes.
  - TRADE_COMPLETE  — a full entry->exit round trip closed. Useful for
                       performance tracking, less urgent than a signal
                       change (the position risk already happened).
  - DRAWDOWN_BREACH — running strategy drawdown crosses a configured
                       threshold. This is the risk-management case: a
                       human should know this could be happening even
                       between scheduled reports, hence "critical".
  - VOL_SPIKE       — realised volatility over a short rolling window
                       jumps well above its recent baseline; an early
                       warning that the MA crossover regime assumptions
                       (smooth trending) may not currently hold.

Severity levels (info / warning / critical) exist so a real Slack
integration could route info -> a low-traffic log channel, warning ->
a monitored channel, and critical -> paging someone.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
import pandas as pd
import numpy as np


@dataclass
class Notifier:
    """Collects events and 'emits' them (simulated as print + append to log)."""
    log: list = field(default_factory=list)

    def emit(self, event_type: str, severity: str, message: str, meta: Optional[dict] = None):
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "severity": severity,
            "message": message,
            "meta": meta or {},
        }
        self.log.append(event)
        # --- swap point for real Slack integration ---
        # requests.post(SLACK_WEBHOOK_URL, json=self._to_slack_payload(event))
        return event

    def _to_slack_payload(self, event: dict) -> dict:
        emoji = {"info": ":information_source:", "warning": ":warning:", "critical": ":rotating_light:"}
        return {
            "text": f"{emoji.get(event['severity'], '')} *{event['event_type']}* — {event['message']}"
        }

    def to_dataframe(self) -> pd.DataFrame:
        return pd.DataFrame(self.log)


def run_notification_pass(df: pd.DataFrame, label: str,
                           drawdown_threshold: float = -0.15,
                           vol_window: int = 24, vol_spike_multiple: float = 2.5) -> Notifier:
    """
    Walk the backtested dataframe candle-by-candle (as if live) and emit
    events whenever something meaningful happens.
    """
    notifier = Notifier()

    df = df.copy()
    df["strategy_dd"] = df["strategy_equity"] / df["strategy_equity"].cummax() - 1
    df["rolling_vol"] = df["market_return"].rolling(vol_window).std()
    df["baseline_vol"] = df["rolling_vol"].rolling(vol_window * 5).median()

    prev_position = 0
    in_trade_entry = None
    dd_breached = False

    for i in range(len(df)):
        row = df.iloc[i]

        # 1. Signal change
        if row["position"] != prev_position:
            direction = "ENTERED long" if row["position"] == 1 else "EXITED to flat"
            notifier.emit(
                "SIGNAL_CHANGE", "info",
                f"[{label}] {direction} at {row['open_time']} (close={row['close']:.2f})",
                meta={"time": str(row["open_time"]), "price": float(row["close"]), "new_position": int(row["position"])}
            )
            if row["position"] == 1:
                in_trade_entry = row
            elif in_trade_entry is not None:
                ret = row["close"] / in_trade_entry["close"] - 1
                notifier.emit(
                    "TRADE_COMPLETE", "info",
                    f"[{label}] Trade closed {in_trade_entry['open_time']} -> {row['open_time']}, return={ret*100:.2f}%",
                    meta={"entry_time": str(in_trade_entry["open_time"]), "exit_time": str(row["open_time"]),
                          "return_pct": float(ret * 100)}
                )
                in_trade_entry = None

        # 2. Drawdown breach (edge-triggered, so we don't spam every candle)
        if row["strategy_dd"] <= drawdown_threshold and not dd_breached:
            notifier.emit(
                "DRAWDOWN_BREACH", "critical",
                f"[{label}] Strategy drawdown breached {drawdown_threshold*100:.0f}% "
                f"(currently {row['strategy_dd']*100:.1f}%) at {row['open_time']}",
                meta={"time": str(row["open_time"]), "drawdown_pct": float(row["strategy_dd"] * 100)}
            )
            dd_breached = True
        elif row["strategy_dd"] > drawdown_threshold * 0.5:
            dd_breached = False  # reset once meaningfully recovered

        # 3. Volatility spike
        if pd.notna(row["rolling_vol"]) and pd.notna(row["baseline_vol"]) and row["baseline_vol"] > 0:
            if row["rolling_vol"] > row["baseline_vol"] * vol_spike_multiple:
                notifier.emit(
                    "VOL_SPIKE", "warning",
                    f"[{label}] Realised volatility spiked to {row['rolling_vol']*100:.2f}% "
                    f"(baseline {row['baseline_vol']*100:.2f}%) at {row['open_time']}",
                    meta={"time": str(row["open_time"]), "rolling_vol": float(row["rolling_vol"]),
                          "baseline_vol": float(row["baseline_vol"])}
                )

        prev_position = row["position"]

    return notifier


if __name__ == "__main__":
    df_1h = pd.read_pickle("output/df_1h.pkl")
    df_4h = pd.read_pickle("output/df_4h.pkl")

    notifier_1h = run_notification_pass(df_1h, "1h")
    notifier_4h = run_notification_pass(df_4h, "4h")

    events_1h = notifier_1h.to_dataframe()
    events_4h = notifier_4h.to_dataframe()

    events_1h.to_csv("output/events_1h.csv", index=False)
    events_4h.to_csv("output/events_4h.csv", index=False)

    print(f"1h: {len(events_1h)} events —\n{events_1h['event_type'].value_counts()}")
    print(f"\n4h: {len(events_4h)} events —\n{events_4h['event_type'].value_counts()}")
    print("\nSample events:")
    print(events_1h.head(5).to_string())
