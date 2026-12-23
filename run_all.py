"""Nightly scan: universe -> prices (2019-01-01+) -> per-stock V2 analysis -> data/*.json for the static site."""
import json
import os
import pickle
import sys
import time
import urllib.request
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import yfinance as yf

import swing_engine as E

SRC = "https://raw.githubusercontent.com/tridentw3/oversold-dashboard/main/data/portfolios.json"
EXCLUDE = {"orig"}  # "Original watch list"
START = "2019-01-01"
YF = {"SPX": "^GSPC", "NDX": "^NDX", "COMP": "^IXIC", "DJI": "^DJI"}
SHORT = {"indices": "Market indices", "tipranks": "TipRanks Buy", "ai": "AI stock ranker", "biotech": "Commercial biotech",
         "etrade": "E*TRADE screener", "screener": "Mega/Large-cap Strong Buy", "growth": "US growth screener"}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
CACHE = os.environ.get("PRICE_CACHE")  # optional local pickle of {ticker: df} to skip the download


def load_universe():
    j = json.load(urllib.request.urlopen(SRC, timeout=60))
    ports = [p for p in j["portfolios"] if p["id"] not in EXCLUDE]
    ids = {p["id"] for p in ports}
    uni = {}
    for t, ps in j["membership"].items():
        keep = [p for p in ps if p in ids]
        if keep:
            uni[t] = keep
    return ports, uni


def download(tickers):
    if CACHE and os.path.exists(CACHE):
        with open(CACHE, "rb") as f:
            fr = pickle.load(f)
        return {t: fr[t] for t in tickers if t in fr}
    frames, rev = {}, {v: k for k, v in YF.items()}
    for i in range(0, len(tickers), 30):
        chunk = [YF.get(t, t) for t in tickers[i:i + 30]]
        for attempt in range(3):
            try:
                d = yf.download(chunk, start=START, auto_adjust=True, progress=False, group_by="ticker", threads=True)
                break
            except Exception as e:  # noqa: BLE001
                print("download retry", attempt, e, file=sys.stderr)
                time.sleep(3)
        else:
            continue
        for t in chunk:
            try:
                x = d[t] if len(chunk) > 1 else d
                if isinstance(x.columns, pd.MultiIndex):
                    x.columns = x.columns.get_level_values(0)
                x = x.dropna(subset=["Close"])
                if len(x):
                    frames[rev.get(t, t)] = x
            except Exception:  # noqa: BLE001
                pass
    return frames


MK = ("tp", "fp", "fn", "n_pivots", "precision", "recall", "fpr", "lag", "exc_mean")


def compact_metrics(m):
    return {k: {s: {q: m[k][s].get(q) for q in MK} for s in ("low", "high")} for k in ("IS", "OOS2025", "OOS2026", "OOS")}


def _div(a, b):
    return a / b if b else None


def aggregate(rows):
    out = {"n": len(rows)}
    for k in ("IS", "OOS"):
        out[k] = {}
        for s in ("low", "high"):
            tp = sum(r["m"][k][s]["tp"] for r in rows); fp = sum(r["m"][k][s]["fp"] for r in rows)
            fn = sum(r["m"][k][s]["fn"] for r in rows)
            fprs = [r["m"][k][s]["fpr"] for r in rows if r["m"][k][s]["fpr"] is not None]
            lags = [r["m"][k][s]["lag"] for r in rows if r["m"][k][s]["lag"] is not None]
            excs = [r["m"][k][s]["exc_mean"] for r in rows if r["m"][k][s]["exc_mean"] is not None]
            out[k][s] = dict(tp=tp, fp=fp, fn=fn, signals=tp + fp, precision=_div(tp, tp + fp), recall=_div(tp, tp + fn),
                             fpr=float(np.mean(fprs)) if fprs else None, lag=float(np.mean(lags)) if lags else None,
                             exc=float(np.mean(excs)) if excs else None)
        ts = [r["tsum"][k] for r in rows]
        sm = lambda f: sum(t[f] for t in ts)
        nc = sm("n_closed")
        out[k]["trades"] = dict(
            n_closed=nc, n_open=sm("n_open"), win=_div(sm("wins"), nc), avg_roi=_div(sm("roi_sum"), nc),
            avg_hold=_div(sm("hold_sum"), nc), n_sell=sm("n_sell"), n_stop=sm("n_stop"),
            pct_sell=_div(sm("n_sell"), nc), pct_stop=_div(sm("n_stop"), nc),
            roi_sell=_div(sm("roi_sell"), sm("n_sell")), roi_stop=_div(sm("roi_stop"), sm("n_stop")),
            total_roi_per_stock=float(np.mean([t["total_roi"] for t in ts])) if ts else None)
    rr = [r["swing"]["roi_per_swing"] for r in rows]
    out["avg_roi_per_swing"] = float(np.mean(rr)) if rr else None
    out["verdicts"] = {v: sum(1 for r in rows if r["suit"]["verdict"] == v) for v in ("Good", "Watch", "Risky")}
    out["status"] = {v: sum(1 for r in rows if r["today"]["status"] == v) for v in ("BUY", "SELL", "HOLD")}
    out["avg_suit"] = float(np.mean([r["suit"]["score"] for r in rows])) if rows else None
    return out


def main():
    os.makedirs(os.path.join(OUT, "s"), exist_ok=True)
    ports, uni = load_universe()
    tickers = sorted(uni)
    print(len(ports), "portfolios,", len(tickers), "tickers")
    frames = download(tickers)
    lasts = pd.Series({t: f.index[-1] for t, f in frames.items()})
    asof = lasts.mode().iloc[0]  # common as-of date; drops a partial/in-progress session
    rows, skipped = [], {}
    for t in tickers:
        df = frames.get(t)
        if df is None:
            skipped[t] = "no price data"
            continue
        try:
            r = E.analyze(t, df, asof)
        except E.Excluded as e:
            skipped[t] = str(e)
            continue
        except Exception as e:  # noqa: BLE001
            skipped[t] = f"analysis error: {e}"
            continue
        r["portfolios"] = uni[t]
        with open(os.path.join(OUT, "s", t.replace("^", "_") + ".json"), "w") as f:
            json.dump(r, f, separators=(",", ":"), allow_nan=False, default=lambda o: o.item() if hasattr(o, "item") else float(o))
        e = r["econ"]
        rows.append(dict(
            t=t, f=t.replace("^", "_"), ports=uni[t], asof=r["asof"], close=r["today"]["close"], ready=r["ready"],
            today={k: r["today"][k] for k in ("status", "d_low", "d_high", "w_low", "w_high", "w_low_now", "w_high_now",
                                              "low_conf_days", "high_conf_days", "low_signal_d", "high_signal_d",
                                              "stop_hit", "rsi", "pct_from_50")},
            open_position=r["today"]["open_position"],
            suit=dict(score=r["suit"]["score"], verdict=r["suit"]["verdict"], reasons=r["suit"]["reasons"],
                      strengths=r["suit"]["strengths"]),
            swing=dict(n=e["n_swings"], per_year=e["swings_per_year"], avg_pct=e["avg_pct"], avg_delta=e["avg_delta"],
                       roi_per_swing=e["roi_per_swing"], annual_roi=e["annual_roi"], worst_pct=e["worst_swing_pct"],
                       premium_now=e["premium_now"], premium_pct=e["premium_pct"], expected_gain=e["expected_gain_now"]),
            oos_trade=r["trades_stats"]["OOS"], is_trade=r["trades_stats"]["IS"], tsum=r["tsum"],
            m=compact_metrics(r["metrics"]), flags=r["flags"], oos_signals=r["oos_signals"],
            oos_eff_precision=r["oos_eff_precision"],
        ))
        print(f"{t:8s} {r['suit']['verdict']:6s} {r['suit']['score']:5.1f} {r['today']['status']}")

    if len(rows) < 0.7 * len(tickers):
        raise SystemExit(f"only {len(rows)}/{len(tickers)} tickers analysed; refusing to publish partial data")
    pout = []
    for p in ports:
        sub = [r for r in rows if p["id"] in r["ports"]]
        pout.append(dict(id=p["id"], name=p["name"], short=SHORT.get(p["id"], p["short"]), tickers=[r["t"] for r in sub], agg=aggregate(sub)))
    ready = pd.to_datetime([r["ready"] for r in rows])
    summary = dict(
        generated=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), asof=str(asof.date()), rows=rows,
        portfolios=pout, all=aggregate(rows), skipped=skipped, folds=E.FOLDS,
        coverage=dict(median_ready=str(ready.sort_values()[len(ready) // 2].date()), earliest_ready=str(ready.min().date()),
                      latest_ready=str(ready.max().date()), by_year={str(y): int((ready.year == y).sum()) for y in sorted(set(ready.year))}),
        constants=dict(tol_days=E.TOL_DAYS, tol_px=E.TOL_PX, capture=E.CAPTURE, iv_mult=E.IV_MULT, rfr=E.RFR,
                       trail_gain=E.TRAIL_GAIN, tail=E.P, votes=E.NV, weekly_window=E.WIN, cooldown=E.CD,
                       min_bars=E.MIN_BARS, min_pre_days=E.MIN_PRE_DAYS),
    )
    with open(os.path.join(OUT, "summary.json"), "w") as f:
        json.dump(summary, f, separators=(",", ":"), allow_nan=False, default=lambda o: o.item() if hasattr(o, "item") else float(o))
    print("done:", len(rows), "analysed,", len(skipped), "skipped")
    for k, v in skipped.items():
        print("  skipped", k, v)


if __name__ == "__main__":
    main()
