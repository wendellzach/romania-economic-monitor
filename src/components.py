"""Small HTML building blocks rendered with st.markdown (all text escaped)."""
from __future__ import annotations

from html import escape

from src.data_loader import fmt_utc
from src.kpis import Kpi
from src.styling import FLAG_SVG, RO_BLUE, RO_RED, RO_YELLOW


def header(meta: dict, source_label: str = "") -> str:
    ok = meta.get("last_successful_refresh_utc")
    attempted = meta.get("last_attempted_refresh_utc")
    status = meta.get("overall_status", "unknown")
    extra = ""
    if attempted and attempted != ok:
        extra = f"<br>Last attempt: {escape(fmt_utc(attempted))} ({escape(status)})"
    return f"""
<div class="rem-header">
  <div class="rem-header-row">
    {FLAG_SVG}
    <div>
      <div class="rem-title" role="heading" aria-level="1">Romania Economic Monitor</div>
      <div class="rem-subtitle">Macroeconomic Intelligence &amp; International Finance</div>
    </div>
    <div class="rem-refresh">Data last refreshed successfully<br><b>{escape(fmt_utc(ok))}</b>{extra}
    {f'<br><span title="Where this app instance reads its data from">Source: {escape(source_label)}</span>' if source_label else ''}</div>
  </div>
  <div class="rem-stripe"><span style="background:{RO_BLUE}"></span><span style="background:{RO_YELLOW}"></span>
  <span style="background:{RO_RED}"></span></div>
</div>"""


def section(title: str, subtitle: str = "") -> str:
    return f'<div class="rem-section"><div class="rem-section-title">{escape(title)}</div><div class="rem-section-sub">{escape(subtitle)}</div></div>'


def kpi_card(k: Kpi) -> str:
    flag = f'<span class="rem-flag-badge">{escape(k.flag)}</span>' if k.flag else ""
    note = f'<div class="rem-kpi-note">{escape(k.note)}</div>' if k.note else ""
    return f"""
<div class="rem-kpi" role="group" aria-label="{escape(k.label)}">
  <div class="rem-kpi-label">{escape(k.label)}</div>
  <div class="rem-kpi-value">{escape(k.value)}<span class="rem-kpi-unit">{escape(k.unit)}</span></div>
  <div class="rem-kpi-period">{escape(k.period)}{flag}</div>
  <div class="rem-kpi-change">{escape(k.change)}</div>
  {note}
</div>"""


def chart_heading(title: str, subtitle: str) -> str:
    return f'<div class="rem-chart-title">{escape(title)}</div><div class="rem-chart-sub">{escape(subtitle)}</div>'


def chart_footer(source: str, latest_overall: str, latest_in_view: str | None = None, note: str = "") -> str:
    parts = [f"<b>Source:</b> {escape(source)}", f"<b>Latest observation:</b> {escape(latest_overall)}"]
    if latest_in_view and latest_in_view != latest_overall:
        parts.append(f"<b>Latest in selected period:</b> {escape(latest_in_view)}")
    body = " &nbsp;·&nbsp; ".join(parts)
    if note:
        body += f"<br>{escape(note)}"
    return f'<div class="rem-chart-foot">{body}</div>'


def status_pill(status: str) -> str:
    cls = {"success": "success", "ok": "success", "partial": "partial", "failed": "failed"}.get(status, "pending")
    label = {"success": "Success", "ok": "OK", "partial": "Partial", "failed": "Failed"}.get(status, status.title())
    return f'<span class="rem-pill rem-pill-{cls}">{escape(label)}</span>'
