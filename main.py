#!/usr/bin/env python3
"""Sandbox entrypoint: copy the bind receipt to /output/PREDICTED.json.

The live strategy is bot.py, running on our own infrastructure against
predicted.gg throughout the race window; the sandbox only proves the
bind. Falls back to a PREDICTED.json beside this file when /bot is not
the mount point (local runs).
"""
import os
import shutil
import sys


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = ["/bot/PREDICTED.json", os.path.join(here, "PREDICTED.json"),
                  "PREDICTED.json"]
    src = next((p for p in candidates if os.path.exists(p)), None)
    if src is None:
        print("PREDICTED.json not found", file=sys.stderr)
        return 1
    out_dir = "/output" if os.path.isdir("/output") else "."
    dst = os.path.join(out_dir, "PREDICTED.json")
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copyfile(src, dst)
    print(f"copied {src} -> {dst} ({os.path.getsize(dst)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
