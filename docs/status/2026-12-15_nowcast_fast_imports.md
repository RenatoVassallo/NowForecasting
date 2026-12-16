# Research: Peru nowcast, what SUNAT's early imports would be worth, 2026-12-15

**Status: RUN 2026-12-15. Outcome: early imports do not lower the error; no SUNAT loader.**
Pre-registered 2026-12-15 (commit e20d6a8), before any back-test of these variants.
Results go in a separate section; nothing above it changes after seeing them.

An economist's report of 7 December 2026 gives November imports by economic use
(consumer, intermediate, capital goods) built from SUNAT's customs records, 7 days
after the month. The project reads the same three series from the BCRP at 40 days,
in the DFM only. The value is measured before any loader is built.

## What was looked at before

- SUNAT's monthly table by use (`cdro_F1.xlsx`) carried the date 16 November 2026 on
  15 December: about 16 days after October, and November not there yet. One
  observation of its lag.
- The report's SUNAT figures for November 2025 against the BCRP's: total 4,961 and
  4,950 USD million; capital 1,509 and 1,486; consumer 1,102 and 1,215; inputs 2,350
  and 2,241. The classifications differ.
- With editions on the 2nd and the 16th, the BCRP's imports enter together with the
  monthly GDP of the same month.

## Design

`rcyc.run_horse_race`, 2010 on, production specs and lags (GDP 44, flash 30). Only the
DFM reads imports, so only the DFM is re-run. Windows: 2010-2026 without 2020-21
(main), 2010-2019, 2022-2026.

- **D:** the production DFM (imports at 40 days).
- **D7:** the three import series at 7 days (customs records).
- **D17:** the same at 17 days (SUNAT's monthly table).
- **DX:** no imports at all: what the block is worth today.
- Ensemble: mean of each DFM with the production BVAR and sectoral bridge.

## Expectations

D7: ensemble under 1% below D; imports are three of the DFM's hard series, in nominal
dollars, and the DFM is a third of the mean. D17: under 0.5%. DX: within 1% of D.

## Rule

A loader is **worth building** if the ensemble with the variant has an all-leads RMSE
at least 2% below the ensemble with D in the main window and is not above it in
2022-2026. Production does not change in this note.

## Declared limits

The BCRP's final figures stand in for SUNAT's first ones: an upper bound. The BVAR and
the bridge do not read imports here; a model that did is another hypothesis.

## Results (computed after the pre-registration above; nothing in it was changed)

Script `notebooks/peru/nowcast/eval_fast_imports.py`, 59 quarters by 9 leads in the
main window. All-leads RMSE (pp), DFM / ensemble:

| window | D (40 days) | D17 | D7 | DX (no imports) |
|:-|:-|:-|:-|:-|
| 2010-2026 without 2020-21 | 0.895 / 0.815 | 0.896 / 0.815 | 0.897 / 0.815 | 0.871 / 0.820 |
| 2010-2019 | 0.994 / 0.888 | 0.993 / 0.886 | 0.994 / 0.886 | 0.977 / 0.885 |
| 2022-2026 | 0.641 / 0.634 | 0.643 / 0.639 | 0.647 / 0.640 | 0.590 / 0.661 |

Ensemble ratios to D: D7 1.0006 in the main window and 1.010 in 2022-2026; D17 1.0003
and 1.008. By lead, main window, D / D7: -120 1.183 / 1.180; -105 1.127 / 1.125; -90
1.069 / 1.076; -75 0.962 / 0.967; -60 0.662 / 0.660; nearly equal after.

**Rule: D7 and D17 fail.** No loader is worth building for this nowcast.

### Reading

- Having imports a month earlier does not move the error. The expectation (under 1%)
  held.
- The DFM alone is better WITHOUT imports in every window; the ensemble is slightly
  better with them (0.6%, 4% since 2022), so there the block only offsets the other
  members' errors. Not a reason to drop it (DX was a diagnostic, with no rule).
- Not tested: imports by volume or without fuels, other models reading them, and
  imports as an indicator of domestic demand or private investment, the use the
  report itself gives them.
