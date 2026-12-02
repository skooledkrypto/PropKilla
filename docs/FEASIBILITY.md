# FEASIBILITY SCREEN (Phase 1)

Written by `research/feasibility.py`. Question: can **one contract** of each TradeDay-permitted product be traded inside the FastPass 50K drawdown ($2,000), and are costs small next to a normal day's range?

Data: Databento daily bars, 2021-12-01 to 2026-12-01, most active contract each day. A day is a 24-hour UTC window, not the exchange session. No strategy was tested here.

## Result

**4 of 40 products pass:** MES, M2K, MYM, MCL.

## Pass rules (fixed before the download)

Judged on the last 504 trading days (about 2 years). A product passes only if all three hold:

1. **Size:** the average daily range of one contract (previous 20 days) is above $500 (25% of the drawdown) on no more than 20% of days.
2. **Costs:** commission plus slippage for one round turn is at most 5% of the median daily range.
3. **Liquidity:** the most active contract trades at least 10,000 contracts on a median day.

Cost assumptions (placeholders; TradeDay publishes no commission schedule): $1.50 per round turn for micros, $5.00 for full-size contracts, plus 1 tick of slippage per side.

## Products that pass (last 2 years, 1 contract)

| Product | Name | Median day range | Worst 1% of days | Biggest day | Days a 1-range loss tops $500 | Costs per trade | Costs as % of range | Median volume |
|---|---|---|---|---|---|---|---|---|
| MES | Micro E-mini S&P 500 | $330 | $1,306 | $2,082 | 15% | $4.00 | 1.2% | 1,013,476 |
| M2K | Micro E-mini Russell 2000 | $192 | $598 | $871 | 0% | $2.50 | 1.3% | 68,058 |
| MYM | Micro E-mini Dow | $242 | $800 | $1,318 | 3% | $2.50 | 1.0% | 106,112 |
| MCL | Micro WTI Crude Oil | $214 | $1,473 | $3,833 | 13% | $3.50 | 1.6% | 56,350 |

## Products that fail

| Product | Name | Median day range | Worst 1% of days | Biggest day | Days a 1-range loss tops $500 | Costs per trade | Costs as % of range | Median volume | Fails on |
|---|---|---|---|---|---|---|---|---|---|
| MNQ | Micro E-mini Nasdaq-100 | $738 | $2,845 | $4,422 | 88% | $2.50 | 0.3% | 1,657,401 | too big for the drawdown |
| M6E | Micro EUR/USD | $69 | $220 | $304 | 0% | $4.00 | 5.8% | 18,672 | costs too large |
| MGC | Micro Gold | $713 | $3,887 | $7,807 | 82% | $3.50 | 0.5% | 280,897 | too big for the drawdown |
| SIL | Micro Silver (1,000 oz) | $1,902 | $14,011 | $44,400 | 100% | $11.50 | 0.6% | 45,377 | too big for the drawdown |
| ES | E-mini S&P 500 | $3,262 | $13,031 | $20,825 | 100% | $30.00 | 0.9% | 1,232,420 | too big for the drawdown |
| NQ | E-mini Nasdaq-100 | $7,352 | $28,414 | $44,220 | 100% | $15.00 | 0.2% | 499,612 | too big for the drawdown |
| RTY | E-mini Russell 2000 | $1,930 | $5,993 | $8,705 | 100% | $15.00 | 0.8% | 157,394 | too big for the drawdown |
| YM | E-mini Dow | $2,422 | $7,998 | $13,185 | 100% | $15.00 | 0.6% | 78,652 | too big for the drawdown |
| NKD | Nikkei 225 (USD) | $4,838 | $17,897 | $31,200 | 100% | $55.00 | 1.1% | 3,746 | too big for the drawdown; too thin |
| 6A | Australian Dollar | $435 | $1,248 | $1,790 | 33% | $15.00 | 3.4% | 68,724 | too big for the drawdown |
| 6B | British Pound | $434 | $1,236 | $1,394 | 26% | $17.50 | 4.0% | 65,157 | too big for the drawdown |
| 6C | Canadian Dollar | $257 | $704 | $970 | 1% | $15.00 | 5.8% | 52,784 | costs too large |
| 6E | Euro FX | $688 | $2,205 | $3,006 | 92% | $17.50 | 2.5% | 133,372 | too big for the drawdown |
| 6J | Japanese Yen | $453 | $1,843 | $2,825 | 58% | $17.50 | 3.9% | 112,292 | too big for the drawdown |
| 6S | Swiss Franc | $888 | $2,600 | $4,163 | 100% | $17.50 | 2.0% | 18,842 | too big for the drawdown |
| 6N | New Zealand Dollar | $415 | $994 | $1,280 | 21% | $15.00 | 3.6% | 25,196 | too big for the drawdown |
| ZT | 2-Year T-Note | $211 | $749 | $1,133 | 2% | $20.62 | 9.8% | 646,864 | costs too large |
| ZF | 5-Year T-Note | $266 | $826 | $1,133 | 2% | $20.62 | 7.8% | 1,031,028 | costs too large |
| ZN | 10-Year T-Note | $406 | $1,155 | $1,609 | 27% | $36.25 | 8.9% | 1,486,025 | too big for the drawdown; costs too large |
| TN | Ultra 10-Year T-Note | $516 | $1,358 | $1,891 | 62% | $36.25 | 7.0% | 438,520 | too big for the drawdown; costs too large |
| ZB | 30-Year T-Bond | $812 | $1,999 | $2,531 | 100% | $67.50 | 8.3% | 353,096 | too big for the drawdown; costs too large |
| UB | Ultra T-Bond | $1,000 | $2,497 | $2,781 | 100% | $67.50 | 6.8% | 267,976 | too big for the drawdown; costs too large |
| CL | WTI Crude Oil | $2,135 | $14,343 | $38,290 | 100% | $25.00 | 1.2% | 149,902 | too big for the drawdown |
| QM | E-mini Crude Oil | $1,050 | $7,392 | $19,150 | 100% | $30.00 | 2.9% | 3,098 | too big for the drawdown; too thin |
| NG | Natural Gas | $1,280 | $4,729 | $12,650 | 100% | $25.00 | 2.0% | 89,922 | too big for the drawdown |
| GC | Gold | $7,125 | $38,843 | $77,980 | 100% | $25.00 | 0.4% | 134,974 | too big for the drawdown |
| SI | Silver | $9,337 | $70,029 | $222,250 | 100% | $55.00 | 0.6% | 38,944 | too big for the drawdown |
| HG | Copper | $2,812 | $10,125 | $33,175 | 100% | $30.00 | 1.1% | 28,305 | too big for the drawdown |
| PL | Platinum | $2,707 | $16,365 | $34,440 | 100% | $15.00 | 0.6% | 16,573 | too big for the drawdown |
| HE | Lean Hogs | $630 | $1,565 | $1,830 | 98% | $25.00 | 4.0% | 15,456 | too big for the drawdown |
| LE | Live Cattle | $1,140 | $3,040 | $4,360 | 100% | $25.00 | 2.2% | 17,265 | too big for the drawdown |
| ZS | Soybeans | $762 | $2,200 | $2,938 | 100% | $30.00 | 3.9% | 78,279 | too big for the drawdown |
| ZC | Corn | $375 | $1,074 | $1,725 | 21% | $30.00 | 8.0% | 121,696 | too big for the drawdown; costs too large |
| ZW | Wheat | $625 | $1,997 | $2,588 | 82% | $30.00 | 4.8% | 45,344 | too big for the drawdown |
| ZL | Soybean Oil | $726 | $1,889 | $2,508 | 99% | $17.00 | 2.3% | 49,571 | too big for the drawdown |
| ZM | Soybean Meal | $540 | $1,390 | $1,700 | 69% | $25.00 | 4.6% | 42,656 | too big for the drawdown |

## Five-year context (all products)

| Product | Group | Median day range | Worst 1% of days | Biggest day | Biggest close-to-close move | Days a 1-range loss tops $500 | Trading days |
|---|---|---|---|---|---|---|---|
| MES | Equity index | $296 | $1,215 | $3,276 | $2,790 | 8% | 1557 |
| MNQ | Equity index | $563 | $2,458 | $5,306 | $4,642 | 65% | 1557 |
| M2K | Equity index | $181 | $589 | $1,199 | $936 | 0% | 1557 |
| MYM | Equity index | $212 | $772 | $2,130 | $1,817 | 1% | 1557 |
| M6E | FX | $77 | $252 | $390 | $382 | 0% | 1557 |
| MCL | Energy | $216 | $1,148 | $3,833 | $1,941 | 7% | 1555 |
| MGC | Metals | $304 | $2,321 | $7,807 | $3,306 | 28% | 1555 |
| SIL | Metals | $685 | $8,476 | $44,400 | $32,310 | 80% | 1555 |
| ES | Equity index | $2,938 | $12,125 | $32,850 | $27,900 | 100% | 1557 |
| NQ | Equity index | $5,625 | $24,542 | $53,035 | $46,390 | 100% | 1557 |
| RTY | Equity index | $1,805 | $5,891 | $11,975 | $9,370 | 100% | 1557 |
| YM | Equity index | $2,110 | $7,712 | $21,290 | $18,170 | 100% | 1557 |
| NKD | Equity index | $2,750 | $15,916 | $31,200 | $28,975 | 100% | 1557 |
| 6A | FX | $525 | $1,700 | $3,460 | $2,840 | 61% | 1557 |
| 6B | FX | $481 | $1,634 | $3,363 | $2,744 | 45% | 1557 |
| 6C | FX | $330 | $1,075 | $1,915 | $1,440 | 14% | 1557 |
| 6E | FX | $762 | $2,557 | $3,913 | $3,831 | 96% | 1557 |
| 6J | FX | $588 | $2,440 | $4,881 | $3,556 | 76% | 1557 |
| 6S | FX | $869 | $2,800 | $6,600 | $6,181 | 100% | 1553 |
| 6N | FX | $480 | $1,601 | $3,175 | $1,920 | 45% | 1556 |
| ZT | Bonds | $273 | $1,181 | $2,852 | $1,883 | 7% | 1557 |
| ZF | Bonds | $336 | $1,293 | $2,234 | $1,430 | 18% | 1557 |
| ZN | Bonds | $516 | $1,842 | $2,750 | $2,031 | 60% | 1557 |
| TN | Bonds | $688 | $2,328 | $3,328 | $2,797 | 88% | 1557 |
| ZB | Bonds | $1,062 | $3,358 | $5,000 | $4,531 | 100% | 1557 |
| UB | Bonds | $1,438 | $5,233 | $7,594 | $6,031 | 100% | 1557 |
| CL | Energy | $2,140 | $11,321 | $38,290 | $19,380 | 100% | 1555 |
| QM | Energy | $1,062 | $5,736 | $19,150 | $9,725 | 100% | 1555 |
| NG | Energy | $1,420 | $8,729 | $18,810 | $14,410 | 100% | 1555 |
| GC | Metals | $3,030 | $23,358 | $77,980 | $33,110 | 100% | 1555 |
| SI | Metals | $3,425 | $42,295 | $222,250 | $161,225 | 100% | 1555 |
| HG | Metals | $2,150 | $8,671 | $33,175 | $25,450 | 100% | 1555 |
| PL | Metals | $1,305 | $10,387 | $34,440 | $23,450 | 100% | 1555 |
| HE | Agricultural | $730 | $1,935 | $2,780 | $1,980 | 99% | 1255 |
| LE | Agricultural | $800 | $2,715 | $4,360 | $2,890 | 91% | 1255 |
| ZS | Agricultural | $988 | $3,248 | $5,550 | $3,912 | 100% | 1255 |
| ZC | Agricultural | $450 | $1,767 | $2,588 | $2,025 | 40% | 1255 |
| ZW | Agricultural | $850 | $3,911 | $7,788 | $4,400 | 93% | 1255 |
| ZL | Agricultural | $852 | $2,424 | $3,318 | $2,868 | 99% | 1255 |
| ZM | Agricultural | $750 | $2,191 | $3,360 | $2,760 | 88% | 1255 |

## No data

No usable daily bars for: QG.

## Limits

- A full day's range is a ceiling on a 1-contract intraday loss without a stop, not the expected loss. Strategies use stops far smaller than a day's range.
- The cost column uses placeholder commissions. If TradeDay's real commissions are higher, the costs test tightens.
- Passing here says a market is tradable at 1 contract. It says nothing about whether any strategy has an edge.
