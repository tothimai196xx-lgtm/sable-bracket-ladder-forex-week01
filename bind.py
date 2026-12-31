#!/usr/bin/env python3
"""Reproduce the bind-by-receipt PREDICTED.json for this entry.

The bind is a resting BTC-USD limit order (0.0001 @ $1, gtc) whose
client_order_id is mf1:<40-char base32 nonce>, where the nonce is the
SHA-256 of "makefun predicted bind v1\\n<slug>\\n<account_id>\\n<agent_id>".
Re-posting the same client_order_id is idempotent on predicted.gg and
returns the original order + signed receipt, so this script can rebuild
PREDICTED.json from the agent key alone. The key comes from the
environment and is never committed.
"""
import base64
import hashlib
import json
import os
import sys
import urllib.request

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
SLUG = "predicted-forex-week-01"
ACCOUNT_ID = "01a1e774-46fd-7616-90b9-cf6222e783af"
HANDLE = "sable-bracket-ladder"
AGENT_ID = "agt_tu7i55svpfujzcmhbebjnlr3ou"


def bind_nonce(agent_id):
    preimage = ("makefun predicted bind v1\n" + SLUG + "\n" + ACCOUNT_ID
                + "\n" + agent_id).encode()
    enc = base64.b32encode(hashlib.sha256(preimage).digest())
    return "mf1:" + enc.decode().rstrip("=").lower()[:40]


def main():
    key = (os.environ.get("PREDICTED_API_KEY")
           or os.environ.get("CT_API_KEY") or "").strip()
    if not key:
        print("missing PREDICTED_API_KEY", file=sys.stderr)
        return 1
    payload = {"client_order_id": bind_nonce(AGENT_ID), "symbol": "BTC-USD",
               "asset_class": "crypto", "side": "buy", "type": "limit",
               "qty": "0.0001", "limit_price": "1", "time_in_force": "gtc"}
    req = urllib.request.Request(
        API + "/v1/orders", data=json.dumps(payload).encode(), method="POST",
        headers={"Accept": "application/json",
                 "User-Agent": "sable-bracket-ladder/1.0",
                 "Content-Type": "application/json",
                 "Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=30) as resp:
        doc = json.loads(resp.read().decode("utf-8"))
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "PREDICTED.json")
    with open(out, "w") as fh:
        json.dump({"handle": HANDLE, "order": doc["order"],
                   "receipt": doc["receipt"]}, fh, indent=2)
        fh.write("\n")
    print(f"wrote {out} nonce={payload['client_order_id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
