# Research: Peru nowcast, what a timely mining indicator would be worth, 2026-12-12

**Status: PRE-REGISTERED 2026-12-12, before the run.** No back-test of these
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
