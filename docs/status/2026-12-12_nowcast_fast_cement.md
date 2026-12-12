# Research: Peru nowcast, what earlier cement data would be worth, 2026-12-12

**Status: RUN 2026-12-12. Outcome: no faster cement source is worth loading
by the rule. Cement alone early gives 1.0 to 1.6% of the ensemble's RMSE;
cement and electricity both at 5 days give 3.3% (passes), but at realistic
lags the pair gives 2.0 to 2.6% and fails, by a hair or since 2022.**
Pre-registered 2026-12-12 (commits f74d147 and, for the follow-up, 7f443ed). No back-test of these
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

### Follow-up results

Output `bt_cement2.parquet`. All-leads RMSE, bridge / ensemble:

| window | S | SCE5 | SCE15 | SC15E5 |
|:-|:-|:-|:-|:-|
| 2010-2026 without 2020-21 | 1.043 / 0.828 | 1.011 / 0.801 | 1.002 / 0.812 | 1.028 / 0.806 |
| 2010-2019 | 1.041 / 0.902 | 1.015 / 0.868 | 1.015 / 0.885 | 1.025 / 0.870 |
| 2022-2026 | 1.047 / 0.645 | 1.001 / 0.636 | 0.975 / 0.631 | 1.035 / 0.650 |

Ensemble against EW3 with S: SCE15 0.9803 main, 0.978 in 2022-2026; SC15E5
0.974 main, 1.008 in 2022-2026.

**Rule: both fail.** SCE15 misses the 2% by 0.03 of a point (0.8117 against
the 0.8114 required); SC15E5 has the larger gain in the main window and is
above S since 2022. The expectation on sizes held (SCE15 2 to 3%: 2.0%); the
one on order did not (SC15E5 is BELOW SCE15 in the main window).

### Reading

- An honest summary is "about 2%, on the edge of the rule, as an upper
  bound": the stand-ins are INEI's own indices, and industry dispatches or
  COES demand would track them imperfectly. A real pair of loaders would
  deliver less than 2%.
- Against that, only the bridge was re-run: the DFM and the BVAR would read
  the earlier data too. That side is not measured and could move the answer.
- The whole gain is at -120 to -90 and at -30: the days right after a month
  closes.
- Not adopted, not rejected for good: the test to run before building
  anything is the three-member ensemble with both series early.

## Source lags, verified 2026-12-12 (owner's request, before any further test)

**Cement (ASOCEM, national dispatches).** Press dates of the first report of
each month: April 2026 on 11 May (Gestión, 11 days), June on 8 July (Gestión,
8 days), August on 12 September (Andina, 12 days; El Peruano the 13th). Lag 8
to 12 days: the 15 days assumed in SCE15 are conservative. Three caveats:
(i) the figure is an ESTIMATE that includes firms outside the association
("estimado", Gestión's chart note), so it is revised; (ii) it is dispatches,
not INEI's domestic consumption (dispatches plus imports); (iii)
asocem.org.pe answers with a bot-protection challenge (HTTP 403), which the
project will not work around: no automatic loader from the site, and no
October or November 2026 press report was found. A press-typed monthly figure
is the only feasible route seen so far.

**Electricity (COES).** The portal's demand query
(`coes.org.pe/Portal/portalinformacion/demanda`) returns half-hourly executed
demand of the SEIN (MW), open, with no challenge: answered for 2004, 2012 and
through midnight of the day before the query. Lag one day; a month is
complete on the 1st of the next. COES's monthly production figure reaches the
press at 12 days (October 2026 on 12 November, Gestión). Not verified: how
closely monthly SEIN demand tracks INEI's electricity production index (the
stand-in of the tests above), and the history before 2004.

**What this changes.** The realistic pair is cement at about 10 days by hand
and electricity at 1 to 5 days by loader, close to SC15E5 (2.6% in the main
window, 0.8% WORSE since 2022) unless electricity is held back until cement
is out (SCE15, 2.0%). Both readings are upper bounds.

## COES demand against INEI's electricity index (2026-12-12, descriptive)

Half-hourly executed demand downloaded from the portal's public query, one
request per month, 2001-01 to 2026-11 (308 months answered; before 2005 many
months are incomplete and are dropped under 98% of half-hours). Monthly
energy = mean MW times hours; October 2026 gives 5,679 GWh against the 5,617
GWh of production in the press. Monthly file kept, git-ignored, in
`notebooks/peru/nowcast/output/primary_flash_2026-12-12/coes_monthly.csv`.

YoY of monthly energy against the flash's electricity YoY:

| window | n | correlation | sd of the difference (pp) |
|:-|:-|:-|:-|
| all | 257 | 0.951 | 1.78 |
| 2010-2019 | 118 | 0.771 | 2.15 |
| 2022-2026 | 58 | 0.992 | 0.30 |

Mean absolute difference by year: 0.1 to 0.5 pp in every year from 2005
EXCEPT 2010 (4.1), 2011 (1.3) and 2012 (2.8), where the months disagree with
alternating signs (February against March of 2010 and 2012: the portal's
2011 values look misdated; not investigated), and 2020-21 (1.1 to 1.3).
Without those months 2010-2019 gives correlation 0.99. Predicting the INEI
rate of the same month from COES, out of sample from 2012 without 2020-21:
RMSE 1.18 pp against 1.91 for an AR(1), the gap inflated by 2012.

**Reading.** COES demand IS the flash's electricity index for practical
purposes since 2013 (the flash is almost certainly built on it), available
31 days earlier, open and loadable; the electricity stand-in of the tests
above was fair. The binding constraint is cement, not electricity: ASOCEM
only by hand from the press, an estimate, not every month found. With
electricity alone early the bridge is worse, so a COES loader has no use
without cement. The case stays where the follow-up left it: about 2% at
best, with a hand-typed input. Not built.
