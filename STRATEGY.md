# Strategy analysis — sharpest 6h pump.fun paper sprint

## Rules that shape the design (from competition.yaml / RULES.txt)

- Capital 10 SOL paper; final grade on 6h of fresh pump.fun data recorded after
  entries close; ranking by net PnL after fees; a paid place needs PnL > 0
  (beat holding cash).
- Guardrails: a round trip of at least 0.01 SOL on each of at least 20 coins, and
  maximum drawdown at most 50%. Missing the bar ranks below every entry that meets it.
- Caps: at most 5 open positions, each batch's buys on a coin at most 1% of its real
  quote reserves, at most 16 orders per batch, 2-slot latency, no shorts/leverage.
- Fees: 95 bps protocol + 30 bps creator fallback per side (~2.5% round trip) plus
  0.000105 SOL tx fee per order. Any signal must clear ~3% before it earns anything.

## What the dev window said (128,058 events, 1,222 coins, ~24h)

Event study of forward price returns, then a portfolio simulator, then the kit's own
`grade-local` as the final arbiter (the simulator was optimistic; grade-local numbers
below are the ones reported):

- Fresh coins (age < 150 slots) have a fat right tail but a terrible median
  (−11% at +150 slots); a sniping variant lost about −2.6 SOL in simulation.
  Not used.
- Dip-buying (−25% from the window high plus inflow) kept falling. Not used.
- Mature momentum (age ≥ 200, real reserves 3–60 SOL, net inflow, distinct buyers,
  price near the window high) was roughly breakeven; adding the acceleration filter
  (newer-half net inflow ≥ older-half) was the single biggest improvement, and it
  held in all four 6h quarters of the dev window in simulation.
- Exit speed matters more than entry cleverness: forward returns decay after
  ~150–450 slots. Holding 375 or 600 slots both graded worse than 450.
- Stake size: 0.25 SOL graded −0.112 SOL, 0.20 → −0.036, 0.15 → +0.015,
  0.12/0.10 → about +0.04 (with TP 20%). Own price impact eats the edge above
  ~0.15 SOL, so the stake is capped at 0.12 SOL (1.2% of bankroll per coin,
  at most ~6% deployed across 5 positions).

## Final parameters (main.py)

Entry, all over a 600-slot tape window, one entry per coin:

- age ≥ 200 slots since CreateEvent; real reserves 3–60 SOL
- net inflow ≥ 1.5 SOL; ≥ 5 buys; ≥ 4 distinct buyers; top buyer ≤ 60% of buy SOL
- price up 10–100% over the window (confirmed, not vertical); within 3% of window high
- acceleration: newer-half (300 slots) net inflow ≥ older-half net inflow
- stake = min(1%-of-reserve cap, 0.12 SOL), at least 0.012 SOL; slippage 10000 bps
  (wide open so orders fill instead of failing; size and signal do the work)

Exit, first trigger wins, whole position:

- take profit +20% of cost, stop loss −20%, trailing stop 9% below best value
  once up ≥ 15%, or 450 slots held. Completed curves are left to the replay's close.

## Guardrail compliance

- Distinct coins: dev pace was 111 coins / 113 round trips over 24h
  (~23–35 per 6h quarter in simulation), above the 20-coin bar; every stake is
  ≥ 0.012 SOL so each filled buy clears the 0.01 SOL round-trip minimum.
  A pace probe (0.02 SOL, relaxed signal, 200-slot max hold) arms only after
  60,000 slots if distinct coins bought lag the pace for 26 coins by more than 4,
  as insurance for a slow final window. Probes never consume the main entry slot.
- Drawdown: 1.95% max on dev, far under the 50% cap; worst single trade is bounded
  by the 0.12 SOL stake and the −20% stop (gap dumps can exceed it, stake caps it).
- Determinism: no clock, no randomness, iteration only over batch event order and
  insertion-ordered dicts; grade-local reproduced the action log byte for byte.

## Honest limits

Dev net PnL is +0.0406 SOL with a 90% interval of −0.330 … +0.398 SOL, and at
2× fees it is −0.209 SOL. The top 3 coins made 19% of the gains; without them dev
PnL is −0.13 SOL. This is a thin, fee-sensitive edge chosen on one dev window;
parameters were kept on plateaus (stake 0.10–0.15 all graded ≈ +0.04) rather than
at a sharp optimum to limit overfitting to the dev coins.
