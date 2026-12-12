# Research: Peru nowcast, what earlier cement data would be worth, 2026-12-12

**Status: PRE-REGISTERED 2026-12-12, before the run.** No back-test of these
variants had been computed when this was written. Results go in a separate
section; nothing above it changes after seeing them.

Follows `2026-12-12_nowcast_fast_indicators.md`: electricity early without
cement made the sectoral bridge worse, which points at cement as the
indicator that carries the non-primary bridge. The owner asked (2026-12-12)
what bringing cement forward would be worth. No faster source has been
verified yet; the value is measured first.

## Design

The harness and script of the fishing note; windows 2010-2026 without 2020-21
(main), 2010-2019, 2022-2026. The flash's cement index stands in for a faster
source at that source's lag. Incumbent S: electricity and cement at 32 days.

- **SC5:** cement at 5 days, electricity at 32. The upper bound.
- **SC15:** cement at 15 days, electricity at 32. A monthly industry report
  published in the first half of the following month.
- **SCE5:** cement and electricity both at 5 days.
- Ensemble: EW3 from the stored DFM and BVAR back-tests with each variant.

### Expectations, stated before the run

SC5 lowers the ensemble's all-leads RMSE by 2 to 4% against EW3 with S; SC15
gives about two thirds of that; SCE5 a little more than SC5. My last two
expectations on fast indicators were wrong in sign or size, so this is stated
to be checked.

### Rules (fixed now)

1. A faster cement source is **worth looking for and loading** if EW3 with
   SC15 is at least 2% below EW3 with S in the main window and not above it in
   2022-2026. If only SC5 meets that, it is worth it only for a source inside
   one week of the month's close.
2. Production does not change in this note.

### Declared limits

- The stand-in is INEI's index of domestic cement consumption (dispatches
  plus imports). An industry series of dispatches is not the same series; a
  real source would do somewhat worse.
- Only the bridge is re-run; the DFM and the BVAR would also read earlier
  cement, so the ensemble effect is understated on that side.
- Final-vintage values; the lag assumed constant.
