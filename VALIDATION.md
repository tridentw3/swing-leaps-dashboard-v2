# V1 vs V2 Validation Report
As-of 2026-12-23. IS = each stock from its own indicator_ready_date → latest (thresholds / V1 tuning fit on that same window); OOS = pooled 2025 + 2026 (Fold 1 fit through 2024-12-31, Fold 2 through 2025-12-31). Same universe, same prices, same ground-truth pivots for V1 and V2.

## 0. Data coverage audit
- Prices downloaded from 2019-01-01. indicator_ready_date = first trading day all 18 daily + weekly indicators are valid (strict full lookbacks: min_periods = full window for all 18 indicators — 52 full weeks for weekly drawdown/extension, 126 full days for daily, 26+9 bars for MACD; no partial-window value enters any percentile or V1 tuning).
- Median indicator_ready_date: **2019-12-30** (earliest 2019-12-30, latest 2023-11-27).
- Ready in 2019: **333** of 368; later: 2020: 8, 2021: 10, 2022: 12, 2023: 5.
- Late starters (ready after 2020): RVMD 2021-02-08, GFL 2021-03-01, WMG 2021-06-01, PCVX 2021-06-07, RKT 2021-08-02, SNOW 2021-09-13, PLTR 2021-09-27, DASH 2021-12-06, ABNB 2021-12-06, UPST 2021-12-13, SOFI 2022-01-03, EXE 2022-02-07, CPNG 2022-03-07, COIN 2022-04-11, APP 2022-04-11, GLBE 2022-05-09, PCOR 2022-05-16, OKLO 2022-07-05, HOOD 2022-07-25, TOST 2022-09-19, GFS 2022-10-24, IREN 2022-11-14, TPG 2023-01-09, CEG 2023-01-17, CRDO 2023-01-23, CRBG 2023-09-11, BAM 2023-11-27

## 1. Universe
- Portfolios imported (7), **'Original watch list' excluded**: Market indices (4); TipRanks Buy portfolio (46); AI stock ranker (41); Commercial biotech (15); E*TRADE screener (Oct-2026) (49); Mega/Large-cap Strong Buy screener (84); US growth screener (3-5yr EPS growth >12%) (155)
- Unique tickers after exclusion: 391 (3 belong to 2+ portfolios, tags kept). Analysed: **368**. Not analysed: **23**.
- Not analysed: AHR (only 0 valid indicator days before 2025 (< 252); indicator_ready_date 2025-02-03), ALAB (only 0 valid indicator days before 2025 (< 252); indicator_ready_date 2025-03-17), BTSG (only 0 valid indicator days before 2025 (< 252); indicator_ready_date 2025-01-21), CART (only 75 valid indicator days before 2025 (< 252); indicator_ready_date 2024-09-16), CBRS (only 154 daily bars (< 650)), CHYM (only 385 daily bars (< 650)), CORZ (only 0 valid indicator days before 2025 (< 252); indicator_ready_date 2025-01-21), CR (only 195 valid indicator days before 2025 (< 252); indicator_ready_date 2024-03-25), CRWV (only 437 daily bars (< 650)), FIG (only 352 daily bars (< 650)), GEV (only 0 valid indicator days before 2025 (< 252); indicator_ready_date 2025-03-24), HONA (only 133 daily bars (< 650)), MDLN (only 255 daily bars (< 650)), NBIS (only 545 daily bars (< 650)), Q (only 291 daily bars (< 650)), RDDT (only 0 valid indicator days before 2025 (< 252); indicator_ready_date 2025-03-17), SKHY (only 116 daily bars (< 650)), SN (only 109 valid indicator days before 2025 (< 252); indicator_ready_date 2024-07-29), SNDK (only 467 daily bars (< 650)), SUNB (only 206 daily bars (< 650)), TEM (only 633 daily bars (< 650)), VG (only 481 daily bars (< 650)), VIK (only 0 valid indicator days before 2025 (< 252); indicator_ready_date 2025-04-28)

## 2. Buy side (all 368 stocks, pooled)
| Metric | V1 IS | V1 OOS | V2 IS | V2 OOS |
|---|---|---|---|---|
| Signals scored (TP+FP) | 3266 | 1003 | 3711 | 1197 |
| TP / FP | 1806 / 1460 | 342 / 661 | 1303 / 2408 | 422 / 775 |
| Precision | 55.3% | 34.1% | 35.1% | 35.3% |
| IS→OOS precision gap (pts) |  | +21.2 |  | -0.1 |
| Recall (TP / pivots) | 47.3% (1806/3815) | 30.2% (342/1131) | 34.2% (1303/3815) | 37.3% (422/1131) |
| FPR (mean per stock) | 0.27% | 0.43% | 0.44% | 0.51% |
| Mean lag vs pivot (days) | -1.1 | -1.0 | -1.3 | -1.1 |
| Avg further drawdown in next 40d | -7.4% | -8.8% | -9.6% | -9.1% |

## 3a. Sell side (all 368 stocks, pooled)
| Metric | V1 IS | V1 OOS | V2 IS | V2 OOS |
|---|---|---|---|---|
| Signals scored (TP+FP) | 14424 | 3765 | 2980 | 957 |
| TP / FP | 2997 / 11427 | 574 / 3191 | 537 / 2443 | 183 / 774 |
| Precision | 20.8% | 15.2% | 18.0% | 19.1% |
| IS→OOS precision gap (pts) |  | +5.5 |  | -1.1 |
| Recall (TP / pivots) | 77.6% (2997/3860) | 50.7% (574/1133) | 13.9% (537/3860) | 16.2% (183/1133) |
| FPR (mean per stock) | 2.11% | 2.04% | 0.45% | 0.50% |
| Mean lag vs pivot (days) | -1.7 | -1.9 | -2.3 | -1.9 |
| Avg further run-up in next 40d | 12.6% | 15.2% | 13.2% | 18.5% |

## 3b. Exits and open trades
| Metric | V1 IS | V1 OOS | V2 IS | V2 OOS |
|---|---|---|---|---|
| Completed trades | 2203 | 603 | 1748 | 534 |
| Exits via Sell signal (count, %) | 1578 (72%) | 448 (74%) | 553 (32%) | 148 (28%) |
| Exits via 20-DMA trailing stop (count, %) | 625 (28%) | 155 (26%) | 1195 (68%) | 386 (72%) |
| Avg ROI/trade, signal exits | 26% | 24% | 34% | 59% |
| Avg ROI/trade, stop exits | 28% | 25% | 35% | 37% |
| Still-open trades | 112 | 114 | 185 | 192 |

## 4. Trade economics (simulated 2-yr ATM LEAPS, gain = 0.60 × stock move)
Win rate / avg ROI per completed trade / avg holding days exclude open trades; Total ROI per stock = mean over stocks of the sum of trade ROIs incl. open mark-to-market.

Each cell = win rate / avg ROI per trade / avg hold days / total ROI per stock.

| Group (n stocks) | V1 IS | V2 IS | V1 OOS | V2 OOS |
|---|---|---|---|---|
| **Overall (368)** | 87% / 26% / 41d / 155% | 90% / 35% / 108d / 164% | 85% / 24% / 45d / 37% | 95% / 43% / 73d / 58% |
| Indices (4) | 96% / 41% / 42d / 246% | 88% / 61% / 167d / 259% | 100% / 29% / 28d / 60% | 100% / 62% / 83d / 137% |
| TipRanks Buy (44) | 87% / 26% / 41d / 145% | 88% / 29% / 88d / 144% | 81% / 19% / 52d / 31% | 94% / 32% / 68d / 46% |
| AI stocks (35) | 91% / 28% / 27d / 141% | 94% / 43% / 73d / 226% | 93% / 25% / 25d / 41% | 98% / 48% / 50d / 80% |
| Biotech (15) | 92% / 28% / 41d / 175% | 96% / 40% / 91d / 192% | 79% / 22% / 51d / 28% | 94% / 48% / 66d / 43% |
| E*TRADE screener (46) | 86% / 26% / 39d / 142% | 90% / 30% / 88d / 145% | 85% / 24% / 42d / 31% | 97% / 39% / 67d / 44% |
| Mega/Large-cap (78) | 86% / 26% / 43d / 169% | 88% / 33% / 117d / 158% | 83% / 23% / 47d / 34% | 94% / 40% / 76d / 51% |
| US growth screener (149) | 87% / 26% / 43d / 153% | 90% / 36% / 126d / 159% | 85% / 27% / 48d / 42% | 94% / 46% / 80d / 63% |

## 5. Suitability
| Tier | V1 count | V2 count |
|---|---|---|
| Good | 156 | 183 |
| Watch | 137 | 140 |
| Risky | 75 | 45 |
| Mean score | 65.3 | 68.9 |

Stocks per portfolio by tier (V1 → V2 Good/Watch/Risky):

- Indices (4): 2/2/0 → 3/1/0
- TipRanks Buy (44): 14/18/12 → 14/21/9
- AI stocks (35): 12/16/7 → 11/22/2
- Biotech (15): 6/4/5 → 7/6/2
- E*TRADE screener (46): 9/16/21 → 13/21/12
- Mega/Large-cap (78): 36/31/11 → 43/26/9
- US growth screener (149): 78/51/20 → 93/44/12

**Top 5 improved (V1→V2 score):** SMTC 40→80; BCRX 41→80; C 50→89; PR 44→81; TWLO 41→78

**Top 5 degraded:** BABA 86→48; WELL 84→49; AXON 80→48; EXPD 83→51; GILD 86→55

### BLK side by side
|  | V1 | V2 |
|---|---|---|
| Suitability | 85 Good | 85 Good |
| IS Buy: signals / TP / precision / recall | 12 / 8 / 67% / 73% | 12 / 6 / 50% / 55% |
| IS Sell: signals / TP / precision / recall | 67 / 11 / 16% / 100% | 8 / 2 / 25% / 18% |
| OOS Buy: signals / TP / precision / recall | 2 / 2 / 100% / 50% | 2 / 2 / 100% / 50% |
| OOS Sell: signals / TP / precision / recall | 14 / 4 / 29% / 100% | 1 / 0 / 0% / 0% |

OOS trades (entry → exit, reason, ROI):

- **V1**: 2025-04-07→2025-05-14 HIGH signal 61%; 2026-03-09→2026-04-13 HIGH signal 19%
- **V2**: 2025-04-07→2025-06-13 trailing stop 65%; 2026-03-09→2026-05-19 trailing stop 23%

Ground-truth OOS swings (V1/V2 share them): 2025-04-08→2025-10-15 49%; 2025-11-20→2026-01-16 18%; 2026-03-12→2026-05-14 20%