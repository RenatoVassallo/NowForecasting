# Research: Peru nowcast, what a timely mining indicator would be worth, 2026-12-12

**Status: RUN 2026-12-12. Outcome: a MINEM loader is NOT worth building. A
mining indicator at MINEM's best lag lowers the ensemble's RMSE by 0.3% over
fishing alone (rule: 2%); even at the flash's lag it gives 0.9%. Step closed.**
Pre-registered 2026-12-12 (commit 3a7311a), before the run. No back-test of these
variants had been computed when this was written. Results go in a separate
section; nothing above it changes after seeing them.

Follows `2026-12-12_nowcast_primary_flash.md` (fishing: qualifies, small). The
owner asked for step 3, MINEM's monthly mining production as a source. Before
building a loader, two facts decide whether it is worth it.

## What was found (before this pre-registration)

1. **MINEM is not reliably ahead of monthly GDP.** Three dated cases: October
   2026 copper in the press on 7 and 8 December 2026 (37 to 38 days after the
   month); October 2024 on 16 December 2024 (46 days); September 2025 on 26
   November 2025 (57 days); the bulletin for February 2026 is dated 19 April
   (50 days). INEI's monthly production report is at about 45 days and the
   project's monthly GDP at 51. So the best case is a lead of about two weeks,
   and often there is none.
2. **gob.pe refused the session's browser** (HTTP 418, "Acceso restringido")
   on MINEM's statistics page. The project's INEI loader reads gob.pe by plain
   requests; whether MINEM's files can be fetched the same way was not tried.
3. **The history exists without MINEM.** The flash's own mining-and-
   hydrocarbons index (2002 to 2025-09, now recovered by the parser fix)
   measures the same sector MINEM's volumes do.

So the question a back-test can answer: how much would the nowcast gain from a
mining indicator at the flash's lag (what INEI took away in October 2025) and
at MINEM's best-case lag?

## Design

The harness and script of the fishing note, windows cut at 2025Q3 (the mining
index ends 2025-09): 2010-2025Q3 without 2020-21 (main), 2010-2019,
2022-2025Q3.

- **S:** incumbent. **SF:** primary GDP on fishing (32 days), as before.
- **SM32:** primary GDP on fishing and mining-and-hydrocarbons, both at 32
  days. A COUNTERFACTUAL: the flash as it was until September 2025.
- **SM38:** the same with the mining index at 38 days, MINEM's best observed
  lag. The stand-in for a MINEM loader.
- Ensemble: EW3 from the stored DFM and BVAR back-tests with each variant.

### Expectations, stated before the run

SM32 lowers the bridge's all-leads RMSE by 5 to 10% and the ensemble's by 2
to 4%. SM38 gives less than half of that, because at 38 days the indicator is
ahead of GDP for at most 13 of every 30 days.

### Rules (fixed now)

1. **A MINEM loader is worth building** if EW3 with SM38 has an all-leads
   RMSE at least 2% below EW3 with SF in the main window. Otherwise it is not:
   the note records the size and the step is closed.
2. SM32 decides nothing (the data no longer exist); it measures what the
   October 2025 change of the flash cost.
3. Production does not change in this note.

### Declared limits

- 38 days is the best of three observed lags (37, 46, 57): rule 1 is generous
  to MINEM.
- The INEI index stands in for MINEM's volumes: same sector, not the same
  series (hydrocarbons are included, weights differ).
- Final-vintage values; the flash assumed on time every month.

## Results (computed after the pre-registration above; nothing in it was changed)

Script `notebooks/peru/nowcast/eval_primary_flash.py` (`mining`,
`score_mining`), output `primary_flash_2026-12-12/bt_mining.parquet`.

All-leads RMSE (pp), bridge / ensemble:

| window | S | SF (fishing) | SM32 | SM38 |
|:-|:-|:-|:-|:-|
| 2010-2025Q3 without 2020-21 | 1.045 / 0.838 | 1.017 / 0.826 | 1.012 / 0.819 | 1.014 / 0.823 |
| 2010-2019 | 1.041 / 0.902 | 1.000 / 0.889 | 0.984 / 0.879 | 0.995 / 0.886 |
| 2022-2025Q3 | 1.056 / 0.636 | 1.062 / 0.628 | 1.082 / 0.631 | 1.061 / 0.625 |

Ensemble against EW3 with SF, main window: SM32 0.991, SM38 0.997. By lead
(main window, bridge): mining at 32 days helps at -75 (1.046 to 1.011), -60
(0.881 to 0.861) and at -15 and -1 (0.371 to 0.336), and hurts at -105 (1.409
to 1.432); at 38 days only -60 and -1 keep the gain.

### Rules applied

1. **Not worth building**: EW3 with SM38 is 0.3% below EW3 with SF, against
   the 2% required. The step is closed.
2. What the October 2025 change of the flash cost: 0.9% of the ensemble's
   RMSE at most (SM32 against SF), and nothing since 2022.

### Reading

- **Both expectations were too high** (5 to 10% for the bridge, 2 to 4% for
  the ensemble; the run gives 3.2% and 2.3% against S, most of it already in
  fishing).
- **Why halving the error of monthly primary GDP moves the nowcast so
  little.** Primary GDP is a quarter of the total, the indicator is ahead of
  GDP only for part of each month, and the quarter's error is dominated by
  the months for which nothing at all is out. The exploratory regression
  measured a one-month error; the nowcast is a quarter.
- **Since 2022 the mining index does not help at all** (bridge 1.082 against
  1.062 with fishing alone).
- **For the current episode** this means the model has no cheap way to see a
  primary-sector fall before monthly GDP does. The gap to the outside
  estimate closes when October GDP is published (about 15 December), in the
  22 December edition, not through a new indicator.
