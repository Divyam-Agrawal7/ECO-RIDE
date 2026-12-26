"""Custom green-and-white visual theme and reusable UI helpers for EcoRide."""

from __future__ import annotations

import base64
import html
from pathlib import Path
import streamlit as st

BRAND_PRIMARY = "#2563EB"      # Electric Blue (vibrant graphs)
BRAND_ACCENT = "#10B981"       # Emerald Green
BRAND_LIGHT = "#E8E8E6"        # Concrete Light Grey (from logo)
BRAND_TEAL = "#0D9488"         # Bright Teal
AMBER = "#F59E0B"              # Amber Gold
BLUE = "#3B82F6"               # Vivid Blue
RED = "#EF4444"                # Coral Red
SLATE = "#64748B"              # Cool Slate

CHART_COLORWAY = ["#2563EB", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6", "#06B6D4", "#EC4899"]

LOGO_PATH = Path(__file__).resolve().parent.parent / "assets" / "brand_logo_blended.png"
GARAGE_BG_PATH = Path(__file__).resolve().parent.parent / "assets" / "garage_bg.png"


def _logo_data_uri() -> str:
    if LOGO_PATH.exists():
        b64 = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")
        return f"data:image/png;base64,{b64}"
    return ""


def _garage_bg_data_uri() -> str:
    if GARAGE_BG_PATH.exists():
        b64 = base64.b64encode(GARAGE_BG_PATH.read_bytes()).decode("ascii")
        return f"data:image/png;base64,{b64}"
    return ""


def inject_custom_css() -> None:
    """Inject EcoRide's charcoal-black & greasy garage grey theme with blended logo watermark."""
    logo_uri = _logo_data_uri()
    bg_uri = _garage_bg_data_uri()
    bg_css = (
        f"background-image: url('{bg_uri}'); background-size: cover; background-attachment: fixed; background-position: center;"
        if bg_uri
        else "background: linear-gradient(180deg, #E4E4E7 0%, #D4D4D8 100%);"
    )
    watermark_html = (
        f'<div class="eco-bg-watermark" aria-hidden="true">'
        f'<img src="{logo_uri}" alt="" style="width:420px;height:auto;display:block;opacity:0.08;"/>'
        f'</div>'
        if logo_uri
        else ""
    )
    st.markdown(
        f"""
        <style>
        .stApp {{
            {bg_css}
            color: #18181B !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <style>
        /* Main canvas — animated colorful ambient gradient background */
        @keyframes ecoAmbientShift {
            0% { background-position: 0% 50%; }
            50% { background-position: 100% 50%; }
            100% { background-position: 0% 50%; }
        }
        /* Charcoal Black & Charcoal-Tinted Grey Canvas */
        .stApp {
            color: #18181B !important;
            font-family: -apple-system, BlinkMacSystemFont, 'SF Pro Display', 'Inter', sans-serif !important;
        }
        .stApp::before, .stApp::after {
            display: none !important;
        }
        .block-container {
            position: relative;
            z-index: 1;
        }
        .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2.5rem;
            max-width: 1360px;
        }

        /* Sidebar — crisp high-contrast white panel with soft 3D shadow */
        section[data-testid="stSidebar"] {
            background-color: #FFFFFF;
            border-right: 1px solid #E5E7EB;
            box-shadow: 6px 0 24px rgba(0, 0, 0, 0.04);
        }
        section[data-testid="stSidebar"] .block-container {
            padding-top: 1.2rem;
        }

        /* Sidebar radio navigation polish — Uber pill style */
        section[data-testid="stSidebar"] div[role="radiogroup"] > label {
            border-radius: 10px;
            padding: 0.52rem 0.78rem;
            margin-bottom: 0.25rem;
            border: 1px solid transparent;
            transition: transform 0.16s ease, background-color 0.16s ease, box-shadow 0.16s ease;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] > label:hover {
            background-color: #F3F4F6;
            transform: translateX(3px);
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
        }

        /* Apple Brand card */
        .eco-brand-card {
            background: #1D1D1F;
            color: #FFFFFF;
            border-radius: 18px;
            padding: 1.05rem 1.1rem;
            margin-bottom: 1.1rem;
            box-shadow: 0 4px 16px rgba(0, 0, 0, 0.10);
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

        /* Charcoal hero header & cards */
        .eco-page-header {
            background: #18181B;
            border: 1px solid #3F3F46;
            border-radius: 22px;
            padding: 1.4rem 1.7rem;
            margin-bottom: 1.25rem;
            box-shadow: none;
            animation: ecoFadeUp 0.35s ease-out both;
        }
        .eco-page-header h1 {
            margin: 0;
            font-size: clamp(1.5rem, 2.3vw, 2.0rem);
            font-weight: 700;
            letter-spacing: -0.025em;
            color: #F4F4F5;
            line-height: 1.14;
        }
        .eco-page-header p {
            margin: 0.35rem 0 0 0;
            font-size: 0.92rem;
            color: #A1A1AA;
        }

        /* KPI cards — minimal borderless soft-tinted color surfaces */
        .eco-kpi-card {
            background: rgba(255, 255, 255, 0.78);
            border: none;
            border-radius: 14px;
            padding: 0.9rem 1.0rem;
            box-shadow: none;
            height: 100%;
            min-height: 102px;
            position: relative;
            overflow: hidden;
            transition: transform 0.16s ease, background-color 0.16s ease;
        }
        .eco-kpi-card:hover {
            transform: translateY(-2px);
            background: rgba(255, 255, 255, 0.96);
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

        /* Apple Bento containers */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background: #F5F5F7 !important;
            border: 1px solid #E5E5EA !important;
            border-radius: 20px !important;
            padding: 0.5rem 0.65rem !important;
            box-shadow: none !important;
        }

        /* Sidebar — Charcoal-tinted grey rail with charcoal black active pill */
        section[data-testid="stSidebar"] {
            background: #27272A !important;
            backdrop-filter: none;
            border-right: 1px solid #3F3F46 !important;
            box-shadow: none !important;
        }
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] span,
        section[data-testid="stSidebar"] .stCaption,
        section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] * {
            color: #A1A1AA !important;
            background: transparent !important;
        }
        section[data-testid="stSidebar"] hr {
            border-color: #3F3F46 !important;
        }
        section[data-testid="stSidebar"] .stButton > button {
            justify-content: flex-start !important;
            text-align: left !important;
            background: transparent !important;
            border: none !important;
            border-radius: 8px !important;
            padding: 0.56rem 0.85rem !important;
            margin-bottom: 0.08rem !important;
            box-shadow: none !important;
            transition: background-color 0.15s ease !important;
        }
        section[data-testid="stSidebar"] .stButton > button p {
            color: #E4E4E7 !important;
            font-size: 0.87rem !important;
            font-weight: 500 !important;
            letter-spacing: 0.01em !important;
            text-transform: none !important;
        }
        section[data-testid="stSidebar"] .stButton > button:hover {
            background: #3F3F46 !important;
        }
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] {
            background: #18181B !important;
            border-radius: 8px !important;
        }
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] p {
            color: #FFFFFF !important;
            font-weight: 700 !important;
        }

        /* Rounded frames for inputs, selectboxes, and dataframes */
        div[data-baseweb="input"], div[data-baseweb="select"] > div {
            border-radius: 12px !important;
            border-color: #D4D4D8 !important;
            box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.03);
        }
        div[data-testid="stDataFrame"] {
            border-radius: 14px;
            overflow: hidden;
            border: 1px solid #E4E4E7;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.04);
        }
        div[data-testid="stAlert"] {
            border-radius: 16px !important;
            box-shadow: 0 6px 16px rgba(0, 0, 0, 0.05);
        }

        /* Section cards — borderless soft-gray Dashboard surface */
        .eco-card {
            background: rgba(229, 231, 235, 0.75);
            border: none;
            border-radius: 16px;
            padding: 1rem 1.15rem;
            margin-bottom: 1rem;
            box-shadow: none;
            animation: ecoFadeUp 0.35s ease-out both;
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

        /* Charge preview box — Cloud Gray with charcoal tint */
        .eco-charge-box {
            background: linear-gradient(135deg, #E4E4E7 0%, #D4D4D8 100%);
            border: 1.5px solid #52525B;
            border-radius: 12px;
            padding: 0.95rem 1.2rem;
            margin: 0.6rem 0 0.9rem 0;
        }
        .eco-charge-label {
            font-size: 0.78rem;
            font-weight: 700;
            color: #27272A;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }
        .eco-charge-amount {
            font-size: 1.65rem;
            font-weight: 800;
            color: #18181B;
            margin: 0.15rem 0;
            font-variant-numeric: tabular-nums;
        }
        .eco-charge-formula {
            font-size: 0.84rem;
            color: #3F3F46;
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
        .eco-badge-green { background: #E4E4E7; color: #18181B; border: 1px solid #71717A; }
        .eco-badge-amber { background: #FEF3C7; color: #92400E; border: 1px solid #FCD34D; }
        .eco-badge-blue { background: #DBEAFE; color: #1E40AF; border: 1px solid #93C5FD; }
        .eco-badge-red { background: #FEE2E2; color: #991B1B; border: 1px solid #FCA5A5; }
        .eco-badge-grey { background: #F1F5F9; color: #334155; border: 1px solid #CBD5E1; }

        /* Charcoal primary buttons matching logo ink */
        .stButton > button[kind="primary"],
        .stButton > button[data-testid="baseButton-primary"],
        .stButton > button[data-testid="stBaseButton-primary"] {
            background: #1A1A1A !important;
            border: 1px solid #1A1A1A !important;
            color: #FFFFFF !important;
            font-weight: 600;
            border-radius: 999px !important;
            box-shadow: none !important;
            transition: background-color 0.15s ease, transform 0.15s ease;
        }
        .stButton > button[kind="primary"] *,
        .stButton > button[data-testid="baseButton-primary"] *,
        .stButton > button[data-testid="stBaseButton-primary"] * {
            color: #FFFFFF !important;
        }
        .stButton > button[kind="primary"]:hover,
        .stButton > button[data-testid="baseButton-primary"]:hover,
        .stButton > button[data-testid="stBaseButton-primary"]:hover {
            background: #333333 !important;
            transform: translateY(-1px);
        }
        .stButton > button {
            border-radius: 8px;
            font-weight: 600;
        }

        /* Floating pill tabs (Uber taskbar style) */
        div[data-baseweb="tab-list"] {
            background: #F4F4F5;
            border-radius: 14px;
            padding: 0.3rem;
            gap: 0.25rem;
            border: 1px solid #E4E4E7;
            box-shadow: inset 0 2px 5px rgba(0, 0, 0, 0.04);
        }
        button[data-baseweb="tab"] {
            font-weight: 700;
            font-size: 0.88rem;
            padding: 0.5rem 0.95rem;
            border-radius: 10px !important;
            transition: all 0.15s ease;
        }
        button[data-baseweb="tab"][aria-selected="true"] {
            background: #000000 !important;
            color: #FFFFFF !important;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);
        }
        div[data-baseweb="tab-highlight"] {
            display: none !important;
        }

        /* Uber-inspired 3D animations */
        @keyframes ecoFadeUp {
            0% { opacity: 0; transform: translateY(14px); }
            100% { opacity: 1; transform: translateY(0); }
        }
        @keyframes ecoFloat {
            0%, 100% { transform: perspective(900px) rotateY(-4deg) translateY(0px); }
            50% { transform: perspective(900px) rotateY(-4deg) translateY(-6px); }
        }
        .eco-hero-grid {
            display: grid;
            grid-template-columns: 1.45fr 1fr;
            gap: 1.1rem;
            margin-bottom: 1.1rem;
            animation: ecoFadeUp 0.45s ease-out both;
        }
        .eco-hero-left {
            background: #F5F5F7;
            border: 1px solid #E5E5EA;
            border-radius: 26px;
            padding: 1.8rem 2.0rem;
            color: #1D1D1F;
            box-shadow: none;
        }
        .eco-hero-eyebrow {
            display: inline-block;
            background: #1A1A1A;
            color: #F4F4F1;
            border: none;
            border-radius: 999px;
            padding: 0.22rem 0.75rem;
            font-size: 0.72rem;
            font-weight: 600;
            letter-spacing: 0.05em;
            text-transform: uppercase;
            margin-bottom: 0.7rem;
        }
        .eco-hero-title {
            font-size: clamp(1.85rem, 2.8vw, 2.5rem);
            font-weight: 700;
            letter-spacing: -0.035em;
            line-height: 1.06;
            margin: 0 0 0.5rem 0;
            color: #1D1D1F;
        }
        .eco-hero-sub {
            font-size: 0.96rem;
            color: #6E6E73;
            margin: 0;
            line-height: 1.48;
        }
        .eco-hero-right {
            background: #FFFFFF;
            border: 1px solid #E5E5EA;
            border-radius: 26px;
            padding: 1.45rem 1.55rem;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.04);
            animation: ecoFadeUp 0.45s ease-out both;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }
        .eco-hero-stat-label {
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #52525B;
        }
        .eco-hero-stat-big {
            font-size: 2.0rem;
            font-weight: 900;
            color: #000000;
            letter-spacing: -0.03em;
            line-height: 1.1;
            margin: 0.25rem 0;
        }
        .eco-hero-stat-pill {
            display: inline-block;
            border-radius: 999px;
            padding: 0.24rem 0.7rem;
            font-size: 0.75rem;
            font-weight: 700;
            width: fit-content;
            margin-top: 0.35rem;
        }
        .eco-pill-surge { background: #FEE2E2; color: #991B1B; }
        .eco-pill-offpeak { background: #D4D4D8; color: #18181B; }
        .eco-pill-std { background: #E4E4E7; color: #18181B; }

        /* Footer note */
        .eco-footer-note {
            font-size: 0.76rem;
            color: #64748B;
            text-align: center;
            margin-top: 1.5rem;
            padding-top: 0.85rem;
            border-top: 1px solid #E2E8F0;
        }
        /* Subtle blended logo watermark behind content */
        .eco-bg-watermark {
            position: fixed;
            top: 52%;
            left: 58%;
            transform: translate(-50%, -50%) rotate(-8deg);
            pointer-events: none;
            z-index: 0;
            user-select: none;
        }
        </style>
        """ + watermark_html,
        unsafe_allow_html=True,
    )


def render_brand_sidebar() -> None:
    """Render the edited transparent charcoal logo seamlessly on the dark sidebar."""
    logo_uri = _logo_data_uri()
    if logo_uri:
        st.sidebar.markdown(
            f"""
            <div style="border-radius:16px;overflow:hidden;border:1px solid #3F3F46;margin-bottom:1.0rem;background:#E4E4E7;padding:0.65rem 0.75rem;">
                <img src="{logo_uri}" alt="EcoRide Brand Logo" style="width:100%;display:block;object-fit:contain;"/>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.sidebar.markdown(
            '<div class="eco-brand-card"><p class="eco-brand-title">EcoRide</p>'
            '<p class="eco-brand-tagline">Smart Rentals. Greener Journeys.</p></div>',
            unsafe_allow_html=True,
        )


def render_page_header(title: str, subtitle: str, icon: str = "") -> None:
    """Render a consistent card-style header at the top of each page."""
    prefix = f"{icon} " if icon else ""
    st.markdown(
        f"""
        <div class="eco-page-header">
            <div class="eco-hero-eyebrow">⚡ EcoRide Workspace</div>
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
    bg_tint: str = "rgba(255, 255, 255, 0.80)",
) -> None:
    """Render a styled KPI metric card."""
    st.markdown(
        f"""
        <div class="eco-kpi-card" style="background:{bg_tint};">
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
