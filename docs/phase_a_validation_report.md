# Phase A — Data Source Validation Report

**Validated:** 2026-11-30 (UTC), via live requests to the Eurostat Statistics API, the Eurostat Comext API and the ECB Data API.
**Reproduce:** `python scripts/validate_sources.py --json docs/phase_a_source_validation.json`
**Result:** all 13 series (10 core Romanian/ECB series, 3 optional EU-27 comparators) plus the archived HICP reference series returned nonempty, finite, uniquely filtered Romanian (or EU-27) data matching the intended definitions.

API bases: `https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/` and `https://data-api.ecb.europa.eu/service/data/`

## 1. Validated series

| # | Indicator | Dataset | Exact filters (all confirmed against returned dimension labels) | Freq | First obs (RO) | Latest obs | Latest value | Flags |
|---|---|---|---|---|---|---|---|---|
| 1 | Real GDP growth, y/y | `namq_10_gdp` | `geo=RO&na_item=B1GQ&unit=CLV_PCH_SM&s_adj=SCA` | Q | ≤2010-Q1 (pulled from 2014-Q1) | 2026-Q3 | 0.3 % | 2025-Q1…2026-Q3 `p` (provisional) |
| 2 | HICP inflation, y/y | `prc_hicp_minr` | `geo=RO&coicop18=TOTAL&unit=RCH_A` | M | 1997-01 | 2026-10 | 7.0 % | none |
| 3 | Unemployment rate | `une_rt_m` | `geo=RO&s_adj=SA&age=TOTAL&sex=T&unit=PC_ACT` | M | (pulled from 2014-01) | 2026-09 | 6.3 % | none |
| 4 | Industrial production | `sts_inpr_m` | `geo=RO&indic_bt=PRD&nace_r2=B-D&s_adj=SCA&unit=I21` | M | (pulled from 2014-01) | 2026-09 | 90.7 (2021=100) | last 3 months `p` |
| 5 | Gov. budget balance | `gov_10dd_edpt1` | `geo=RO&na_item=B9&sector=S13&unit=PC_GDP` | A | 1995 | 2025 | −7.8 % of GDP | none |
| 6 | Gov. gross debt | `gov_10q_ggdebt` | `geo=RO&na_item=GD&sector=S13&unit=PC_GDP` | Q | 2000-Q1 | 2026-Q2 | 59.4 % of GDP | 2026-Q1/Q2 `p` |
| 7a | RON per EUR | ECB `EXR/D.RON.EUR.SP00.A` | `format=csvdata&startPeriod=…` | D | (pulled from 2014-12-01) | 2026-11-30 | 5.3445 | `OBS_STATUS=A` |
| 7b | USD per EUR | ECB `EXR/D.USD.EUR.SP00.A` | same | D | (pulled from 2014-12-01) | 2026-11-30 | 1.0894 | `OBS_STATUS=A` |
| 8a | Merchandise exports | `ext_st_27_2020msbec` | `geo=RO&stk_flow=EXP&indic_et=TRD_VAL&partner=WORLD&bclas_bec=TOTAL` | M | (pulled from 2013-01) | 2026-09 | 9,453.0 MEUR | none |
| 8b | Merchandise imports | `ext_st_27_2020msbec` | `…stk_flow=IMP…` | M | (pulled from 2013-01) | 2026-09 | 12,527.4 MEUR | none |
| EU | GDP / HICP / unemployment | same datasets | `geo=EU27_2020`, otherwise identical filters | Q/M | — | 2026-Q3 / 2026-10 / 2026-09 | 1.5 / 4.0 / 6.2 % | none |

Example working URL (GDP):
`https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/namq_10_gdp?geo=RO&na_item=B1GQ&unit=CLV_PCH_SM&s_adj=SCA&sinceTimePeriod=2014-Q1`
Exact URLs for every series are in `docs/phase_a_source_validation.json`.

## 2. Definition checks performed

- **GDP:** `CLV_PCH_SM` is labelled "Chain linked volumes, percentage change compared to same period in previous year": real, year-over-year, not q/q (`CLV_PCH_PRE`) and not nominal. Recomputing from `CLV20_MEUR` SCA levels reproduces the official rate within rounding (e.g. 2026-Q3: 0.33 vs 0.3; 2026-Q2: −1.87 vs −1.9). We will use the officially published rate.
- **HICP:** `RCH_A` = annual rate of change (not `RCH_M` month-on-month, not the `I25` index). See deviation D1.
- **Unemployment:** the Eurostat ESMS metadata (`une_rt_m_esms.htm`) states that the unemployment rate uses persons aged **15 to 74**. `age=TOTAL` is therefore the standard 15–74 definition.
- **Industrial production:** the current base year is confirmed as **2021=100** (`I21`). `B-D` = mining, manufacturing, and electricity/gas/steam supply, i.e. total industry excluding construction.
- **Budget balance:** `B9` = net lending (+) / net borrowing (−), so negative values are deficits. `S13` = general government. This is EDP-notification data.
- **Debt:** `GD` = "Government consolidated gross debt" (Maastricht definition). `S13` = general government.
- **Trade:** `partner=WORLD` equals `EU27_2020 + EXT_EU27_2020` to within 0.1 MEUR in every month since 2015, so the data are not limited to extra-EU trade. `bclas_bec=TOTAL` exceeds `INT+CAP+CONS` by 1–14 %, which shows TOTAL also covers goods BEC leaves unclassified, i.e. all products and not a subset. **Cross-check against Comext `DS-059331`** (`reporter=RO&partner=WORLD&product=TOTAL`, in euros): Jan-2025 imports €9,994,477,222 and exports €7,243,424,740, identical to `msbec`'s 9,994.5 / 7,243.4 MEUR. Units are **million EUR**: we will divide by 1,000 to get EUR billions.
- **ECB:** `CURRENCY`/`CURRENCY_DENOM`/`FREQ` confirmed as RON/EUR/D and USD/EUR/D, with `UNIT_MULT=0` and 4 decimals. Both series have the same 3,071 trading dates since 2014-12-01, with no duplicates and no NaN values. USD/RON on 2026-11-30 = 5.3445 / 1.0894 = **4.9059**.

## 3. Deviations from the specification (approval requested)

| ID | Spec | Proposed | Reason |
|---|---|---|---|
| **D1** | HICP: `prc_hicp_minr`, possibly spliced with `prc_hicp_manr` | Use **`prc_hicp_minr` alone** (`coicop18=TOTAL`). Keep `prc_hicp_manr` (`coicop=CP00`) only as a raw archived reference, not in the displayed series. | `prc_hicp_manr` is frozen at 2025-12 (last updated 2026-02-06). `prc_hicp_minr` (ECOICOP 2) runs unbroken for RO from 1997-01 to 2026-10, so no splice is needed. In the 2015–2025 overlap, 121 of 132 months are identical and the rest differ by ≤0.1 pp, which is consistent with re-referencing and rounding. The pre-2015 differences are larger (up to 0.8 pp in 1997) but fall outside the display window. |
| **D2** | Unemployment: "seasonally adjusted" | `s_adj=SA` | `une_rt_m` offers only NSA, SA and TC. There is no SCA variant. |
| **D3** | IP y/y growth: computed from same month a year earlier | Compute y/y from the **SCA index** as specified. Document that Eurostat publishes y/y only on a calendar-adjusted (`CA`) basis, not SCA. | Since 2015, the computed SCA y/y differs from the official CA y/y by 0.01 pp on average (mean absolute 0.12 pp, max 0.89 pp). This will be disclosed on the chart. |
| **D4** | Trade: `ext_st_27_2020msbec`; alternative Comext `DS-059331` | Use **`ext_st_27_2020msbec`** as the primary source. Use Comext `DS-059331` only as a documented verification cross-check. | `msbec` is more current: Sep-2026 was available in `msbec` but not yet in Comext when checked, and the values match exactly. |

## 4. Limitations and notes

- **Provisional data:** GDP (the last 7 quarters), debt (2026-Q1/Q2) and IP (the last 3 months) carry Eurostat flag `p`. We will preserve these flags and show them in charts and tooltips.
- **Release lags (as of 2026-11-30):** HICP to Oct-2026; unemployment, IP and trade to Sep-2026; GDP to 2026-Q3; debt to 2026-Q2; budget balance annual to 2025. Eurostat returns an empty 2026-10 period for unemployment, which we will treat as not yet released and not as zero.
- **Trade valuation:** Eurostat ITGS values exports FOB and imports CIF. The trade balance therefore slightly overstates the deficit relative to a FOB/FOB balance-of-payments measure. These are merchandise figures only and exclude services. Trade values are **not seasonally adjusted** (`TRD_VAL`). We use NSA because the trailing-12-month and y/y transformations neutralise seasonality, and the dashboard will say so. An SCA variant (`TRD_VAL_SCA`) exists if you prefer it.
- **Revisions:** all Eurostat series are revised. The refresh pipeline will overwrite with the latest vintage and keep raw snapshots.
- **Debt and the 60 % threshold:** Romania is at 59.4 % (2026-Q2p), close to the reference line, so chart labelling must stay legible near 60 %.
- **ECB reference rates** are set around 14:15 CET on TARGET business days. Weekends and holidays have no observation, and we will not fill them. The dashboard's 13:00 UTC daily refresh runs *before* the 14:15 CET rate is published, so each day's refresh will normally pick up the previous business day's rate. Moving the refresh to ~15:00 UTC would capture the same-day rate (see question Q2).
- **Network:** the cloud session needed outbound access to `ec.europa.eu` and `data-api.ecb.europa.eu`. GitHub Actions and Streamlit Community Cloud have open egress, so no change is needed there.

## 5. Questions for approval

- **Q1.** Approve deviations D1–D4?
- **Q2.** Keep the 13:00 UTC refresh as specified, or move it to ~15:00 UTC so it captures the same day's ECB rate?
- **Q3.** Trade: confirm NSA values (`TRD_VAL`, as officially reported) over seasonally adjusted (`TRD_VAL_SCA`)?
