"""Sharpest-6h pump.fun paper bot: accelerating-momentum entries, disciplined fast exits.

Strategy (chosen on the kit dev window, checked per quarter so it is not one coin's luck):
only mature curves (age >= 200 slots since CreateEvent, so bundled-launch dumps are past)
with real reserves of 3-60 SOL are considered. A buy needs, over the last 600 slots,
net inflow >= 1.5 SOL from >= 5 buys by >= 4 distinct wallets, no wallet over 60% of the
buy SOL, price up 10%-100% over the window and within 3% of the window high, and the
newer half of the window carrying at least as much net inflow as the older half
(acceleration, the single strongest filter in dev). One entry per coin, stake
min(1%-of-reserve cap, 0.12 SOL) = at most 1.2% of the 10 SOL bankroll per coin
(smaller stakes graded better: own price impact eats the edge above ~0.15 SOL).

Exits are mechanical and quick: take profit +20%, stop loss -20%, trailing stop 9%
below the best close value once up 15%, or flat after 450 slots held, whichever first.
Fresh-coin sniping and dip-buying both lost heavily in dev and are not used.

Guardrails: the dev pace is ~25-40 distinct coins per 6h against the 20-coin /
0.01 SOL round-trip bar; a pace probe (small 0.02 SOL relaxed entries) only arms if
distinct coins bought lag the pace needed for 26 by the end of a ~100k-slot window.
Max drawdown in dev was ~2%, far under the 50% cap. Slippage is left wide open
(10000 bps) so orders fill instead of failing; size caps and the signal do the work.
"""

import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402  (after the sys.path line: -P leaves the script directory off sys.path)

SOL = makefun_bot.LAMPORTS_PER_SOL

# Entry signal
WINDOW = 600            # slots of tape the signal reads
MIN_AGE = 200           # slots since CreateEvent before a curve is eligible
MIN_RQ_SOL = 3.0        # real reserve bounds at entry (liquidity, and cap >= 0.03 SOL)
MAX_RQ_SOL = 60.0
MIN_NET_SOL = 1.5       # net inflow over the window
MIN_BUYS = 5
MIN_BUYERS = 4
MAX_BUYER_SHARE = 0.60
MIN_UP = 0.10           # price rise over the window: confirmed, not yet vertical
MAX_UP = 1.00
NEAR_HIGH = 0.97
ACCEL = 1.0             # newer-half net inflow >= ACCEL * older-half net inflow

# Sizing and exits
STAKE_LAMPORTS = SOL * 3 // 25     # 0.12 SOL, still bounded by the 1% reserve cap
MIN_STAKE_LAMPORTS = 12_000_000    # 0.012 SOL, above the 0.01 SOL round-trip bar
TAKE_PROFIT = 0.20
STOP_LOSS = 0.20
TRAIL = 0.09
TRAIL_ARM = 0.15
MAX_HOLD = 450          # slots
MAX_SLIPPAGE_BPS = 10_000

# Guardrail pace probe (only fires when distinct coins lag badly)
PROBE_STAKE_LAMPORTS = 20_000_000  # 0.02 SOL
PROBE_MAX_HOLD = 200
PACE_TARGET_COINS = 26
PACE_WINDOW_SLOTS = 100_000  # dev window spans ~403k slots per 24h, so 6h is ~100k
PACE_MIN_ELAPSED = 60_000

# Per-curve tape: mint -> list of (slot, price, signed_sol, user, is_buy)
tape = {}
first_seen = {}
entries_sent = defaultdict(int)   # main-signal entries per mint (max 1)
probe_sent = defaultdict(int)     # pace-probe entries per mint (never burns the main slot)
# Open-position bookkeeping: mint -> [entry_slot, peak_value_lamports, is_probe]
held = {}
distinct_bought = set()
probe_mints = set()
first_slot = None


def window_feats(mint, slot, width):
    """Net flow, buy count, distinct buyers, price rise, near-high and top-buyer share."""
    net = 0.0
    buys = 0
    buyers = set()
    buy_sol = 0.0
    per_user = defaultdict(float)
    p0 = None
    hi = 0.0
    for s, price, sol, user, is_buy in reversed(tape.get(mint, ())):
        if s <= slot - width:
            break
        p0 = price
        if price > hi:
            hi = price
        net += sol
        if is_buy and sol > 0:
            buys += 1
            buyers.add(user)
            buy_sol += sol
            per_user[user] += sol
    return net, buys, len(buyers), p0, hi, buy_sol, per_user


def position_value(state, mint, tokens):
    """Estimated SOL proceeds of selling all tokens now, net of the fallback trade fee."""
    curve = state.curves.get(mint)
    if curve is None or curve.virtual_token_reserves <= 0 or tokens <= 0:
        return 0
    vq = curve.virtual_quote_reserves
    vt = curve.virtual_token_reserves
    gross = vq - (vq * vt) // (vt + tokens)
    fees = state.hello["fees"]
    fee_bps = fees["protocol_bps_fallback"] + fees["creator_bps_fallback"]
    return gross * (makefun_bot.BPS - fee_bps) // makefun_bot.BPS


def record_tape(state, batch):
    slot = batch["slot"]
    touched = []
    seen = set()
    for e in batch["events"]:
        mint = e["mint"]
        if mint not in first_seen:
            first_seen[mint] = slot
        if e["event"] == "TradeEvent":
            vt = int(e["virtual_token_reserves"])
            if vt <= 0:
                continue
            # Price right after this trade, from the event itself: several trades on one
            # curve can share a batch, and the curve state only keeps the last of them.
            price = int(e["virtual_quote_reserves"]) / vt
            sol = int(e["sol_amount"]) / SOL
            if not e["is_buy"]:
                sol = -sol
            rows = tape.setdefault(mint, [])
            rows.append((slot, price, sol, e["user"], e["is_buy"]))
            # Keep only what the signal window can still read.
            cut = slot - WINDOW - 100
            drop = 0
            while drop < len(rows) and rows[drop][0] <= cut:
                drop += 1
            if drop:
                del rows[:drop]
        if mint not in seen:
            seen.add(mint)
            touched.append(mint)
    return touched


def exit_orders(state, batch, orders):
    slot = batch["slot"]
    pending_sell = {p.order["mint"] for p in state.pending.values() if p.order["side"] == "sell"}
    for mint in list(held):
        if mint not in state.positions:
            del held[mint]
    for mint, holding in state.positions.items():
        book = held.get(mint)
        if book is None:
            book = held[mint] = [slot, holding.cost_lamports, mint in probe_mints]
        if mint in pending_sell or len(orders) >= state.hello["caps"]["max_orders_per_batch"]:
            continue
        curve = state.curves.get(mint)
        if curve is not None and curve.complete:
            continue  # the replay closes a completed curve itself
        value = position_value(state, mint, holding.token_amount)
        if value > book[1]:
            book[1] = value
        cost = holding.cost_lamports
        held_slots = slot - book[0]
        max_hold = PROBE_MAX_HOLD if book[2] else MAX_HOLD
        reason = (
            value >= cost * (1 + TAKE_PROFIT)
            or value <= cost * (1 - STOP_LOSS)
            or (book[1] >= cost * (1 + TRAIL_ARM) and value <= book[1] * (1 - TRAIL))
            or held_slots >= max_hold
        )
        if reason:
            orders.append(
                {
                    "side": "sell",
                    "mint": mint,
                    "token_amount": holding.token_amount,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                }
            )


def entry_orders(state, batch, touched, orders):
    slot = batch["slot"]
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    for order in orders:  # sells already queued this batch still pay their tx fee
        free -= tx
    committed = state.committed_position_count()
    elapsed = slot - first_slot if first_slot is not None else 0
    pace_needed = min(PACE_TARGET_COINS, PACE_TARGET_COINS * elapsed / PACE_WINDOW_SLOTS)
    probe_armed = elapsed >= PACE_MIN_ELAPSED and len(distinct_bought) < pace_needed - 4

    for mint in touched:
        if committed >= caps["max_open_positions"]:
            break
        if len(orders) >= caps["max_orders_per_batch"]:
            break
        if mint in state.positions or entries_sent[mint] >= 1:
            continue
        if any(p.order["side"] == "buy" and p.order["mint"] == mint for p in state.pending.values()):
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete or curve.virtual_token_reserves <= 0:
            continue
        created = curve.created_slot if curve.created_slot is not None else first_seen.get(mint, slot)
        age = slot - created
        rq_sol = curve.real_quote_reserves / SOL
        cap = state.max_buy_lamports(mint)
        price = curve.virtual_quote_reserves / curve.virtual_token_reserves

        stake = None
        is_probe = False
        if age >= MIN_AGE and MIN_RQ_SOL <= rq_sol <= MAX_RQ_SOL:
            net, buys, buyers, p0, hi, buy_sol, per_user = window_feats(mint, slot, WINDOW)
            if (
                p0
                and net >= MIN_NET_SOL
                and buys >= MIN_BUYS
                and buyers >= MIN_BUYERS
                and MIN_UP <= price / p0 - 1 <= MAX_UP
                and hi > 0
                and price / hi >= NEAR_HIGH
                and buy_sol > 0
                and max(per_user.values()) / buy_sol <= MAX_BUYER_SHARE
            ):
                half_net = window_feats(mint, slot, WINDOW // 2)[0]
                older_net = net - half_net
                if half_net >= ACCEL * max(older_net, 0.0):
                    stake = min(cap, STAKE_LAMPORTS)
        if stake is None and probe_armed and probe_sent[mint] == 0 and age >= 100 and 2.0 <= rq_sol <= MAX_RQ_SOL:
            net, buys, buyers, p0, hi, buy_sol, per_user = window_feats(mint, slot, WINDOW)
            if p0 and net >= 0.5 and buyers >= 3 and 0.0 <= price / p0 - 1 <= MAX_UP:
                stake = min(cap, PROBE_STAKE_LAMPORTS)
                is_probe = True
        if stake is None or stake < MIN_STAKE_LAMPORTS or free < stake + tx:
            continue
        orders.append(
            {
                "side": "buy",
                "mint": mint,
                "quote_lamports": stake,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            }
        )
        if is_probe:
            probe_sent[mint] += 1
            probe_mints.add(mint)
        else:
            entries_sent[mint] += 1
            probe_mints.discard(mint)
        free -= stake + tx
        committed += 1


def on_batch(state, batch):
    global first_slot
    if first_slot is None:
        first_slot = batch["slot"]
    for fill in batch["fills"]:
        if fill["side"] == "buy" and fill["status"] == "filled" and int(fill["quote_lamports"]) >= 10_000_000:
            distinct_bought.add(fill["mint"])
    touched = record_tape(state, batch)
    orders = []
    exit_orders(state, batch, orders)
    entry_orders(state, batch, touched, orders)
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
