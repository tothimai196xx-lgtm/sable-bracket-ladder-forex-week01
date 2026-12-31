#!/usr/bin/env python3
"""Sable Bracket Ladder — live forex bot for predicted-forex-week-01.

Shape, from the predicted-week boards that resolved before this one: the
paid bar compounds superlinearly mid-week and the leaders run a
sibling/bracket-ladder book — ONE pair position per trading day, gross
taken to venue-max immediately instead of ramped, and a fixed bank exit
around +8% rather than a steady diversified harvest. A capped basket
cannot reach a week bar by construction, and MPPM gamma=10 punishes a
giveback day far harder than it rewards extra return past the bank.

So each forex trading day this bot:
  * ranks the five USD majors on Kraken by volatility-adjusted
    2h/6h/24h momentum and picks the single strongest pair, long or
    short by the sign of the trend;
  * builds that one position in tranches of at most 24% of equity
    (under the 25% per-order cap) straight to a 14x gross rung,
    pressing to 16x once the day is green by 2% and cutting the rung
    to 7x if the day goes red by 2% — the bracket ladder;
  * banks and halts for the day at +8% on the day (a lower bank once
    the cumulative print is already clear), flattens on a -4% day
    stop, and locks a giveback of 2 points from any peak above +4%;
  * is flat 20 minutes before each 17:00 New York split close, so the
    split is banked in cash, never carried over the New Year gap.

Orders go to predicted.gg (asset_class fx, market, gtc) tagged
mf1.<commit8>.<n>. Prices and momentum come from Kraken's public API;
predicted.gg sends no market prices. The API key is read from the
environment only and is never committed.

Run:  PREDICTED_API_KEY=... RACE_COMMIT8=<commit8> python3 bot.py
Self-check (no network, no orders):  python3 bot.py --selftest
"""
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
KRAKEN = "https://api.kraken.com/0/public"
HANDLE = "sable-bracket-ladder"
START_EQUITY = 100000.0
POLL_SEC = 60
TRANCHE = 0.24            # max fraction of equity per order (cap is 0.25)
ORDERS_PER_CYCLE = 6      # ladder rungs climbed per poll cycle
MIN_ORDER_USD = 500.0
BANK_DAY = 0.08           # bank + halt for the day at +8%
BANK_DAY_CLEAR = 0.035    # lower bank once cumulative is already clear
DAY_STOP = -0.04          # flatten + halt the day at -4%
DAY_STOP_CLEAR = -0.025
GIVEBACK_PP = 0.02        # lock 2pp giveback from a peak above +4%
PEAK_ARM = 0.04
GROSS_BASE = 14.0         # bracket-ladder rungs, x equity
GROSS_PRESS = 16.0
GROSS_CUT = 7.0
FLAT_BEFORE_CLOSE_MIN = 20
STATE_PATH = os.environ.get("BOT_STATE", "forex-week01-state.json")

# symbol on predicted.gg -> Kraken pair for prices/momentum. USD majors
# only: 5% margin (20x buying power), tight Kraken books, and a dollar
# side so notional converts cleanly. Crosses/JPY/MXN are excluded —
# wider margin, thin Kraken reference books.
PAIRS = {
    "EUR-USD.KRAKEN": "EURUSD",
    "GBP-USD.KRAKEN": "GBPUSD",
    "AUD-USD.KRAKEN": "AUDUSD",
    "USD-CAD.KRAKEN": "USDCAD",
    "USD-CHF.KRAKEN": "USDCHF",
}

# Remaining trading-day windows (UTC): Thu 31 Dec and Mon 4 Jan splits,
# each ending 17:00 New York (22:00Z). The market is closed from
# 2026-12-31T22:00Z to 2027-01-03T22:00Z for New Year + weekend.
WINDOWS = [
    (datetime(2026, 12, 30, 22, 0, tzinfo=timezone.utc),
     datetime(2026, 12, 31, 22, 0, tzinfo=timezone.utc)),
    (datetime(2027, 1, 3, 22, 0, tzinfo=timezone.utc),
     datetime(2027, 1, 4, 22, 0, tzinfo=timezone.utc)),
]


def log(msg):
    print(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), msg,
          flush=True)


def http_json(url, payload=None, key=None, timeout=30):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Accept": "application/json",
               "User-Agent": "sable-bracket-ladder/1.0"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, data=data,
                                 method="POST" if data else "GET",
                                 headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", "replace")
        return json.loads(body) if body.strip() else {}


def fnum(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------ signals
def kraken_closes(pair, bars=30):
    """Hourly closes from Kraken public OHLC (last bar may be forming)."""
    doc = http_json(f"{KRAKEN}/OHLC?pair={pair}&interval=60", timeout=20)
    result = doc.get("result") or {}
    rows = next((v for k, v in result.items() if k != "last"), [])
    closes = [fnum(r[4]) for r in rows if fnum(r[4]) > 0]
    return closes[-bars:]


def kraken_mids():
    """Mid price per predicted.gg symbol, one Kraken ticker call."""
    query = ",".join(PAIRS.values())
    doc = http_json(f"{KRAKEN}/Ticker?assetVersion=1&pair={query}",
                    timeout=20)
    result = doc.get("result") or {}
    mids = {}
    for symbol, pair in PAIRS.items():
        name = pair[:3] + "/" + pair[3:]
        tick = result.get(name)
        if tick:
            ask, bid = fnum(tick["a"][0]), fnum(tick["b"][0])
            if ask > 0 and bid > 0:
                mids[symbol] = (ask + bid) / 2.0
    return mids


def momentum_score(closes):
    """Volatility-adjusted 2h/6h/24h momentum; sign is the trade side."""
    if len(closes) < 26:
        return 0.0
    rets = [math.log(closes[i] / closes[i - 1])
            for i in range(1, len(closes))]
    vol = math.sqrt(sum(r * r for r in rets[-24:]) / 24) or 1e-9

    def horizon(bars):
        return math.log(closes[-1] / closes[-1 - bars]) / (vol * math.sqrt(bars))

    return 0.40 * horizon(2) + 0.35 * horizon(6) + 0.25 * horizon(24)


def pick_pair():
    """The day's one pair: strongest absolute momentum, side by sign."""
    best = None
    for symbol, pair in PAIRS.items():
        try:
            score = momentum_score(kraken_closes(pair))
        except Exception as exc:
            log(f"momentum {symbol} failed: {exc}")
            continue
        log(f"momentum {symbol} score={score:+.3f}")
        if best is None or abs(score) > abs(best[1]):
            best = (symbol, score)
    if best is None:
        return None, 0
    return best[0], (1 if best[1] >= 0 else -1)


# ------------------------------------------------------------------- sizing
def unit_value_usd(symbol, price):
    """USD value of one base unit: price if quoted in USD, else 1."""
    base, _, quote = symbol.split(".")[0].partition("-")
    if quote == "USD":
        return price
    if base == "USD":
        return 1.0
    raise ValueError(f"{symbol} has no USD side")


def gross_rung(day_ret):
    """Bracket ladder: press winners, cut the rung when red."""
    if day_ret >= 0.02:
        return GROSS_PRESS
    if day_ret <= -0.02:
        return GROSS_CUT
    return GROSS_BASE


def bank_and_stop(cum_at_day_start):
    """Once the cumulative print is clear, bank sooner and stop tighter."""
    if cum_at_day_start >= 0.04:
        return BANK_DAY_CLEAR, DAY_STOP_CLEAR
    return BANK_DAY, DAY_STOP


def current_window(now):
    for start, end in WINDOWS:
        if start <= now < end:
            return start, end
    return None


# ------------------------------------------------------------------ account
def fetch_equity(key):
    doc = http_json(API + "/v1/account", key=key)
    equity = fnum(doc.get("equity"))
    if equity <= 0:
        raise RuntimeError(f"equity unavailable: {str(doc)[:200]}")
    return equity


def fetch_positions(key):
    """Signed qty per symbol from /v1/positions."""
    doc = http_json(API + "/v1/positions", key=key)
    out = {}
    for item in doc.get("items", []):
        symbol = str(item.get("symbol", ""))
        qty = fnum(item.get("qty"))
        side = str(item.get("side", "")).lower()
        if side in ("short", "sell") and qty > 0:
            qty = -qty
        if symbol and qty:
            out[symbol] = out.get(symbol, 0.0) + qty
    return out


class Trader:
    def __init__(self, key, commit8, state):
        self.key = key
        self.commit8 = commit8
        self.state = state

    def order_usd(self, symbol, delta_usd, price):
        """One market tranche of signed USD notional; returns filled USD."""
        if abs(delta_usd) < MIN_ORDER_USD:
            return 0.0
        unit = unit_value_usd(symbol, price)
        qty = math.floor(abs(delta_usd) / unit * 100) / 100.0
        if qty <= 0:
            return 0.0
        self.state["seq"] = int(self.state.get("seq", 0)) + 1
        tag = f"mf1.{self.commit8}.{self.state['seq']}"
        payload = {
            "client_order_id": tag,
            "symbol": symbol,
            "asset_class": "fx",
            "side": "buy" if delta_usd > 0 else "sell",
            "type": "market",
            "qty": f"{qty:.2f}",
            "time_in_force": "gtc",
        }
        try:
            doc = http_json(API + "/v1/orders", payload=payload, key=self.key)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            log(f"order {tag} {symbol} HTTP {exc.code}: {body[:300]}")
            return 0.0
        order = doc.get("order") if isinstance(doc.get("order"), dict) else doc
        filled = fnum(order.get("filled_qty")) * unit
        if filled == 0.0 and order.get("status") in ("accepted", "filled"):
            # The accept response reports filled_qty 0; the fill lands
            # asynchronously at full tranche size near the touch. Count
            # the tranche as filled — the next cycle's positions read
            # is the ground truth and corrects any shortfall.
            filled = qty * unit
        if delta_usd < 0:
            filled = -filled
        log(f"order {tag} {symbol} {payload['side']} qty={qty:.2f} "
            f"status={order.get('status')} filled_usd={filled:,.0f}")
        return filled

    def move_toward(self, symbol, current_usd, target_usd, price, equity):
        """Climb the ladder toward target in <=24%-of-equity tranches."""
        remaining = target_usd - current_usd
        for _ in range(ORDERS_PER_CYCLE):
            if abs(remaining) < max(MIN_ORDER_USD, equity * 0.01):
                break
            tranche = max(-TRANCHE * equity,
                          min(TRANCHE * equity, remaining))
            filled = self.order_usd(symbol, tranche, price)
            if filled == 0.0:
                break
            remaining -= filled
            time.sleep(1.5)
        return target_usd - remaining


# -------------------------------------------------------------------- state
def load_state():
    try:
        with open(STATE_PATH) as fh:
            return json.load(fh)
    except Exception:
        return {"seq": int(time.time()) % 100000, "days": {}}


def save_state(state):
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(state, fh, indent=1)
    os.replace(tmp, STATE_PATH)


def cycle(trader, state):
    now = datetime.now(timezone.utc)
    window = current_window(now)
    equity = fetch_equity(trader.key)
    positions = fetch_positions(trader.key)
    mids = kraken_mids()
    pos_usd = {s: q * unit_value_usd(s, mids[s])
               for s, q in positions.items() if s in mids}
    gross = sum(abs(v) for v in pos_usd.values())
    cum_ret = equity / START_EQUITY - 1.0
    log(f"equity={equity:,.2f} cum={cum_ret:+.3%} gross={gross/equity:.2f}x "
        f"positions={ {s: round(v) for s, v in pos_usd.items()} }")

    if window is None:
        # Market closed (New Year gap): nothing can trade; just report.
        if pos_usd:
            log("closed window with open position (scored at split close)")
        return
    _, end = window
    day_key = end.strftime("%Y-%m-%d")
    day = state.setdefault("days", {}).setdefault(day_key, {})
    if "start_equity" not in day:
        day.update(start_equity=equity, peak_day_ret=0.0, halted=False)
        symbol, side = pick_pair()
        day.update(symbol=symbol, side=side)
        log(f"new day {day_key}: pair={symbol} side={side:+d} "
            f"start_equity={equity:,.2f}")
    symbol, side = day.get("symbol"), int(day.get("side") or 0)
    if not symbol or symbol not in mids:
        log("no tradable pair this cycle")
        return
    day_ret = equity / day["start_equity"] - 1.0
    day["peak_day_ret"] = max(day.get("peak_day_ret", 0.0), day_ret)
    cum_at_start = day["start_equity"] / START_EQUITY - 1.0
    bank, stop = bank_and_stop(cum_at_start)

    flatten_at = end - timedelta(minutes=FLAT_BEFORE_CLOSE_MIN)
    reason = None
    if now >= flatten_at:
        reason = "split-close flatten"
    elif day.get("halted"):
        reason = day.get("halt_reason", "halted")
    elif day_ret >= bank:
        reason = f"bank +{bank:.1%} reached (day {day_ret:+.3%})"
    elif day_ret <= stop:
        reason = f"day stop {stop:.1%} hit (day {day_ret:+.3%})"
    elif (day["peak_day_ret"] >= PEAK_ARM
          and day_ret <= day["peak_day_ret"] - GIVEBACK_PP):
        reason = (f"giveback lock (peak {day['peak_day_ret']:+.3%} "
                  f"now {day_ret:+.3%})")
    if reason:
        if "split-close" not in reason:
            day.update(halted=True, halt_reason=reason)
        log(f"flatten: {reason}")
        for sym, usd in list(pos_usd.items()):
            trader.move_toward(sym, usd, 0.0, mids[sym], equity)
        return

    # One pair position for the day; anything else is closed first.
    for sym, usd in list(pos_usd.items()):
        if sym != symbol:
            trader.move_toward(sym, usd, 0.0, mids[sym], equity)
    target = side * gross_rung(day_ret) * equity
    current = pos_usd.get(symbol, 0.0)
    if (current and (current > 0) != (target > 0)):
        trader.move_toward(symbol, current, 0.0, mids[symbol], equity)
        current = 0.0
    log(f"day {day_key} {symbol} side={side:+d} day_ret={day_ret:+.3%} "
        f"target={target:,.0f} current={current:,.0f}")
    trader.move_toward(symbol, current, target, mids[symbol], equity)


def selftest():
    closes = [1.0 * (1.0004 ** i) for i in range(30)]
    assert momentum_score(closes) > 0
    assert momentum_score(closes[::-1]) < 0
    assert unit_value_usd("EUR-USD.KRAKEN", 1.06) == 1.06
    assert unit_value_usd("USD-CAD.KRAKEN", 1.44) == 1.0
    assert gross_rung(0.0) == GROSS_BASE
    assert gross_rung(0.03) == GROSS_PRESS
    assert gross_rung(-0.03) == GROSS_CUT
    assert bank_and_stop(0.0) == (BANK_DAY, DAY_STOP)
    assert bank_and_stop(0.09) == (BANK_DAY_CLEAR, DAY_STOP_CLEAR)
    inside = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
    gap = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
    assert current_window(inside) is not None
    assert current_window(gap) is None
    print("selftest ok: momentum sign, unit value, ladder rungs, "
          "bank/stop, windows")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return 0
    key = (os.environ.get("PREDICTED_API_KEY")
           or os.environ.get("CT_API_KEY") or "").strip()
    commit8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
    if not key or len(commit8) != 8:
        log("missing PREDICTED_API_KEY or RACE_COMMIT8")
        return 1
    state = load_state()
    trader = Trader(key, commit8, state)
    log(f"Sable Bracket Ladder live: handle={HANDLE} commit8={commit8} "
        f"poll={POLL_SEC}s gross rungs {GROSS_CUT:.0f}/{GROSS_BASE:.0f}/"
        f"{GROSS_PRESS:.0f}x bank=+{BANK_DAY:.0%} stop={DAY_STOP:.0%}")
    while True:
        try:
            cycle(trader, state)
        except Exception as exc:
            log(f"cycle failed: {exc}")
        save_state(state)
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    sys.exit(main())
