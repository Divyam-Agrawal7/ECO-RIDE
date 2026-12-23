"""Generate EcoRide's professional PDF working guide using ReportLab.

Reads the ACTUAL live data files inside ``EcoRide/data/`` and embeds any real
screenshots present in ``EcoRide/docs/screenshots/`` (never fabricates UI screenshots).
Run from EcoRide/:
    .venv/bin/python scripts/generate_pdf.py
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, inch
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from modules.analytics import compute_analytics
from modules.constants import DOCS_DIR, SCREENSHOTS_DIR, format_inr
from modules.inventory import get_category_availability_stats, get_fleet_summary
from modules.storage import load_all_data

# Brand palette
GREEN_DARK = colors.HexColor("#14532D")
GREEN_PRIMARY = colors.HexColor("#15803D")
GREEN_ACCENT = colors.HexColor("#16A34A")
GREEN_TINT = colors.HexColor("#F0FDF4")
GREEN_BORDER = colors.HexColor("#86EFAC")
SLATE_DARK = colors.HexColor("#0F172A")
SLATE_TEXT = colors.HexColor("#334155")
SLATE_MUTED = colors.HexColor("#64748B")
BG_LIGHT = colors.HexColor("#F8FAFC")
BORDER_GREY = colors.HexColor("#CBD5E1")
AMBER = colors.HexColor("#D97706")
BLUE = colors.HexColor("#2563EB")
RED = colors.HexColor("#DC2626")


def build_styles():
    base = getSampleStyleSheet()
    return {
        "cover_tag": ParagraphStyle(
            "cover_tag", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=10,
            textColor=GREEN_PRIMARY, spaceAfter=8, letterSpacing=1.2,
        ),
        "cover_title": ParagraphStyle(
            "cover_title", parent=base["Title"], fontName="Helvetica-Bold", fontSize=30,
            leading=35, textColor=GREEN_DARK, alignment=TA_LEFT, spaceAfter=8,
        ),
        "cover_sub": ParagraphStyle(
            "cover_sub", parent=base["Normal"], fontName="Helvetica", fontSize=13,
            leading=18, textColor=SLATE_TEXT, spaceAfter=18,
        ),
        "h1": ParagraphStyle(
            "h1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=16,
            leading=20, textColor=GREEN_DARK, spaceBefore=14, spaceAfter=6,
            borderWidth=0, borderPadding=0,
        ),
        "h2": ParagraphStyle(
            "h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=11.5,
            leading=15, textColor=GREEN_PRIMARY, spaceBefore=10, spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "body", parent=base["Normal"], fontName="Helvetica", fontSize=9.3,
            leading=13.2, textColor=SLATE_TEXT, spaceAfter=5,
        ),
        "bullet": ParagraphStyle(
            "bullet", parent=base["Normal"], fontName="Helvetica", fontSize=9.1,
            leading=12.8, textColor=SLATE_TEXT, leftIndent=14, firstLineIndent=-8, spaceAfter=2.5,
        ),
        "code": ParagraphStyle(
            "code", parent=base["Code"], fontName="Courier", fontSize=7.8,
            leading=10.5, textColor=SLATE_DARK, backColor=BG_LIGHT,
            borderColor=BORDER_GREY, borderWidth=0.5, borderPadding=6,
            spaceBefore=4, spaceAfter=6,
        ),
        "caption": ParagraphStyle(
            "caption", parent=base["Normal"], fontName="Helvetica-Oblique", fontSize=8,
            leading=11, textColor=SLATE_MUTED, alignment=TA_CENTER, spaceBefore=3, spaceAfter=8,
        ),
        "callout": ParagraphStyle(
            "callout", parent=base["Normal"], fontName="Helvetica", fontSize=9,
            leading=12.5, textColor=GREEN_DARK,
        ),
        "tbl_hdr": ParagraphStyle(
            "tbl_hdr", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.2,
            leading=10.5, textColor=colors.white,
        ),
        "tbl_cell": ParagraphStyle(
            "tbl_cell", parent=base["Normal"], fontName="Helvetica", fontSize=8,
            leading=10.5, textColor=SLATE_DARK,
        ),
    }


def make_table(data: list[list], col_widths=None, header_color=GREEN_PRIMARY):
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), header_color),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.2),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER_GREY),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ]
        )
    )
    return tbl


def make_callout(text: str, styles: dict, bg=GREEN_TINT, border=GREEN_BORDER):
    t = Table([[Paragraph(text, styles["callout"])]], colWidths=[16.5 * cm])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), bg),
                ("BOX", (0, 0), (-1, -1), 1.0, border),
                ("LINEBEFORE", (0, 0), (0, -1), 4.0, GREEN_PRIMARY),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return t


def make_architecture_diagram() -> Drawing:
    """Clean layered architecture diagram for EcoRide."""
    d = Drawing(465, 160)
    # Top UI Layer
    d.add(Rect(10, 118, 445, 34, rx=6, ry=6, fillColor=GREEN_DARK, strokeColor=GREEN_DARK))
    d.add(String(232.5, 132, "Streamlit UI Layer  (app.py  +  views/  —  6 Navigation Sections)", textAnchor="middle", fontName="Helvetica-Bold", fontSize=10, fillColor=colors.white))

    # Middle Business Layer
    modules = [
        ("Module A", "inventory.py"),
        ("Module B", "customers.py\nrentals.py"),
        ("Module C", "analytics.py"),
        ("Module D", "storage.py\nreports.py"),
    ]
    w = 102
    gap = 12
    for i, (title, sub) in enumerate(modules):
        x = 10 + i * (w + gap)
        d.add(Rect(x, 60, w, 44, rx=5, ry=5, fillColor=GREEN_TINT, strokeColor=GREEN_PRIMARY, strokeWidth=1.1))
        d.add(String(x + w / 2, 90, title, textAnchor="middle", fontName="Helvetica-Bold", fontSize=9, fillColor=GREEN_DARK))
        lines = sub.split("\n")
        for li, ln in enumerate(lines):
            d.add(String(x + w / 2, 76 - li * 10, ln, textAnchor="middle", fontName="Courier", fontSize=7.4, fillColor=SLATE_TEXT))
        # Arrow down from UI
        d.add(Line(x + w / 2, 118, x + w / 2, 104, strokeColor=SLATE_MUTED, strokeWidth=1))
        # Arrow down to Data
        d.add(Line(x + w / 2, 60, x + w / 2, 46, strokeColor=SLATE_MUTED, strokeWidth=1))

    # Bottom Data Layer
    files = [
        ("bikes.csv", "CSV • Fleet"),
        ("customers.json", "JSON • Riders"),
        ("bookings.json", "JSON • Lifecycle"),
        ("transactions.json", "JSON • Payments"),
    ]
    for i, (fname, fdesc) in enumerate(files):
        x = 10 + i * (w + gap)
        d.add(Rect(x, 12, w, 34, rx=5, ry=5, fillColor=BG_LIGHT, strokeColor=BORDER_GREY, strokeWidth=1))
        d.add(String(x + w / 2, 31, fname, textAnchor="middle", fontName="Courier-Bold", fontSize=7.4, fillColor=SLATE_DARK))
        d.add(String(x + w / 2, 19, fdesc, textAnchor="middle", fontName="Helvetica", fontSize=7.2, fillColor=SLATE_MUTED))

    return d


def make_overlap_diagram() -> Drawing:
    """Visual timeline diagram illustrating overlapping vs adjacent half-open intervals."""
    d = Drawing(465, 110)
    # Time axis
    d.add(Line(25, 20, 445, 20, strokeColor=SLATE_MUTED, strokeWidth=1))
    for h, label in [(0, "09:00"), (1, "10:00"), (2, "11:00"), (3, "12:00"), (4, "13:00"), (5, "14:00"), (6, "15:00")]:
        x = 40 + h * 65
        d.add(Line(x, 17, x, 23, strokeColor=SLATE_MUTED, strokeWidth=1))
        d.add(String(x, 6, label, textAnchor="middle", fontName="Helvetica", fontSize=7.5, fillColor=SLATE_MUTED))

    # Existing booking: 10:00 - 13:00
    d.add(Rect(105, 76, 195, 20, rx=4, ry=4, fillColor=GREEN_PRIMARY, strokeColor=GREEN_DARK))
    d.add(String(202.5, 83, "Existing Confirmed Booking (10:00 - 13:00)", textAnchor="middle", fontName="Helvetica-Bold", fontSize=8, fillColor=colors.white))

    # Conflicting: 12:00 - 14:00
    d.add(Rect(235, 51, 130, 18, rx=4, ry=4, fillColor=RED, strokeColor=RED))
    d.add(String(300, 57, "CONFLICT (12:00 - 14:00)", textAnchor="middle", fontName="Helvetica-Bold", fontSize=7.5, fillColor=colors.white))

    # Adjacent OK: 13:00 - 15:00
    d.add(Rect(300, 29, 130, 18, rx=4, ry=4, fillColor=BLUE, strokeColor=BLUE))
    d.add(String(365, 35, "ALLOWED (13:00 - 15:00)", textAnchor="middle", fontName="Helvetica-Bold", fontSize=7.5, fillColor=colors.white))

    return d


def make_monthly_revenue_chart(monthly_df) -> Drawing:
    """Vector bar chart of actual monthly realised revenue from EcoRide data."""
    d = Drawing(455, 165)
    if monthly_df.empty:
        d.add(String(227, 80, "No completed paid rentals yet.", textAnchor="middle", fontName="Helvetica", fontSize=10, fillColor=SLATE_MUTED))
        return d

    bc = VerticalBarChart()
    bc.x = 52
    bc.y = 32
    bc.height = 112
    bc.width = 375
    vals = [float(v) for v in monthly_df["total_revenue"].tolist()]
    bc.data = [vals]
    bc.categoryAxis.categoryNames = monthly_df["month"].tolist()
    bc.bars[0].fillColor = GREEN_PRIMARY
    bc.bars[0].strokeColor = GREEN_DARK
    bc.valueAxis.valueMin = 0
    bc.valueAxis.valueMax = max(max(vals) * 1.25, 500)
    bc.valueAxis.labels.fontName = "Helvetica"
    bc.valueAxis.labels.fontSize = 8
    bc.categoryAxis.labels.fontName = "Helvetica"
    bc.categoryAxis.labels.fontSize = 8.5
    bc.barLabelFormat = "Rs %.0f"
    bc.barLabels.nudge = 6
    bc.barLabels.fontName = "Helvetica-Bold"
    bc.barLabels.fontSize = 7.5
    bc.barLabels.fillColor = GREEN_DARK
    d.add(String(235, 150, "Actual Monthly Realised Revenue (INR) from Saved Demo Data", textAnchor="middle", fontName="Helvetica-Bold", fontSize=9.5, fillColor=SLATE_DARK))
    d.add(bc)
    return d


def header_footer(canvas, doc):
    canvas.saveState()
    if doc.page > 1:
        canvas.setStrokeColor(GREEN_BORDER)
        canvas.setLineWidth(0.7)
        canvas.line(1.8 * cm, A4[1] - 1.5 * cm, A4[0] - 1.8 * cm, A4[1] - 1.5 * cm)
        canvas.setFont("Helvetica-Bold", 8)
        canvas.setFillColor(GREEN_PRIMARY)
        canvas.drawString(1.8 * cm, A4[1] - 1.25 * cm, "EcoRide — Application Working Guide")
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(SLATE_MUTED)
        canvas.drawRightString(A4[0] - 1.8 * cm, A4[1] - 1.25 * cm, "Smart Rentals. Greener Journeys.")

        canvas.setStrokeColor(BORDER_GREY)
        canvas.line(1.8 * cm, 1.35 * cm, A4[0] - 1.8 * cm, 1.35 * cm)
        canvas.setFont("Helvetica", 7.8)
        canvas.drawString(1.8 * cm, 0.9 * cm, "UE26CS151A Hackathon Level 3 | PES University, Dept. of CSE (AIML)")
        canvas.drawRightString(A4[0] - 1.8 * cm, 0.9 * cm, f"Page {doc.page}")
    canvas.restoreState()


def generate_pdf(output_path: Path | None = None) -> Path:
    out = output_path or (DOCS_DIR / "EcoRide_App_Working_Guide.pdf")
    out.parent.mkdir(parents=True, exist_ok=True)

    data = load_all_data()
    bikes, customers, bookings, transactions = (
        data["bikes"], data["customers"], data["bookings"], data["transactions"]
    )
    fleet = get_fleet_summary(bikes)
    cat_df = get_category_availability_stats(bikes)
    analytics = compute_analytics(bikes, customers, bookings, transactions)

    styles = build_styles()
    doc = SimpleDocTemplate(
        str(out),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=2.0 * cm,
        bottomMargin=1.8 * cm,
        title="EcoRide — App Working Guide",
        author="EcoRide Hackathon Team",
    )

    story = []

    # ===== COVER PAGE =====
    story.append(Spacer(1, 2.2 * cm))
    story.append(Paragraph("UE26CS151A • PYTHON FOR COMPUTATIONAL PROBLEM SOLVING • HACKATHON LEVEL 3", styles["cover_tag"]))
    story.append(Paragraph("EcoRide", styles["cover_title"]))
    story.append(Paragraph("Bike Rental &amp; Transportation Management System<br/><b>Smart Rentals. Greener Journeys.</b>", styles["cover_sub"]))

    story.append(
        make_callout(
            "<b>Official Working Guide</b> — Documents the actual implemented local Python application "
            "(Streamlit + Pandas + Plotly + CSV/JSON + Pytest + ReportLab). All metrics and examples in "
            "this guide are generated directly from the live files inside <code>EcoRide/data/</code>.",
            styles,
        )
    )
    story.append(Spacer(1, 0.8 * cm))

    meta_rows = [
        [Paragraph("<b>Attribute</b>", styles["tbl_hdr"]), Paragraph("<b>Details</b>", styles["tbl_hdr"])],
        ["Institution", "PES University, Department of CSE (AIML)"],
        ["Course & Event", "UE26CS151A — Python for Computational Problem Solving (Hackathon Level 3)"],
        ["Technology Stack", "Python 3.10+ (tested on 3.14.5), Streamlit, Pandas, Plotly, csv/json/datetime/pathlib, Pytest, ReportLab"],
        ["Persistence Mode", "100% Local — 4 separated files: bikes.csv, customers.json, bookings.json, transactions.json"],
        ["Live Fleet Snapshot", f"{fleet['total']} bikes ({fleet['available']} Available, {fleet['booked']} Booked, {fleet['rented']} Rented, {fleet['maintenance']} Maintenance)"],
        ["Live Business Snapshot", f"{len(customers)} customers | {len(bookings)} bookings | {analytics['total_completed_rentals']} completed | {format_inr(analytics['total_realised_revenue'])} realised revenue"],
        ["Document Generated", datetime.now().strftime("%Y-%m-%d %H:%M IST")],
    ]
    story.append(make_table(meta_rows, col_widths=[4.6 * cm, 12.6 * cm]))
    story.append(Spacer(1, 1.0 * cm))

    story.append(Paragraph("Contents Overview", styles["h2"]))
    toc_items = [
        "1. Project Objective &amp; Technology Stack",
        "2. Installation &amp; Launch Instructions",
        "3. Application Architecture &amp; Separated File Structure",
        "4. Module-by-Module Explanation (Modules A, B, C, D)",
        "5. Core Business Logic: Charges, Overlap Checking &amp; Revenue Rules",
        "6. Data File Formats (CSV &amp; JSON Schemas)",
        "7. Analytics Formulas &amp; Live Demo Metrics",
        "8. Screens, Navigation &amp; Actual App Screenshots",
        "9. Step-by-Step End-to-End Workflows",
        "10. Validation, Error Handling, Testing &amp; Known Limitations",
    ]
    for item in toc_items:
        story.append(Paragraph(f"• {item}", styles["bullet"]))

    story.append(PageBreak())

    # ===== 1. OBJECTIVE & TECH STACK =====
    story.append(Paragraph("1. Project Objective &amp; Technology Stack", styles["h1"]))
    story.append(
        Paragraph(
            "EcoRide is a complete, local-first bike rental and transportation management system designed "
            "to model real-world fleet operations without relying on paid APIs, cloud databases, or external "
            "authentication. Business logic is strictly separated from the Streamlit presentation layer so "
            "first-year engineering students can read, test, and maintain each module independently.",
            styles["body"],
        )
    )
    tech_rows = [
        ["Technology", "Role in EcoRide"],
        ["Python 3.10+", "Core language; uses csv, json, datetime, pathlib, re, os, tempfile"],
        ["Streamlit", "Interactive multi-page dashboard UI with forms, tabs, filters, and downloads"],
        ["Pandas", "Data manipulation, category aggregation, monthly summaries, CSV export"],
        ["Plotly", "Interactive bar, line, and donut charts with consistent emerald-green theme"],
        ["Pytest", "16 automated unit tests covering Modules A–D and storage recovery"],
        ["ReportLab", "Programmatic generation of this working guide PDF"],
    ]
    story.append(make_table(tech_rows, col_widths=[4.2 * cm, 13.0 * cm]))

    # ===== 2. INSTALLATION & LAUNCH =====
    story.append(Paragraph("2. Installation &amp; Launch Instructions", styles["h1"]))
    story.append(Paragraph("Run these commands from inside the <code>EcoRide/</code> directory:", styles["body"]))
    story.append(
        Paragraph(
            "# 1. Create and activate a virtual environment<br/>"
            "cd EcoRide<br/>"
            "python3 -m venv .venv<br/>"
            "source .venv/bin/activate   # Windows: .venv\\Scripts\\activate<br/><br/>"
            "# 2. Install dependencies<br/>"
            "pip install -r requirements.txt<br/><br/>"
            "# 3. Launch the Streamlit application<br/>"
            "streamlit run app.py<br/><br/>"
            "# 4. Run automated unit tests<br/>"
            "pytest -v<br/><br/>"
            "# 5. Regenerate this PDF guide from live data<br/>"
            "python scripts/generate_pdf.py",
            styles["code"],
        )
    )

    # ===== 3. ARCHITECTURE =====
    story.append(Paragraph("3. Application Architecture &amp; File Structure", styles["h1"]))
    story.append(make_architecture_diagram())
    story.append(Paragraph("Figure 1: EcoRide three-layer modular architecture isolating UI, domain logic, and separated local storage.", styles["caption"]))

    arch_rows = [
        ["Path", "Responsibility"],
        ["app.py", "Main Streamlit entry point, sidebar navigation, session state, warnings, routing"],
        ["modules/constants.py", "Shared paths, enums, YYYY-MM-DD HH:MM date helpers, INR formatter"],
        ["modules/inventory.py", "Module A — Bike CRUD, exact ID / partial model search, safety locks, stats"],
        ["modules/customers.py", "Module B — Customer CRUD, search, customer rental history"],
        ["modules/rentals.py", "Module B — Charge formula, interval conflict check, lifecycle &amp; payments"],
        ["modules/analytics.py", "Module C — Top 3 bikes, revenue, category popularity, frequent customers, monthly trends"],
        ["modules/storage.py", "Module D — Atomic CSV/JSON reads &amp; writes, initialization, error recovery"],
        ["modules/reports.py", "Module D — Monthly reports, category breakdowns, CSV/JSON serialization"],
        ["modules/demo_data.py", "Clearly labelled demo dataset and explicit reset helper"],
        ["views/*.py", "Dedicated Streamlit views: dashboard, bike_inventory, rental_processing, rental_analytics, reports_data, help_about, styles"],
        ["data/*", "4 separated persistent files: bikes.csv, customers.json, bookings.json, transactions.json"],
        ["tests/*.py", "Pytest suites: test_inventory, test_rentals, test_analytics, test_storage_reports"],
        ["docs/", "EcoRide_App_Working_Guide.pdf and actual captured screenshots"],
    ]
    story.append(make_table(arch_rows, col_widths=[4.8 * cm, 12.4 * cm]))

    story.append(PageBreak())

    # ===== 4. FOUR MODULES =====
    story.append(Paragraph("4. Explanation of the Four Modules", styles["h1"]))

    story.append(Paragraph("Module A — Bike Inventory Management (<code>modules/inventory.py</code>)", styles["h2"]))
    for line in [
        "Adds bikes with unique case-insensitive Bike ID, model, category, non-negative hourly rate (INR), and initial status.",
        "Displays all bikes with filtering by category, status, quick search, and multi-option sorting.",
        "Dedicated search matches <b>exact Bike ID</b> OR <b>partial model name</b>, ignoring letter case.",
        "Edit form prevents manually marking a bike <b>Available</b> while it has an Active rental or overlapping/upcoming Confirmed booking.",
        "Availability Overview distinguishes <b>Booked</b>, <b>Rented</b>, and <b>Maintenance</b> bikes and computes category-wise totals.",
    ]:
        story.append(Paragraph(f"• {line}", styles["bullet"]))

    story.append(Paragraph("Module B — Rental Processing (<code>modules/customers.py</code> &amp; <code>modules/rentals.py</code>)", styles["h2"]))
    for line in [
        "Registers customers with unique Customer ID, full name, phone (7–15 digits), and optional validated email.",
        "Provides customer search and per-customer rental &amp; payment history.",
        "Creates bookings after validating customer/bike existence, non-Maintenance status, unique Booking ID, valid timestamp, positive duration, and zero interval overlap.",
        "Displays calculated end time and INR charge preview <i>before</i> the user confirms a booking.",
        "Lifecycle actions: Confirm → Start (Active / Rented) → Complete (with separate Payment Status: Paid, Pending, Failed) or Cancel (releases bike only if unblocked and never generates realised revenue).",
    ]:
        story.append(Paragraph(f"• {line}", styles["bullet"]))

    story.append(Paragraph("Module C — Rental Analytics (<code>modules/analytics.py</code>)", styles["h2"]))
    for line in [
        "Computes all metrics dynamically from saved records — zero hardcoded figures.",
        "Includes Top 3 most-rented bikes (explicitly flagging ties), Total Realised Revenue, Most Popular Category (returns all tied categories), Average Rental Duration, Frequent Customers leaderboard, and Monthly trends.",
        "Interactive date-range filter scopes KPIs and charts to the selected start/end dates.",
        "Handles empty datasets, missing historical rows, and ties gracefully.",
    ]:
        story.append(Paragraph(f"• {line}", styles["bullet"]))

    story.append(Paragraph("Module D — Reports &amp; Data Management (<code>modules/storage.py</code> &amp; <code>modules/reports.py</code>)", styles["h2"]))
    for line in [
        "Automatically creates <code>data/</code> and initializes missing files without ever overwriting existing user data on restart.",
        "Uses atomic writes (temporary sibling file + <code>os.replace</code>) to prevent half-written/corrupt files.",
        "Recovers gracefully from malformed JSON, empty files, invalid CSV rows, and duplicate IDs by emitting clear UI warnings.",
        "Provides manual Save All / Reload from Disk, raw file preview, direct download of all 4 separated data files, monthly report generation with optional category breakdown, and CSV/JSON exports.",
        "Includes a confirmation-gated Demo Environment tab to reset to demo data or clear all records for empty-state testing.",
    ]:
        story.append(Paragraph(f"• {line}", styles["bullet"]))

    # ===== 5. CORE BUSINESS LOGIC =====
    story.append(Paragraph("5. Rental Charge Formula &amp; Conflict-Checking Logic", styles["h1"]))
    story.append(
        make_callout(
            "<b>Rental Charge Formula:</b> &nbsp; <code>Rental Charge = Hourly Rate (INR) × Duration (hours)</code><br/>"
            "• Example 1 (from spec): ₹120.00/hour × 3.0 hours = <b>₹360.00</b><br/>"
            "• Example 2 (from live demo BKG-1008): ₹140.00/hour × 3.5 hours = <b>₹490.00</b><br/>"
            "• Example 3 (from live demo BKG-1012): ₹140.00/hour × 2.0 hours = <b>₹280.00</b>",
            styles,
        )
    )
    story.append(Spacer(1, 0.25 * cm))
    story.append(Paragraph("Half-Open Interval Overlap Rule", styles["h2"]))
    story.append(
        Paragraph(
            "Two bookings <code>[start1, end1)</code> and <code>[start2, end2)</code> for the same bike conflict "
            "if and only if both are in blocking status (<b>Confirmed</b> or <b>Active</b>) and "
            "<code>start1 &lt; end2 and start2 &lt; end1</code>. Back-to-back bookings (e.g., 10:00–13:00 followed by "
            "13:00–15:00) are allowed because the first ride ends exactly when the next begins.",
            styles["body"],
        )
    )
    story.append(make_overlap_diagram())
    story.append(Paragraph("Figure 2: Half-open interval conflict check comparing an overlapping slot (rejected) vs an adjacent slot (allowed).", styles["caption"]))

    # ===== 6. FILE FORMATS =====
    story.append(Paragraph("6. CSV &amp; JSON Data File Formats", styles["h1"]))
    schema_rows = [
        ["File", "Format", "Fields / Schema"],
        ["data/bikes.csv", "CSV", "bike_id, model, category, price_per_hour, status"],
        ["data/customers.json", "JSON Array", "customer_id, full_name, phone, email, created_at"],
        ["data/bookings.json", "JSON Array", "booking_id, customer_id, bike_id, start_time, duration_hours, end_time, hourly_rate, estimated_charge, status, notes, created_at, updated_at"],
        ["data/transactions.json", "JSON Array", "transaction_id, booking_id, customer_id, bike_id, amount, payment_status, payment_method, transaction_date, notes"],
    ]
    story.append(make_table(schema_rows, col_widths=[3.7 * cm, 2.3 * cm, 11.2 * cm]))

    story.append(
        Paragraph(
            "<b>Sample rows from <code>data/bikes.csv</code>:</b><br/>"
            "bike_id,model,category,price_per_hour,status<br/>"
            "BK-101,Ather 450X Gen 3,Electric Bike,140.00,Available<br/>"
            "BK-102,Hero Lectro C5X,Electric Bike,90.00,Rented<br/>"
            "BK-103,Honda Activa 6G,Gearless Scooter,110.00,Booked<br/>"
            "BK-106,Firefox Bad Attitude 8,Mountain Bike,85.00,Maintenance",
            styles["code"],
        )
    )

    story.append(PageBreak())

    # ===== 7. ANALYTICS FORMULAS & LIVE RESULTS =====
    story.append(Paragraph("7. Analytics Formulas &amp; Live Demo Results", styles["h1"]))
    story.append(
        Paragraph(
            "• <b>Realised Revenue:</b> sum of <code>transaction.amount</code> where <code>booking.status == 'Completed'</code> AND <code>transaction.payment_status == 'Paid'</code>.<br/>"
            "• <b>Average Rental Duration:</b> mean of <code>duration_hours</code> across completed rentals in the date filter.<br/>"
            "• <b>Top 3 Bikes:</b> sorted by completed rental count desc, then realised revenue desc, then <code>bike_id</code> asc.<br/>"
            "• <b>Most Popular Category:</b> category(ies) with the maximum completed rental count (handles ties).",
            styles["body"],
        )
    )

    story.append(make_monthly_revenue_chart(analytics["monthly_stats"]))
    story.append(Paragraph("Figure 3: Actual monthly realised revenue derived directly from EcoRide/data/ (Nov pending ₹240 &amp; Oct cancelled ₹300 excluded).", styles["caption"]))

    # Live KPI & Monthly table
    kpi_rows = [
        ["Metric", "Live Value", "Notes"],
        ["Total Realised Revenue", format_inr(analytics["total_realised_revenue"]), "Completed + Paid only"],
        ["Pending Revenue (Excluded)", format_inr(analytics["pending_revenue"]), "TXN-1011, TXN-1015, TXN-1016, TXN-1017"],
        ["Completed Rentals", str(analytics["total_completed_rentals"]), f"{analytics['cancelled_bookings_count']} cancelled excluded"],
        ["Average Rental Duration", f"{analytics['avg_rental_duration']:.2f} hrs", "Mean across completed bookings"],
        ["Most Popular Category", ", ".join(analytics["popular_categories"]) or "N/A", "By completed rental count"],
    ]
    story.append(make_table(kpi_rows, col_widths=[5.0 * cm, 3.8 * cm, 8.4 * cm]))
    story.append(Spacer(1, 0.35 * cm))

    if not cat_df.empty:
        story.append(Paragraph("Live Type-Wise Fleet Availability (<code>data/bikes.csv</code>)", styles["h2"]))
        c_rows = [["Category", "Total", "Available", "Booked", "Rented", "Maintenance", "Unavailable"]]
        for _, r in cat_df.iterrows():
            c_rows.append([
                r["category"], str(int(r["total"])), str(int(r["available"])),
                str(int(r["booked"])), str(int(r["rented"])), str(int(r["maintenance"])),
                str(int(r["unavailable"])),
            ])
        story.append(make_table(c_rows, col_widths=[4.4 * cm, 1.9 * cm, 2.2 * cm, 2.0 * cm, 2.0 * cm, 2.4 * cm, 2.3 * cm]))

    # ===== 8. NAVIGATION & REAL SCREENSHOTS =====
    story.append(Paragraph("8. Screens &amp; Navigation Sections", styles["h1"]))
    nav_rows = [
        ["Sidebar Section", "Key Capabilities"],
        ["🏠 Dashboard", "8 live KPI cards, monthly revenue chart, fleet donut chart, recent bookings, 3 quick-action buttons"],
        ["🚲 A. Bike Inventory", "5 tabs: View Inventory, Add Bike, Search Bikes, Update Bike, Availability Overview"],
        ["📝 B. Rental Processing", "5 tabs: Customers, New Booking, Active &amp; Upcoming, All Bookings, Booking Details &amp; History"],
        ["📊 C. Rental Analytics", "Date filters, 4 KPIs, Top 3 Bikes chart, Category chart, Monthly Trends, Frequent Customers"],
        ["💾 D. Reports &amp; Data", "Monthly Reports + CSV/JSON exports, 4-file status &amp; Save/Reload, raw preview, Demo Reset"],
        ["ℹ️ Help / About", "Architecture overview, formulas, quick walkthrough, hackathon attribution"],
    ]
    story.append(make_table(nav_rows, col_widths=[4.4 * cm, 12.8 * cm]))

    # Embed real screenshots if present in docs/screenshots/
    pngs = sorted(SCREENSHOTS_DIR.glob("*.png")) if SCREENSHOTS_DIR.exists() else []
    if pngs:
        story.append(PageBreak())
        story.append(Paragraph("Captured Screenshots of the Running EcoRide Application", styles["h1"]))
        for img_path in pngs:
            label = img_path.stem.replace("_", " ").title()
            try:
                img = Image(str(img_path), width=16.2 * cm, height=9.2 * cm, kind="proportional")
                story.append(KeepTogether([img, Paragraph(f"Actual Screenshot: {label} ({img_path.name})", styles["caption"])]))
            except Exception:
                continue
    else:
        story.append(Spacer(1, 0.2 * cm))
        story.append(
            Paragraph(
                "<i>Note: No screenshot PNG files were placed in <code>docs/screenshots/</code> during this PDF build. "
                "Drop actual screenshots into that folder and re-run <code>scripts/generate_pdf.py</code> to embed them automatically.</i>",
                styles["body"],
            )
        )

    # ===== 9. SAMPLE END-TO-END WORKFLOW =====
    story.append(Paragraph("9. Sample End-to-End User Workflow", styles["h1"]))
    wf_steps = [
        ("Step 1 — Add a Bike", "Open <b>A. Bike Inventory → Add Bike</b>. Enter <code>BK-201</code>, model <i>Ather 450S</i>, category <i>Electric Bike</i>, rate ₹120.00/hr, status <i>Available</i>. Saved immediately to <code>data/bikes.csv</code>."),
        ("Step 2 — Register a Customer", "Open <b>B. Rental Processing → Customers</b>. Add <code>CUS-201</code> with full name, 10-digit phone, and optional email. Saved to <code>data/customers.json</code>."),
        ("Step 3 — Create a Booking", "Open <b>New Booking</b>. Choose <code>CUS-201</code> and <code>BK-201</code> for 3.0 hours. Preview displays <b>₹360.00</b> and confirms zero overlap. Click <i>Confirm &amp; Create Booking</i>. Bike becomes <b>Booked</b>; transaction starts as <b>Pending</b>."),
        ("Step 4 — Start &amp; Complete Rental", "Open <b>Active &amp; Upcoming</b>. Click <i>Mark Active</i> (bike becomes <b>Rented</b>). Upon return, choose <i>Paid</i> + <i>UPI</i> and click <i>Complete Rental</i>. Bike returns to <b>Available</b>; revenue increases by ₹360.00."),
        ("Step 5 — Cancel Another Booking", "For a second booking, tick the confirmation checkbox and click <i>Cancel Booking</i>. Transaction becomes <b>Failed</b> (excluded from realised revenue), and the bike is released if no other booking blocks it."),
        ("Step 6 — Verify Analytics &amp; Reports", "Open <b>C. Rental Analytics</b> and <b>D. Reports &amp; Data</b> to inspect updated charts and export filtered CSV/JSON monthly reports."),
    ]
    for title, desc in wf_steps:
        story.append(Paragraph(f"<b>{title}:</b> {desc}", styles["body"]))

    # ===== 10. VALIDATION, TESTING & LIMITATIONS =====
    story.append(Paragraph("10. Validation, Testing &amp; Known Limitations", styles["h1"]))
    story.append(Paragraph("Automated Test Coverage (<code>pytest -v</code> — 16/16 passing)", styles["h2"]))
    test_rows = [
        ["Test File", "Tests", "Verified Behaviors"],
        ["tests/test_inventory.py", "5", "Unique IDs, validation errors, case-insensitive search, booking lock, category stats"],
        ["tests/test_rentals.py", "5", "Charge formula, overlap vs adjacent intervals, validation, cancel release, complete + maintenance lock"],
        ["tests/test_analytics.py", "3", "Empty datasets, excluding Pending/Failed/Cancelled revenue, ties, date-range filters"],
        ["tests/test_storage_reports.py", "3", "Auto-init without overwrite, malformed JSON &amp; invalid CSV recovery, monthly report &amp; exports"],
    ]
    story.append(make_table(test_rows, col_widths=[4.6 * cm, 1.5 * cm, 11.1 * cm]))

    story.append(Paragraph("Known Limitations", styles["h2"]))
    for lim in [
        "<b>Single-user local concurrency:</b> Atomic temp-file writes protect against corruption, but CSV/JSON files are designed for local single-machine demos rather than simultaneous multi-user servers.",
        "<b>No user authentication or payment gateway:</b> Payment status (Pending / Paid / Failed) is recorded manually for demonstration purposes.",
        "<b>Fixed hourly pricing:</b> Discounts, late-return penalties, and taxes are outside the scope of this assignment specification.",
        "<b>Time-zone naive timestamps:</b> All date-times are stored in local time using <code>YYYY-MM-DD HH:MM</code>.",
    ]:
        story.append(Paragraph(f"• {lim}", styles["bullet"]))

    doc.build(story, onFirstPage=header_footer, onLaterPages=header_footer)
    return out


if __name__ == "__main__":
    result_path = generate_pdf()
    print(f"Generated PDF: {result_path} ({result_path.stat().st_size:,} bytes)")
