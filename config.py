"""Central configuration: paths, API endpoints and the registry of official source series.

Every series the dashboard uses is declared once in ``SERIES``. The filters below were
validated against live API metadata in Phase A (see docs/phase_a_validation_report.md).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RAW_SUBDIR = "raw"
PROCESSED_SUBDIR = "processed"
METADATA_FILENAME = "refresh_metadata.json"
VERIFICATION_FILE = DATA_DIR / "verification.csv"

EUROSTAT_API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
ECB_API = "https://data-api.ecb.europa.eu/service/data/"
USER_AGENT = "romania-economic-monitor/1.0 (academic research dashboard)"

# Public repository whose data/ folder the deployed app syncs from (see src/data_source.py).
GITHUB_REPO = "wendellzach/romania-economic-monitor"

# Display window starts in 2015; earlier observations are retrieved so that y/y growth and
# trailing-12-month totals are fully defined from January 2015 onward.
HISTORY_START_YEAR = 2013
DISPLAY_START = "2015-01-01"
COVERAGE_REQUIRED_FROM = "2015-01-01"

# How many past refresh runs to keep in the metadata log.
RUN_LOG_LENGTH = 30


@dataclass(frozen=True)
class SeriesSpec:
    """One underlying official source series."""

    id: str
    source: str  # "eurostat" or "ecb"
    dataset: str  # Eurostat dataset code or ECB flow/key, e.g. "EXR/D.RON.EUR.SP00.A"
    filters: dict = field(default_factory=dict)
    freq: str = "M"  # "A", "Q", "M" or "D"
    name: str = ""
    unit: str = ""
    expected_labels: dict = field(default_factory=dict)
    bounds: tuple[float, float] = (float("-inf"), float("inf"))
    required: bool = True
    role: str = "core"  # "core", "comparison" (EU-27) or "reference" (archived)
    notes: str = ""

    def request_params(self) -> dict:
        """API query parameters, including the history start appropriate to the frequency."""
        params = dict(self.filters)
        if self.source == "eurostat":
            y = HISTORY_START_YEAR
            params["sinceTimePeriod"] = {"A": f"{y}", "Q": f"{y}-Q1", "M": f"{y}-01"}[self.freq]
        else:
            params.update({"startPeriod": f"{HISTORY_START_YEAR}-01-01", "format": "csvdata"})
        return params

    @property
    def base_url(self) -> str:
        return (EUROSTAT_API if self.source == "eurostat" else ECB_API) + self.dataset


_GDP = {"na_item": "B1GQ", "unit": "CLV_PCH_SM", "s_adj": "SCA"}
_GDP_LABELS = {
    "freq": "Quarterly",
    "unit": "Chain linked volumes, percentage change compared to same period in previous year",
    "s_adj": "Seasonally and calendar adjusted",
    "na_item": "Gross domestic product at market prices",
}
_HICP = {"coicop18": "TOTAL", "unit": "RCH_A"}
_HICP_LABELS = {"freq": "Monthly", "unit": "Annual rate of change", "coicop18": "Total"}
_UNE = {"s_adj": "SA", "age": "TOTAL", "sex": "T", "unit": "PC_ACT"}
_UNE_LABELS = {
    "freq": "Monthly",
    "s_adj": "Seasonally adjusted data, not calendar adjusted",
    "age": "Total",
    "sex": "Total",
    "unit": "Percentage of population in the labour force",
}
_TRADE = {"indic_et": "TRD_VAL", "partner": "WORLD", "bclas_bec": "TOTAL"}
_TRADE_LABELS = {
    "freq": "Monthly",
    "indic_et": "Trade value in million ECU/EURO",
    "partner": "All countries of the world",
    "bclas_bec": "Total",
}

SERIES: list[SeriesSpec] = [
    SeriesSpec(
        id="gdp_real_yoy_ro", source="eurostat", dataset="namq_10_gdp",
        filters={"geo": "RO", **_GDP}, freq="Q",
        name="Real GDP growth (Romania)", unit="% change on same quarter of previous year",
        expected_labels={**_GDP_LABELS, "geo": "Romania"}, bounds=(-30, 30),
    ),
    SeriesSpec(
        id="hicp_yoy_ro", source="eurostat", dataset="prc_hicp_minr",
        filters={"geo": "RO", **_HICP}, freq="M",
        name="HICP inflation (Romania)", unit="% annual rate of change",
        expected_labels={**_HICP_LABELS, "geo": "Romania"}, bounds=(-10, 60),
    ),
    SeriesSpec(
        id="unemployment_ro", source="eurostat", dataset="une_rt_m",
        filters={"geo": "RO", **_UNE}, freq="M",
        name="Unemployment rate (Romania)", unit="% of labour force, ages 15-74",
        expected_labels={**_UNE_LABELS, "geo": "Romania"}, bounds=(0, 40),
    ),
    SeriesSpec(
        id="industrial_production_ro", source="eurostat", dataset="sts_inpr_m",
        filters={"geo": "RO", "indic_bt": "PRD", "nace_r2": "B-D", "s_adj": "SCA", "unit": "I21"}, freq="M",
        name="Industrial production volume index (Romania)", unit="Index, 2021=100",
        expected_labels={
            "geo": "Romania", "freq": "Monthly", "indic_bt": "Production (volume)",
            "nace_r2": "Mining and quarrying; manufacturing; electricity, gas, steam and air conditioning supply",
            "s_adj": "Seasonally and calendar adjusted", "unit": "Index, 2021=100",
        },
        bounds=(20, 250),
    ),
    SeriesSpec(
        id="budget_balance_ro", source="eurostat", dataset="gov_10dd_edpt1",
        filters={"geo": "RO", "na_item": "B9", "sector": "S13", "unit": "PC_GDP"}, freq="A",
        name="General government net lending (+) / borrowing (-) (Romania)", unit="% of GDP",
        expected_labels={
            "geo": "Romania", "freq": "Annual", "na_item": "Net lending (+)/net borrowing (-)",
            "sector": "General government", "unit": "Percentage of gross domestic product (GDP)",
        },
        bounds=(-30, 15),
    ),
    SeriesSpec(
        id="gov_debt_ro", source="eurostat", dataset="gov_10q_ggdebt",
        filters={"geo": "RO", "na_item": "GD", "sector": "S13", "unit": "PC_GDP"}, freq="Q",
        name="General government consolidated gross debt (Romania)", unit="% of GDP",
        expected_labels={
            "geo": "Romania", "freq": "Quarterly", "na_item": "Government consolidated gross debt",
            "sector": "General government", "unit": "Percentage of gross domestic product (GDP)",
        },
        bounds=(0, 200),
    ),
    SeriesSpec(
        id="ecb_ron_per_eur", source="ecb", dataset="EXR/D.RON.EUR.SP00.A", freq="D",
        name="ECB reference rate: Romanian lei per euro", unit="RON per 1 EUR",
        expected_labels={"FREQ": "D", "CURRENCY": "RON", "CURRENCY_DENOM": "EUR",
                         "EXR_TYPE": "SP00", "EXR_SUFFIX": "A", "UNIT_MULT": "0"},
        bounds=(3, 10),
    ),
    SeriesSpec(
        id="ecb_usd_per_eur", source="ecb", dataset="EXR/D.USD.EUR.SP00.A", freq="D",
        name="ECB reference rate: US dollars per euro", unit="USD per 1 EUR",
        expected_labels={"FREQ": "D", "CURRENCY": "USD", "CURRENCY_DENOM": "EUR",
                         "EXR_TYPE": "SP00", "EXR_SUFFIX": "A", "UNIT_MULT": "0"},
        bounds=(0.5, 2.0),
    ),
    SeriesSpec(
        id="exports_ro", source="eurostat", dataset="ext_st_27_2020msbec",
        filters={"geo": "RO", "stk_flow": "EXP", **_TRADE}, freq="M",
        name="Merchandise exports to the world (Romania)", unit="EUR million (FOB)",
        expected_labels={**_TRADE_LABELS, "geo": "Romania", "stk_flow": "Exports"}, bounds=(100, 100_000),
    ),
    SeriesSpec(
        id="imports_ro", source="eurostat", dataset="ext_st_27_2020msbec",
        filters={"geo": "RO", "stk_flow": "IMP", **_TRADE}, freq="M",
        name="Merchandise imports from the world (Romania)", unit="EUR million (CIF)",
        expected_labels={**_TRADE_LABELS, "geo": "Romania", "stk_flow": "Imports"}, bounds=(100, 100_000),
    ),
    # --- Optional EU-27 comparison series (official Eurostat aggregates) ---
    SeriesSpec(
        id="gdp_real_yoy_eu27", source="eurostat", dataset="namq_10_gdp",
        filters={"geo": "EU27_2020", **_GDP}, freq="Q",
        name="Real GDP growth (EU-27)", unit="% change on same quarter of previous year",
        expected_labels={**_GDP_LABELS, "geo": "European Union - 27 countries (from 2020)"},
        bounds=(-30, 30), required=False, role="comparison",
    ),
    SeriesSpec(
        id="hicp_yoy_eu27", source="eurostat", dataset="prc_hicp_minr",
        filters={"geo": "EU27_2020", **_HICP}, freq="M",
        name="HICP inflation (EU-27)", unit="% annual rate of change",
        expected_labels={**_HICP_LABELS, "geo": "European Union - 27 countries (from 2020)"},
        bounds=(-10, 60), required=False, role="comparison",
    ),
    SeriesSpec(
        id="unemployment_eu27", source="eurostat", dataset="une_rt_m",
        filters={"geo": "EU27_2020", **_UNE}, freq="M",
        name="Unemployment rate (EU-27)", unit="% of labour force, ages 15-74",
        expected_labels={**_UNE_LABELS, "geo": "European Union - 27 countries (from 2020)"},
        bounds=(0, 40), required=False, role="comparison",
    ),
    # --- Archived reference series (frozen at 2025-12; kept for documentation of deviation D1) ---
    SeriesSpec(
        id="hicp_yoy_ro_archived", source="eurostat", dataset="prc_hicp_manr",
        filters={"geo": "RO", "coicop": "CP00", "unit": "RCH_A"}, freq="M",
        name="HICP inflation (Romania), archived ECOICOP 1 series", unit="% annual rate of change",
        expected_labels={"geo": "Romania", "freq": "Monthly", "unit": "Annual rate of change",
                         "coicop": "All-items HICP"},
        bounds=(-10, 60), required=False, role="reference",
        notes="Discontinued after 2025-12; not displayed. Used to document overlap with prc_hicp_minr.",
    ),
]

SERIES_BY_ID: dict[str, SeriesSpec] = {s.id: s for s in SERIES}

# Staleness thresholds (days after the end of the latest observed period) before a warning.
STALENESS_DAYS = {"D": 10, "M": 160, "Q": 280, "A": 760}
