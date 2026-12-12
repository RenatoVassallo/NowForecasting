# Research: Peru nowcast, what daily anchoveta landings and weekly electricity would be worth, 2026-12-12

**Status: PRE-REGISTERED 2026-12-12, before the run.** No back-test of these
variants had been computed when this was written. Results go in a separate
section; nothing above it changes after seeing them.

The owner asked (2026-12-12) about two faster sources: anchoveta landings
(IMARPE and PRODUCE report them daily in the season) and electricity (COES
publishes demand daily). Neither is in the project. As in
`2026-12-12_nowcast_primary_mining.md`, the value is measured before any
loader is built, with a series the project already has standing in for the
fast source at the fast source's lag.

## What was looked at (before this pre-registration)

- The project's anchoveta landings (BCRP, 51 days) against the flash's fishing
  index, YoY, 2004 to 2026: Pearson 0.02 (closed seasons give extreme rates),
  rank correlation 0.51. Landings are a partial proxy of the fishing index,
  so the fishing index at a short lag is an UPPER bound for them.
- The flash's electricity index is already the main input of the non-primary
  bridge, at 32 days.

## Design

The harness and script of the fishing note; windows 2010-2026 without 2020-21
(main), 2010-2019, 2022-2026.

- **S:** incumbent. **SF:** primary GDP on fishing at 32 days.
- **SA (anchoveta stand-in):** SF with the fishing index at 5 days.
- **SE (COES stand-in):** S with the electricity index at 5 days (cement at
  32 as now).
- Ensemble: EW3 from the stored DFM and BVAR back-tests with each variant.

### Expectations, stated before the run

SA: ensemble under 1% below EW3 with SF (fishing is 0.7% of GDP; its swings
reach primary manufacturing). SE: the larger of the two, ensemble 2 to 5%
below EW3 with S, concentrated at the leads where a month has ended and its
flash is not out.

### Rules (fixed now)

1. A loader is **worth building** if the ensemble with the variant has an
   all-leads RMSE at least 2% below its reference in the main window (SA
   against EW3 with SF; SE against EW3 with S) and is not above it in
   2022-2026.
2. Production does not change in this note.

### Declared limits

- Stand-ins at a short lag are upper bounds: daily COES demand is not INEI's
  production index (coverage, auto-producers), and a month's landings are not
  the fishing index. A real series would do worse.
- The other two members would gain from faster electricity too (the DFM reads
  it); only the bridge is re-run, so the ensemble effect of SE is understated
  on that side.
- 5 days assumes the month's total is known at once; final-vintage values.
