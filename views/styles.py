"""Custom green-and-white visual theme and reusable UI helpers for EcoRide."""

from __future__ import annotations

import html
import streamlit as st

BRAND_PRIMARY = "#15803D"      # Forest Emerald
BRAND_ACCENT = "#16A34A"       # Fresh Green
BRAND_LIGHT = "#DCFCE7"        # Mint Tint
BRAND_TEAL = "#0F766E"         # Teal accent
AMBER = "#D97706"              # Booked / Pending
BLUE = "#2563EB"               # Rented / Active
RED = "#DC2626"                # Maintenance / Cancelled / Failed
SLATE = "#475569"              # Neutral text

CHART_COLORWAY = ["#15803D", "#22C55E", "#0F766E", "#0284C7", "#D97706", "#64748B"]


def inject_custom_css() -> None:
    """Inject EcoRide's clean green-and-white dashboard styling."""
    st.markdown(
        """
        <style>
        /* Main canvas */
        .stApp {
            background-color: #F4F7F5;
            color: #111827;
        }
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
            max-width: 1320px;
        }

        /* Sidebar styling */
        section[data-testid="stSidebar"] {
            background-color: #FFFFFF;
            border-right: 1px solid #E2E8F0;
        }
        section[data-testid="stSidebar"] .block-container {
            padding-top: 1.2rem;
        }

        /* Sidebar radio navigation polish */
        section[data-testid="stSidebar"] div[role="radiogroup"] > label {
            border-radius: 10px;
            padding: 0.5rem 0.75rem;
            margin-bottom: 0.25rem;
            border: 1px solid transparent;
            transition: background-color 0.15s ease, border-color 0.15s ease;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] > label:hover {
            background-color: #F0FDF4;
            border-color: #BBF7D0;
        }

        /* Brand card in sidebar */
        .eco-brand-card {
            background: linear-gradient(135deg, #14532D 0%, #15803D 60%, #16A34A 100%);
            color: #FFFFFF;
            border-radius: 14px;
            padding: 1rem 1.05rem;
            margin-bottom: 1.1rem;
            box-shadow: 0 6px 18px rgba(21, 128, 61, 0.18);
        }
        .eco-brand-row {
            display: flex;
            align-items: center;
            gap: 0.65rem;
        }
        .eco-brand-title {
            font-size: 1.35rem;
            font-weight: 800;
            letter-spacing: -0.02em;
            line-height: 1.1;
            margin: 0;
            color: #FFFFFF;
        }
        .eco-brand-tagline {
            font-size: 0.76rem;
            color: #DCFCE7;
            margin: 0.2rem 0 0 0;
            font-weight: 500;
        }

        /* Hero / page header */
        .eco-page-header {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-left: 5px solid #15803D;
            border-radius: 12px;
            padding: 1rem 1.25rem;
            margin-bottom: 1.25rem;
            box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
        }
        .eco-page-header h1 {
            margin: 0;
            font-size: 1.55rem;
            font-weight: 700;
            color: #0F172A;
            line-height: 1.25;
        }
        .eco-page-header p {
            margin: 0.25rem 0 0 0;
            font-size: 0.9rem;
            color: #475569;
        }

        /* KPI cards */
        .eco-kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 12px;
            padding: 0.9rem 0.95rem 0.85rem 0.95rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
            height: 100%;
            min-height: 106px;
            position: relative;
            overflow: hidden;
        }
        .eco-kpi-accent {
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 4px;
        }
        .eco-kpi-top {
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            gap: 0.35rem;
            margin-bottom: 0.35rem;
        }
        .eco-kpi-label {
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.03em;
            color: #64748B;
            line-height: 1.25;
        }
        .eco-kpi-icon {
            font-size: 1.02rem;
            line-height: 1;
            flex-shrink: 0;
        }
        .eco-kpi-value {
            font-size: clamp(1.1rem, 1.5vw, 1.52rem);
            font-weight: 800;
            color: #0F172A;
            line-height: 1.18;
            font-variant-numeric: tabular-nums;
            overflow-wrap: break-word;
        }
        .eco-kpi-sub {
            font-size: 0.75rem;
            color: #64748B;
            margin-top: 0.28rem;
            line-height: 1.25;
        }

        /* Native bordered containers styled as clean white cards */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0 !important;
            border-radius: 12px !important;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        }

        /* Section cards */
        .eco-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 12px;
            padding: 1rem 1.15rem;
            margin-bottom: 1rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.03);
        }
        .eco-card-title {
            font-size: 1.0rem;
            font-weight: 700;
            color: #0F172A;
            margin: 0 0 0.2rem 0;
        }
        .eco-card-desc {
            font-size: 0.84rem;
            color: #64748B;
            margin: 0;
        }

        /* Charge preview box */
        .eco-charge-box {
            background: linear-gradient(135deg, #F0FDF4 0%, #DCFCE7 100%);
            border: 1.5px solid #86EFAC;
            border-radius: 12px;
            padding: 0.95rem 1.2rem;
            margin: 0.6rem 0 0.9rem 0;
        }
        .eco-charge-label {
            font-size: 0.78rem;
            font-weight: 700;
            color: #166534;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }
        .eco-charge-amount {
            font-size: 1.65rem;
            font-weight: 800;
            color: #14532D;
            margin: 0.15rem 0;
            font-variant-numeric: tabular-nums;
        }
        .eco-charge-formula {
            font-size: 0.84rem;
            color: #166534;
        }

        /* Empty state */
        .eco-empty-state {
            background: #FFFFFF;
            border: 1.5px dashed #CBD5E1;
            border-radius: 12px;
            padding: 1.6rem 1.25rem;
            text-align: center;
            color: #475569;
            margin: 0.6rem 0;
        }
        .eco-empty-state .emoji {
            font-size: 2rem;
            margin-bottom: 0.35rem;
        }
        .eco-empty-state h4 {
            margin: 0 0 0.25rem 0;
            color: #0F172A;
            font-size: 1.02rem;
        }
        .eco-empty-state p {
            margin: 0;
            font-size: 0.88rem;
        }

        /* Status pills */
        .eco-badge {
            display: inline-block;
            padding: 0.18rem 0.6rem;
            border-radius: 999px;
            font-size: 0.76rem;
            font-weight: 700;
            letter-spacing: 0.01em;
        }
        .eco-badge-green { background: #DCFCE7; color: #166534; border: 1px solid #86EFAC; }
        .eco-badge-amber { background: #FEF3C7; color: #92400E; border: 1px solid #FCD34D; }
        .eco-badge-blue { background: #DBEAFE; color: #1E40AF; border: 1px solid #93C5FD; }
        .eco-badge-red { background: #FEE2E2; color: #991B1B; border: 1px solid #FCA5A5; }
        .eco-badge-grey { background: #F1F5F9; color: #334155; border: 1px solid #CBD5E1; }

        /* Buttons */
        .stButton > button[kind="primary"],
        .stButton > button[data-testid="baseButton-primary"],
        .stButton > button[data-testid="stBaseButton-primary"] {
            background-color: #15803D;
            border-color: #15803D;
            color: #FFFFFF !important;
            font-weight: 600;
            border-radius: 8px;
        }
        .stButton > button[kind="primary"] *,
        .stButton > button[data-testid="baseButton-primary"] *,
        .stButton > button[data-testid="stBaseButton-primary"] * {
            color: #FFFFFF !important;
        }
        .stButton > button[kind="primary"]:hover,
        .stButton > button[data-testid="baseButton-primary"]:hover,
        .stButton > button[data-testid="stBaseButton-primary"]:hover {
            background-color: #166534;
            border-color: #166534;
            color: #FFFFFF !important;
        }
        .stButton > button {
            border-radius: 8px;
            font-weight: 600;
        }

        /* Tabs */
        button[data-baseweb="tab"] {
            font-weight: 600;
            font-size: 0.92rem;
            padding: 0.55rem 0.9rem;
        }

        /* Footer note */
        .eco-footer-note {
            font-size: 0.76rem;
            color: #64748B;
            text-align: center;
            margin-top: 1.5rem;
            padding-top: 0.85rem;
            border-top: 1px solid #E2E8F0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_brand_sidebar() -> None:
    """Render the EcoRide logo and tagline at the top of the sidebar."""
    st.sidebar.markdown(
        """
        <div class="eco-brand-card">
            <div class="eco-brand-row">
                <svg width="36" height="36" viewBox="0 0 36 36" fill="none" xmlns="http://www.w3.org/2000/svg" aria-label="EcoRide Logo">
                    <rect width="36" height="36" rx="10" fill="rgba(255,255,255,0.18)"/>
                    <circle cx="11" cy="23" r="5" stroke="#DCFCE7" stroke-width="2.2"/>
                    <circle cx="25" cy="23" r="5" stroke="#DCFCE7" stroke-width="2.2"/>
                    <path d="M11 23L16 14H22L25 23M16 14L19 23H11M20 11H24" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
                <div>
                    <p class="eco-brand-title">EcoRide</p>
                    <p class="eco-brand-tagline">Smart Rentals. Greener Journeys.</p>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(title: str, subtitle: str, icon: str = "") -> None:
    """Render a consistent card-style header at the top of each page."""
    prefix = f"{icon} " if icon else ""
    st.markdown(
        f"""
        <div class="eco-page-header">
            <h1>{html.escape(prefix + title)}</h1>
            <p>{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str,
    subtitle: str = "",
    icon: str = "",
    accent: str = BRAND_PRIMARY,
) -> None:
    """Render a styled KPI metric card."""
    st.markdown(
        f"""
        <div class="eco-kpi-card">
            <div class="eco-kpi-accent" style="background:{accent};"></div>
            <div class="eco-kpi-top">
                <span class="eco-kpi-label">{html.escape(label)}</span>
                <span class="eco-kpi-icon">{icon}</span>
            </div>
            <div class="eco-kpi-value">{html.escape(str(value))}</div>
            <div class="eco-kpi-sub">{html.escape(subtitle)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, message: str, icon: str = "📭") -> None:
    """Render a clear, friendly empty-state panel."""
    st.markdown(
        f"""
        <div class="eco-empty-state">
            <div class="emoji">{icon}</div>
            <h4>{html.escape(title)}</h4>
            <p>{html.escape(message)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_badge_html(status: str) -> str:
    """Return an HTML status pill badge for bike, booking, or payment statuses."""
    s = (status or "").strip()
    if s in ("Available", "Completed", "Paid"):
        css = "eco-badge-green"
    elif s in ("Booked", "Confirmed", "Pending"):
        css = "eco-badge-amber"
    elif s in ("Rented", "Active"):
        css = "eco-badge-blue"
    elif s in ("Maintenance", "Cancelled", "Failed"):
        css = "eco-badge-red"
    else:
        css = "eco-badge-grey"
    return f'<span class="eco-badge {css}">{html.escape(s)}</span>'


def apply_plotly_theme(fig, height: int = 340, title: str | None = None, show_legend: bool = True):
    """Apply consistent clean white-and-emerald styling to Plotly figures."""
    layout_kwargs = dict(
        height=height,
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Inter, -apple-system, BlinkMacSystemFont, sans-serif", color="#1E293B", size=12),
        margin=dict(l=36, r=20, t=54 if title else 24, b=64 if show_legend else 40),
        colorway=CHART_COLORWAY,
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.16,
            xanchor="center",
            x=0.5,
            title_text="",
        ),
    )
    if title:
        layout_kwargs["title"] = dict(
            text=title,
            font=dict(size=13.5, color="#0F172A"),
            x=0.02,
            xanchor="left",
            y=0.96,
        )
    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(showgrid=False, linecolor="#CBD5E1")
    fig.update_yaxes(gridcolor="#E2E8F0", zerolinecolor="#CBD5E1")
    return fig
