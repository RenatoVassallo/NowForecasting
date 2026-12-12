# Research: Peru nowcast, what daily anchoveta landings and weekly electricity would be worth, 2026-12-12

**Status: RUN 2026-12-12. Outcome: neither loader is worth building. Faster
electricity alone makes the bridge worse; early fishing would be worth 3% of
the ensemble's RMSE, but the landings series delivers 0.6% of it.**
Pre-registered 2026-12-12 (commits 7aea806 and, for the follow-up, 160adb3). No back-test of these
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

## Results (computed after the pre-registration above; nothing in it was changed)

Script `eval_primary_flash.py` (`fast`, `score_fast`), output `bt_fast.parquet`.
The stand-in electricity column equals the panel's flash column exactly.

All-leads RMSE (pp), bridge / ensemble:

| window | S | SF | SA (fishing at 5 days) | SE (electricity at 5 days) |
|:-|:-|:-|:-|:-|
| 2010-2026 without 2020-21 | 1.043 / 0.828 | 1.014 / 0.816 | 0.982 / 0.792 | 1.061 / 0.817 |
| 2010-2019 | 1.041 / 0.902 | 1.000 / 0.889 | 0.940 / 0.862 | 1.054 / 0.876 |
| 2022-2026 | 1.047 / 0.645 | 1.043 / 0.635 | 1.064 / 0.619 | 1.075 / 0.677 |

Ensemble ratios, main window: SA against SF 0.970; SE against S 0.987. In
2022-2026: SA against SF 0.975; SE against S 1.049. Ensemble by lead, main
window (SF / SA): -105 1.101 / 1.069; -90 1.069 / 1.031; -75 0.918 / 0.867;
-60 0.769 / 0.729; -45 0.599 / 0.575; equal from -30.

### Rules applied

1. **Anchoveta stand-in: passes** (3.0% below EW3 with SF, 2.5% below in
   2022-2026). **Electricity stand-in: fails** (1.3% below EW3 with S in the
   main window, 4.9% ABOVE in 2022-2026).

### Reading

- **Both expectations were wrong, in opposite directions.** I expected
  electricity to matter and fishing not to.
- **Faster electricity alone makes the bridge worse** (1.043 to 1.061). When
  electricity is out and cement is not, the bridge switches from the
  autoregression to a regression on electricity alone, and that regression is
  the weaker of the two. Cement is what carries the non-primary bridge;
  electricity without it is not worth having early. A COES loader is not
  worth building unless cement comes early too.
- **Fishing early is worth 3% of the ensemble's RMSE, as an upper bound.**
  The gain is at 105 to 45 days before publication, when a month has ended
  and nothing else about it is out. But the stand-in is the fishing index
  itself; daily landings only track it loosely (rank correlation 0.51). The
  follow-up below uses the landings series.

## Follow-up (pre-registered 2026-12-12 after the results above, before its run)

- **SL:** SF plus the project's anchoveta landings series (BCRP, the column
  the panel carries, `g_pbim_anchoveta`) at 5 days as a second primary flash
  column. This is what a daily-landings loader would deliver at best: the
  month's landings, known at its close.
- **Expectation:** less than half of SA's gain (under 1.5% against EW3 with
  SF).
- **Rule:** the same as rule 1 (at least 2% below EW3 with SF in the main
  window, not above it in 2022-2026). If SL fails, the landings loader is not
  worth building, whatever SA says.
- **Limit:** landings YoY is undefined or extreme around closed seasons; it
  is used as the panel carries it.

### Follow-up results

Landings column: 273 months, finite in 99% since 2004. All-leads RMSE,
bridge / ensemble: main window SL 1.010 / 0.811 (SF 1.014 / 0.816, SA 0.982 /
0.792); 2010-2019 0.989 / 0.883; 2022-2026 1.051 / 0.634. Ensemble against EW3
with SF: 0.994 main, 0.997 in 2022-2026.

**Rule: SL fails** (0.6% against the 2% required). The expectation held (under
1.5%). Monthly anchoveta landings known at the month's close recover a fifth
of what the fishing index itself would give: the index also carries the other
species and direct human consumption, and landings' YoY is dominated by the
calendar of the seasons. A daily-landings loader is not worth building.

What remains true: a timely measure of the WHOLE fishing sector would be worth
about 3% to the ensemble at 105 to 45 days before publication. No such
measure is known to exist before the flash.
