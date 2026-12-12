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

## Results (computed after the pre-registration above; nothing in it was changed)

Script `eval_primary_flash.py` (`cement`), output `bt_cement.parquet`. The
stand-in columns equal the panel's flash columns exactly.

All-leads RMSE (pp), bridge / ensemble:

| window | S | SC5 | SC15 | SCE5 |
|:-|:-|:-|:-|:-|
| 2010-2026 without 2020-21 | 1.043 / 0.828 | 1.022 / 0.815 | 1.010 / 0.820 | 1.011 / 0.801 |
| 2010-2019 | 1.041 / 0.902 | 1.050 / 0.890 | 1.037 / 0.897 | 1.015 / 0.868 |
| 2022-2026 | 1.047 / 0.645 | 0.961 / 0.627 | 0.950 / 0.627 | 1.001 / 0.636 |

Ensemble against EW3 with S, main window: SC5 0.984, SC15 0.990, SCE5 0.967;
in 2022-2026: 0.972, 0.971, 0.986. Ensemble by lead, main window (S / SC5 /
SCE5): -120 1.162 / 1.146 / 1.130; -105 1.107 / 1.072 / 1.043; -90 1.069 /
1.035 / 1.016; -30 0.463 / 0.445 / 0.419; within 0.01 elsewhere.

### Rules applied

1. **Cement alone fails at both lags** (1.0% at 15 days, 1.6% at 5, against
   the 2% required). **Cement and electricity together at 5 days pass** (3.3%
   in the main window, 1.4% below in 2022-2026).

### Reading

- The expectation for cement alone was too high again (2 to 4% expected).
- **The two indicators are worth having early only as a pair.** Electricity
  alone early: +1.7% for the bridge (previous note). Cement alone early: the
  bridge gains at -120, -90 and -30 and LOSES at -75 to -45 (1.188 to 1.250 at
  -75), the same mechanism in mirror: a one-indicator regression replaces a
  better one. Together: 3.3% for the ensemble.
- SCE5 assumes both at 5 days. COES publishes daily; the cement industry's
  dispatches are reported in the press about two weeks after the month (to be
  verified). The follow-up uses those lags.

## Follow-up (pre-registered 2026-12-12 after the results above, before its run)

- **SCE15:** cement and electricity both at 15 days.
- **SC15E5:** cement at 15 days, electricity at 5: the realistic pair.
- **Expectation:** SCE15 between 2 and 3% below EW3 with S; SC15E5 below
  SCE15, because of the days when electricity is out alone.
- **Rule:** the same (at least 2% below EW3 with S in the main window, not
  above it in 2022-2026). If SCE15 passes and SC15E5 does not, the loaders are
  worth building only with electricity HELD BACK until cement is out, which
  is SCE15 by construction.
