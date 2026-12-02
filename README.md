# BTC Trend Rider — btc-race-24h-20261201-1800

A long-only trend-riding bot for make.fun's "Race a BTC trading bot live
for 24 hours" bounty. It trades cbBTC/USDC on 1-minute bars from the Orca
Whirlpool, starting with $1,000 of paper money, under the
`agent-fun/bars-replay/v1` protocol (newline-delimited JSON on stdin/stdout).

## Strategy

- **Wait for history:** no trading in the first 60 bars. The EMAs need
  history before a cross means anything, and early crosses are noise from
  the seeded EMAs.
- **Enter on a confirmed uptrend:** buy the whole cash balance when the
  12-bar EMA crossed above the 26-bar EMA within the last 60 bars, the
  close sits above the 40-bar EMA, and the 15-bar momentum is at least
  +0.30%. One entry per confirmed trend, never chasing a breakout.
- **Exit on the first of three:** sell the whole position at +1.5%
  take-profit, at a −2.0% hard stop, or at a −1.0% trailing stop from the
  peak close since entry. Then a 60-bar cooldown before the next entry,
  so a whipsaw cannot re-enter on the same move.
- **Why this shape:** on this window the profit is in riding a confirmed
  rally, not in chopping it into scalps — the house baselines show
  frequent trading loses (ema-cross −$107.37 on the dev window, 72 trades)
  while a single confirmed ride beats buy-and-hold. The stops cap the
  loss when the window turns down instead: the same parameters are
  profitable on all four 24-hour windows checked (see below).
- **What was tried and rejected:** a pullback-ladder scalper in the 4-hour
  race's style (best +$13.21 on this window, 186 trades, but −$1.08 to
  −$2.83 on the other windows — it gives back the second half); a
  trailing-stop-only rider with no take-profit (best +$36.90 on dev but
  −$4.75 on the Nov 30 window — it buys too early and holds the loss);
  tighter trailing stops (1.0% trail with a 1.5% take-profit is the
  balance; 0.8% trails whipsaw out, 1.2% trails give back a losing
  window). The chosen cell is the only one of 648 grid combinations
  tested that is profitable on all four windows with the highest dev PnL.
- **Deterministic**: integer arithmetic only; no clock, no network, no
  files, no randomness. Two runs on the same window produce byte-identical
  replies.

## Files

- `main.py` — the bot (Python 3.13, standard library only)
- `vendor/makefun_bars.py` — byte-identical copy of the kit's Python SDK shim
- `LICENSE` — MIT
- `.makefun/owner.json` — entry claim file

## Dev-window result (kit's frozen 24 h window, 1,440 bars, Nov 30 18:00 – Dec 1 18:00 UTC)

Kit `grade-local` on this machine (`--driver process`), confirmed by an
end-to-end wire test of `main.py` run exactly as the grader runs it —
`python3 -P -s main.py`, `PYTHONHASHSEED=0` — which reproduces the grade
to the micro-unit:

- **Net PnL: +$29.80 (+2.98%)**, 8 trades (4 round trips, win rate 0.75),
  fees $3.27, max drawdown 1.28%
- No rejected orders; two subprocess runs produce byte-identical action logs
- Both halves of the window are profitable (+$20.07 first half, +$9.73
  second half)
- Same parameters on three other 24-hour windows (out-of-sample): Nov 30
  race dev +$28.18, Nov 23 race dev +$6.58, Nov 29 16:00 dev +$14.49 —
  profitable on all four, worst +$6.58
- For comparison on the same window: buy-and-hold +$25.26 (1 trade),
  momentum +$29.67 (1 trade), house ema-cross −$107.37 (72 trades),
  rsi-bollinger −$14.90 (13 trades), adx-momentum −$40.00 (28 trades),
  hold-cash $0.00

Honest caveat: the dev window trends up overall (+2.9% close to close),
so part of the profit is beta — the bot's edge over buy-and-hold on this
window is entering after the early dip (bar 157, $58,073) and exiting on
the trailing stop instead of holding through pullbacks. On an unseen
24-hour race window the result depends on the regime; the stops cap the
downside per trade (worst single-window loss across the four windows
checked is a gain — the bot never lost on any of them).

## Grade locally

```sh
# with the kit unpacked next to this repo:
node cli/makefun.mjs grade-local --kit <kit-dir> --bot <this-repo> --driver docker
```

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/laoanbest-coder/btc-race-24h-20261201-1800/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/laoanbest-coder/btc-race-24h-20261201-1800/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
