# Data dictionary

All data live in [`data/`](../data). They are produced by `scripts/refresh_data.py` (run daily by GitHub
Actions) and are never edited by hand, except `verification.csv`. Timestamps are UTC (ISO 8601, `Z` suffix).
Observation periods use the official labels: `YYYY` (annual), `YYYY-Qn` (quarterly), `YYYY-MM` (monthly),
`YYYY-MM-DD` (daily).

## Layout

```
data/
├── raw/                    exact source responses / extracts (one file per series)
├── processed/              validated tidy series + derived tables
├── refresh_metadata.json   refresh status, per-series diagnostics, run log
└── verification.csv        independent-verification register (edited by people)
```

## Source series (`data/processed/<series_id>.csv`)

Every source series has the same four columns:

| Column | Type | Description |
|---|---|---|
| `period` | string | Official period label as published (e.g. `2026-Q3`, `2026-10`, `2025`, `2026-11-30`) |
| `date` | date | First day of the period (`2026-Q3` → `2026-07-01`); used only for plotting and joining |
| `value` | float | Observation exactly as published (no rounding or rescaling) |
| `status` | string | Source observation flag; empty if none. Eurostat: `p` provisional, `e` estimated, `b` break in series, `d` definition differs, `u` low reliability, `c` confidential. ECB: empty for normal values (`OBS_STATUS=A`); other ECB codes are kept, lower-cased. |

Missing observations are **absent rows**, never zeros or interpolated values.

| `series_id` | Source | Dataset and filters | Frequency | Unit | Role |
|---|---|---|---|---|---|
| `gdp_real_yoy_ro` | Eurostat | `namq_10_gdp`: geo=RO, na_item=B1GQ, unit=CLV_PCH_SM, s_adj=SCA | Q | % change on same quarter of previous year (real) | core |
| `hicp_yoy_ro` | Eurostat | `prc_hicp_minr`: geo=RO, coicop18=TOTAL, unit=RCH_A | M | % annual rate of change | core |
| `unemployment_ro` | Eurostat | `une_rt_m`: geo=RO, s_adj=SA, age=TOTAL (15–74), sex=T, unit=PC_ACT | M | % of labour force | core |
| `industrial_production_ro` | Eurostat | `sts_inpr_m`: geo=RO, indic_bt=PRD, nace_r2=B-D, s_adj=SCA, unit=I21 | M | Volume index, 2021 = 100 | core |
| `budget_balance_ro` | Eurostat | `gov_10dd_edpt1`: geo=RO, na_item=B9, sector=S13, unit=PC_GDP | A | % of GDP (negative = deficit) | core |
| `gov_debt_ro` | Eurostat | `gov_10q_ggdebt`: geo=RO, na_item=GD, sector=S13, unit=PC_GDP | Q | % of GDP | core |
| `ecb_ron_per_eur` | ECB | `EXR.D.RON.EUR.SP00.A` | D | RON per 1 EUR | core |
| `ecb_usd_per_eur` | ECB | `EXR.D.USD.EUR.SP00.A` | D | USD per 1 EUR | core |
| `exports_ro` | Eurostat | `ext_st_27_2020msbec`: geo=RO, stk_flow=EXP, indic_et=TRD_VAL, partner=WORLD, bclas_bec=TOTAL | M | EUR million (FOB) | core |
| `imports_ro` | Eurostat | same, stk_flow=IMP | M | EUR million (CIF) | core |
| `gdp_real_yoy_eu27` | Eurostat | as GDP, geo=EU27_2020 | Q | as GDP | comparison |
| `hicp_yoy_eu27` | Eurostat | as HICP, geo=EU27_2020 | M | as HICP | comparison |
| `unemployment_eu27` | Eurostat | as unemployment, geo=EU27_2020 | M | as unemployment | comparison |
| `hicp_yoy_ro_archived` | Eurostat | `prc_hicp_manr`: geo=RO, coicop=CP00, unit=RCH_A (discontinued after 2025-12) | M | % annual rate of change | reference (not displayed) |

Coverage: all series are retrieved from 2013 (Eurostat `sinceTimePeriod`, ECB `startPeriod=2013-01-01`), so
growth rates and trailing totals are defined from January 2015.

## Derived tables (`data/processed/`)

Built only from the validated series above. Formulas are given in each column description.

**`fx_daily.csv`**: one row per date on which *both* ECB rates exist (no forward filling).

| Column | Description |
|---|---|
| `period`, `date` | Observation date |
| `eur_ron` | RON per 1 EUR (ECB) |
| `usd_eur` | USD per 1 EUR (ECB) |
| `usd_ron` | RON per 1 USD = `eur_ron / usd_eur` |

**`fx_monthly.csv`**

| Column | Description |
|---|---|
| `period`, `date` | Month (`YYYY-MM`; date = first day) |
| `eur_ron` | Arithmetic mean of daily `eur_ron` in the month |
| `usd_ron` | Arithmetic mean of **daily** `usd_ron` (not the ratio of monthly means) |
| `n_obs` | Number of daily observations averaged |
| `complete` | `False` for the current month, which is month-to-date and provisional, until it has ended |

**`industrial_production.csv`**

| Column | Description |
|---|---|
| `period`, `date` | Month |
| `index_2021_100` | Published SCA volume index |
| `yoy_pct` | `(index_t / index_{same month previous year} − 1) × 100`, matched by date; empty if the earlier month is missing |
| `status` | Eurostat flag of the index observation |

**`trade.csv`**: all monetary columns in EUR billions (source million euro ÷ 1,000).

| Column | Description |
|---|---|
| `period`, `date` | Month |
| `exports_bn`, `imports_bn` | Monthly exports / imports |
| `trade_balance_bn` | `exports_bn − imports_bn` |
| `exports_t12m_bn`, `imports_t12m_bn` | Sum of the latest 12 consecutive months; empty if any month in the window is missing |
| `trade_balance_t12m_bn` | `exports_t12m_bn − imports_t12m_bn` |
| `exports_yoy_pct`, `imports_yoy_pct` | % change on the same month of the previous year |
| `coverage_ratio_pct` | `exports_bn / imports_bn × 100` |
| `coverage_ratio_t12m_pct` | `exports_t12m_bn / imports_t12m_bn × 100` |
| `exports_status`, `imports_status` | Eurostat flags of the underlying observations |

## Raw files (`data/raw/`)

| File | Content |
|---|---|
| `<series_id>.json` | Complete Eurostat JSON-stat 2.0 response, exactly as returned (dimensions, labels, values, flags, `updated` timestamp) |
| `<series_id>.csv` | ECB SDMX-CSV extract with identifying columns: `KEY, FREQ, CURRENCY, CURRENCY_DENOM, EXR_TYPE, EXR_SUFFIX, TIME_PERIOD, OBS_VALUE, OBS_STATUS, OBS_CONF, TITLE, UNIT, UNIT_MULT, DECIMALS` |

An automated test confirms that every processed Eurostat value equals the value in its raw response.

## `refresh_metadata.json`

| Field | Description |
|---|---|
| `last_attempted_refresh_utc` | Start of the most recent refresh attempt |
| `last_successful_refresh_utc` | Most recent refresh in which **every required series** succeeded; does not advance on partial or failed runs. This is distinct from observation dates. |
| `overall_status` | `success`, `partial` or `failed` (see README) |
| `trigger` | `github-actions`, `dashboard-manual`, `local`, … |
| `failed_required_series`, `failed_optional_series` | Series IDs that failed in the latest attempt |
| `series.<id>` | Per-series entry: `status` (`ok`/`failed`), `data_source` (`fresh`, `last_known_good`, `none`), `request_url` (exact API URL), `n_obs`, `first_obs`, `latest_obs`, `latest_value`, `latest_status_flag`, `last_success_utc`, `source_last_updated` (Eurostat dataset update time), `new_periods`/`n_new_periods`, `revised_periods`/`n_revised_periods`, `labels` (dimension labels returned by the source), `errors`, `warnings` |
| `derived.<table>` | `status`, `rows`, `first_period`, `latest_period` (and `latest_period_complete` for `fx_monthly`) |
| `recent_runs` | Last 30 runs: time, trigger, status, counts, failed series, series with new data or revisions |

## `verification.csv`

| Column | Filled by | Description |
|---|---|---|
| `check_id` | generator | `V01`–`V17` |
| `indicator_or_series`, `series_id`, `unit` | generator | What is checked |
| `observation_date` | generator | Period checked |
| `dashboard_value` | generator | Dashboard value when the register was created |
| `dashboard_value_retrieved_utc` | generator | When the dashboard retrieved that value |
| `official_source_value` | **person** | Value read in the official source (or recalculated) |
| `difference` | dashboard | `dashboard_value − official_source_value` (computed when displayed) |
| `verification_result` | **person** | Starts `Pending`; e.g. `Match`, `Mismatch - revision` |
| `official_source_link` | generator | Eurostat data browser / ECB Data Portal page |
| `checked_by`, `checked_on` | **person** | Who checked, and when (UTC date) |
| `verification_notes` | generator + person | Flags, precision notes, source update date, explanation of differences |
