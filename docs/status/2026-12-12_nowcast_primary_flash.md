# Research: Peru nowcast, primary GDP from the INEI flash's fishing index, 2026-12-12

**Status: RUN 2026-12-12. Outcome: the candidate qualifies by the rule (bridge
RMSE -2.8%, ensemble -1.4%) and is PROPOSED to the owner; production is
unchanged. It does not capture the current episode: on 8 December data it
RAISES the bridge's 2026Q4 reading (3.98 against 3.86).** Pre-registered
2026-12-12 (commit 8b0bdae), before the run. No back-test of the
candidate had been computed when this was written. What was looked at is
listed under "Diagnosis". Results go in a separate section; nothing above it
changes after seeing them.

## Why

Feedback from an outside economist (I. Mendoza, 2026-12-11): the nowcast does
not see the primary sectors, which El Niño is hitting (his estimate for
2026Q4 is 1.5%, ours of 8 December 3.16%). He is right about the mechanism:
`SectoralFlashBridgeNowcaster` projects primary GDP (a quarter of GDP) with an
autoregression, on the stated ground that "no timely primary indicator exists
in the panel". Research only; production is not changed here.

## What was found in the data (before this pre-registration)

1. **The flash parser was dropping rows.** On the bulletin's cover page a
   sidebar shares its lines with the first tables; the parser read the first
   word of a line as the row label, so "Subjefe de Estadistica  Oct. ..." was
   skipped and "Martha ... Ene. ..." was read as March. Fishing and the mining
   table lost their latest months in most bulletins and carried wrong values.
   Fixed in 19c9de5 (test added). The nine INEI series production reads are
   bit-identical after a re-parse of the 67 stored bulletins.
2. **INEI changed the table in October 2025.** Until the September 2025
   bulletin the flash printed "mining and hydrocarbons" (the whole sector,
   more than half of primary GDP). Since October 2025 it prints hydrocarbons
   alone. The two are now separate series (`prod_mineria_hidrocarburos`, ends
   2025-09; `prod_hidrocarburos`, from 2023). The docstring's "mining is
   absent from the flash" is true only since then.
3. **Timeliness.** Fishing is printed for the bulletin's own month in 50 of 68
   bulletins (26 of 38 since 2023); otherwise a month behind, when monthly GDP
   is already out. Agriculture is always at least a month behind: no use.
4. **Exploratory regressions** (monthly primary GDP YoY, expanding window,
   one step, 2012 to 2026 without 2020-21; inertia = own lags 2 and 3): RMSE
   5.13 with inertia alone, **3.95 adding fishing** (2012-19: 5.63 to 4.31;
   2022-26: 4.15 to 3.26), 2.42 adding fishing and mining-and-hydrocarbons
   (months to 2025-09; no longer published). The coastal sea-temperature
   anomaly (NOAA Niño 1+2) adds nothing to inertia (4.79 to 4.77 in sample;
   correlation with primary YoY -0.03, with non-primary -0.34), and its
   November 2026 value (+5.7) is outside the sample (maximum +3.3).

So the one timely primary indicator the flash still carries is fishing.

## Design

The harness of `2026-12-04_new_models.md` (`notebooks/peru/nowcast/
eval_sectoral.py`): `nowcast.release_cycle.run_horse_race`, 2010 to 2026,
leads -120 to -1 by 15 days, expanding window, today's panel.

- **S (incumbent):** `Bridge (INEI flash, sectoral)` as in production.
- **SF (candidate):** the same with primary GDP YoY from a
  `FlashBridgeNowcaster` on `inei_prod_pesca` (log YoY x 100, the panel's
  convention; 32-day lag as the other flash series), falling back to the same
  autoregression when fishing is not out. New option `primary_flash` of the
  class, empty by default (production unchanged).
- **Ensemble:** EW3 recomputed from the stored member back-tests
  (`combo_2026-12-04/combos.parquet`) with SF in place of S.

Nothing is tuned. Hydrocarbons alone is left out (history from 2023 only).

### Expectations, stated before the run

SF lowers the bridge's all-leads RMSE by 1 to 4%, with the gain at the leads
where a flash month is out and its GDP is not; the ensemble moves by under
1%. Large only in quarters with fishing swings beyond 30%.

### Rules (fixed now)

Windows: 2010-2026 without 2020-21 (main), 2010-2019, 2022-2026.

1. SF **qualifies** if its all-leads RMSE is below S's in the main window and
   in both sub-windows, and EW3 with SF is not above EW3 with S in the main
   window.
2. If it qualifies, it is PROPOSED to the owner for production after the 22
   December edition, as a change of the challenger's specification; production
   does not change in this note.
3. If it does not, the option stays in the class, off, and the result is
   recorded.

### Declared limits

- Fishing is assumed out at 32 days every month. In the bulletins it was so
  68 to 74% of the time; the back-test overstates the gain by about a third.
- Final-vintage values (pseudo real time), as everywhere in the project.
- Log YoY of fishing is extreme in closed seasons (-73% is -130 log points);
  not winsorised.
- The larger gain is in mining, which the flash no longer prints. Its source
  would be MINEM's monthly production (not in the project): a separate step.
- El Niño itself is not modelled: two warm episodes in the sample (2015,
  2023) do not identify its effect, and today's is larger than both.

## Results (computed after the pre-registration above; nothing in it was changed)

Script `notebooks/peru/nowcast/eval_primary_flash.py`, outputs in
`output/primary_flash_2026-12-12/`, flash store re-parsed with the fixed
parser in a scratch copy (the production store is untouched). The incumbent
reproduces the 4 December back-test exactly (603 cells, max abs diff 0).

All-leads RMSE (pp):

| window | S (incumbent) | SF (fishing) | ratio | EW3 with S | EW3 with SF | ratio |
|:-|:-|:-|:-|:-|:-|:-|
| 2010-2026 without 2020-21 | 1.043 | 1.014 | 0.972 | 0.828 | 0.816 | 0.986 |
| 2010-2019 | 1.041 | 1.000 | 0.960 | 0.902 | 0.889 | 0.986 |
| 2022-2026 | 1.047 | 1.043 | 0.996 | 0.645 | 0.635 | 0.984 |

By lead, main window (S / SF): -105 1.441 / 1.405; -75 1.188 / 1.087; -60
0.904 / 0.895; -45 0.820 / 0.706; -15 and -1 0.407 / 0.394; equal at -120,
-90 and -30. In 2022-2026 SF is WORSE at -60 (0.809 / 0.903) and at -15 and
-1 (0.384 / 0.430) and better at -45 (0.725 / 0.611). The two differ in 55%
of the cells, by 0.30 pp on average and 2.1 at most. By quarter the largest
gains are 2015Q3 (0.26), 2017Q2 (0.21) and 2015Q1 (0.20), the largest losses
2015Q2 (-0.22) and 2022Q1 (-0.15); 2026Q2 gains 0.12, 2026Q3 loses 0.02.

### Rules applied

1. **SF qualifies**: below S in the three windows, and EW3 with SF below EW3
   with S in the main window.
2. Proposed to the owner; production does not change in this note.

### Reading

- **The expectation for the bridge held (2.8%, inside 1 to 4%); for the
  ensemble it was low (1.4%, I said under 1%).** The ensemble ratio is
  steadier across windows than the bridge's because the other two members
  dilute the losses as well as the gains.
- **The evidence since 2022 is thin.** The bridge gains 0.4% there, with two
  leads clearly worse. The rule is met, but on the strength of 2010-2019.
  Add the declared overstatement (fishing is out on time about 70% of the
  months) and the honest size of the gain is about 1% of the ensemble's RMSE.
- **It does not answer the feedback that prompted it.** With October fishing
  at -28.7%, SF's 2026Q4 reading is 3.98, ABOVE the incumbent's 3.86: the
  autoregression was already projecting a weak primary sector from
  September's -4.4%, and fishing alone says less. The outside estimate of
  -9.8% for primary GDP in October rests on metal mining (-10.5%) and
  agriculture (-9.7%), neither of which the flash prints on time.
- **Where the signal is.** Mining and hydrocarbons, which the flash printed
  until September 2025, cut the error of primary GDP by half in the
  exploratory regressions (5.15 to 2.42). Recovering it needs MINEM's monthly
  mining production. That is the step with the larger pay-off.
- **Also found:** the stored member "Sectoral bridge" in
  `combo_2026-12-04/combos.parquet` differs from the incumbent here by up to
  0.45 pp, so the ensemble columns above use this back-test's S and SF with
  the stored DFM and BVAR; EW3 comes out at 0.828 against the 0.82 on record.
