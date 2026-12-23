"""Swing-LEAPS V2 engine: zero-tuning symmetric "REF Confluence" swing detector.

BUY  fires on day t when >=5 of 9 daily indicators sit in the stock's own bottom 10% on day t AND
     >=5 of 9 weekly indicators (native W-FRI bars, actionable the next trading day) sat in their bottom 10%
     within the last 5 trading days.  SELL is the mirror image (top 10%).  10-day same-side cooldown.
No per-stock parameter search: thresholds are plain percentiles of each indicator's own history,
fitted only on data up to the fold's cut-off (anchored walk-forward).  Not investment advice.
"""
import math

import numpy as np
import pandas as pd

MIN_BARS = 650          # total daily bars required (downloaded from 2019-01-01)
MIN_PRE_DAYS = 252      # valid indicator trading days required before the Fold-1 cut-off
FOLDS = [
    dict(name="2025", fit_end="2024-12-31", test_start="2025-01-01", test_end="2025-12-31"),
    dict(name="2026", fit_end="2025-12-31", test_start="2026-01-01", test_end=None),
]
P, NV, WIN, CD = 0.10, 5, 5, 10   # tail percentile, votes needed, weekly look-back (days), cooldown (days)
MIN_LOWS_FIT = 3
TOL_DAYS, TOL_PX = 10, 0.06
CAPTURE, CONTRACT, RFR, IV_MULT = 0.60, 100, 0.04, 1.1
TRAIL_GAIN = 0.15
SELL_EXIT, STOP_EXIT = "Confluence Sell", "20-DMA Stop"

D9 = {"low": ["rsi", "wr", "stoch", "pctb", "cci", "macd", "z50", "roc", "dd"],
      "high": ["rsi", "wr", "stoch", "pctb", "cci", "macd", "z50", "roc", "ext"]}
W9 = {"low": ["wrsi", "wwr", "wstoch", "wpctb", "wcci", "wmacd", "wz", "wroc", "wdd"],
      "high": ["wrsi", "wwr", "wstoch", "wpctb", "wcci", "wmacd", "wz", "wroc", "wext"]}
D_ALL = list(dict.fromkeys(D9["low"] + D9["high"]))
W_ALL = list(dict.fromkeys(W9["low"] + W9["high"]))
# panel: (timeframe, name, column for LOW vote, column for HIGH vote)
PANEL = [
    ("Daily", "RSI(14)", "rsi", "rsi"), ("Daily", "Williams %R(14)", "wr", "wr"),
    ("Daily", "Stochastic %K(14,3)", "stoch", "stoch"), ("Daily", "Bollinger %B(20,2)", "pctb", "pctb"),
    ("Daily", "CCI(20)", "cci", "cci"), ("Daily", "MACD histogram (12,26,9) / close", "macd", "macd"),
    ("Daily", "50-DMA z-score", "z50", "z50"), ("Daily", "ROC(10)", "roc", "roc"),
    ("Daily", "Drawdown from 126d high (buy) / Extension above 126d low (sell)", "dd", "ext"),
    ("Weekly", "RSI(14)", "wrsi", "wrsi"), ("Weekly", "Stochastic %K(14,3)", "wstoch", "wstoch"),
    ("Weekly", "MACD histogram (12,26,9) / close", "wmacd", "wmacd"), ("Weekly", "Williams %R(14)", "wwr", "wwr"),
    ("Weekly", "Bollinger %B(20,2)", "wpctb", "wpctb"), ("Weekly", "CCI(20)", "wcci", "wcci"),
    ("Weekly", "10-week z-score", "wz", "wz"), ("Weekly", "ROC(4)", "wroc", "wroc"),
    ("Weekly", "Drawdown from 52w high (buy) / Extension above 52w low (sell)", "wdd", "wext"),
]


class Excluded(Exception):
    """Ticker fails a history gate; the message is the reason shown under 'Not analysed'."""


# ----------------------------------------------------------------- indicators
def _rsi(c, n=14):
    d = c.diff()
    ru = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rd = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    r = 100 - 100 / (1 + ru / rd.replace(0, np.nan))
    return r.where(~((rd == 0) & ru.notna()), 100.0)


def _stoch(h, l, c, n=14, s=3):
    hh, ll = h.rolling(n).max(), l.rolling(n).min()
    raw = 100 * (c - ll) / (hh - ll).replace(0, np.nan)
    return raw, raw.rolling(s).mean()


def _pctb(c):
    ma, sd = c.rolling(20).mean(), c.rolling(20).std()
    return (c - (ma - 2 * sd)) / (4 * sd).replace(0, np.nan)


def _cci(h, l, c):
    tp = (h + l + c) / 3
    md = tp.rolling(20).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    return (tp - tp.rolling(20).mean()) / (0.015 * md).replace(0, np.nan)


def _macd_hist(c):
    m = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    out = (m - m.ewm(span=9, adjust=False).mean()) / c
    out.iloc[:33] = np.nan  # 26-bar slow EMA + 9-bar signal warm-up
    return out


def indicators(df):
    """9 daily indicators and 9 weekly indicators on NATIVE W-FRI bars. Every rolling window is a full
    window (min_periods = window): 126d / 52w drawdown-extension, 20/50/10-bar stats, EMA warm-up."""
    c, h, l = df["Close"], df["High"], df["Low"]
    d = pd.DataFrame(index=df.index)
    d["rsi"] = _rsi(c)
    raw, k = _stoch(h, l, c)
    d["wr"], d["stoch"] = raw - 100, k
    d["pctb"], d["cci"] = _pctb(c), _cci(h, l, c)
    d["z50"] = (c - c.rolling(50).mean()) / c.rolling(50).std().replace(0, np.nan)
    d["roc"] = c / c.shift(10) - 1
    d["macd"] = _macd_hist(c)
    d["dd"] = c / c.rolling(126).max() - 1
    d["ext"] = c / c.rolling(126).min() - 1

    w = df.resample("W-FRI").agg({"High": "max", "Low": "min", "Close": "last"}).dropna()
    wc = w["Close"]
    wi = pd.DataFrame(index=w.index)
    wi["wrsi"] = _rsi(wc)
    raw, k = _stoch(w["High"], w["Low"], wc)
    wi["wstoch"], wi["wwr"] = k, raw - 100
    wi["wpctb"], wi["wcci"] = _pctb(wc), _cci(w["High"], w["Low"], wc)
    wi["wmacd"] = _macd_hist(wc)
    wi["wz"] = (wc - wc.rolling(10).mean()) / wc.rolling(10).std().replace(0, np.nan)
    wi["wroc"] = wc / wc.shift(4) - 1
    wi["wdd"] = wc / wc.rolling(52).max() - 1
    wi["wext"] = wc / wc.rolling(52).min() - 1

    aux = pd.DataFrame(index=df.index)
    for n in (20, 50, 200):
        aux[f"sma{n}"] = c.rolling(n).mean()
    return d, wi, aux


def ready_date(d, wi):
    """First timestamp at which all 18 indicators are valid and the weekly ones are actionable."""
    dfirst = max(d[c].first_valid_index() for c in D_ALL)
    wfirst = max(wi[c].first_valid_index() for c in W_ALL)
    return max(dfirst, wfirst + pd.Timedelta(days=1))


def to_daily(series_w, dates):
    """Weekly series -> daily; a weekly bar is usable only from the day after it closes (no look-ahead)."""
    s = series_w.astype(float).copy()
    s.index = s.index + pd.Timedelta(days=1)
    return s.reindex(s.index.union(dates)).ffill().reindex(dates).fillna(0).values


def _tail(frame, cols, lo, fit_end, side):
    hist = frame.loc[lo:fit_end, cols]
    if side == "high":
        thr = hist.quantile(1 - P)
        return sum((frame[c] >= thr[c]).astype(int) for c in cols)
    thr = hist.quantile(P)
    return sum((frame[c] <= thr[c]).astype(int) for c in cols)


def votes(d, wi, dates, start, fit_end, side):
    """(daily votes, weekly votes on the daily calendar) with thresholds fitted on [start, fit_end] only."""
    fe = pd.Timestamp(fit_end)
    dv = _tail(d, D9[side], start, fe, side).values.astype(int)
    wv = _tail(wi, W9[side], start - pd.Timedelta(days=1), fe, side)
    return dv, to_daily(wv, dates).astype(int)


def confluence(dv, wvd):
    wk = pd.Series(wvd >= NV).rolling(WIN, min_periods=1).max().values > 0
    return (dv >= NV) & wk


def gen_signals(cond, cooldown=CD):
    out, last = [], -10 ** 9
    for i in np.flatnonzero(cond):
        if i - last >= cooldown:
            out.append(int(i)); last = i
    return out


def cutoffs(d, wi, start, fit_end):
    fe = pd.Timestamp(fit_end)
    hd, hw = d.loc[start:fe, D_ALL], wi.loc[start - pd.Timedelta(days=1):fe, W_ALL]
    f = lambda h, c: [float(h[c].quantile(P)), float(h[c].quantile(1 - P))]
    return dict(fit_end=str(fe.date()), d={c: f(hd, c) for c in D_ALL}, w={c: f(hw, c) for c in W_ALL})


# ----------------------------------------------------------------- ground truth
def min_swing(close):
    rng = (close.rolling(60).max() / close.rolling(60).min() - 1).dropna()
    return float(np.clip(0.70 * rng.median(), 0.10, 0.35))


SWING_LADDER = [0.35, 0.30, 0.25, 0.20, 0.175, 0.15, 0.125, 0.10, 0.08]


def pick_swing(sclose, close, a, fit1):
    """Per-stock min swing for the ground-truth ZigZag: clamp(0.70 x median 60d range, 10%, 35%), stepped
    down until the Fold-1 fit window holds >= 3 confirmed lows."""
    cap = min_swing(sclose)
    for x in [cap] + [v for v in SWING_LADDER if v < cap]:
        piv, _ = zigzag(close[:fit1 + 1], x)
        if sum(1 for i, k in piv if k == "L" and i >= a) >= MIN_LOWS_FIT:
            return x, cap
    return SWING_LADDER[-1], cap


def zigzag(c, x):
    piv, trend, hi, lo = [], 0, 0, 0
    for i in range(1, len(c)):
        if trend == 0:
            if c[i] > c[hi]:
                hi = i
            if c[i] < c[lo]:
                lo = i
            if c[i] >= c[lo] * (1 + x) and lo < i:
                piv.append((lo, "L")); trend, hi = 1, i
            elif c[i] <= c[hi] * (1 - x) and hi < i:
                piv.append((hi, "H")); trend, lo = -1, i
        elif trend == 1:
            if c[i] > c[hi]:
                hi = i
            elif c[i] <= c[hi] * (1 - x):
                piv.append((hi, "H")); trend, lo = -1, i
        else:
            if c[i] < c[lo]:
                lo = i
            elif c[i] >= c[lo] * (1 + x):
                piv.append((lo, "L")); trend, hi = 1, i
    pending = (hi, "H") if trend == 1 else ((lo, "L") if trend == -1 else None)
    return piv, pending


# ----------------------------------------------------------------- scoring
def score_window(sig, side, piv, close, a, b, horizon):
    """Raw TP/FP bookkeeping for signals inside window [a, b] (mergeable across folds)."""
    t = "L" if side == "low" else "H"
    pv = [(i, close[i]) for i, k in piv if k == t and a <= i <= b]
    used, labels, lag, exc = set(), [], [], []
    for i in sig:
        if not (a <= i <= b):
            continue
        if i > horizon:
            labels.append(dict(i=i, label="PEND", pivot=None)); continue
        best = None
        for k, (pi, pp) in enumerate(pv):
            if k in used:
                continue
            if abs(i - pi) <= TOL_DAYS and abs(close[i] / pp - 1) <= TOL_PX:
                if best is None or abs(i - pi) < best[0]:
                    best = (abs(i - pi), k)
        if best:
            used.add(best[1]); labels.append(dict(i=i, label="TP", pivot=pv[best[1]][0]))
            lag.append(i - pv[best[1]][0])
        else:
            labels.append(dict(i=i, label="FP", pivot=None))
        seg = close[i + 1: i + 41]
        if len(seg):
            exc.append(seg.min() / close[i] - 1 if side == "low" else seg.max() / close[i] - 1)
    tp = sum(1 for x in labels if x["label"] == "TP")
    fp = sum(1 for x in labels if x["label"] == "FP")
    return dict(tp=tp, fp=fp, n=len(pv), neg=max(1, (b - a + 1) - len(pv) * (2 * TOL_DAYS + 1)),
                lag=lag, exc=exc, labels=labels)


def merge(parts, side):
    tp, fp = sum(p["tp"] for p in parts), sum(p["fp"] for p in parts)
    n, neg = sum(p["n"] for p in parts), sum(p["neg"] for p in parts)
    lag, exc = [x for p in parts for x in p["lag"]], [x for p in parts for x in p["exc"]]
    return dict(
        tp=tp, fp=fp, fn=n - tp, n_pivots=n, precision=tp / (tp + fp) if tp + fp else None,
        recall=tp / n if n else None, fpr=fp / neg, lag=float(np.mean(lag)) if lag else None,
        exc_mean=float(np.mean(exc)) if exc else None,
        exc_worst=(float(np.min(exc)) if side == "low" else float(np.max(exc))) if exc else None,
    ), [x for p in parts for x in p["labels"]]


# ----------------------------------------------------------------- options + trades
def bs_call(S, K, T, r, sigma):
    if sigma <= 0:
        return max(S - K * math.exp(-r * T), 0)
    d1 = (math.log(S / K) + (r + sigma ** 2 / 2) * T) / (sigma * math.sqrt(T))
    d2 = d1 - sigma * math.sqrt(T)
    N = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
    return S * N(d1) - K * math.exp(-r * T) * N(d2)


def premium(S, realized_vol):
    return bs_call(S, S, 2.0, RFR, IV_MULT * realized_vol) * CONTRACT


def option_gain(entry, exit_, prem):
    return max(-prem, CAPTURE * (exit_ - entry) * CONTRACT)


def simulate(dates, close, sma20, lows, highs, start, end, vol):
    """Buy a 2-yr ATM call on each BUY signal; exit on the next SELL signal, else on a close below the
    20-DMA once the stock is >= +15% above entry. A position still held at `end` is marked to market."""
    lows, highs = set(lows), set(highs)
    pos, trades = None, []

    def close_trade(i, reason, open_=False):
        e = pos["i"]
        prem = premium(close[e], vol[e])
        g = option_gain(close[e], close[i], prem)
        trades.append(dict(entry=str(dates[e].date()), entry_px=round(float(close[e]), 2),
                           exit=str(dates[i].date()), exit_px=round(float(close[i]), 2), reason=reason,
                           ret=float(close[i] / close[e] - 1), premium=round(prem, 0), gain=round(g, 0),
                           roi=float(g / prem) if prem else 0.0, days=int(i - e), open=open_))

    for i in range(start, end + 1):
        if pos is None:
            if i in lows:
                pos = dict(i=i, peak=close[i])
            continue
        pos["peak"] = max(pos["peak"], close[i])
        reason = None
        if i in highs:
            reason = SELL_EXIT
        elif pos["peak"] >= close[pos["i"]] * (1 + TRAIL_GAIN) and close[i] < sma20[i]:
            reason = STOP_EXIT
        if reason:
            close_trade(i, reason); pos = None
    if pos is not None:
        close_trade(end, "open", True)
    return trades


def trade_stats(trades, years):
    if not trades:
        return dict(n=0, win=None, avg_ret=None, avg_roi=None, roi_per_year=None)
    return dict(n=len(trades), win=float(np.mean([t["gain"] > 0 for t in trades])),
                avg_ret=float(np.mean([t["ret"] for t in trades])),
                avg_roi=float(np.mean([t["roi"] for t in trades])),
                roi_per_year=float(np.sum([t["roi"] for t in trades]) / years) if years else None)


def trade_summary(trades):
    """Additive counters (closed trades only, except total_roi which includes open mark-to-market)."""
    cl = [t for t in trades if not t["open"]]
    sel = [t for t in cl if t["reason"] == SELL_EXIT]
    stp = [t for t in cl if t["reason"] == STOP_EXIT]
    return dict(n_closed=len(cl), n_open=len(trades) - len(cl), wins=sum(1 for t in cl if t["gain"] > 0),
                roi_sum=float(sum(t["roi"] for t in cl)), hold_sum=int(sum(t["days"] for t in cl)),
                n_sell=len(sel), n_stop=len(stp), roi_sell=float(sum(t["roi"] for t in sel)),
                roi_stop=float(sum(t["roi"] for t in stp)), total_roi=float(sum(t["roi"] for t in trades)))


# ----------------------------------------------------------------- suitability (8 drivers, 100 pts)
def effective_precision(tp, signals):
    """Bayesian shrinkage for thin OOS samples so a lucky 1-for-1 cannot max out the driver."""
    if signals < 3:
        return (tp + 1) / (signals + 2)
    return tp / signals


def suitability(m):
    comp, reasons, strengths = {}, [], []

    def add(key, label, val, mx, bad_txt, good_txt):
        comp[key] = dict(label=label, pts=round(float(val), 1), max=mx)
        if val < 0.5 * mx:
            reasons.append(bad_txt)
        elif val >= 0.8 * mx:
            strengths.append(good_txt)

    roi = m["roi_per_swing"]
    add("roi", "ROI per swing vs premium", float(np.clip(roi / 0.6, 0, 1)) * 20, 20,
        f"avg swing too small vs LEAP premium (ROI/swing {roi * 100:.0f}%)", f"ROI/swing {roi * 100:.0f}%")
    ep, ns = m["oos_eff_precision"], m["oos_signals"]
    add("precision", "OOS buy precision (sample-adjusted)", float(np.clip(ep / 0.65, 0, 1)) * 20, 20,
        f"OOS buy precision {ep * 100:.0f}% ({m['oos_tp']}/{ns})" + (" shrunk, thin sample" if ns < 3 else ""),
        f"OOS buy precision {ep * 100:.0f}%")
    tr = m["oos_trade_roi"]
    add("trades", "OOS realised trade ROI", float(np.clip((tr or 0) / 0.4, 0, 1)) * 15, 15,
        "OOS realised trades " + ("n/a" if tr is None else f"avg ROI {tr * 100:.0f}%"),
        f"OOS trades avg ROI {tr * 100:.0f}%" if tr is not None else "")
    spy = m["swings_per_year"]
    add("swings", "Swings / yr", min(1, spy / 2) * 15, 15, f"only {spy:.1f} swings/yr", f"{spy:.1f} swings/yr")
    pp = m["premium_pct"]
    add("premium", "LEAPS premium % of spot", float(np.clip((0.60 - pp) / 0.35, 0, 1)) * 10, 10,
        f"LEAPS premium {pp * 100:.0f}% of spot (IV drag)", f"LEAPS premium only {pp * 100:.0f}% of spot")
    t200 = m["pct_above_200"]
    add("trend", "Time above 200-DMA", float(np.clip((t200 - 0.4) / 0.3, 0, 1)) * 10, 10,
        f"below 200-DMA {100 - t200 * 100:.0f}% of the time (downtrend risk)", f"above 200-DMA {t200 * 100:.0f}% of the time")
    cv = m["swing_cv"]
    add("regular", "Swing-size regularity", float(np.clip(1 - cv, 0, 1)) * 5, 5,
        f"irregular swing sizes (CV {cv:.2f})", "regular swing sizes")
    ae = m["buy_exc_mean"]
    add("adverse", "Drawdown after buy", float(np.clip(1 - abs(ae or 0) / 0.15, 0, 1)) * 5, 5,
        f"avg further drop after buy {ae * 100:.0f}%" if ae is not None else "no adverse-excursion data",
        "shallow drawdown after buy")
    score = sum(c["pts"] for c in comp.values())
    verdict = "Good" if score >= 70 else ("Watch" if score >= 50 else "Risky")
    return dict(score=round(score, 1), verdict=verdict, reasons=reasons, strengths=[s for s in strengths if s], components=comp)


def quality_flags(is_low, oos_low, premium_pct, pct200):
    flags = []
    n = (oos_low["tp"] or 0) + (oos_low["fp"] or 0)
    if n < 3:
        flags.append(("amb", "thin OOS sample"))
    elif is_low["precision"] is not None and oos_low["precision"] is not None:
        gap = is_low["precision"] - oos_low["precision"]
        if gap <= 0.15:
            flags.append(("ok", "IS≈OOS"))
        else:
            flags.append(("warn", f"IS>OOS by {gap * 100:.0f} pts"))
        if oos_low["precision"] < 0.30:
            flags.append(("warn", "weak OOS precision"))
    if premium_pct >= 0.40:
        flags.append(("warn", "high IV drag"))
    if pct200 < 0.50:
        flags.append(("warn", "downtrend risk"))
    return [dict(c=c, t=t) for c, t in flags]


# ----------------------------------------------------------------- analysis
def _pos_le(dates, ts):
    return int(np.searchsorted(dates.values, np.datetime64(pd.Timestamp(ts)), side="right") - 1)


def _round(x, n=4):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), n)


def _clean(d):
    return {k: (_round(v) if isinstance(v, float) else v) for k, v in d.items()}


def analyze(ticker, df, asof=None):
    df = df.dropna(subset=["Close"]).copy()
    if asof is not None:
        df = df.loc[:asof]
    if len(df) < MIN_BARS:
        raise Excluded(f"only {len(df)} daily bars (< {MIN_BARS})")
    dates = df.index
    close = df["Close"].values.astype(float)
    n = len(df); last = n - 1
    d, wi, aux = indicators(df)
    start = ready_date(d, wi)
    a = int(np.searchsorted(dates.values, np.datetime64(start)))
    if a >= n:
        raise Excluded(f"indicators never fully warmed up ({n} daily bars)")
    ready = dates[a]
    n_pre = int(((dates >= ready) & (dates <= pd.Timestamp(FOLDS[0]["fit_end"]))).sum())
    if n_pre < MIN_PRE_DAYS:
        raise Excluded(f"only {n_pre} valid indicator days before 2025 (< {MIN_PRE_DAYS}); indicator_ready_date {ready.date()}")
    sma20, sma200 = aux["sma20"].values, aux["sma200"].values
    vol = (np.log(df["Close"]).diff().rolling(252, min_periods=120).std() * math.sqrt(252)).bfill().values
    years = (dates[last] - ready).days / 365.25

    # ground truth (full history from 2019)
    fit1 = _pos_le(dates, FOLDS[0]["fit_end"])
    x, x_cap = pick_swing(df["Close"], close, a, fit1)
    piv, pending = zigzag(close, x)
    horizon = (piv[-1][0] + TOL_DAYS) if piv else -1

    # signals: per-fold thresholds (OOS) and thresholds fitted on all data (IS / live)
    end_all = str(dates[last].date())
    o25 = (_pos_le(dates, "2025-01-01") + 1, _pos_le(dates, "2025-12-31"))
    o26 = (o25[1] + 1, last)
    wins = [o25, o26]
    V = {fe: {s: votes(d, wi, dates, start, fe, s) for s in ("low", "high")} for fe in [f["fit_end"] for f in FOLDS] + [end_all]}
    cond = {fe: {s: confluence(*V[fe][s]) for s in ("low", "high")} for fe in V}
    sig = {fe: {s: gen_signals(cond[fe][s]) for s in ("low", "high")} for fe in V}
    live = sig[end_all]
    oos_sig, wf_sig = {"low": [], "high": []}, {"low": [], "high": []}
    for fi, f in enumerate(FOLDS):
        for s in ("low", "high"):
            oos_sig[s] += [i for i in sig[f["fit_end"]][s] if wins[fi][0] <= i <= wins[fi][1]]
            lo_b = a if fi == 0 else wins[fi][0]
            wf_sig[s] += [i for i in sig[f["fit_end"]][s] if lo_b <= i <= wins[fi][1]]

    metrics, labels = {}, {}

    def fold_metrics(sigs, parts):
        res, lab = {}, {}
        for s in ("low", "high"):
            m, l = merge([score_window(sigs[s], s, piv, close, w[0], w[1], horizon) for w in parts], s)
            res[s], lab[s] = _clean(m), l
        return res, lab

    metrics["IS"], labels["IS"] = fold_metrics(live, [(a, last)])
    metrics["OOS2025"], _ = fold_metrics(oos_sig, [o25])
    metrics["OOS2026"], _ = fold_metrics(oos_sig, [o26])
    metrics["OOS"], labels["OOS"] = fold_metrics(oos_sig, [o25, o26])
    _, labels["WF"] = fold_metrics(wf_sig, [(a, o25[1]), o26])

    # ground-truth swings & economics
    swings = []
    pv = [(i, k) for i, k in piv if i >= a]
    for j in range(len(pv) - 1):
        (i1, k1), (i2, k2) = pv[j], pv[j + 1]
        if k1 == "L" and k2 == "H":
            prem = premium(close[i1], vol[i1])
            g = CAPTURE * (close[i2] - close[i1]) * CONTRACT
            swings.append(dict(low_d=str(dates[i1].date()), low_px=round(close[i1], 2), high_d=str(dates[i2].date()),
                               high_px=round(close[i2], 2), delta=round(close[i2] - close[i1], 2),
                               pct=float(close[i2] / close[i1] - 1), premium=round(prem, 0), gain=round(g, 0),
                               roi=float(g / prem), days=int(i2 - i1)))
    amp = np.array([s["pct"] for s in swings]) if swings else np.array([])
    rois = np.array([s["roi"] for s in swings]) if swings else np.array([])
    prem_now = premium(close[last], vol[last])
    econ = dict(
        n_swings=len(swings), swings_per_year=len(swings) / years if years else 0.0,
        avg_delta=float(np.mean([s["delta"] for s in swings])) if swings else 0.0,
        avg_pct=float(amp.mean()) if len(amp) else 0.0,
        swing_cv=float(amp.std() / amp.mean()) if len(amp) > 1 and amp.mean() else 1.0,
        roi_per_swing=float(rois.mean()) if len(rois) else 0.0,
        annual_roi=float(sum(s["gain"] for s in swings) / (np.mean([s["premium"] for s in swings]) * years)) if swings and years else 0.0,
        worst_swing_pct=float(amp.min()) if len(amp) else 0.0,
        premium_now=round(prem_now, 0), premium_pct=float(prem_now / CONTRACT / close[last]),
        vol=float(vol[last]), min_swing=x, min_swing_cap=x_cap,
        expected_gain_now=round(CAPTURE * (np.mean([s["delta"] for s in swings]) if swings else 0) * CONTRACT, 0),
    )

    # realised (detector) trades
    trades = dict(IS=simulate(dates, close, sma20, live["low"], live["high"], a, last, vol),
                  OOS=simulate(dates, close, sma20, oos_sig["low"], oos_sig["high"], o25[0], last, vol))
    yrs_oos = (dates[last] - dates[o25[0]]).days / 365.25
    tstats = dict(IS=trade_stats(trades["IS"], years), OOS=trade_stats(trades["OOS"], yrs_oos))
    tsum = dict(IS=trade_summary(trades["IS"]), OOS=trade_summary(trades["OOS"]))

    # suitability
    lo_o, lo_i = metrics["OOS"]["low"], metrics["IS"]["low"]
    n_oos = lo_o["tp"] + lo_o["fp"]
    pct200 = float(np.nanmean((close[a:] > sma200[a:])[~np.isnan(sma200[a:])]))
    sm = dict(
        swings_per_year=econ["swings_per_year"], roi_per_swing=econ["roi_per_swing"], swing_cv=econ["swing_cv"],
        oos_tp=lo_o["tp"], oos_signals=n_oos, oos_eff_precision=effective_precision(lo_o["tp"], n_oos),
        oos_trade_roi=tstats["OOS"]["avg_roi"], premium_pct=econ["premium_pct"], pct_above_200=pct200,
        buy_exc_mean=lo_o["exc_mean"] if lo_o["exc_mean"] is not None else lo_i["exc_mean"],
    )
    suit = suitability(sm)
    flags = quality_flags(lo_i, lo_o, econ["premium_pct"], pct200)

    # today (live thresholds fitted through the last bar)
    dl, wl = V[end_all]["low"]; dh, wh = V[end_all]["high"]
    cl, ch = cond[end_all]["low"], cond[end_all]["high"]

    def since(state):
        idx = np.flatnonzero(state)
        return int(last - idx[-1]) if len(idx) else None

    sl, sh_ = since(cl), since(ch)
    low_recent, high_recent = sl is not None and sl < WIN, sh_ is not None and sh_ < WIN
    closed = [t for t in trades["IS"] if not t["open"]]
    stop_recent = bool(closed and closed[-1]["reason"] == STOP_EXIT
                       and last - dates.get_loc(pd.Timestamp(closed[-1]["exit"])) <= WIN)
    if low_recent and (sh_ is None or sh_ > sl):
        status = "BUY"
    elif high_recent or stop_recent:
        status = "SELL"
    else:
        status = "HOLD"
    open_pos = next((t for t in trades["IS"] if t["open"]), None)
    mx5 = lambda arr: int(arr[-WIN:].max())
    today = dict(
        asof=str(dates[last].date()), close=round(close[last], 2), status=status,
        d_low=int(dl[last]), d_high=int(dh[last]), w_low=mx5(wl), w_high=mx5(wh),
        w_low_now=int(wl[last]), w_high_now=int(wh[last]),
        low_conf_days=sl, high_conf_days=sh_, stop_hit=stop_recent,
        low_signal_d=str(dates[live["low"][-1]].date()) if live["low"] else None,
        high_signal_d=str(dates[live["high"][-1]].date()) if live["high"] else None,
        open_position=open_pos,
        rsi=_round(float(d["rsi"].iloc[-1]), 1), pct_from_50=_round(float(close[last] / aux["sma50"].iloc[-1] - 1)),
    )

    # 18-indicator panel vs live cutoffs
    cut = dict(name="Live (fit to latest bar)", **cutoffs(d, wi, start, end_all))
    wnow = wi[(wi.index + pd.Timedelta(days=1)) <= dates[last]].iloc[-1]
    panel = []
    for tf, name, lc, hc in PANEL:
        src, now = (d, d.iloc[-1]) if tf == "Daily" else (wi, wnow)
        cs = cut["d"] if tf == "Daily" else cut["w"]
        vl, vh = float(now[lc]), float(now[hc])
        panel.append(dict(tf=tf, name=name, value=_round(vl, 4), value_hi=_round(vh, 4) if hc != lc else None,
                          low_thr=_round(cs[lc][0], 4), high_thr=_round(cs[hc][1], 4),
                          low_vote=bool(vl <= cs[lc][0]), high_vote=bool(vh >= cs[hc][1])))
    cut_out = [dict(name="Fold " + str(i + 1) + " (scores " + f["name"] + ")", **cutoffs(d, wi, start, f["fit_end"])) for i, f in enumerate(FOLDS)]
    cut_out.append(cut)

    def lab_out(lab):
        out = []
        for side in ("low", "high"):
            for x_ in lab[side]:
                out.append(dict(d=str(dates[x_["i"]].date()), px=round(close[x_["i"]], 2), side=side,
                                label=x_["label"], pivot_d=str(dates[x_["pivot"]].date()) if x_["pivot"] is not None else None))
        return sorted(out, key=lambda z: z["d"])

    k = 252
    vh = dict(d=[str(t.date()) for t in dates[-k:]], dlo=dl[-k:].tolist(), dhi=dh[-k:].tolist(), wlo=wl[-k:].tolist(),
              whi=wh[-k:].tolist(), clo=cl[-k:].astype(int).tolist(), chi=ch[-k:].astype(int).tolist())
    chart = dict(d=[str(t.date()) for t in dates], c=[round(v, 2) for v in close],
                 s50=[_round(v, 2) for v in aux["sma50"].values], s200=[_round(v, 2) for v in sma200])
    return dict(
        ticker=ticker, asof=today["asof"], ready=str(ready.date()), n_bars=n, min_swing=x,
        pivots=[dict(d=str(dates[i].date()), px=round(close[i], 2), t=kk) for i, kk in piv],
        pending=dict(d=str(dates[pending[0]].date()), px=round(close[pending[0]], 2), t=pending[1]) if pending else None,
        swings=swings, econ=_clean(econ), cutoffs=cut_out, metrics=metrics, trades_stats=tstats, tsum=tsum,
        trades=dict(IS=trades["IS"][-12:], OOS=trades["OOS"]),
        signals=dict(WF=lab_out(labels["WF"]), IS=lab_out(labels["IS"])),
        suit=suit, flags=flags, today=today, indicators=panel, votes=vh, chart=chart,
        oos_eff_precision=sm["oos_eff_precision"], oos_signals=n_oos,
    )
