"""Trend rider for make.fun btc-race-24h-20261201-1800.

Long-only cbBTC/USDC on 1-minute bars, $1,000 paper start, under the
agent-fun/bars-replay/v1 protocol (newline-delimited JSON on stdin/stdout).

Strategy (written fresh for this race, grid-searched on this kit's dev
window and checked on three other 24-hour windows):
  * No trading in the first 60 bars: the EMAs need history before a cross
    means anything, and early crosses are noise from the seeded EMAs.
  * Entry: buy the whole cash balance when the trend is confirmed --
    the 12-bar EMA crossed above the 26-bar EMA within the last 60 bars,
    the close sits above the 40-bar EMA, and the 15-bar momentum is at
    least +0.30%. One entry per confirmed trend, never chasing.
  * Exit: sell the whole position on the first of a +1.5% take-profit,
    a -2.0% hard stop, or a -1.0% trailing stop from the peak close
    since entry. Then a 60-bar cooldown before the next entry, so a
    whipsaw cannot re-enter on the same move.
  * Why this shape: on this window the profit is in riding a confirmed
    rally, not in chopping it into scalps -- the house baselines show
    frequent trading loses (ema-cross -$107 on the dev window) while a
    single confirmed ride beats buy-and-hold. The stops cap the loss
    when the window turns down instead: the same parameters are
    profitable on all four 24-hour windows checked (see STATUS.md).

All math is integer arithmetic; there is no clock, no network, no files,
no randomness and no environment read, so two runs on the same window
produce byte-identical replies. The only state is the three EMAs, the
close history, the open position (entry close + peak close) and the one
pending order awaiting its fill.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

# --- tuned parameters (grid-searched on this kit's 1,440-bar dev window) ---
FAST_EMA = 12            # bars in the fast trend EMA
SLOW_EMA = 26            # bars in the slow trend EMA
TREND_EMA = 40           # bars in the trend EMA the close must sit above
MOM_LOOKBACK = 15        # bars for the entry momentum filter
MOM_BPS = 30             # minimum 15-bar momentum to enter (+0.30%)
TAKE_BPS = 150           # sell the position this far above its entry close
STOP_BPS = 200           # sell the position this far below its entry close
TRAIL_BPS = 100          # sell the position this far below its peak close
COOLDOWN_BARS = 60       # minimum bars after an exit before the next entry
CROSS_WIN_BARS = 60      # the fast/slow cross must be this recent to enter
MIN_BARS = 60            # no trading before this many bars of history
MAX_SLIPPAGE_BPS = 200   # fill cap vs the latest close (fills run ~15 bps)


class Rider:
    """The bot's state: three integer EMAs, close history, one position."""

    def __init__(self):
        self.ema_fast = None
        self.ema_slow = None
        self.ema_trend = None
        self.closes = []             # closes, oldest first, current last
        self.last_cross = -10 ** 9   # last seq the fast EMA crossed above slow
        self.in_position = False
        self.entry_close = 0         # close at the bar the buy fill was seen
        self.peak_close = 0          # highest close since entry
        self.pending_buy = None      # client_id of a buy awaiting its fill
        self.pending_sell = None     # client_id of a sell awaiting its fill
        self.last_exit = -10 ** 9    # seq the last sell fill was seen

    def _ema(self, prev, close, period):
        # Integer EMA, seeded at the first close: e += (c - e) * 2 // (n + 1).
        if prev is None:
            return close
        return prev + (close - prev) * 2 // (period + 1)

    def on_batch(self, state, batch):
        # 1. Settle the order sent on the previous batch from this batch's
        #    fills, before anything else (a fill can arrive on a gap batch
        #    with no bar, and must not be dropped). The entry/peak close is
        #    the latest close when the fill is seen.
        for fill in batch.get("fills", []):
            if self.pending_buy is not None and fill.get("client_id") == self.pending_buy:
                if fill.get("status") == "filled":
                    self.in_position = True
                    close = state.close(SYMBOL)
                    self.entry_close = close if close is not None else 0
                    self.peak_close = self.entry_close
                self.pending_buy = None
            if self.pending_sell is not None and fill.get("client_id") == self.pending_sell:
                if fill.get("status") == "filled":
                    self.in_position = False
                    self.last_exit = state.seq
                self.pending_sell = None

        bar = None
        for b in batch.get("bars", []):
            if b.get("symbol") == SYMBOL:
                bar = b
                break
        if bar is None:
            return []  # a gap minute: no bar, no decision
        close = int(bar["c"])

        # 2. Update the indicators with this bar's close.
        prev_fast, prev_slow = self.ema_fast, self.ema_slow
        self.ema_fast = self._ema(self.ema_fast, close, FAST_EMA)
        self.ema_slow = self._ema(self.ema_slow, close, SLOW_EMA)
        self.ema_trend = self._ema(self.ema_trend, close, TREND_EMA)
        self.closes.append(close)

        if state.warming_up or state.seq < MIN_BARS:
            return []  # build history; orders here would be noise

        # 3. Track the fast/slow cross (only once history is built).
        if prev_fast is not None and prev_slow is not None:
            if prev_fast <= prev_slow and self.ema_fast > self.ema_slow:
                self.last_cross = state.seq

        if self.pending_buy is not None or self.pending_sell is not None:
            return []  # one order in flight; wait for its fill

        holding = state.positions.get(SYMBOL)
        holding_qty = holding.qty if holding is not None else 0

        # 4. In a position: ride it, exiting on take-profit, hard stop or
        #    trailing stop. One order per bar.
        if self.in_position:
            if holding_qty <= 0:
                # Position gone without our sell (should not happen).
                self.in_position = False
                return []
            if self.entry_close <= 0:
                # Entry price unknown (a buy fill seen before any bar):
                # the exit math would divide by zero, so hold this bar
                # rather than crash the run. Unreachable on a normal
                # window -- a buy can only follow a bar -- but a crash
                # here would fail the whole graded execution.
                return []
            if close > self.peak_close:
                self.peak_close = close
            gain_bps = (close - self.entry_close) * 10000 // self.entry_close
            drop_bps = (self.peak_close - close) * 10000 // self.peak_close
            if (gain_bps >= TAKE_BPS or -gain_bps >= STOP_BPS
                    or drop_bps >= TRAIL_BPS):
                cid = state.client_id()
                self.pending_sell = cid
                return [{"side": "sell", "client_id": cid, "symbol": SYMBOL,
                         "qty": holding_qty,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            return []

        # 5. Flat: enter on a confirmed uptrend only.
        if state.seq - self.last_exit < COOLDOWN_BARS:
            return []
        if not (self.ema_fast > self.ema_slow and close > self.ema_trend):
            return []
        if state.seq - self.last_cross > CROSS_WIN_BARS:
            return []
        if len(self.closes) <= MOM_LOOKBACK:
            return []
        momentum_bps = ((close - self.closes[-1 - MOM_LOOKBACK]) * 10000
                        // self.closes[-1 - MOM_LOOKBACK])
        if momentum_bps < MOM_BPS:
            return []
        if state.cash < 1_000_000:  # the minimum buy is 1 USDC
            return []
        cid = state.client_id()
        self.pending_buy = cid
        return [{"side": "buy", "client_id": cid, "symbol": SYMBOL,
                 "notional_quote_units": state.cash,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]


def main():
    makefun_bars.run(Rider().on_batch)


if __name__ == "__main__":
    main()
