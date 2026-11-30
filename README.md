# Romania Economic Monitor

**Macroeconomic Intelligence & International Finance**: an interactive dashboard of Romania's economy, built
from official Eurostat and European Central Bank data and refreshed automatically every day.

Built for a graduate International Finance course at Northwestern University's Kellogg School of Management.

![Economic Overview](docs/images/overview.png)

## Research question

> How is Romania's economy evolving in terms of economic growth, inflation, fiscal sustainability, and
> international competitiveness, and what do these trends imply for the stability of the Romanian leu?

The dashboard brings together the indicators needed to answer it: activity (GDP, industry), prices and labour
(HICP inflation, unemployment), public finances (deficit, debt against the EU's −3% and 60% reference values),
and external position (the leu against the euro and dollar, merchandise trade). Optional EU-27 comparisons are
included. Every figure comes from a primary official source and can be traced to the exact API request that
produced it.

## Indicators

| # | Indicator | Source and dataset | Frequency | Units |
|---|---|---|---|---|
| 1 | Real GDP growth | Eurostat `namq_10_gdp` (B1GQ, CLV_PCH_SM, SCA) | Quarterly | % change on same quarter of previous year |
| 2 | HICP inflation | Eurostat `prc_hicp_minr` (all items, RCH_A) | Monthly | % annual rate of change |
| 3 | Unemployment rate | Eurostat `une_rt_m` (ages 15–74, total, SA) | Monthly | % of labour force |
| 4 | Industrial production | Eurostat `sts_inpr_m` (NACE B–D, SCA, 2021 = 100) | Monthly | Volume index; y/y % |
| 5 | Government budget balance | Eurostat `gov_10dd_edpt1` (S13, B9) | Annual | % of GDP |
| 6 | Government debt | Eurostat `gov_10q_ggdebt` (S13, Maastricht debt GD) | Quarterly | % of GDP |
| 7 | Leu exchange rates | ECB `EXR.D.RON.EUR.SP00.A`, `EXR.D.USD.EUR.SP00.A` | Daily; monthly averages | EUR/RON = lei per euro; USD/RON = lei per dollar |
| 8 | Merchandise trade | Eurostat `ext_st_27_2020msbec` (partner WORLD, all products) | Monthly | EUR billions |

EU-27 comparisons (official Eurostat aggregate `EU27_2020`, same definitions) are available for indicators 1–3.

**Exchange-rate convention:** both rates are quoted as lei per unit of foreign currency, so **an increase means
the leu has depreciated**.

Full definitions, filters and transformations: [`docs/data_dictionary.md`](docs/data_dictionary.md) and the
dashboard's *Data & Methodology* tab. Phase A source validation (exact URLs, coverage, definition checks):
[`docs/phase_a_validation_report.md`](docs/phase_a_validation_report.md).

## Dashboard

| Tab | Contents |
|---|---|
| **Economic Overview** | Six KPI cards (latest value, period, change since previous comparable observation), then eight charts in four sections. Each chart shows its units, frequency, source and latest observation date. Controls: 3Y / 5Y / 10Y / All / custom period, EU-27 comparison, CSV download of the displayed data, and **Refresh now**. |
| **Data & Methodology** | One row per official series with links to the exact API request and the official data browser, per-indicator methodology, conventions (quotation, revisions, missing values), and raw/processed downloads |
| **Verification & Refresh Status** | Overall and per-series refresh status, last attempted and last successful refresh (UTC), errors and warnings, recent run log, and the independent-verification register |

| International Finance & Trade | Verification & Refresh Status |
|---|---|
| ![Exchange rates and trade](docs/images/international.png) | ![Status tab](docs/images/status.png) |

To capture fresh screenshots, run the app locally (below) and use your browser's screenshot tool, or
"Download plot as PNG" in each chart's toolbar.

## Architecture

```
Eurostat API ─┐                                ┌─ data/raw/          exact responses
              ├─ scripts/refresh_data.py ──────┼─ data/processed/    validated series + derived tables
ECB API ──────┘   (src/pipeline.py)            └─ data/refresh_metadata.json
                        ▲                                   │ committed daily by
   GitHub Actions ──────┘  (daily 09:00 America/Chicago)    ▼ GitHub Actions
                                                    GitHub repository (public)
                                                            │ raw.githubusercontent.com,
                                                            ▼ checked every 15 min
                                     Streamlit app (app.py) ── working copy of data/
                                         └─ "Refresh now": runs the same pipeline for this app instance
```

| Path | Purpose |
|---|---|
| `config.py` | Registry of every official series (dataset, filters, expected labels, plausible range) |
| `src/http_utils.py` | HTTP with timeouts, exponential backoff, `Retry-After` handling, no retry on client errors |
| `src/eurostat.py`, `src/ecb.py` | Source adapters: JSON-stat and SDMX-CSV parsing; flags preserved |
| `src/validation.py` | Dimension and label checks, frequency, duplicates, ordering, non-finite values, plausible range, coverage, truncated responses, staleness and gap warnings |
| `src/transformations.py`, `src/trade.py` | Date-matched y/y growth, trailing sums, USD/RON cross rate, monthly averages, rebasing, trade table |
| `src/storage.py` | Atomic writes (temporary file + rename) |
| `src/pipeline.py` | Orchestration, last-known-good fallback, refresh metadata |
| `src/data_source.py` | Keeps the deployed app's data current (bundled → repository → manual refresh) |
| `src/charts.py`, `src/components.py`, `src/styling.py`, `src/kpis.py`, `src/methodology.py` | Presentation |
| `src/verification.py` | Verification register |
| `scripts/` | `validate_sources.py` (live source checks), `refresh_data.py` (pipeline), `init_verification.py` |
| `tests/` | 105 automated tests |
| `.github/workflows/` | `refresh_data.yml` (daily refresh), `tests.yml` (CI) |

## Running locally

Requires Python 3.11 or newer (tested on 3.12 and 3.13). No API keys are needed.

```bash
git clone https://github.com/wendellzach/romania-economic-monitor.git
```

```bash
cd romania-economic-monitor
```

```bash
pip install -r requirements.txt
```

Retrieve the latest official data. This is optional: the repository already contains the data, refreshed daily.

```bash
python scripts/refresh_data.py
```

Run the tests:

```bash
python -m pytest -q
```

Launch the dashboard (opens at http://localhost:8501):

```bash
streamlit run app.py
```

Optionally, check every source against the live APIs without writing any data:

```bash
python scripts/validate_sources.py
```

## Automatic refresh (GitHub Actions)

The workflow [`.github/workflows/refresh_data.yml`](.github/workflows/refresh_data.yml) runs **daily at 09:00
America/Chicago** and can also be started manually.

1. **Schedule.** GitHub cron runs in UTC, and Chicago is UTC−5 in summer and UTC−6 in winter, so the workflow
   is scheduled at 14:00 and 15:00 UTC. A gate step runs only the one that matches Chicago's current offset.
   Both times are after the ECB's daily ~14:15 CET fixing.
2. **Refresh.** `scripts/refresh_data.py` retrieves and validates every series. A series is written only after
   it passes validation, and writes are atomic. A series that fails keeps its previous valid data, and the
   failure is recorded.
3. **Test.** The full test suite runs on the refreshed data. If any test fails, nothing is committed.
4. **Summary.** A per-series status table is written to the run's summary page, and the log is kept as an
   artifact for 30 days.
5. **Commit.** `data/` is committed and pushed as `github-actions[bot]`. A run with no new releases still
   commits the updated metadata, recording a successful refresh.
6. **Overlap.** `concurrency: refresh-data` ensures two refreshes never run at once.

| Status | Meaning | Job result |
|---|---|---|
| `success` | Every required series retrieved and validated; new values not required | ✅ |
| `partial` | Some required series failed; their last-known-good data are kept and flagged | ✅ with warning |
| `failed` | Every required series failed; all previous data kept | ❌ |

Failures of the optional EU-27 and archived series are reported but do not change the status.

**Setup** (one-time, on GitHub):
1. Settings → Actions → General → allow Actions; under **Workflow permissions** choose **Read and write
   permissions**. The workflow requests `contents: write`, but this repository setting can block it.
2. Actions → **Refresh data** → **Run workflow** runs a refresh immediately. The run's summary page is the
   evidence of a successful refresh.

GitHub disables scheduled workflows in repositories with no activity for 60 days. The daily data commits
normally prevent this; if it happens, re-enable the workflow on the Actions tab.

## Deploying to Streamlit Community Cloud

1. Sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub and authorise access to the
   repository.
2. **Create app** (or **New app**) and choose to deploy from a GitHub repository:
   - Repository: `wendellzach/romania-economic-monitor`
   - Branch: `main`
   - Main file path: `app.py`
   - Advanced settings → Python version: **3.12**
3. Deploy. No secrets are required.

**How the deployed app stays current.** The app works on a copy of `data/` in its temporary folder. Every 15
minutes it checks the repository's `data/` at `raw.githubusercontent.com` (public, no credentials). When the
daily refresh has committed a newer snapshot, the app downloads it completely, validates it, then swaps it in,
so no redeploy is needed. If GitHub is unreachable, it keeps serving its current data. Optional root-level
secrets or environment variables: `REM_DATA_BRANCH` (default `main`), `REM_DATA_URL`, or `REM_REMOTE_DATA=0` to
disable remote sync.

**Refresh now** runs the real pipeline against Eurostat and the ECB, with a per-series progress bar. It updates
the **running app instance only**: it does not write to GitHub, and the app says so. Streamlit Community Cloud
storage is temporary, so a restarted or reawakened app starts again from the newest of the bundled and
repository data. A lock and a 10-minute cooldown prevent repeated calls to the official APIs. The header
timestamp changes only after a fully successful refresh; partial and failed attempts are shown separately.

## Verification

Independent checks are recorded in [`data/verification.csv`](data/verification.csv) and shown in the
*Verification & Refresh Status* tab. All 17 entries (10 source series, 4 recalculations, 3 EU-27 series) start as
**Pending**. Matching the dashboard against its own API response does not count as independent verification.
[`docs/verification_guide.md`](docs/verification_guide.md) gives, for each check, the official data-browser link,
the exact filters, precision conventions, worked recalculations (USD/RON cross rate, monthly average, trade
balance, coverage ratio), and how to record the result.

## Known limitations

- **Release lags and revisions.** Monthly indicators lag by 1–2 months, quarterly by about a quarter, and the
  budget balance is annual. Recent observations are often provisional (`p`, shown as open markers) and are
  revised; each refresh reflects the latest official vintage, so past values can change.
- **Merchandise trade.** Goods only (services excluded). Values are not seasonally adjusted. Exports are FOB and
  imports CIF, so the balance differs from the balance-of-payments goods balance.
- **Industrial production y/y** is computed from the SCA index; Eurostat's own y/y rate is calendar-adjusted
  only. They differ by 0.12 pp on average.
- **Unemployment** is seasonally adjusted (SA); no seasonally and calendar adjusted series exists.
- **HICP classification change.** From 2026 Eurostat publishes the HICP under ECOICOP 2 (`prc_hicp_minr`). The
  former series ended in December 2025 and differs by up to 0.1 pp in 2015–2025.
- **ECB reference rates** are set once a day on TARGET business days and are for information. They differ
  slightly from the National Bank of Romania's rate and from market rates. Weekends and holidays have no
  observation, and none is filled in.
- **Manual refresh** is not persistent. It affects one running app instance until its next restart, or until a
  newer repository snapshot arrives.
- **Scheduled runs** can start late when GitHub is busy. The gate keeps the run at the correct Chicago time even
  when it starts late.
- **Dependence on public endpoints.** If Eurostat, the ECB or GitHub's raw-content server is unavailable, the
  dashboard keeps showing the last validated data and reports the failure; it never substitutes synthetic
  values.

## Project documents

- [`docs/coding_prompt.md`](docs/coding_prompt.md): the original specification, verbatim
- [`docs/changes_from_specification.md`](docs/changes_from_specification.md): every deviation and design decision, with reasons
- [`docs/phase_a_validation_report.md`](docs/phase_a_validation_report.md): source validation
- [`docs/data_dictionary.md`](docs/data_dictionary.md): files, columns and metadata fields
- [`docs/verification_guide.md`](docs/verification_guide.md): independent verification procedure

## Data sources and licences

- **Eurostat** (European Commission): Statistics API and data browser. Reuse is authorised with
  acknowledgement of the source.
- **European Central Bank**: Data Portal, euro foreign exchange reference rates. Reuse is permitted with
  acknowledgement of the source.

Source: Eurostat and European Central Bank. Data are shown as published; transformations are documented above.
