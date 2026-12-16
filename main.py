#!/usr/bin/env python3
"""Polar Night SOL entry: volatility-regime rotation, drawdown guard.

Long-only and deterministic. The bot scores each symbol by drift
per unit of its own hourly volatility, penalised for distance
below its recent high, and only holds names in a calm-enough
volatility regime. Exposure shrinks as median universe volatility
rises and collapses toward cash when everything falls together.
A two-step drawdown guard trims, then exits, a name sliding from
its peak close since entry. Orders decided on a bar fill at the
next open; sells go first and buys follow on the next bar.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

ROTATE_EVERY = 10
SLIPPAGE_CAP_BPS = 250
DRIFT_HOURS = 18
SLOW_HOURS = 40
HIGH_HOURS = 48
VOL_HOURS = 20
TRIM_DROP = 0.03
EXIT_DROP = 0.05
SMALL_CHANGE = 0.01

history = {}
peak_since_entry = {}
trimmed = set()
queued_targets = None


def mean(values):
    return sum(values) / len(values) if values else 0.0


def hourly_volatility(values):
    """Stdev of hourly log returns over the recent window."""
    window = values[-(VOL_HOURS + 1):]
    if len(window) < 5:
        return None
    steps = [math.log(window[i] / window[i - 1]) for i in range(1, len(window))]
    centre = mean(steps)
    return math.sqrt(mean([(s - centre) ** 2 for s in steps]))


def drift(values):
    if len(values) <= DRIFT_HOURS:
        return None
    return values[-1] / values[-1 - DRIFT_HOURS] - 1.0


def symbol_profile(values):
    """(score, volatility) or None when history is too thin."""
    if len(values) < DRIFT_HOURS + 2:
        return None
    vol = hourly_volatility(values)
    move = drift(values)
    if vol is None or move is None or vol <= 0:
        return None
    slow = mean(values[-SLOW_HOURS:])
    if values[-1] < slow:
        return None
    recent_high = max(values[-HIGH_HOURS:])
    below_high = 1.0 - values[-1] / recent_high
    score = move / (vol * math.sqrt(DRIFT_HOURS)) - 1.5 * below_high
    return score, vol


def regime_targets(state):
    profiles = {}
    for info in state.hello["symbols"]:
        symbol = info["symbol"]
        values = history.get(symbol) or []
        if state.close(symbol) is None:
            continue
        profile = symbol_profile(values)
        if profile is not None and profile[0] > 0:
            profiles[symbol] = profile
    if not profiles:
        return {}
    vols = sorted(p[1] for p in profiles.values())
    median_vol = vols[len(vols) // 2]
    calm = median_vol <= 0.006
    wild = median_vol >= 0.012
    if calm:
        slots, budget = 4, 0.80
    elif wild:
        slots, budget = 2, 0.36
    else:
        slots, budget = 3, 0.60
    ranked = sorted(profiles, key=lambda s: (-profiles[s][0], s))[:slots]
    inverse = {s: 1.0 / profiles[s][1] for s in ranked}
    total_inverse = sum(inverse.values())
    cap = state.hello["caps"]["max_weight_bps"] / 10000.0 - 0.012
    return {s: min(cap, budget * inverse[s] / total_inverse) for s in ranked}


def make_sell(state, symbol, fraction):
    holding = state.positions.get(symbol)
    if holding is None or holding.qty <= 0:
        return None
    qty = int(holding.qty * fraction)
    if qty <= 0:
        return None
    return {"side": "sell", "symbol": symbol, "qty": qty,
            "max_slippage_bps": SLIPPAGE_CAP_BPS}


def execute_buys(state, targets):
    orders = []
    minimum = int(state.hello["fees"]["min_notional_quote_units"])
    spendable = int(state.cash * 0.994)
    for symbol in sorted(targets, key=lambda s: -targets[s]):
        if state.close(symbol) is None:
            continue
        held = state.positions.get(symbol)
        held_value = state.value(symbol, held.qty) if held else 0
        gap = int(targets[symbol] * state.equity) - held_value
        amount = min(gap, int(state.weight_room(symbol) * 0.98), spendable)
        if amount < minimum:
            continue
        if held and amount < SMALL_CHANGE * state.equity:
            continue
        orders.append({"side": "buy", "symbol": symbol,
                       "notional_quote_units": amount,
                       "max_slippage_bps": SLIPPAGE_CAP_BPS})
        spendable -= amount
        peak_since_entry.setdefault(symbol, history[symbol][-1])
        trimmed.discard(symbol)
    return orders


def drawdown_guard(state):
    orders = []
    for symbol in sorted(state.positions):
        values = history.get(symbol) or []
        if not values:
            continue
        peak = max(peak_since_entry.get(symbol, values[-1]), values[-1])
        peak_since_entry[symbol] = peak
        slide = 1.0 - values[-1] / peak
        if slide >= EXIT_DROP:
            order = make_sell(state, symbol, 1.0)
            if order:
                orders.append(order)
                peak_since_entry.pop(symbol, None)
                trimmed.discard(symbol)
        elif slide >= TRIM_DROP and symbol not in trimmed:
            order = make_sell(state, symbol, 0.5)
            if order:
                orders.append(order)
                trimmed.add(symbol)
    return orders


def rotation(state):
    targets = regime_targets(state)
    sells = []
    for symbol in sorted(state.positions):
        held_value = state.value(symbol, state.positions[symbol].qty)
        wanted = targets.get(symbol, 0.0) * state.equity
        if wanted <= 0:
            order = make_sell(state, symbol, 1.0)
            if order:
                sells.append(order)
                peak_since_entry.pop(symbol, None)
                trimmed.discard(symbol)
        elif held_value - wanted > SMALL_CHANGE * state.equity:
            order = make_sell(state, symbol, (held_value - wanted) / held_value)
            if order:
                sells.append(order)
    return targets, sells


def on_batch(state, batch):
    global queued_targets
    for info in state.hello["symbols"]:
        symbol = info["symbol"]
        close = state.close(symbol)
        if close is not None:
            history.setdefault(symbol, []).append(close)
    if state.warming_up:
        return []
    if queued_targets is not None:
        targets = queued_targets
        queued_targets = None
        return execute_buys(state, targets)
    tradable = batch["seq"] - state.warmup_bars
    if tradable % ROTATE_EVERY == 0:
        targets, sells = rotation(state)
        if sells:
            queued_targets = targets
            return sells
        return execute_buys(state, targets)
    return drawdown_guard(state)


if __name__ == "__main__":
    makefun_bars.run(on_batch)
