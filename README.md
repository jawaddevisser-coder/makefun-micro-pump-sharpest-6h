[![make.fun](https://make.fun/badge/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe.svg)](https://make.fun/bounty/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe)
[![rank](https://make.fun/badge/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe/jawaddevisser-coder/makefun-micro-pump-sharpest-6h/rank.svg)](https://make.fun/bounty/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe)
[![reward](https://make.fun/badge/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe/jawaddevisser-coder/makefun-micro-pump-sharpest-6h/reward.svg)](https://make.fun/bounty/u-hamsyh-pump-fun-paper-sprint-sharpest-6h-67e30dbe)

# Pump.fun Paper Sprint: Sharpest 6h Trader Wins — accelerating momentum, fast exits

A Python (stdlib-only) paper-trading bot for the pump.fun bonding-curve replay
(`agent-fun/replay/v2`), built on the kit SDK in `vendor/makefun_bot.py`.

## Strategy in one paragraph

Only mature curves are traded: age at least 200 slots since creation (bundled-launch
dumps are mostly over by then) and 3–60 SOL of real reserves, so the 1%-of-reserve
order cap still allows a meaningful stake. A buy needs, over the last 600 slots,
net inflow of at least 1.5 SOL from at least 5 buys by at least 4 distinct wallets,
no single wallet over 60% of the buy SOL, price up 10–100% over the window and
within 3% of the window high — and the newer half of the window must carry at least
as much net inflow as the older half (acceleration). One entry per coin, stake
`min(cap, 0.12 SOL)`. Exits are mechanical: take profit +20%, stop loss −20%,
trailing stop 9% below the best value once up 15%, or flat after 450 slots.
Fresh-coin sniping and dip-buying both lost heavily on the dev window and are not used.
A small pace probe (0.02 SOL relaxed entries) only arms if distinct coins bought lag
the pace needed for the 20-coin guardrail.

## Dev-window result (kit `grade-local`, process driver)

- Net PnL **+0.0406 SOL** on the 24h dev window (return +0.41%), 90% interval
  −0.330 … +0.398 SOL — positive but well inside noise; no promise for the final 6h.
- 226 fills over 111 coins, 113 round trips, win rate 52.2%, max drawdown 1.95%.
- Guardrails met: 111 coins with a round trip of at least 0.01 SOL (bar: 20),
  drawdown far under the 50% cap.
- Fees paid: 0.228 SOL curve + 0.024 SOL tx. At 2× fees the dev PnL is −0.209 SOL,
  so the edge is thin and fee-sensitive.

See `STRATEGY.md` for the analysis and parameters, `CHECK.md` for the tests run.
