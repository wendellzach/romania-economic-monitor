# Independent verification guide

The assignment requires at least one observation from each underlying source series to be checked against
its **original source**. Comparing the dashboard with the API response it was built from is *not* independent
verification, so every entry in the register starts as **Pending** and changes only when a person records what
they read in the official source.

- **Register:** [`data/verification.csv`](../data/verification.csv), version-controlled; one row per check, `V01`–`V17`.
- **Display:** dashboard → *Verification & Refresh Status* → *Independent verification*. The table shows the
  value recorded when the check was created and the value the dashboard holds now, so later revisions are
  visible.
- **Rebuilding the register:** `python scripts/init_verification.py --force` regenerates the pending checks for
  the latest observations. It erases recorded results, so do this only before you start checking.

## 1. Before you start

1. Note today's date (UTC). This is your **check date**.
2. In the dashboard, open *Verification & Refresh Status*. For each check, note the **observation date**,
   **dashboard value** and **dashboard_value_retrieved_utc** (when the dashboard retrieved the value).
3. If the official source was updated after that retrieval time, the value may have been revised. Eurostat's
   data browser shows a *last update* date, and the dashboard's *Source updated* column shows the update date
   it saw. Record revisions as such rather than as errors (see §5).

### Precision conventions

| Source | Published precision | Compare at |
|---|---|---|
| Eurostat rates (GDP growth, HICP, unemployment, budget balance, debt) | 1 decimal | 1 decimal; any difference is a real difference |
| Eurostat industrial production index | 1 decimal | 1 decimal |
| Eurostat trade values | 1 decimal, million euro | 1 decimal, million euro (the dashboard displays EUR billions = million ÷ 1,000) |
| ECB reference rates | 4 decimals | 4 decimals |
| Derived values (cross rate, averages, balance, coverage) | stored at full precision | round your recalculation and the dashboard value to the same number of decimals (4 for exchange rates, 2 for EUR bn, 1 for percentages) |

## 2. Checking source series in the Eurostat data browser

The general procedure is the same for every Eurostat series:

1. Open the **data browser link** given for the check. It is also in the register's `official_source_link` column.
2. Use the filter controls above the table (one for each dimension) to select exactly the codes listed for that
   check. Deselect everything else, including other countries.
3. Find the column for the **observation date** (e.g. `2026-Q3`, `2026-10`, `2025`) and read the value. A
   letter next to it is a flag: `p` = provisional, `e` = estimated.
4. Note the dataset's *last update* date shown on the page.

| ID | Indicator | Data browser | Filters to select | Value when register created |
|---|---|---|---|---|
| V01 | Real GDP growth, Romania | [namq_10_gdp](https://ec.europa.eu/eurostat/databrowser/view/namq_10_gdp/default/table?lang=en) | Unit: *Chain linked volumes, percentage change compared to same period in previous year* (`CLV_PCH_SM`) · Seasonal adjustment: *Seasonally and calendar adjusted data* (`SCA`) · National accounts indicator: *Gross domestic product at market prices* (`B1GQ`) · Geo: *Romania* | 2026-Q3: 0.3 (p) |
| V02 | HICP inflation, Romania | [prc_hicp_minr](https://ec.europa.eu/eurostat/databrowser/view/prc_hicp_minr/default/table?lang=en) | Unit: *Annual rate of change* (`RCH_A`) · Classification (ECOICOP 2): *Total* (`TOTAL`) · Geo: *Romania* | 2026-10: 7.0 |
| V03 | Unemployment rate, Romania | [une_rt_m](https://ec.europa.eu/eurostat/databrowser/view/une_rt_m/default/table?lang=en) | Seasonal adjustment: *Seasonally adjusted data* (`SA`) · Age: *Total* · Sex: *Total* · Unit: *Percentage of population in the labour force* (`PC_ACT`) · Geo: *Romania* | 2026-09: 6.3 |
| V04 | Industrial production index, Romania | [sts_inpr_m](https://ec.europa.eu/eurostat/databrowser/view/sts_inpr_m/default/table?lang=en) | Indicator: *Production (volume)* (`PRD`) · NACE: *Mining and quarrying; manufacturing; electricity, gas, steam and air conditioning supply* (`B-D`) · Seasonal adjustment: *Seasonally and calendar adjusted data* (`SCA`) · Unit: *Index, 2021=100* (`I21`) · Geo: *Romania* | 2026-09: 90.7 (p) |
| V05 | Government budget balance, Romania | [gov_10dd_edpt1](https://ec.europa.eu/eurostat/databrowser/view/gov_10dd_edpt1/default/table?lang=en) | Indicator: *Net lending (+)/net borrowing (-)* (`B9`) · Sector: *General government* (`S13`) · Unit: *Percentage of gross domestic product (GDP)* · Geo: *Romania* | 2025: −7.8 |
| V06 | Government debt, Romania | [gov_10q_ggdebt](https://ec.europa.eu/eurostat/databrowser/view/gov_10q_ggdebt/default/table?lang=en) | Indicator: *Government consolidated gross debt* (`GD`) · Sector: *General government* (`S13`) · Unit: *Percentage of gross domestic product (GDP)* · Geo: *Romania* | 2026-Q2: 59.4 (p) |
| V09 | Merchandise exports, Romania | [ext_st_27_2020msbec](https://ec.europa.eu/eurostat/databrowser/view/ext_st_27_2020msbec/default/table?lang=en) | Stock or flow: *Exports* · Indicator: *Trade value in million ECU/EURO* (`TRD_VAL`) · Partner: *All countries of the world* (`WORLD`) · BEC: *Total* · Geo: *Romania* | 2026-09: 9,453.0 (EUR million) |
| V10 | Merchandise imports, Romania | same as V09 | as V09 but Stock or flow: *Imports* | 2026-09: 12,527.4 (EUR million) |
| V15 | Real GDP growth, EU-27 | as V01 | as V01 but Geo: *European Union - 27 countries (from 2020)* (`EU27_2020`) | 2026-Q3: 1.5 |
| V16 | HICP inflation, EU-27 | as V02 | as V02 but Geo: `EU27_2020` | 2026-10: 4.0 |
| V17 | Unemployment rate, EU-27 | as V03 | as V03 but Geo: `EU27_2020` | 2026-09: 6.2 |

Optional second sources:
- Eurostat's *euro indicators* news releases publish GDP, HICP, unemployment and industrial production
  headline figures.
- For trade, Eurostat Comext dataset `DS-059331` (reporter RO, partner WORLD, product TOTAL) reports the same
  values in euros; it was used as a cross-check in Phase A.
- National sources (Romania's INS, the National Bank of Romania) may use different adjustments or vintages and
  are not like-for-like comparisons.

## 3. Checking the ECB exchange rates

| ID | Series | ECB Data Portal | Value when register created |
|---|---|---|---|
| V07 | Romanian lei per euro | [EXR.D.RON.EUR.SP00.A](https://data.ecb.europa.eu/data/datasets/EXR/EXR.D.RON.EUR.SP00.A) | 2026-11-30: 5.3445 |
| V08 | US dollars per euro | [EXR.D.USD.EUR.SP00.A](https://data.ecb.europa.eu/data/datasets/EXR/EXR.D.USD.EUR.SP00.A) | 2026-11-30: 1.0894 |

1. Open the series page and switch to its data table, or download it as CSV.
2. Find the observation date and read the value (4 decimals).
3. The ECB's [euro foreign exchange reference rates](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html)
   page shows the latest day's rates and can serve as a second source for the most recent date.

Do **not** compare against the National Bank of Romania's own reference rate: it is fixed at a different time
and will differ slightly.

## 4. Independent recalculations

Use the official values you looked up in §2–§3, not the dashboard's values, and a spreadsheet or calculator.

| ID | Recalculation | How | Dashboard value when register created |
|---|---|---|---|
| V11 | **USD/RON cross rate** for one date | (RON per EUR, V07) ÷ (USD per EUR, V08) for the **same date**. Example: 5.3445 ÷ 1.0894 = 4.9059. | 2026-11-30: 4.9059 |
| V12 | **EUR/RON monthly average** for a complete month | Download all daily EUR/RON rates for the month from the ECB portal (business days only; never fill weekends or holidays). Average them. For USD/RON, first compute the daily cross rate for each day, then average; do **not** divide the two monthly averages. | 2026-10: 5.3392 (mean of 22 daily rates) |
| V13 | **Merchandise trade balance** | (Exports V09 − Imports V10) ÷ 1,000. Example: (9,453.0 − 12,527.4) ÷ 1,000 = −3.0744 EUR bn. | 2026-09: −3.07 EUR bn |
| V14 | **Export coverage ratio** | Exports V09 ÷ Imports V10 × 100. Example: 9,453.0 ÷ 12,527.4 × 100 = 75.46. | 2026-09: 75.5 |

Other transformations can be checked the same way:
- **Industrial production y/y:** index in month *t* ÷ index in the same month a year earlier − 1, × 100.
- **Trailing-12-month totals:** sum of the latest 12 monthly values.
- **Indexed exchange-rate view:** each value ÷ value at the first common observation of the displayed period × 100.

## 5. Recording a result

Edit `data/verification.csv` (in a spreadsheet or text editor), fill in these columns for the row, then commit
and push:

| Column | What to enter |
|---|---|
| `official_source_value` | The value exactly as read from the official source, or as you recalculated it |
| `verification_result` | `Match`; `Match within rounding`; `Mismatch - revision` (the source changed after the dashboard retrieved the value); or `Mismatch - unexplained` |
| `checked_by` | Your name |
| `checked_on` | Check date (YYYY-MM-DD, UTC) |
| `verification_notes` | The source's *last update* date, any flag (e.g. `p`), and an explanation of any difference |

Leave `difference` blank: the dashboard computes it as recorded dashboard value − official value.

If the dashboard has since been refreshed and the value was revised, the table's *Revised since recorded*
column shows it. Either record the mismatch as a revision, or regenerate the register (see the top of this
guide) and re-check against the new value.

The dashboard never marks a check as verified on its own. A row moves from *Pending* only when
`official_source_value` and `verification_result` have been filled in by a person.
