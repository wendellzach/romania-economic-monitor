# Changes from the original specification

This file records every material difference between the original prompt ([`coding_prompt.md`](coding_prompt.md))
and the implementation, with the reason for each. Data-source changes D1–D4 were identified in Phase A
([`phase_a_validation_report.md`](phase_a_validation_report.md)) and approved before implementation began.

## Data sources and definitions

| ID | Specification | Implementation | Reason |
|---|---|---|---|
| D1 | HICP from `prc_hicp_minr`, possibly combined with the historical fallback `prc_hicp_manr` | `prc_hicp_minr` alone (`coicop18=TOTAL`, `unit=RCH_A`). `prc_hicp_manr` (`coicop=CP00`) is retrieved as an archived reference series only and is not displayed. | `prc_hicp_manr` stopped at December 2025 (last updated 6 Feb 2026). `prc_hicp_minr`, published under ECOICOP 2 from 2026, provides an unbroken Romanian series from January 1997, so no splice is needed. Between 2015 and 2025, 121 of 132 months are identical and the rest differ by at most 0.1 percentage points (rounding after re-referencing to 2025 = 100). This is checked by an automated test. |
| D2 | Unemployment "seasonally adjusted" | `s_adj=SA` | `une_rt_m` offers only NSA, SA and trend-cycle; there is no seasonally *and calendar* adjusted variant. `age=TOTAL` is confirmed by Eurostat's ESMS metadata as ages 15–74. |
| D3 | Industrial production y/y "using the observation from the same month of the previous year" | Computed from the SCA index, as specified | Eurostat does not publish a y/y rate for the SCA index; it publishes y/y only on a calendar-adjusted (CA) basis. Since 2015 the computed SCA rate differs from the official CA rate by 0.01 pp on average (mean absolute difference 0.12 pp, maximum 0.89 pp). This is disclosed on the chart and in the methodology tab. |
| D4 | Trade from `ext_st_27_2020msbec`, alternative Comext `DS-059331` | `ext_st_27_2020msbec` (`partner=WORLD`, `bclas_bec=TOTAL`, `indic_et=TRD_VAL`). `DS-059331` is used only as a documented cross-check. | `msbec` is more current; at validation, September 2026 was available there but not yet in Comext. The January 2025 values match Comext exactly (imports €9,994,477,222; exports €7,243,424,740). `WORLD` equals EU27 + extra-EU27 to within 0.1 MEUR in every month, and `TOTAL` exceeds the sum of the BEC categories, which shows it covers all products. |
| — | Trade values (adjustment unspecified) | Officially reported, not seasonally adjusted values (`TRD_VAL`) | Chosen by the project owner after Phase A. The trailing-12-month and y/y views remove most seasonality. |

## Refresh schedule

| Specification | Implementation | Reason |
|---|---|---|
| Daily refresh "preferably at 13:00 UTC" | Daily at **09:00 America/Chicago**: cron entries at 14:00 and 15:00 UTC, with a gate step that runs only the one matching Chicago's current UTC offset (CDT/CST) | Requested by the project owner after Phase A. The ECB publishes reference rates at about 14:15 CET; a 13:00 UTC run would usually miss the same day's rate in winter, whereas both 14:00 and 15:00 UTC fall after publication. The gate compares the cron string that fired against the current offset, so a delayed scheduled start does not cause a skipped or duplicate run. |

## Architecture and behaviour

| Topic | Decision |
|---|---|
| Repository structure | Follows the suggested layout. The following modules were added to keep responsibilities separate: `src/http_utils.py` (retries and backoff), `src/storage.py` (atomic writes), `src/pipeline.py` (orchestration), `src/data_loader.py`, `src/kpis.py`, `src/methodology.py`, `src/verification.py` and `src/data_source.py` (keeps the deployed app current). Additional tests: `test_pipeline.py`, `test_dashboard.py`, `test_data_source.py`. |
| History start | All series are retrieved from 2013, so that y/y growth and trailing-12-month totals are fully defined from January 2015. The "All" display preset starts in January 2015. |
| Keeping the deployed app current | The app keeps a working copy of `data/` in the system temp folder. Every 15 minutes it checks the repository's `data/` via `raw.githubusercontent.com` (public, no credentials) and swaps in a newer snapshot only after downloading and validating it completely. If GitHub is unreachable, it keeps serving its current data. |
| Refresh Now button | Runs the real pipeline against the official APIs for the **running app instance only**. It does not write to GitHub; the button and result message say so. A lock prevents concurrent runs, and a 10-minute cooldown protects the official APIs. |
| Overall status | `success` = every required series retrieved and validated (new values not required). `partial` = some required series failed and their last-known-good data are kept. `failed` = every required series failed. Failures of the optional EU-27 and archived series are reported but do not downgrade the status. |
| ECB observation status | ECB `OBS_STATUS=A` ("normal value") is not treated as a flag. Any other ECB status code is kept, lower-cased. Eurostat flags (e.g. `p` = provisional) are kept as published. |
| Exchange-rate chart | A daily view was added alongside the monthly averages the spec required. |
| Theme | The dashboard is fixed to a light theme. The mandated Romanian blue `#002B7F` is darker than the recommended lightness band for chart colours on a dark background; it passes colour-blind separation (ΔE 37.8 against dark gold) and contrast checks on white. |
| Raw ECB extracts | ECB responses are stored with identifying columns only (`KEY`, dimensions, `TIME_PERIOD`, `OBS_VALUE`, `OBS_STATUS`, title, unit, decimals). The full response repeats long metadata on every row; the stored columns are sufficient to reproduce every processed value. |
| Verification register | `data/verification.csv` has 17 checks: the 10 core series, 4 recalculations and 3 EU-27 series. All start as `Pending`; none are pre-filled. |
| CI | A `tests.yml` workflow (not in the specification) runs the test suite on every push and pull request. |
