# Original master prompt

This is the original specification given to the AI coding assistant (Claude Code) for this project, preserved
verbatim for academic submission. Material changes made during implementation are documented in
[`changes_from_specification.md`](changes_from_specification.md).

---

Project: Romania Economic Monitor
1. Project objective
Act as a senior Python software engineer, economic data analyst, and financial dashboard designer.
Build a professional, interactive macroeconomic dashboard for Romania as part of a graduate-level International Finance course at Northwestern University's Kellogg School of Management.
The dashboard should help answer the following research question:
How is Romania's economy evolving in terms of economic growth, inflation, fiscal sustainability, and international competitiveness, and what do these trends imply for the stability of the Romanian leu?
The application must retrieve data from reliable primary sources, automatically refresh as new data become available, clearly communicate economic definitions and transformations, and support independent data verification.
The finished product should resemble a professional economic research dashboard that could be used by an investment management firm, investment bank, or macroeconomic research team.
2. Technology stack
Use the following technologies:

* Python 3.11 or newer
* Streamlit for the web application
* Plotly for interactive charts
* Pandas and NumPy for data processing
* Requests for API retrieval
* GitHub for version control and data storage
* GitHub Actions for scheduled data refreshes
* Streamlit Community Cloud for deployment
* Pytest for automated testing

Use free, publicly accessible official APIs. Avoid paid subscriptions, API keys, unnecessary external dependencies, and secondary financial data providers.
Keep the architecture modular, maintainable, and easy for another developer to understand.
3. Economic indicators and data sources
Build the dashboard around the following eight economic indicator categories.
Retrieve historical data from January 2015 onward, through the latest available observation. Retrieve additional historical observations before 2015 when required to calculate growth rates or rolling statistics.
Indicator 1: Real GDP growth

* Source: Eurostat
* Dataset: `namq_10_gdp`
* Geography: Romania (`RO`)
* Frequency: Quarterly
* Units: Real year-over-year percentage growth
* National accounts item: Gross domestic product at market prices (`B1GQ`)
* Preferred adjustment: Seasonally and calendar adjusted
* Candidate unit filter: `CLV_PCH_SM`

Verify the dataset's actual dimension definitions and confirm that the selected series represents real growth compared with the same quarter of the previous year, rather than quarter-over-quarter growth or nominal GDP growth.
Use the officially reported year-over-year growth rate when available.
Visualization: Line chart with a horizontal zero-growth reference line.
Indicator 2: Inflation

* Source: Eurostat
* Preferred dataset: `prc_hicp_minr`
* Historical fallback: `prc_hicp_manr`
* Geography: Romania
* Measure: All-items Harmonised Index of Consumer Prices (HICP)
* Frequency: Monthly
* Units: Year-over-year percentage change

Eurostat introduced changes to its HICP classification in 2026. Verify that the chosen dataset continues updating and provides adequate historical coverage.
If necessary, combine compatible archived and current all-items inflation series. Validate their definitions and overlap before combining them, and document the methodology.
Do not confuse annual inflation with month-over-month inflation or the underlying price index.
Visualization: Line chart with a clearly labeled zero-inflation reference line.
Indicator 3: Unemployment rate

* Source: Eurostat
* Dataset: `une_rt_m`
* Geography: Romania
* Frequency: Monthly
* Units: Percentage of the labor force
* Sex: Total
* Age: Total standard working-age population, using the applicable Eurostat definition
* Seasonal adjustment: Seasonally adjusted

Verify the correct age category and dataset filters using official metadata.
Visualization: Line chart.
Indicator 4: Industrial production

* Source: Eurostat
* Dataset: `sts_inpr_m`
* Geography: Romania
* Frequency: Monthly
* Units: Industrial production volume index, 2021 = 100, subject to verification of the current official base year
* Industry coverage: Total industry excluding construction
* Preferred adjustment: Seasonally and calendar adjusted
* Candidate filters: `nace_r2=B-D`, `unit=I21`, `s_adj=SCA`

Provide a visualization toggle between:

* Published industrial production index
* Year-over-year industrial production growth

Calculate year-over-year growth using the observation from the same month of the previous year.
Visualization: Line chart.
Indicator 5: Government budget balance

* Source: Eurostat
* Dataset: `gov_10dd_edpt1`
* Geography: Romania
* Frequency: Annual
* Units: Percentage of GDP
* Government sector: General government (`S13`)
* Measure: Net lending/net borrowing (`B9`)

Negative values represent government deficits. Positive values represent government surpluses.
Visualization: Vertical bar chart with a horizontal zero line and a labeled reference line at -3% of GDP, representing the EU fiscal deficit reference value.
Clearly distinguish annual observations from monthly and quarterly observations elsewhere in the dashboard.
Indicator 6: Government debt

* Source: Eurostat
* Dataset: `gov_10q_ggdebt`
* Geography: Romania
* Frequency: Quarterly
* Units: Percentage of GDP
* Government sector: General government
* Measure: Consolidated gross government debt under the applicable Maastricht debt definition

Verify the relevant dimensions and filters.
Visualization: Line chart with a labeled reference line at 60% of GDP, representing the EU government debt reference value.
Indicator 7: Romanian leu exchange rates
Source: European Central Bank Data Portal.
Retrieve the following daily exchange rate series:

* `EXR.D.RON.EUR.SP00.A`
* `EXR.D.USD.EUR.SP00.A`

The first series represents Romanian lei per euro.
The second series represents US dollars per euro.
Calculate both displayed exchange rates using the following conventions:

* EUR/RON = Romanian lei per one euro.
* USD/RON = Romanian lei per one US dollar.

Calculate the daily USD/RON cross rate by dividing the number of Romanian lei per euro by the number of US dollars per euro.
Align the daily observations by date before calculating the cross rate. Do not forward-fill missing daily exchange rates.
Calculate monthly arithmetic averages from the daily observations. Do not calculate the monthly USD/RON exchange rate by dividing the two monthly averages.
Clearly explain that an increase in either displayed exchange rate represents depreciation of the Romanian leu against the relevant foreign currency.
Provide the following visualization options:

* Both exchange rates
* EUR/RON only
* USD/RON only
* Indexed comparison, with both series rebased to 100 at the first common observation of the selected display period

Label an incomplete current-month average as month-to-date or provisional.
Use blue for EUR/RON and dark gold for USD/RON.
Visualization: Interactive line chart.
Indicator 8: International trade

* Source: Eurostat
* Preferred candidate dataset: `ext_st_27_2020msbec`
* Alternative: Eurostat Comext, including `DS-059331` if suitable
* Reporting country: Romania
* Trading partners: World, including both intra-EU and extra-EU trade
* Product coverage: All merchandise goods
* Frequency: Monthly
* Units: EUR billions

Retrieve two underlying official series:

* Total merchandise exports
* Total merchandise imports

Confirm that the selected dataset covers all products and global trading partners. Do not accidentally restrict the data to extra-EU trade, a specific product category, or a subset of trading partners.
Do not double-count aggregates and individual trading partners or product categories.
Use consistent valuation definitions and explain any differences between export and import valuation conventions.
Calculate:

* Trade balance = exports minus imports
* Trailing 12-month exports and imports
* Trailing 12-month trade balance
* Year-over-year export and import growth
* Export coverage ratio = exports divided by imports multiplied by 100

Convert monetary observations to EUR billions using the actual units provided by the source.
The dashboard should explicitly state that these are merchandise trade statistics and exclude services.
Provide the following visualization options:

* Monthly trade values
* Trailing 12-month trade values
* Year-over-year growth
* Export coverage ratio

Display exports and imports as comparative line charts, with trade balance as a separate bar chart underneath when applicable.
Use Romanian blue for exports, dark gold for imports, and red for negative trade balances.
4. API implementation and validation
Use the official Eurostat Statistics API where supported:
`https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/`
Use the official ECB Data API:
`https://data-api.ecb.europa.eu/service/data/`
Use the official Eurostat Comext API if required for merchandise trade.
Do not assume that the candidate dataset identifiers, dimension codes, or filters above are correct without testing them.
Before implementing the dashboard:

1. Retrieve the metadata for each dataset.
2. Identify the appropriate dimension codes and series filters.
3. Execute a real API request for every underlying source series.
4. Confirm that the returned data are for Romania and match the requested statistical definition.
5. Confirm that the data cover the intended historical period.
6. Record the first and latest available observation dates.
7. Confirm that each series contains nonempty numeric observations.
8. Record the exact working API URL and parameters.
9. Report any limitations, discontinuities, or unavailable data.

If a proposed dataset is unsuitable, identify a compatible official alternative and explain the change before adopting it.
Never fabricate economic data or silently substitute a different economic measure.
Preserve raw source responses or raw extracted series where practical to support reproducibility and verification.
5. Dashboard design and visual identity
Create a clean, professional, minimalist financial research dashboard.
Use the Romanian national flag colors as subtle design accents rather than overwhelming the interface.
Color palette

* Romanian blue: `#002B7F`
* Romanian yellow: `#FCD116`
* Romanian red: `#CE1126`
* Deep navy: `#14243D`
* Soft gray background: `#F5F7FA`
* White chart cards: `#FFFFFF`
* Muted slate text: `#65748B`
* Accessible dark gold for chart lines: `#B38B00`

Use blue as the primary visualization color, dark gold for comparative series, and red sparingly for negative values or meaningful financial warnings.
Ensure text and chart colors have adequate contrast. Do not rely on color alone to convey information.
Header
Include:

* A small Romanian flag
* Title: Romania Economic Monitor
* Subtitle: Macroeconomic Intelligence & International Finance
* A thin blue-yellow-red accent stripe
* Latest successful data refresh timestamp

Use a deep navy header with clean white typography.
General visual requirements

* Generous whitespace
* Consistent typography
* Consistent chart sizes
* Restrained use of borders and rounded corners
* Subtle chart gridlines
* Professional number formatting
* Minimal decorative elements
* No unnecessary gradients, animations, stock imagery, or large graphics
* Responsive desktop and mobile layouts
* Consistent spacing and alignment

Do not use default Streamlit styling alone. Apply a custom Streamlit theme and carefully scoped CSS where appropriate.
6. Dashboard layout
Organize the application into three main tabs:
Tab 1: Economic Overview
At the top, display six KPI cards:

1. Latest real GDP growth
2. Latest HICP inflation
3. Latest unemployment rate
4. Latest EUR/RON exchange rate
5. Latest USD/RON exchange rate
6. Latest monthly merchandise trade balance

Each card must include:

* Latest available value
* Appropriate units
* Observation period
* Change from the previous comparable observation, where appropriate

For percentage-based indicators, distinguish percentage-point changes from percentage changes.
Avoid labeling every increase as positive or every decrease as negative, since the economic interpretation depends on the indicator.
Below the KPI cards, create four sections with two chart panels per section:
Section 1 — Economic Activity

* Real GDP growth
* Industrial production

Section 2 — Prices & Labor Market

* HICP inflation
* Unemployment rate

Section 3 — Public Finances

* Government budget balance
* Government debt

Section 4 — International Finance & Trade

* Romanian leu exchange rates
* Merchandise imports, exports, and trade balance

Allow the international trade panel additional vertical space when necessary.
Global controls
Include:

* Date-range selector
* Preset periods: 3 years, 5 years, 10 years, and all available history
* Custom date range
* Refresh Now button
* CSV download button

Default to the complete historical period from January 2015 onward.
Date-range selections must affect chart display without changing the underlying raw observations or incorrectly truncating rolling calculations.
Optional EU comparison
Provide an optional toggle to compare Romania with the EU-27 aggregate for:

* Real GDP growth
* HICP inflation
* Unemployment rate

Use official Eurostat EU aggregate observations with matching definitions, rather than calculating an unweighted average of member states.
This feature is secondary to the eight required Romanian indicators. Do not allow it to delay or compromise the core application.
Tab 2: Data & Methodology
Create a transparent data documentation page containing:

* Indicator names and economic definitions
* Original source organizations
* Dataset identifiers
* Exact API URLs
* Units
* Observation frequencies
* Seasonal adjustment conventions
* First and latest available observation dates
* Transformation descriptions
* Exchange rate quotation conventions
* Notes about missing values, provisional data, and statistical revisions

Include downloadable raw and processed CSV files.
Use readable tables and expandable methodology sections.
Tab 3: Verification & Refresh Status
Display:

* Overall refresh status
* Timestamp of the last attempted refresh
* Timestamp of the last fully successful refresh
* Per-series refresh status
* Per-series latest observation date
* Number of observations retrieved
* Any retrieval or validation errors
* Recent refresh logs

Include a verification table with the following columns:

* Indicator or underlying series
* Observation date
* Dashboard value
* Independently checked official source value
* Difference
* Verification result
* Official source link
* Verification notes

Do not mark observations as independently verified simply because the same API request returned them.
Initialize independent verification entries as pending until the user has checked them against the original source.
Support a version-controlled verification file that can be populated later.
7. Chart requirements
Use Plotly to create responsive, interactive financial charts.
Every chart must clearly display:

* Indicator name
* Units
* Data frequency
* Official source
* Latest observation date
* Transformation or methodological note, when applicable

Provide hover tooltips with precise observation dates and values.
Use appropriate date formatting for monthly, quarterly, and annual observations.
Do not display misleading daily timestamps for annual or quarterly economic statistics.
Where relevant, distinguish the latest available observation overall from the latest observation visible within a selected historical window.
For missing observations, display gaps rather than substituting zero or creating artificial interpolation.
Use consistent axis formatting and accessible legends.
8. Automated data refresh
Create a separate Python data pipeline that can run independently of the Streamlit application.
Use GitHub Actions to automatically refresh the official economic datasets once per day, preferably at 13:00 UTC.
Support manual workflow execution using `workflow_dispatch`.
The workflow must:

1. Retrieve all required official source series.
2. Validate each returned dataset.
3. Apply the documented transformations.
4. Generate normalized data files.
5. Generate a refresh metadata file.
6. Record per-series observation dates and retrieval status.
7. Run automated validation tests.
8. Commit and push updated data and metadata files to the repository.

Configure the necessary GitHub Actions write permissions.
Prevent overlapping refresh jobs using appropriate workflow concurrency settings.
Do not overwrite valid historical datasets with empty, invalid, or incomplete responses.
Use staged or atomic file writes where practical.
If one required source fails, retain the previous valid data and clearly report the failure.
Distinguish a partial refresh from a fully successful refresh.
A successful refresh does not require economic values to change. If all sources are successfully retrieved and validated but no new observations have been released, record the refresh as successful.
Store timestamps in UTC and display a clearly labeled timezone in the dashboard.
Ensure the Streamlit application can read updated repository data without requiring a user to manually redeploy the application. Implement a suitable cache expiration or remote-data retrieval strategy and test the behavior.
Manual refresh
The Refresh Now button should initiate a genuine data retrieval or refresh operation, not merely reload the page.
The application should:

* Show progress while retrieving data
* Report success or failure
* Update relevant displayed timestamps only when appropriate
* Retain the previous valid data if retrieval fails

Account for Streamlit Community Cloud filesystem limitations. Do not claim that a manual session refresh permanently updates GitHub unless that behavior is actually implemented.
Do not require GitHub credentials in the dashboard for normal operation.
9. Data reliability and error handling
Implement robust data retrieval and validation, including:

* Request timeouts
* Retry logic with exponential backoff
* Handling of rate limits
* Clear error messages
* JSON and CSV response validation
* Duplicate observation detection
* Chronological sorting
* Missing-value handling
* Validation of source dimensions
* Frequency validation
* Nonfinite numeric value detection
* Reasonable data sanity checks
* Last-known-good data fallback

Preserve source observation status flags, such as provisional or estimated observations, when available.
Never silently replace missing economic data with synthetic data.
If an official source revises historical observations, allow the refreshed dataset to reflect those revisions.
Log important processing decisions and errors.
10. Suggested repository structure
Create a project with a structure similar to the following:

```
romania-economic-monitor/
├── app.py
├── config.py
├── requirements.txt
├── README.md
├── .gitignore
├── .streamlit/
│   └── config.toml
├── .github/
│   └── workflows/
│       └── refresh_data.yml
├── src/
│   ├── __init__.py
│   ├── eurostat.py
│   ├── ecb.py
│   ├── trade.py
│   ├── transformations.py
│   ├── validation.py
│   ├── charts.py
│   ├── components.py
│   └── styling.py
├── scripts/
│   ├── validate_sources.py
│   └── refresh_data.py
├── data/
│   ├── raw/
│   ├── processed/
│   ├── refresh_metadata.json
│   └── verification.csv
├── tests/
│   ├── test_transformations.py
│   ├── test_validation.py
│   └── test_data_integrity.py
└── docs/
    ├── coding_prompt.md
    ├── data_dictionary.md
    └── verification_guide.md
```

Adjust the structure if a simpler or more maintainable approach is appropriate. Avoid unnecessary architectural complexity.
11. Automated testing
Create automated tests covering at least:

* GDP series selection and growth-rate definitions
* Inflation series compatibility
* Daily USD/RON cross-rate calculations
* Monthly exchange rate averaging
* Exchange rate rebasing
* Industrial production year-over-year growth
* Trade unit conversions
* Trade balance calculations
* Trailing 12-month trade totals
* Export coverage ratio
* Missing observations
* Duplicate observations
* Date ordering
* Failed API requests
* Refresh metadata generation
* Preservation of last-known-good data

Use synthetic fixtures only within automated tests. Never display synthetic fixtures as real dashboard data.
Run the automated test suite before reporting that implementation is complete.
12. Independent verification requirements
The academic assignment requires at least one observation from each underlying source series to be checked against its original source.
Prepare a verification guide explaining how to independently check:

1. Real GDP growth
2. HICP inflation
3. Unemployment rate
4. Industrial production
5. Government budget balance
6. Government debt
7. ECB Romanian lei per euro
8. ECB US dollars per euro
9. Merchandise exports
10. Merchandise imports

Additionally, prepare instructions for independently recalculating:

* USD/RON cross rate
* Monthly exchange rate averages
* Merchandise trade balance
* Export coverage ratio

If EU comparison series are implemented, include those in the verification guide as well.
Provide direct links and instructions for locating matching observations in the official source databases.
Record observation dates, retrieval dates, and precision conventions so differences arising from revisions or rounding can be identified.
Do not fabricate verification results or claim that independent checks have been performed when they have not.
13. Documentation and deployment
Create a professional README containing:

* Project objective
* Research question
* Dashboard screenshots or screenshot instructions
* Eight economic indicator categories
* Data sources
* Technical architecture
* Local installation instructions
* Streamlit launch instructions
* GitHub Actions setup instructions
* Streamlit Community Cloud deployment instructions
* Automatic refresh methodology
* Verification instructions
* Known limitations

Include the commands necessary to install dependencies, retrieve data, run tests, and launch the application locally.
Preserve this original master prompt in `docs/coding_prompt.md` for academic submission.
Document any material changes made to the original specification, including alternative datasets and architectural decisions.
14. Acceptance criteria
The project is complete when:

* All eight economic indicator categories display real official Romanian economic data.
* Both EUR/RON and USD/RON are displayed using clearly stated quotation conventions.
* Imports, exports, and merchandise trade balance are displayed.
* Historical data from 2015 onward are available wherever supported.
* Every chart includes units, frequency, source, and latest observation date.
* The dashboard has a professional, Romanian-inspired visual identity.
* Date filters, visualization toggles, and CSV downloads work correctly.
* Automatic refresh is configured through GitHub Actions.
* A successful refresh can be demonstrated using a log or screenshot.
* The last successful refresh timestamp is distinct from observation dates.
* The application handles unavailable data sources without silently displaying misleading information.
* Automated tests pass.
* Independent verification documentation is prepared.
* The project can be deployed to Streamlit Community Cloud.

15. Implementation process
Work through the following phases sequentially.
Phase A — Data source validation
Test all proposed official datasets and underlying source series. Identify exact working API URLs, dimension codes, observation frequencies, units, historical coverage, and latest observation dates.
Produce a concise validation report. Identify any necessary deviations from the proposed data methodology.
Stop after Phase A and request my approval before proceeding.
Phase B — Data pipeline
Implement the modular retrieval, transformation, validation, and storage pipeline. Generate actual historical data files and run initial data integrity tests.
Provide a summary of the resulting datasets and test results before proceeding.
Phase C — Dashboard implementation
Build the Streamlit dashboard, interactive Plotly charts, professional visual design, KPI cards, date filters, downloads, and methodology tabs.
Launch the application locally and test its core functionality.
Phase D — Automated refresh
Implement GitHub Actions, refresh metadata, failure handling, and manual refresh functionality. Test successful and unsuccessful refresh scenarios.
Phase E — Verification and deployment
Prepare the independent verification guide, deployment instructions, and academic submission materials. Run the complete automated test suite and identify any remaining limitations.
Pause after each major phase to summarize:

* What was completed
* Files created or modified
* Tests performed
* Problems encountered
* Decisions or deviations from the original specification
* Remaining work

Begin with Phase A only. Do not implement the complete application before the official data sources have been validated and approved.
