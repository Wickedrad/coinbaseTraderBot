#!/usr/bin/env python3
"""Live TradingView read of BTC.D, USDT.D and context series (tvdatafeed, no login). Read-only research.

Writes one CSV per series and timeframe into --out (ts = bar open, UTC epoch ms; o,h,l,c,v) plus snapshot.json
(fetch time in UTC, last bar and last close per series and timeframe). The last bar of each file is the bar still
forming at fetch time, so its close is the live level.

Runs on a GitHub runner: the cloud session container cannot reach TradingView.
"""
import argparse
import calendar
import datetime as dt
import json
import os
import sys
import time

os.environ["TZ"] = "UTC"
if hasattr(time, "tzset"):
    time.tzset()

SERIES = {
    "BTC.D": ["CRYPTOCAP:BTC.D"],
    "USDT.D": ["CRYPTOCAP:USDT.D"],
    "USDC.D": ["CRYPTOCAP:USDC.D"],
    "ETH.D": ["CRYPTOCAP:ETH.D"],
    "OTHERS.D": ["CRYPTOCAP:OTHERS.D"],
    "TOTAL": ["CRYPTOCAP:TOTAL"],
    "TOTAL2": ["CRYPTOCAP:TOTAL2"],
    "TOTAL3": ["CRYPTOCAP:TOTAL3"],
    "BTCUSD": ["BITSTAMP:BTCUSD", "COINBASE:BTCUSD"],
    "ETHUSD": ["BITSTAMP:ETHUSD", "COINBASE:ETHUSD"],
    "ETHBTC": ["BITFINEX:ETHBTC", "BINANCE:ETHBTC"],
}
# timeframe -> (Interval attribute, bars)
TFS = {"1w": ("in_weekly", 900), "1d": ("in_daily", 1800), "4h": ("in_4_hour", 1500), "1h": ("in_1_hour", 1500), "15m": ("in_15_minute", 1000)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from tvDatafeed import Interval, TvDatafeed

    os.makedirs(a.out, exist_ok=True)
    tv = TvDatafeed()
    snap = {"fetchedUtc": None, "series": {}}
    got = failed = 0
    for name, cands in SERIES.items():
        for tf, (attr, bars) in TFS.items():
            df = used = None
            for full in cands:
                ex, sym = full.split(":", 1)
                for attempt in range(3):
                    try:
                        df = tv.get_hist(symbol=sym, exchange=ex, interval=getattr(Interval, attr), n_bars=bars)
                    except Exception as e:  # noqa: BLE001
                        print(f"  {full} {tf}: {type(e).__name__} {e} (attempt {attempt + 1})")
                        df = None
                    if df is not None and len(df):
                        used = full
                        break
                    time.sleep(2 + attempt * 3)
                if used:
                    break
            if not used:
                print(f"{name} {tf}: no data")
                failed += 1
                continue
            rows = []
            for ts, r in df.iterrows():
                ms = calendar.timegm(ts.to_pydatetime().timetuple()) * 1000
                v = r.get("volume", 0)
                rows.append(f"{ms},{r['open']},{r['high']},{r['low']},{r['close']},{0 if v != v else v}")
            with open(os.path.join(a.out, f"{name}_{tf}.csv"), "w") as f:
                f.write("ts,o,h,l,c,v\n" + "\n".join(rows) + "\n")
            last = df.iloc[-1]
            snap["series"].setdefault(name, {})[tf] = {"symbol": used, "bars": len(rows), "lastBarOpenUtc": df.index[-1].strftime("%Y-%m-%d %H:%M"), "lastClose": float(last["close"])}
            print(f"{name} {tf}: {len(rows)} bars, last {df.index[-1]} close {last['close']} ({used})")
            got += 1
            time.sleep(0.6)
    snap["fetchedUtc"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with open(os.path.join(a.out, "snapshot.json"), "w") as f:
        json.dump(snap, f, indent=1)
    print(f"done: {got} series-timeframes, {failed} failed, fetched {snap['fetchedUtc']} UTC")
    return 0 if got else 1


if __name__ == "__main__":
    sys.exit(main())
