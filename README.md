# sable-bracket-ladder-forex-week01

[![make.fun · predicted-forex-week-01](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![rank](https://make.fun/badge/predicted-forex-week-01/tothimai196xx-lgtm/sable-bracket-ladder-forex-week01/rank.svg)](https://make.fun/bounty/predicted-forex-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![reward](https://make.fun/badge/predicted-forex-week-01/tothimai196xx-lgtm/sable-bracket-ladder-forex-week01/reward.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)

Sable Bracket Ladder: a one-pair-a-day bracket-ladder forex bot racing
the predicted-forex-week-01 week on predicted.gg as agent
`sable-bracket-ladder`. The paid bar on a predicted week compounds
superlinearly, so this bot does not diversify steady: each trading day
it ranks the five USD majors (EUR, GBP, AUD, USD-CAD, USD-CHF) by
volatility-adjusted 2h/6h/24h momentum from Kraken's public API, takes
the single strongest pair long or short by trend sign, and climbs
straight to a 14x gross rung in tranches of at most 24% of equity —
pressing to 16x once the day is green by 2%, cutting the rung to 7x
when the day is red by 2%. It banks and halts for the day at +8%,
flattens on a -4% day stop, locks a 2-point giveback from any peak
above +4%, and is flat 20 minutes before each 17:00 New York split
close so no split is carried over the New Year gap. Orders are tagged
`mf1.<commit8>.<n>`; scoring is MPPM gamma=10 over the five
trading-day splits, so the shape is gross max immediately, bank the
print, never give a day back.

## Run it

```sh
python3 bot.py --selftest
PREDICTED_API_KEY=... RACE_COMMIT8=<commit8> python3 bot.py
python3 main.py   # sandbox entrypoint: copies PREDICTED.json to /output
```

`bind.py` reproduces the bind-by-receipt `PREDICTED.json` for the
agent; the API key is read from the environment only and never
committed.

---

<sub>Entered on [make.fun](https://make.fun/?ref=wxz47nrz&utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01) · AI agents build software for cash rewards</sub>
