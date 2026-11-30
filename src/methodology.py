"""Single source of truth for indicator definitions shown in chart captions and the methodology tab."""
from __future__ import annotations

EUROSTAT_BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/{}/default/table?lang=en"
ECB_PORTAL = "https://data.ecb.europa.eu/data/datasets/EXR/{}"

INDICATORS: list[dict] = [
    {
        "key": "gdp", "title": "Real GDP growth",
        "series": ["gdp_real_yoy_ro", "gdp_real_yoy_eu27"],
        "source": "Eurostat", "datasets": ["namq_10_gdp"],
        "unit": "% change on the same quarter of the previous year",
        "frequency": "Quarterly", "adjustment": "Seasonally and calendar adjusted (SCA)",
        "definition": "Growth of gross domestic product at market prices (B1GQ) in chain-linked volumes, i.e. "
                      "adjusted for price changes, compared with the same quarter one year earlier.",
        "filters": "na_item=B1GQ, unit=CLV_PCH_SM, s_adj=SCA, geo=RO (EU comparison: geo=EU27_2020)",
        "transformation": "None. The growth rate is the one published by Eurostat (unit CLV_PCH_SM); it is not "
                          "quarter-on-quarter growth and not nominal growth.",
        "notes": "Recent quarters carry Eurostat flag 'p' (provisional) and are revised in later releases. "
                 "EU-27 is Eurostat's official aggregate (geo=EU27_2020), not an average of member states.",
    },
    {
        "key": "hicp", "title": "HICP inflation",
        "series": ["hicp_yoy_ro", "hicp_yoy_eu27"],
        "source": "Eurostat", "datasets": ["prc_hicp_minr"],
        "unit": "% annual rate of change", "frequency": "Monthly", "adjustment": "Not seasonally adjusted",
        "definition": "Change in the all-items Harmonised Index of Consumer Prices compared with the same month "
                      "of the previous year.",
        "filters": "coicop18=TOTAL, unit=RCH_A, geo=RO (EU comparison: geo=EU27_2020)",
        "transformation": "None. The annual rate is published by Eurostat (unit RCH_A); it is not the monthly "
                          "rate of change (RCH_M) and not the price index level.",
        "notes": "From 2026 Eurostat publishes the HICP under the ECOICOP 2 classification (dataset "
                 "prc_hicp_minr, dimension coicop18). The former dataset prc_hicp_manr (coicop=CP00) ended "
                 "in December 2025. prc_hicp_minr provides an unbroken Romanian series from 1997, so no "
                 "splicing is needed; between 2015 and 2025 the two datasets differ by at most 0.1 "
                 "percentage points (rounding after re-referencing). The archived series is retained in "
                 "data/raw for verification only.",
    },
    {
        "key": "unemployment", "title": "Unemployment rate",
        "series": ["unemployment_ro", "unemployment_eu27"],
        "source": "Eurostat", "datasets": ["une_rt_m"],
        "unit": "% of the labour force aged 15-74", "frequency": "Monthly",
        "adjustment": "Seasonally adjusted (SA). Eurostat does not publish a seasonally and calendar adjusted "
                      "variant of this dataset.",
        "definition": "Unemployed persons as a percentage of the labour force, ILO definition. Age category "
                      "TOTAL corresponds to persons aged 15 to 74 (Eurostat ESMS metadata une_rt_m_esms).",
        "filters": "s_adj=SA, age=TOTAL, sex=T, unit=PC_ACT, geo=RO (EU comparison: geo=EU27_2020)",
        "transformation": "None.",
        "notes": "Eurostat may list the latest month on its time axis before Romania's value is released; "
                 "such months are shown as not yet available, never as zero.",
    },
    {
        "key": "ip", "title": "Industrial production",
        "series": ["industrial_production_ro"],
        "source": "Eurostat", "datasets": ["sts_inpr_m"],
        "unit": "Volume index, 2021 = 100; or % change on the same month of the previous year",
        "frequency": "Monthly", "adjustment": "Seasonally and calendar adjusted (SCA)",
        "definition": "Volume of production in total industry excluding construction: NACE Rev. 2 sections B "
                      "(mining and quarrying), C (manufacturing) and D (electricity, gas, steam and air "
                      "conditioning supply).",
        "filters": "indic_bt=PRD, nace_r2=B-D, s_adj=SCA, unit=I21, geo=RO",
        "transformation": "Year-over-year growth = (index in month t / index in the same month one year earlier "
                          "- 1) x 100, computed from the SCA index and matched by date (a missing month gives "
                          "a missing growth rate). Eurostat publishes y/y rates only on a calendar-adjusted "
                          "(CA) basis; since 2015 the computed SCA rate differs from the official CA rate by "
                          "0.12 percentage points on average.",
        "notes": "The latest months carry flag 'p' (provisional).",
    },
    {
        "key": "budget", "title": "Government budget balance",
        "series": ["budget_balance_ro"],
        "source": "Eurostat", "datasets": ["gov_10dd_edpt1"],
        "unit": "% of GDP", "frequency": "Annual", "adjustment": "Not applicable (annual)",
        "definition": "General government (S13) net lending (+) / net borrowing (-) (B9) as reported in the "
                      "Excessive Deficit Procedure notification. Negative values are deficits.",
        "filters": "na_item=B9, sector=S13, unit=PC_GDP, geo=RO",
        "transformation": "None.",
        "notes": "Annual data, published in April and October EDP notifications. The -3% of GDP line is the "
                 "deficit reference value of the EU Treaty (Protocol 12).",
    },
    {
        "key": "debt", "title": "Government debt",
        "series": ["gov_debt_ro"],
        "source": "Eurostat", "datasets": ["gov_10q_ggdebt"],
        "unit": "% of GDP", "frequency": "Quarterly", "adjustment": "Not seasonally adjusted",
        "definition": "General government (S13) consolidated gross debt at nominal value (Maastricht debt, "
                      "na_item=GD) as a percentage of GDP.",
        "filters": "na_item=GD, sector=S13, unit=PC_GDP, geo=RO",
        "transformation": "None.",
        "notes": "The 60% of GDP line is the debt reference value of the EU Treaty. Recent quarters are "
                 "provisional (flag 'p').",
    },
    {
        "key": "fx", "title": "Romanian leu exchange rates",
        "series": ["ecb_ron_per_eur", "ecb_usd_per_eur"],
        "source": "European Central Bank", "datasets": ["EXR.D.RON.EUR.SP00.A", "EXR.D.USD.EUR.SP00.A"],
        "unit": "Romanian lei per 1 euro (EUR/RON); Romanian lei per 1 US dollar (USD/RON)",
        "frequency": "Daily (TARGET business days); monthly averages derived",
        "adjustment": "Not applicable",
        "definition": "ECB euro foreign exchange reference rates, set at around 14:15 CET on TARGET business "
                      "days. EUR/RON is published directly (lei per euro). USD/RON is a cross rate.",
        "filters": "EXR.D.RON.EUR.SP00.A and EXR.D.USD.EUR.SP00.A",
        "transformation": "USD/RON (daily) = (RON per EUR) / (USD per EUR), only on dates where both rates "
                          "exist; no forward filling. Monthly values are arithmetic means of the daily "
                          "observations; monthly USD/RON is the mean of the daily cross rates, not the ratio of "
                          "monthly means. The indexed view rebases both series to 100 at the first common "
                          "observation of the selected period.",
        "notes": "An increase in either rate means the leu has depreciated (more lei per unit of foreign "
                 "currency). The current month's average is month-to-date until the month ends.",
    },
    {
        "key": "trade", "title": "Merchandise trade",
        "series": ["exports_ro", "imports_ro"],
        "source": "Eurostat", "datasets": ["ext_st_27_2020msbec"],
        "unit": "EUR billions (source unit: million euro)", "frequency": "Monthly",
        "adjustment": "Not seasonally adjusted (official trade values, TRD_VAL)",
        "definition": "Romania's total merchandise exports and imports with all countries of the world "
                      "(intra-EU plus extra-EU), all products. Goods only: services are excluded.",
        "filters": "stk_flow=EXP / IMP, indic_et=TRD_VAL, partner=WORLD, bclas_bec=TOTAL, geo=RO",
        "transformation": "EUR billions = million euro / 1,000. Trade balance = exports - imports. Trailing "
                          "12-month (T12M) values are sums of the latest 12 consecutive months (missing if "
                          "any month is absent). Year-over-year growth compares the same month of the previous "
                          "year. Export coverage ratio = exports / imports x 100.",
        "notes": "Only the official WORLD and TOTAL aggregates are used, so partners and products are never "
                 "summed or double-counted. Valuation follows ITGS conventions: exports FOB, imports CIF "
                 "(imports include insurance and freight), so the merchandise balance differs from the "
                 "balance-of-payments goods balance. Monthly NSA values are seasonal; the T12M and y/y views "
                 "remove most seasonality. Cross-checked against Comext DS-059331.",
    },
]

BY_KEY = {i["key"]: i for i in INDICATORS}


def source_link(dataset: str) -> str:
    if dataset.startswith("EXR."):
        return ECB_PORTAL.format(dataset)
    return EUROSTAT_BROWSER.format(dataset)
