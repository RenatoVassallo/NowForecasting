# Monthly GDP from INEI's bulletin of the 15th, 2026-12-15

**Status: implemented on branch `inei-gdp`; owner's decision of 2026-12-15.**

## Why

INEI publishes monthly GDP on the 15th of month m+2; BCRPData, the source of the
panel, carried September 2026 with the date 20 November, five days later. The models
also masked monthly GDP until day 51. The project therefore read the month's main
release about six days after everyone else.

## What changed

1. `data/sources/inei_gdp.py` reads INEI's PDF (total, agriculture, fishing, mining
   and hydrocarbons, primary manufacturing) and computes the BCRP-concept levels of
   total, primary and non-primary GDP with the BCRP's levels of a year earlier. Fill
   only: BCRPData's value replaces the fill when it arrives. A bulletin for another
   month, or whose rates do not reproduce its printed contributions, is refused.
   First-release rates are kept in `input/inei/gdp/rates.csv`.
2. Monthly GDP lag 51 -> 45 days (`MONTHLY_GDP_DELAY_DAYS`). QUARTERLY GDP stays at
   51 (BCRP national accounts): the target, its calendar, the leads and the forecast
   stage are unchanged.
3. Readings in the last 6 days before the quarter's release now know its three
   months, so their error is near zero; they are kept out of the calibration of the
   bands (`BANDS_MAX_LEAD`).

## Checks

- Identities on BCRP series since 2008: primary and total reproduce with error 0.
- Reader on the 20 bulletins of 2025-02 to 2026-09: all read. September 2026, not
  revised since: total 2.43 against the BCRP's 2.43, primary -4.29 against -4.30,
  non-primary 4.17 against 4.18. Older months differ because they were REVISED since.
- Back-test, ensemble RMSE by days to publication (2010 on, without 2020-21):

| lag | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|:-|-:|-:|-:|-:|-:|-:|-:|-:|-:|
| 51 | 1.162 | 1.107 | 1.069 | 0.962 | 0.779 | 0.648 | 0.463 | 0.379 | 0.378 |
| 45 | 1.162 | 1.107 | 1.069 | 0.962 | 0.662 | 0.648 | 0.463 | 0.379 | 0.105 |

  2022 on: 0.542 to 0.529 at -60; no lead worse.

## Limits

- **Revisions.** First release against today's BCRP figure, January to September 2026:
  total growth revised up in eight of nine months (by 0.04 to 0.64 pp, none down);
  the primary rate of May went from -8.9 to -5.8. Back-tests use revised data, so
  neither lag's error includes this. `rates.csv` starts the record that can.
- Only monthly GDP comes earlier; the BCRP's other series keep their dates.
- The lag is one number: 45 days is a day early for 30-day months and two days late
  for January (a mid-March run before the 17th would not see it).

## Follow-up, same day: lags 44 and 30

With 45 and 32 days the March editions (2nd and 16th) would not have read January:
February is short. Monthly GDP goes to 44 days and the flash to 30. At the 341
origins of the production run no cell changes, so the back-test, the bands and the
published readings are the same; the editions of 2027 to 2032 read exactly what INEI
has published on their day (`tests/test_release_lags.py`). The site prints INEI's
fixed days (1st and 15th), not the day counts.
