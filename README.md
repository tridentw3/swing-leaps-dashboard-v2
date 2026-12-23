# Swing LEAPS Dashboard — V2 (REF Confluence)

Standalone V2 of the swing-trading dashboard. V1 lives, untouched, at `tridentw3/swing-leaps-dashboard`.

**Live:** https://tridentw3.github.io/swing-leaps-dashboard-v2/

Flags, per stock, swing **lows** (buy a 2-year ATM call) and swing **highs** (sell), validates them with an anchored walk-forward, and rates swing suitability. Educational only — not investment advice.

## V2 rules (no per-stock tuning)
- **Universe:** the 7 portfolios of `tridentw3/oversold-dashboard` (Original watch list excluded); multi-portfolio tags kept.
- **Data:** daily adjusted OHLCV from 2019-01-01 + native W-FRI weekly bars. Every one of the 18 indicators (9 daily + 9 weekly) uses its full lookback window (`min_periods` = window); `indicator_ready_date` = first day all 18 are valid.
- **Gates:** < 650 daily bars, or < 252 valid indicator days between ready date and 2024-12-31 → listed under *Not analysed*.
- **BUY:** ≥ 5/9 daily indicators in the stock's own bottom 10% today AND ≥ 5/9 weekly indicators in the bottom 10% within the last 5 trading days; 10-day cooldown. **SELL:** the mirror image at the top 10%.
- **Backstop:** exit on a close below the 20-DMA once +15% above entry.
- **Walk-forward:** IS = ready date → latest; Fold 1 fits through 2024-12-31 → scores 2025; Fold 2 fits through 2025-12-31 → scores 2026; OOS = pooled.
- **Suitability (100 pts, 8 drivers):** ROI/swing vs premium 20 · OOS buy precision (sample-adjusted) 20 · OOS trade ROI 15 · swings/yr 15 · LEAPS premium % of spot 10 · % time above 200-DMA 10 · swing regularity 5 · drawdown after buy 5. Good ≥ 70, Watch 50–69, Risky < 50.

See `VALIDATION.md` for the approved V1-vs-V2 validation report.

## Files
- `swing_engine.py` – indicators, signals, scoring, simulator, suitability
- `run_all.py` – universe → prices → `data/summary.json` + `data/s/<ticker>.json`
- `index.html` – static dashboard (Today board, Suitability, Stock detail, Methodology)
- `.github/workflows/nightly.yml` – nightly refresh (22:30 UTC, Mon–Fri) and commit of `data/`

## Run locally
```
pip install -r requirements.txt
python run_all.py
python -m http.server 8000   # open http://localhost:8000
```
Set `PRICE_CACHE=<pickle of {ticker: DataFrame}>` to skip the download.
