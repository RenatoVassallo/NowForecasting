# Research: Peru nowcast, what SUNAT's early imports would be worth, 2026-12-15

**Status: PRE-REGISTERED 2026-12-15, before any back-test of these variants.**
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
