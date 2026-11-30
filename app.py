"""Romania Economic Monitor: Streamlit dashboard.

Run locally:  streamlit run app.py
Data come from a working copy kept current by src/data_source.py (bundled data/, the GitHub
repository's data/ updated daily by GitHub Actions, or a manual refresh). Values are never fabricated.
"""
from __future__ import annotations

import io
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

from config import DISPLAY_START, SERIES, SERIES_BY_ID
from src import charts, data_source
from src.components import chart_footer, chart_heading, header, kpi_card, section, status_pill
from src.data_loader import (Bundle, data_signature, fmt_period, fmt_utc, in_window, load_bundle, long_export,
                             preset_window)
from src.kpis import compute_kpis
from src.methodology import BY_KEY, INDICATORS, source_link
from src.styling import CSS, PLOTLY_CONFIG
from src.verification import evaluate

st.set_page_config(page_title="Romania Economic Monitor", page_icon="\U0001F1F7\U0001F1F4", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------- data
@st.cache_data(ttl=900, show_spinner=False)
def _load(data_dir: str, signature: str) -> Bundle:  # signature busts the cache when files change
    return load_bundle(Path(data_dir))


@st.cache_data(ttl=900, show_spinner=False)
def _sync() -> dict:
    """Check (at most every 15 minutes) whether the repository holds a newer data snapshot."""
    return data_source.sync()


sync_info = _sync()
WORK = Path(sync_info["data_dir"])
if not (WORK / "refresh_metadata.json").exists():  # temp folder was cleaned: rebuild the working copy
    _sync.clear()
    sync_info = _sync()
    WORK = Path(sync_info["data_dir"])

b = _load(str(WORK), data_signature(WORK))
meta = b.meta
today = datetime.now(timezone.utc).date()
source_info = data_source.read_source(WORK)

st.markdown(header(meta, source_info.get("label", "")), unsafe_allow_html=True)
if meta.get("overall_status") in ("partial", "failed"):
    failed = ", ".join(meta.get("failed_required_series", [])) or "derived tables"
    outcome = {"partial": "only partly succeeded", "failed": "failed"}[meta["overall_status"]]
    st.warning(f"The latest refresh attempt ({fmt_utc(meta.get('last_attempted_refresh_utc'))}) "
               f"**{outcome}**. Affected: {failed}. Their last validated data are shown; "
               "see the Verification & Refresh Status tab.", icon=":material/warning:")

tab_overview, tab_method, tab_status = st.tabs(["Economic Overview", "Data & Methodology",
                                               "Verification & Refresh Status"])


# ---------------------------------------------------------------- helpers
def latest_label(df: pd.DataFrame | None, freq: str, value_col: str = "value", status_col: str = "status") -> str:
    if df is None or df.empty:
        return "n/a"
    d = df.dropna(subset=[value_col]) if value_col in df else df
    if d.empty:
        return "n/a"
    last = d.iloc[-1]
    flag = ""
    if status_col in d and str(last[status_col]):
        flag = " (provisional)" if last[status_col] == "p" else f" ({last[status_col]})"
    return fmt_period(last["period"], freq) + flag


def footer(ind_key: str, full: pd.DataFrame | None, view: pd.DataFrame, freq: str, note: str = "",
           value_col: str = "value", status_col: str = "status") -> str:
    ind = BY_KEY[ind_key]
    src = f"{ind['source']} ({', '.join(ind['datasets'])})"
    return chart_footer(src, latest_label(full, freq, value_col, status_col),
                        latest_label(view, freq, value_col, status_col) if not view.empty else "none", note)


def plot(fig, key: str) -> None:
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=key)


def radio(label: str, options: dict[str, str], key: str) -> str:
    """Compact single-choice toggle; returns the option key (first option if deselected)."""
    labels = list(options.values())
    choice = st.segmented_control(label, labels, default=labels[0], key=key, label_visibility="collapsed")
    return {v: k for k, v in options.items()}.get(choice, next(iter(options)))


# ================================================================ TAB 1: overview
with tab_overview:
    c1, c2, c3, c4, c5 = st.columns([2.2, 2.2, 1.6, 1.3, 1.3], vertical_alignment="bottom")
    with c1:
        preset = st.segmented_control("Display period", ["3Y", "5Y", "10Y", "All", "Custom"], default="All",
                                      key="preset", help="'All' shows January 2015 onward. Growth rates and "
                                      "12-month totals are always computed on the full stored history.")
    preset = preset or "All"
    with c2:
        if preset == "Custom":
            rng = st.date_input("Custom range", value=(pd.Timestamp(DISPLAY_START).date(), today),
                                min_value=pd.Timestamp("2013-01-01").date(), max_value=today, key="custom_range")
            start, end = (pd.Timestamp(rng[0]), pd.Timestamp(rng[1])) if len(rng) == 2 else preset_window("All", today)
        else:
            start, end = preset_window(preset, today)
            st.markdown(f'<div class="rem-note" style="padding-bottom:8px">Showing {start:%b %Y} – {end:%-d %b %Y}</div>', unsafe_allow_html=True)
    with c3:
        compare_eu = st.toggle("Compare with EU-27", value=False, key="eu",
                               help="Adds Eurostat's official EU-27 aggregate to GDP growth, inflation and "
                                    "unemployment.")
    with c4:
        export = long_export(b, start, end)
        st.download_button("Download CSV", export.to_csv(index=False).encode("utf-8"),
                           file_name=f"romania_economic_monitor_{start:%Y%m%d}_{end:%Y%m%d}.csv",
                           mime="text/csv", icon=":material/download:", width="stretch",
                           help="All displayed series for the selected period, in tidy (long) format.")
    with c5:
        cooldown = data_source.cooldown_remaining(meta)
        st.button("Refresh now", icon=":material/refresh:", width="stretch", disabled=cooldown > 0,
                  on_click=lambda: st.session_state.update(run_refresh=True),
                  help=(f"Available again in {cooldown} min (limits load on the official APIs)." if cooldown else
                        "Retrieve all series from Eurostat and the ECB now. Updates this running app only; "
                        "the GitHub repository is updated by the daily automated refresh."))

    if st.session_state.pop("run_refresh", False):
        with st.status("Retrieving official data from Eurostat and the ECB…", expanded=True) as box:
            bar = st.progress(0.0, text="Starting…")

            def _progress(i: int, n: int, entry: dict) -> None:
                bar.progress(i / n, text=f"{i}/{n} · {entry['id']}: "
                                         f"{'OK' if entry['status'] == 'ok' else 'FAILED (previous data kept)'}")
            try:
                m = data_source.manual_refresh(WORK, _progress)
                st.session_state["refresh_result"] = {
                    "status": m["overall_status"], "at": m["last_attempted_refresh_utc"],
                    "failed": m.get("failed_required_series", []) + m.get("failed_optional_series", [])}
                box.update(label=f"Refresh {m['overall_status']}",
                           state="complete" if m["overall_status"] == "success" else "error")
            except data_source.RefreshBusy:
                st.session_state["refresh_result"] = {"status": "busy"}
            except Exception as exc:  # noqa: BLE001 - report, keep previous data
                st.session_state["refresh_result"] = {"status": "error", "error": str(exc)}
                box.update(label="Refresh failed", state="error")
        st.rerun()

    if res := st.session_state.pop("refresh_result", None):
        scope = ("This updated the running app only; the GitHub repository is updated by the daily automated "
                 "refresh.")
        if res["status"] == "success":
            st.success(f"Refresh completed at {fmt_utc(res['at'])}: all series retrieved and validated. "
                       + scope, icon=":material/check_circle:")
        elif res["status"] in ("partial", "failed"):
            st.warning(f"Refresh {res['status']} at {fmt_utc(res['at'])}. Failed: {', '.join(res['failed'])}. "
                       "The previous validated data are kept for those series; the last successful refresh "
                       "time was not changed. " + scope, icon=":material/warning:")
        elif res["status"] == "busy":
            st.info("A refresh is already running in this app instance. Try again shortly.")
        else:
            st.error(f"Refresh could not run ({res.get('error')}). Previous data are unchanged.")

    # KPI cards
    st.markdown(section("Latest readings", "Latest available observation for each indicator; "
                        "changes are versus the previous comparable observation"), unsafe_allow_html=True)
    kpis = compute_kpis(b)
    for row in (kpis[:3], kpis[3:]):
        cols = st.columns(3)
        for col, k in zip(cols, row):
            col.markdown(kpi_card(k), unsafe_allow_html=True)
    st.markdown('<div class="rem-note">pp = percentage points. Arrows show direction '
                'of change only; whether a change is favourable depends on the indicator.</div>',
                unsafe_allow_html=True)

    def eu(sid):
        return in_window(b.s(sid), SERIES_BY_ID[sid].freq, start, end) if compare_eu else None

    # Section 1: Economic activity
    st.markdown(section("Economic Activity", "Output growth and industry"), unsafe_allow_html=True)
    left, right = st.columns(2, gap="medium")
    with left, st.container(key="card-gdp"):
        st.markdown(chart_heading("Real GDP growth", "% change on same quarter of previous year · "
                                  "Quarterly · Seasonally & calendar adjusted"), unsafe_allow_html=True)
        full = b.s("gdp_real_yoy_ro")
        view = in_window(full, "Q", start, end)
        plot(charts.gdp_chart(view, eu("gdp_real_yoy_eu27")), "fig-gdp")
        st.markdown(footer("gdp", full, view, "Q", "Chain-linked volumes (real). Open markers = provisional."),
                    unsafe_allow_html=True)
    with right, st.container(key="card-ip"):
        st.markdown(chart_heading("Industrial production", "Total industry excl. construction (NACE B–D) · "
                                  "Monthly · Seasonally & calendar adjusted"), unsafe_allow_html=True)
        ip_view = radio("Industrial production view", {"index": "Index (2021 = 100)", "yoy": "Year-over-year %"},
                        "ip_view")
        full = b.tables.get("industrial_production")
        view = in_window(full, "M", start, end)
        plot(charts.industrial_production_chart(view, ip_view), "fig-ip")
        note = ("Published volume index." if ip_view == "index" else
                "y/y computed from the SCA index vs the same month a year earlier (Eurostat publishes y/y "
                "only on a calendar-adjusted basis).")
        st.markdown(footer("ip", full, view, "M", note, value_col="index_2021_100"), unsafe_allow_html=True)

    # Section 2: Prices & labour
    st.markdown(section("Prices & Labor Market", "Consumer prices and unemployment"), unsafe_allow_html=True)
    left, right = st.columns(2, gap="medium")
    with left, st.container(key="card-hicp"):
        st.markdown(chart_heading("HICP inflation", "All-items HICP · % annual rate of change · Monthly"),
                    unsafe_allow_html=True)
        full = b.s("hicp_yoy_ro")
        view = in_window(full, "M", start, end)
        plot(charts.hicp_chart(view, eu("hicp_yoy_eu27")), "fig-hicp")
        st.markdown(footer("hicp", full, view, "M", "Annual rate vs the same month of the previous year "
                           "(not month-on-month)."), unsafe_allow_html=True)
    with right, st.container(key="card-une"):
        st.markdown(chart_heading("Unemployment rate", "% of labour force aged 15–74 · Monthly · "
                                  "Seasonally adjusted"), unsafe_allow_html=True)
        full = b.s("unemployment_ro")
        view = in_window(full, "M", start, end)
        plot(charts.unemployment_chart(view, eu("unemployment_eu27")), "fig-une")
        st.markdown(footer("unemployment", full, view, "M", "ILO definition."), unsafe_allow_html=True)

    # Section 3: Public finances
    st.markdown(section("Public Finances", "Annual deficit and quarterly debt"), unsafe_allow_html=True)
    left, right = st.columns(2, gap="medium")
    with left, st.container(key="card-budget"):
        st.markdown(chart_heading("Government budget balance", "General government net lending (+) / "
                                  "borrowing (−) · % of GDP · ANNUAL"), unsafe_allow_html=True)
        full = b.s("budget_balance_ro")
        view = in_window(full, "A", start, end)
        plot(charts.budget_chart(view), "fig-budget")
        st.markdown(footer("budget", full, view, "A", "Annual EDP data. Negative values are deficits."),
                    unsafe_allow_html=True)
    with right, st.container(key="card-debt"):
        st.markdown(chart_heading("Government debt", "General government consolidated gross debt "
                                  "(Maastricht) · % of GDP · Quarterly"), unsafe_allow_html=True)
        full = b.s("gov_debt_ro")
        view = in_window(full, "Q", start, end)
        plot(charts.debt_chart(view), "fig-debt")
        st.markdown(footer("debt", full, view, "Q", "Open markers = provisional."), unsafe_allow_html=True)

    # Section 4: International
    st.markdown(section("International Finance & Trade", "Leu exchange rates and merchandise trade"),
                unsafe_allow_html=True)
    left, right = st.columns(2, gap="medium")
    with left, st.container(key="card-fx"):
        st.markdown(chart_heading("Romanian leu exchange rates", "Lei per unit of foreign currency · "
                                  "ECB reference rates"), unsafe_allow_html=True)
        fc1, fc2 = st.columns([7, 4])
        with fc1:
            fx_view = radio("Exchange-rate view", {"both": "Both", "eur": "EUR/RON", "usd": "USD/RON",
                                                   "indexed": "Indexed"}, "fx_view")
        with fc2:
            fx_freq = radio("Exchange-rate frequency", {"monthly": "Monthly avg", "daily": "Daily"}, "fx_freq")
        st.markdown('<div class="rem-note">An increase means the leu has <b>depreciated</b>.</div>',
                    unsafe_allow_html=True)
        table = b.tables.get("fx_monthly" if fx_freq == "monthly" else "fx_daily")
        fq = "M" if fx_freq == "monthly" else "D"
        view = in_window(table, fq, start, end)
        plot(charts.fx_chart(view, fx_view, fx_freq), "fig-fx")
        mtd = ""
        if fx_freq == "monthly" and table is not None and not bool(table["complete"].iloc[-1]):
            mtd = (f" The {fmt_period(table['period'].iloc[-1], 'M')} average is month-to-date "
                   f"({int(table['n_obs'].iloc[-1])} business days) and provisional.")
        st.markdown(footer("fx", b.tables.get("fx_daily"), in_window(b.tables.get("fx_daily"), "D", start, end),
                           "D", "EUR/RON = lei per euro; USD/RON = lei per US dollar (cross rate via EUR). "
                           "A rise in either line means the leu has DEPRECIATED." + mtd,
                           value_col="eur_ron", status_col="none"), unsafe_allow_html=True)
    with right, st.container(key="card-trade"):
        st.markdown(chart_heading("Merchandise trade", "Exports, imports and balance with the world · "
                                  "EUR billions · Monthly, not seasonally adjusted"), unsafe_allow_html=True)
        tr_view = radio("Trade view", {"monthly": "Monthly", "t12m": "Trailing 12 months", "yoy": "Y/Y growth",
                                       "coverage": "Coverage ratio"}, "tr_view")
        full = b.tables.get("trade")
        view = in_window(full, "M", start, end)
        plot(charts.trade_chart(view, tr_view), "fig-trade")
        tr_note = {"monthly": "Red bars = deficit, blue bars = surplus.",
                   "t12m": "Sums of the latest 12 months; red bars = deficit, blue bars = surplus.",
                   "yoy": "Change vs the same month of the previous year.",
                   "coverage": "Exports / imports x 100; below 100 means a merchandise trade deficit."}[tr_view]
        st.markdown(footer("trade", full, view, "M", "Goods only (services excluded). Exports valued FOB, "
                           "imports CIF. " + tr_note, value_col="exports_bn",
                           status_col="exports_status"), unsafe_allow_html=True)


# ================================================================ TAB 2: methodology
with tab_method:
    st.markdown(section("Data sources", "One row per official source series; links open the exact API "
                        "request and the official data browser"), unsafe_allow_html=True)
    rows = []
    for spec in SERIES:
        m = meta.get("series", {}).get(spec.id, {})
        rows.append({
            "Series": spec.name, "Role": spec.role, "Source": "Eurostat" if spec.source == "eurostat" else "ECB",
            "Dataset": spec.dataset, "Filters": ", ".join(f"{k}={v}" for k, v in spec.filters.items()) or
            spec.dataset.split("/")[-1], "Units": spec.unit,
            "Frequency": {"A": "Annual", "Q": "Quarterly", "M": "Monthly", "D": "Daily"}[spec.freq],
            "First obs.": m.get("first_obs"), "Latest obs.": m.get("latest_obs"),
            "API request": m.get("request_url"),
            "Official browser": source_link(spec.dataset.replace("EXR/", "EXR.")),
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
        "API request": st.column_config.LinkColumn(display_text="API URL"),
        "Official browser": st.column_config.LinkColumn(display_text="Open"),
    })
    st.caption("First observation = earliest observation stored (history is retrieved from 2013 so that "
               "growth rates and 12-month totals are defined from January 2015). Role: core = displayed "
               "Romanian indicator; comparison = optional EU-27 aggregate; reference = archived series kept "
               "for verification only.")

    st.markdown(section("Indicator methodology", "Definitions, filters, transformations and caveats"),
                unsafe_allow_html=True)
    for ind in INDICATORS:
        with st.expander(f"{ind['title']} — {ind['source']}, {', '.join(ind['datasets'])}"):
            st.markdown(
                f"**Definition.** {ind['definition']}\n\n"
                f"**Units.** {ind['unit']}  \n**Frequency.** {ind['frequency']}  \n"
                f"**Seasonal adjustment.** {ind['adjustment']}  \n**API filters.** `{ind['filters']}`\n\n"
                f"**Transformation.** {ind['transformation']}\n\n**Notes.** {ind['notes']}")

    st.markdown(section("Conventions", "Applies throughout the dashboard"), unsafe_allow_html=True)
    st.markdown(
        "- **Exchange-rate quotation.** EUR/RON and USD/RON are quoted as *lei per one unit of foreign "
        "currency*. An **increase** means the leu has **depreciated**; a decrease means it has appreciated.\n"
        "- **Percentage points vs percent.** Changes in rates (GDP growth, inflation, unemployment) are in "
        "percentage points (pp); changes in exchange rates are in percent.\n"
        "- **Provisional data and revisions.** Eurostat flags such as `p` (provisional) are kept and shown as "
        "open markers and in tooltips. Each refresh replaces stored data with the latest official vintage, "
        "so historical values can change when sources revise them.\n"
        "- **Missing values.** Missing observations are shown as gaps; they are never set to zero, "
        "interpolated or forward-filled. Months listed by Eurostat before Romania's figure is released are "
        "treated as not yet available.\n"
        "- **Dates.** Quarterly and annual observations are labelled by period (e.g. Q3 2026, 2025), not by "
        "day. Refresh timestamps are in UTC.\n"
        "- **Display period.** The period selector filters what is displayed only; transformations are "
        "computed on the full stored history.")

    st.markdown(section("Downloads", "Raw source extracts and processed datasets"), unsafe_allow_html=True)

    def zip_dir(sub: str) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted((b.data_dir / sub).glob("*")):
                z.write(f, f"{sub}/{f.name}")
            meta_file = b.data_dir / "refresh_metadata.json"
            if meta_file.exists():
                z.write(meta_file, "refresh_metadata.json")
        return buf.getvalue()

    d1, d2, d3 = st.columns(3)
    d1.download_button("Raw source extracts (.zip)", zip_dir("raw"), "romania_monitor_raw.zip",
                       "application/zip", icon=":material/folder_zip:", width="stretch")
    d2.download_button("Processed datasets (.zip)", zip_dir("processed"), "romania_monitor_processed.zip",
                       "application/zip", icon=":material/folder_zip:", width="stretch")
    full_export = long_export(b, pd.Timestamp("2013-01-01"), pd.Timestamp(today))
    d3.download_button("All series, full history (.csv)", full_export.to_csv(index=False).encode("utf-8"),
                       "romania_monitor_all_series.csv", "text/csv", icon=":material/download:", width="stretch")


# ================================================================ TAB 3: status & verification
with tab_status:
    st.markdown(section("Refresh status", "All times in UTC"), unsafe_allow_html=True)
    s1, s2, s3 = st.columns(3)
    s1.markdown(f"**Overall status of last attempt**<br>{status_pill(meta.get('overall_status', 'unknown'))}",
                unsafe_allow_html=True)
    s2.markdown(f"**Last attempted refresh**<br>{fmt_utc(meta.get('last_attempted_refresh_utc'))}",
                unsafe_allow_html=True)
    s3.markdown(f"**Last fully successful refresh**<br>{fmt_utc(meta.get('last_successful_refresh_utc'))}",
                unsafe_allow_html=True)
    st.caption("A refresh is successful when every required series is retrieved and validated, even if no new "
               "observations were released. 'Partial' means at least one required series failed and its "
               "last validated data are being shown.")
    remote_note = ("checked successfully" if sync_info.get("remote_checked") else
                   (sync_info.get("remote_error") or "remote sync disabled"))
    st.markdown(
        f"**Data source for this app instance:** {source_info.get('label', 'unknown')} "
        f"(since {fmt_utc(source_info.get('since_utc'))}).  \n"
        f"**Repository data:** `{sync_info.get('remote_url') or 'disabled'}`, {remote_note}; checked at most "
        "every 15 minutes.  \n"
        "**Automatic refresh:** GitHub Actions retrieves and validates all series daily at 09:00 "
        "America/Chicago, runs the test suite and commits the data to the repository. "
        "**Manual refresh** (Refresh now) runs the same pipeline for this running app only; it does not "
        "write to GitHub.")

    srows = []
    for sid, e in meta.get("series", {}).items():
        srows.append({
            "Series": sid, "Required": e.get("required"), "Status": e.get("status"),
            "Data shown": {"fresh": "Fresh", "last_known_good": "Last known good", "none": "None"}.get(
                e.get("data_source"), e.get("data_source")),
            "Latest obs.": e.get("latest_obs"), "Latest flag": e.get("latest_status_flag") or "",
            "Observations": e.get("n_obs"), "Last success (UTC)": e.get("last_success_utc"),
            "Source updated": e.get("source_last_updated"),
            "New / revised (last run)": f"{e.get('n_new_periods', 0)} / {e.get('n_revised_periods', 0)}",
            "Errors": "; ".join(e.get("errors", [])), "Warnings": "; ".join(e.get("warnings", [])),
        })
    st.dataframe(pd.DataFrame(srows), hide_index=True, width="stretch")

    st.markdown("**Derived datasets**")
    st.dataframe(pd.DataFrame([{"Dataset": k, **v} for k, v in meta.get("derived", {}).items()]),
                 hide_index=True, width="stretch")

    st.markdown("**Recent refresh log**")
    runs = pd.DataFrame(meta.get("recent_runs", []))
    if not runs.empty:
        for c in [c for c in runs.columns if runs[c].map(lambda v: isinstance(v, list)).any()]:
            runs[c] = runs[c].map(lambda v: ", ".join(v) if isinstance(v, list) else v)
    st.dataframe(runs, hide_index=True, width="stretch")

    st.markdown(section("Independent verification", "Values checked by a person against the official "
                        "source; entries stay Pending until recorded in data/verification.csv"),
                unsafe_allow_html=True)
    if b.verification is None or b.verification.empty:
        st.info("No verification register found (data/verification.csv).")
    else:
        ev = evaluate(b.verification, b)
        n_pending = int((ev["verification_result"] == "Pending").sum())
        st.markdown(f"{status_pill('pending')} &nbsp; {n_pending} of {len(ev)} checks pending",
                    unsafe_allow_html=True)
        show = ev.rename(columns={
            "indicator_or_series": "Indicator or underlying series", "observation_date": "Observation date",
            "dashboard_value": "Dashboard value (recorded)", "current_dashboard_value": "Dashboard value (now)",
            "official_source_value": "Independently checked official value", "difference": "Difference",
            "verification_result": "Verification result", "official_source_link": "Official source link",
            "verification_notes": "Verification notes", "revised_since_recorded": "Revised since recorded",
            "check_id": "ID", "unit": "Unit", "checked_by": "Checked by", "checked_on": "Checked on"})
        st.dataframe(show[["ID", "Indicator or underlying series", "Observation date", "Unit",
                           "Dashboard value (recorded)", "Dashboard value (now)",
                           "Independently checked official value", "Difference", "Verification result",
                           "Official source link", "Verification notes", "Revised since recorded",
                           "Checked by", "Checked on"]],
                     hide_index=True, width="stretch",
                     column_config={"Official source link": st.column_config.LinkColumn(display_text="Open")})
        st.caption("Matching the dashboard against its own API response is not independent verification. "
                   "To record a check, open the official link, find the observation, and enter the value, "
                   "result, your name and date in data/verification.csv (see docs/verification_guide.md).")
