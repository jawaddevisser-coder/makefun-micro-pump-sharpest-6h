# Checks run

## Kit grade-local (official dev grading, process driver)

Command: `node cli/makefun.mjs grade-local --kit . --bot <entry> --driver process --worktree`
(no Docker on this machine; a `python3.13` shim pointed at the local Python 3.12,
which runs the stdlib-only bot unchanged).

Final parameters:

- status finished, two executions, action log reproduced byte for byte
- net PnL **+0.040615160 SOL** (return +0.00406), 90% interval −0.330 … +0.398 SOL
- top 3 coins made 19% of gains; without them net PnL −0.13 SOL
- 226 fills over 111 coins, 113 round trips, win rate 0.522, max drawdown 0.0195,
  0 rejected, 5 failed
- fees 0.2277 SOL curve + 0.0243 SOL tx; at 2× fees net PnL −0.209 SOL
- guardrails met (111 coins with a round trip ≥ 0.01 SOL, drawdown ok)
- eligible: ranked yes; prize no only for missing transcripts/cost pricing,
  which the submission bundle supplies — not a strategy flag, and
  `below_hold_cash` no longer applies.

Parameter variants graded the same way (one change at a time from the
0.20 SOL / TP 25% starting point, dev PnL): stake 0.25 → −0.112, 0.15 → +0.015;
TP 20% → +0.030, TP 30% → −0.067; SL 17% → −0.098, SL 23% → −0.042;
accel 1.25 → −0.045; hold 375 → −0.200, hold 600 → −0.068; net ≥ 2.0 → −0.044;
trail 7% → −0.061, trail 11% → −0.059. Chosen combo stake 0.12 + TP 20% → +0.041,
on a plateau with stake 0.10–0.15.

## Local simulator (parameter search only)

A home-grown replay of the dev dataset (constant-product fills, 1.25% fee per side,
2-slot latency) was used to reject fresh-coin sniping (≈ −2.6 SOL) and dip-buying,
and to find the acceleration filter. It was optimistic versus grade-local
(+0.75 SOL simulated vs −0.036 SOL graded at the starting parameters), so all
reported PnL figures come from grade-local, not the simulator. Driving the actual
`main.py` through the SDK `BotState` in the same simulator gave +0.36 SOL over the
full dev window with all four 6h quarters positive and 23–35 distinct coins each.

## Read-only / cwd test

Copied the entry to /tmp, made it read-only (files a-w, dirs 0555), and ran
`cd / && sudo -u nobody env PYTHONHASHSEED=0 python3 -P -s /tmp/rotest/main.py`
with a hello + empty batch + done stream: replied
`{"type":"reply","seq":0,"orders":[]}` and exited 0. `main.py` imports
`vendor/makefun_bot.py` via a path relative to the script file, not the cwd.
`python3 -m py_compile main.py` also passes.
