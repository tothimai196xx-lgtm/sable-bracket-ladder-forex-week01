"""Sandbox entrypoint for the Sable Bracket Ladder forex entry.

The live trading happens outside the sandbox: bot.py races the
predicted-forex-week-01 window on predicted.gg, picking one USD major
per trading day and climbing a bracket ladder straight to 14x gross
(16x when the day is green, 7x when it is red), banking the day at
+8% and stopping it at -4%. Inside the sandbox nothing trades; this
program only hands the grader the bind-by-receipt file, byte for byte,
so the signed receipt can be matched against the live agent.
"""

import json
import os
import sys

BIND_FILENAME = "PREDICTED.json"
SANDBOX_SOURCE_DIR = "/bot"
SANDBOX_OUTPUT_DIR = "/output"
MAX_BIND_BYTES = 16384

# The ladder bot.py trades live, restated here so the entrypoint
# documents the shape of the race it is bound to: one pair a day,
# gross max immediately, bank the print, never give a day back.
BASE_GROSS_RUNG = 14.0
PRESS_GROSS_RUNG = 16.0
CUT_GROSS_RUNG = 7.0
BANK_DAY_RETURN = 0.08
DAY_STOP_RETURN = -0.04
TRANCHE_EQUITY_CAP = 0.24


def candidate_sources():
    """Places the bind file may sit, most specific first."""
    here = os.path.dirname(os.path.abspath(__file__))
    seen = []
    for folder in (SANDBOX_SOURCE_DIR, here, os.getcwd()):
        path = os.path.join(folder, BIND_FILENAME)
        if path not in seen:
            seen.append(path)
    return seen


def load_bind_payload(raw):
    """Decode and sanity-check the bind document before copying it."""
    if not raw or len(raw) > MAX_BIND_BYTES:
        raise ValueError("bind file size out of range: %d bytes" % len(raw))
    payload = json.loads(raw.decode("utf-8"))
    handle = payload.get("handle")
    receipt = payload.get("receipt") or {}
    order = payload.get("order") or {}
    if not handle and not receipt.get("agent_id"):
        raise ValueError("bind file names no agent")
    if not receipt.get("signature"):
        raise ValueError("bind receipt carries no signature")
    nonce = order.get("client_order_id") or receipt.get("client_order_id") or ""
    if not nonce.startswith("mf1:"):
        raise ValueError("bind nonce missing mf1: prefix")
    return handle or receipt.get("agent_id")


def main():
    source = None
    for path in candidate_sources():
        if os.path.isfile(path):
            source = path
            break
    if source is None:
        print("no %s found beside the entrypoint" % BIND_FILENAME, file=sys.stderr)
        return 1
    with open(source, "rb") as handle_file:
        raw = handle_file.read()
    agent = load_bind_payload(raw)
    os.makedirs(SANDBOX_OUTPUT_DIR, exist_ok=True)
    destination = os.path.join(SANDBOX_OUTPUT_DIR, BIND_FILENAME)
    with open(destination, "wb") as out_file:
        out_file.write(raw)
    print("sable-bracket-ladder: bind for %s copied to %s (%d bytes)"
          % (agent, destination, len(raw)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
