"""Visual identity: colour tokens, scoped CSS and the shared Plotly layout."""
from __future__ import annotations

# Romanian flag accents (used sparingly) and neutral interface tokens.
RO_BLUE = "#002B7F"
RO_YELLOW = "#FCD116"
RO_RED = "#CE1126"
NAVY = "#14243D"
BG = "#F5F7FA"
CARD = "#FFFFFF"
SLATE = "#65748B"
GOLD = "#B38B00"  # accessible dark gold for comparative chart lines
GRID = "#E6EAF0"
BORDER = "#DDE3EB"
REFERENCE = "#65748B"  # neutral reference/zero lines

FONT_STACK = ("Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', "
              "Arial, sans-serif")

CHART_HEIGHT = 340
TRADE_CHART_HEIGHT = 500

FLAG_SVG = (
    '<svg class="rem-flag" viewBox="0 0 3 2" width="36" height="24" role="img" aria-label="Flag of Romania">'
    f'<rect width="1" height="2" x="0" fill="{RO_BLUE}"/><rect width="1" height="2" x="1" fill="{RO_YELLOW}"/>'
    f'<rect width="1" height="2" x="2" fill="{RO_RED}"/></svg>'
)

CSS = f"""
<style>
:root {{ --rem-navy:{NAVY}; --rem-slate:{SLATE}; --rem-border:{BORDER}; --rem-blue:{RO_BLUE}; }}
html, body {{ font-family: {FONT_STACK}; }}
.block-container {{ padding-top: 1.2rem; padding-bottom: 3rem; max-width: 1400px; }}
header[data-testid="stHeader"] {{ background: transparent; height: 0; }}

/* Header */
.rem-header {{ background:{NAVY}; color:#fff; border-radius:10px; padding:20px 26px 18px; margin-bottom:6px; }}
.rem-header-row {{ display:flex; align-items:center; gap:16px; flex-wrap:wrap; }}
.rem-flag {{ border-radius:2px; box-shadow:0 0 0 1px rgba(255,255,255,.25); flex:none; }}
.rem-title {{ font-size:1.65rem; font-weight:650; letter-spacing:-.01em; margin:0; padding:0; line-height:1.2; color:#fff; }}
.rem-subtitle {{ font-size:.95rem; color:#C9D3E3; margin:2px 0 0; }}
.rem-refresh {{ margin-left:auto; text-align:right; font-size:.8rem; color:#C9D3E3; line-height:1.45; }}
.rem-refresh b {{ color:#fff; font-weight:600; }}
.rem-stripe {{ display:flex; height:4px; border-radius:2px; overflow:hidden; margin-top:16px; }}
.rem-stripe span {{ flex:1; }}
@media (max-width: 700px) {{ .rem-refresh {{ margin-left:0; text-align:left; }} .rem-title {{ font-size:1.35rem; }} .rem-kpi {{ min-height:0 !important; }} }}

/* Section headings */
.rem-section {{ display:flex; align-items:baseline; gap:10px; margin:28px 0 8px; padding-bottom:6px;
               border-bottom:1px solid {BORDER}; }}
.rem-section-title {{ font-size:1.15rem; font-weight:650; color:{NAVY}; }}
.rem-section-sub {{ font-size:.82rem; color:{SLATE}; }}

/* KPI cards */
.rem-kpi {{ background:{CARD}; border:1px solid {BORDER}; border-radius:8px; padding:14px 16px 12px;
           min-height:190px; border-top:3px solid {RO_BLUE}; margin-bottom:12px; }}
.rem-kpi-label {{ font-size:.78rem; color:{SLATE}; text-transform:uppercase; letter-spacing:.04em; font-weight:600; }}
.rem-kpi-value {{ font-size:1.7rem; font-weight:650; color:{NAVY}; margin:4px 0 0; font-variant-numeric:tabular-nums; }}
.rem-kpi-unit {{ font-size:.85rem; color:{SLATE}; font-weight:500; margin-left:3px; }}
.rem-kpi-period {{ font-size:.8rem; color:{SLATE}; margin-top:2px; }}
.rem-kpi-change {{ font-size:.8rem; color:{NAVY}; margin-top:8px; font-variant-numeric:tabular-nums; }}
.rem-kpi-note {{ font-size:.72rem; color:{SLATE}; margin-top:3px; }}
.rem-flag-badge {{ display:inline-block; font-size:.68rem; padding:0 5px; border-radius:3px; margin-left:4px;
                  border:1px solid {BORDER}; color:{SLATE}; vertical-align:1px; }}

/* Chart cards: bordered containers whose key starts with "card-" */
div[class*="st-key-card-"] {{ background:{CARD}; border:1px solid {BORDER}; border-radius:8px;
                              padding:16px 18px 24px; }}
.rem-chart-title {{ font-size:1rem; font-weight:650; color:{NAVY}; margin:0; }}
.rem-chart-sub {{ font-size:.8rem; color:{SLATE}; margin:2px 0 4px; }}
.rem-chart-foot {{ font-size:.74rem; color:{SLATE}; line-height:1.5; border-top:1px solid {GRID};
                   padding-top:6px; margin-top:2px; margin-bottom:1rem; }}
.rem-chart-foot b {{ color:{NAVY}; font-weight:600; }}

/* Status pills (always paired with text) */
.rem-pill {{ display:inline-block; padding:2px 10px; border-radius:999px; font-size:.82rem; font-weight:600; }}
.rem-pill-success {{ background:#E7F3EC; color:#1E6B3A; }}
.rem-pill-partial {{ background:#FFF6D6; color:#7A5B00; }}
.rem-pill-failed {{ background:#FBE7E9; color:#9B0D1D; }}
.rem-pill-pending {{ background:#EEF1F5; color:{SLATE}; }}

.rem-note {{ font-size:.82rem; color:{SLATE}; }}
div[data-testid="stTabs"] button p {{ font-size:.95rem; font-weight:600; }}
</style>
"""


def plotly_layout(height: int = CHART_HEIGHT) -> dict:
    """Shared, restrained Plotly layout: white surface, recessive grid, no chart title (card holds it)."""
    axis = dict(showgrid=True, gridcolor=GRID, gridwidth=1, zeroline=False, showline=True, linecolor=BORDER,
                ticks="outside", tickcolor=BORDER, ticklen=4, tickfont=dict(size=11, color=SLATE),
                title=dict(font=dict(size=11, color=SLATE)))
    return dict(
        height=height,
        margin=dict(l=8, r=12, t=8, b=8),
        paper_bgcolor=CARD, plot_bgcolor=CARD,
        font=dict(family=FONT_STACK, size=12, color=NAVY),
        xaxis=dict(axis, showgrid=False),
        yaxis=axis,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0, font=dict(size=11),
                    bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor=CARD, bordercolor=BORDER, font=dict(family=FONT_STACK, size=12, color=NAVY)),
        hovermode="x unified",
        separators=".,",
    )


PLOTLY_CONFIG = {
    "displaylogo": False,
    "responsive": True,
    "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d", "toggleSpikelines"],
    "toImageButtonOptions": {"format": "png", "scale": 2},
}
