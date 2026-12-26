"""Generate a detailed module-by-module code explanation PDF for EcoRide.

Run from EcoRide/:
    .venv/bin/python scripts/generate_code_walkthrough_pdf.py
"""

from __future__ import annotations

import ast
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from modules.constants import DOCS_DIR

GREEN_DARK = colors.HexColor("#14532D")
GREEN_PRIMARY = colors.HexColor("#15803D")
GREEN_TINT = colors.HexColor("#F0FDF4")
GREEN_BORDER = colors.HexColor("#86EFAC")
SLATE_DARK = colors.HexColor("#0F172A")
SLATE_TEXT = colors.HexColor("#334155")
SLATE_MUTED = colors.HexColor("#64748B")
BG_LIGHT = colors.HexColor("#F8FAFC")
BORDER_GREY = colors.HexColor("#CBD5E1")


def build_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "cover_tag": ParagraphStyle(
            "cover_tag", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=10,
            textColor=GREEN_PRIMARY, spaceAfter=8,
        ),
        "cover_title": ParagraphStyle(
            "cover_title", parent=base["Title"], fontName="Helvetica-Bold", fontSize=26,
            leading=31, textColor=GREEN_DARK, alignment=TA_LEFT, spaceAfter=8,
        ),
        "cover_sub": ParagraphStyle(
            "cover_sub", parent=base["Normal"], fontName="Helvetica", fontSize=12.5,
            leading=17, textColor=SLATE_TEXT, spaceAfter=16,
        ),
        "h1": ParagraphStyle(
            "h1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=15.5,
            leading=19, textColor=GREEN_DARK, spaceBefore=6, spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=11,
            leading=14.5, textColor=GREEN_PRIMARY, spaceBefore=8, spaceAfter=3,
        ),
        "body": ParagraphStyle(
            "body", parent=base["Normal"], fontName="Helvetica", fontSize=9.1,
            leading=13, textColor=SLATE_TEXT, spaceAfter=4,
        ),
        "bullet": ParagraphStyle(
            "bullet", parent=base["Normal"], fontName="Helvetica", fontSize=8.9,
            leading=12.4, textColor=SLATE_TEXT, leftIndent=14, firstLineIndent=-8, spaceAfter=2,
        ),
        "code": ParagraphStyle(
            "code", parent=base["Code"], fontName="Courier", fontSize=7.4,
            leading=9.8, textColor=SLATE_DARK, backColor=BG_LIGHT,
            borderColor=BORDER_GREY, borderWidth=0.5, borderPadding=6,
            spaceBefore=3, spaceAfter=6,
        ),
        "callout": ParagraphStyle(
            "callout", parent=base["Normal"], fontName="Helvetica", fontSize=8.8,
            leading=12.2, textColor=GREEN_DARK,
        ),
        "tbl_hdr": ParagraphStyle(
            "tbl_hdr", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.1,
            leading=10, textColor=colors.white,
        ),
    }


def make_table(rows: list[list], col_widths=None, header_color=GREEN_PRIMARY) -> Table:
    tbl = Table(rows, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), header_color),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.1),
                ("FONTSIZE", (0, 1), (-1, -1), 7.9),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER_GREY),
                ("LEFTPADDING", (0, 0), (-1, -1), 5.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5.5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tbl


def make_callout(text: str, styles: dict) -> Table:
    t = Table([[Paragraph(text, styles["callout"])]], colWidths=[17.0 * cm])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), GREEN_TINT),
                ("BOX", (0, 0), (-1, -1), 0.8, GREEN_BORDER),
                ("LINEBEFORE", (0, 0), (0, -1), 4, GREEN_PRIMARY),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return t


def extract_functions_summary(rel_path: str) -> list[list[str]]:
    """Inspect the actual Python file via AST to list real functions and line counts."""
    path = PROJECT_ROOT / rel_path
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    rows = [["Function / Symbol", "Lines", "Purpose (from docstring)"]]
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            doc = (ast.get_docstring(node) or "").strip().splitlines()
            first = doc[0] if doc else "Helper function"
            first = first.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            sig = f"{node.name}()"
            rows.append([sig, f"{node.lineno}–{node.end_lineno}", first])
    return rows


def header_footer(canvas, doc):
    canvas.saveState()
    if doc.page > 1:
        canvas.setStrokeColor(GREEN_BORDER)
        canvas.setLineWidth(0.7)
        canvas.line(1.8 * cm, A4[1] - 1.5 * cm, A4[0] - 1.8 * cm, A4[1] - 1.5 * cm)
        canvas.setFont("Helvetica-Bold", 8)
        canvas.setFillColor(GREEN_PRIMARY)
        canvas.drawString(1.8 * cm, A4[1] - 1.25 * cm, "EcoRide — Complete Code Explanation Guide")
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(SLATE_MUTED)
        canvas.drawRightString(A4[0] - 1.8 * cm, A4[1] - 1.25 * cm, "Module-by-Module Walkthrough")

        canvas.setStrokeColor(BORDER_GREY)
        canvas.line(1.8 * cm, 1.35 * cm, A4[0] - 1.8 * cm, 1.35 * cm)
        canvas.setFont("Helvetica", 7.8)
        canvas.drawString(1.8 * cm, 0.9 * cm, "UE26CS151A Hackathon Level 3 | PES University, Dept. of CSE (AIML)")
        canvas.drawRightString(A4[0] - 1.8 * cm, 0.9 * cm, f"Page {doc.page}")
    canvas.restoreState()


def add_module_section(
    story: list,
    styles: dict,
    title: str,
    file_path: str,
    overview: str,
    how_it_works: list[str],
    snippet: str,
    ui_note: str | None = None,
):
    story.append(Paragraph(title, styles["h1"]))
    full_path = PROJECT_ROOT / file_path
    line_count = len(full_path.read_text(encoding="utf-8").splitlines())
    story.append(make_callout(f"<b>Source file:</b> <code>{file_path}</code> &nbsp;|&nbsp; <b>Length:</b> {line_count} lines", styles))
    story.append(Spacer(1, 0.18 * cm))
    story.append(Paragraph(overview, styles["body"]))

    story.append(Paragraph("Function-by-Function Map (auto-extracted from source)", styles["h2"]))
    fn_rows = extract_functions_summary(file_path)
    story.append(make_table(fn_rows, col_widths=[5.4 * cm, 1.9 * cm, 9.7 * cm]))

    story.append(Paragraph("How the Logic Works Step-by-Step", styles["h2"]))
    for bullet in how_it_works:
        story.append(Paragraph(f"• {bullet}", styles["bullet"]))

    story.append(Paragraph("Key Code Excerpt", styles["h2"]))
    escaped = (
        snippet.strip()
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
        .replace(" ", "&nbsp;")
    )
    story.append(Paragraph(escaped, styles["code"]))

    if ui_note:
        story.append(Paragraph("Corresponding UI Layer", styles["h2"]))
        story.append(Paragraph(ui_note, styles["body"]))

    story.append(PageBreak())


def generate_code_pdf() -> Path:
    out = DOCS_DIR / "EcoRide_Code_Explanation_Guide.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    styles = build_styles()

    doc = SimpleDocTemplate(
        str(out),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=2.0 * cm,
        bottomMargin=1.8 * cm,
        title="EcoRide — Complete Code Explanation Guide",
        author="EcoRide Hackathon Team",
    )

    story: list = []

    # ===== COVER PAGE =====
    story.append(Spacer(1, 2.5 * cm))
    story.append(Paragraph("UE26CS151A • PYTHON FOR COMPUTATIONAL PROBLEM SOLVING • CODE WALKTHROUGH", styles["cover_tag"]))
    story.append(Paragraph("EcoRide Code Explanation Guide", styles["cover_title"]))
    story.append(Paragraph("Separate, Function-by-Function Walkthrough of Every Module,<br/>the Home Dashboard, Persistence Layer, and Automated Tests", styles["cover_sub"]))
    story.append(
        make_callout(
            "<b>Why this guide exists:</b> Explains <i>how the actual Python code works</i> in each "
            "separated file inside <code>EcoRide/</code>. Every function table is extracted directly from "
            "the live source files using Python's <code>ast</code> module so line numbers and docstrings "
            "are 100% accurate for your hackathon viva and demo.",
            styles,
        )
    )
    story.append(Spacer(1, 0.7 * cm))

    toc = [
        ["Page Section", "File(s) Explained"],
        ["1. Shared Foundation &amp; Router", "modules/constants.py  +  app.py"],
        ["2. Module A — Bike Inventory", "modules/inventory.py  +  views/bike_inventory.py"],
        ["3. Module B — Customers", "modules/customers.py"],
        ["4. Module B — Bookings &amp; Payments", "modules/rentals.py  +  views/rental_processing.py"],
        ["5. Module C — Rental Analytics", "modules/analytics.py  +  views/rental_analytics.py"],
        ["6. Module D — Storage Layer", "modules/storage.py"],
        ["7. Module D — Reports &amp; Exports", "modules/reports.py  +  views/reports_data.py"],
        ["8. Home Dashboard &amp; UI Theme", "views/dashboard.py  +  views/styles.py  +  views/help_about.py"],
        ["9. Demo Data Deep-Dive", "modules/demo_data.py (how we built &amp; linked all 4 files)"],
        ["10. Automated Tests &amp; Viva Q&amp;A", "tests/*.py"],
    ]
    story.append(make_table(toc, col_widths=[7.0 * cm, 10.0 * cm]))
    story.append(Spacer(1, 0.8 * cm))
    story.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M IST')}", styles["body"]))
    story.append(PageBreak())

    # ===== 1. CONSTANTS & APP.PY =====
    add_module_section(
        story, styles,
        title="1. Shared Foundation — constants.py &amp; app.py",
        file_path="modules/constants.py",
        overview=(
            "<code>modules/constants.py</code> centralizes every path, date format, status list, "
            "and INR formatting helper so no module hardcodes file names or string constants. "
            "<code>app.py</code> is the Streamlit entry point that loads data into "
            "<code>st.session_state</code>, draws the sidebar, and routes to the active view."
        ),
        how_it_works=[
            "<b>Path resolution:</b> Uses <code>Path(__file__).resolve().parent.parent</code> so the app works regardless of which directory you launch Streamlit from.",
            "<b>Consistent timestamps:</b> Standardizes on <code>%Y-%m-%d %H:%M</code> while <code>parse_datetime()</code> gracefully accepts ISO variants.",
            "<b>INR formatting:</b> <code>format_inr()</code> always outputs two decimal places with comma grouping (e.g., <code>₹4,590.00</code>).",
            "<b>Session routing in <code>app.py</code>:</b> Stores loaded records in <code>st.session_state['ecoride_data']</code> once per session and never overwrites disk files on restart. Quick-action buttons write to <code>st.session_state['pending_nav']</code> before the sidebar radio widget renders so navigation switches cleanly.",
        ],
        snippet=(
            'DATETIME_FORMAT = "%Y-%m-%d %H:%M"\n'
            'DATA_DIR = PROJECT_ROOT / "data"\n'
            'BIKES_FILE = DATA_DIR / "bikes.csv"\n'
            'def format_inr(amount: float) -> str:\n'
            '    return f"{sign}₹{abs(value):,.2f}"'
        ),
        ui_note="<code>app.py</code> (127 lines) imports all 6 views from <code>views/</code>, applies <code>inject_custom_css()</code> and <code>render_brand_sidebar()</code>, displays any non-fatal CSV/JSON load warnings inside an expander, and routes to the selected page.",
    )

    # ===== 2. MODULE A =====
    add_module_section(
        story, styles,
        title="2. Module A — Bike Inventory Management",
        file_path="modules/inventory.py",
        overview=(
            "Manages the complete lifecycle of bikes in memory before <code>storage.py</code> writes "
            "them to <code>data/bikes.csv</code>. It enforces unique Bike IDs, required fields, "
            "non-negative prices, exact-ID / partial-model search, and booking-safety locks."
        ),
        how_it_works=[
            "<b>Validation:</b> <code>validate_bike_fields()</code> trims strings, verifies required fields, rejects negative prices, and checks status against <code>BIKE_STATUSES</code>.",
            "<b>Unique ID check:</b> <code>find_bike_by_id()</code> compares lowercased IDs so <code>BK-101</code> and <code>bk-101</code> are treated as duplicates.",
            "<b>Case-insensitive search:</b> <code>search_bikes()</code> matches <code>bike_id == clean_query OR clean_query in model</code>.",
            "<b>Safety lock:</b> Before <code>update_bike()</code> allows changing status to <code>Available</code>, <code>get_blocking_bookings_for_bike()</code> checks for any <code>Active</code> rental, overlapping <code>Confirmed</code> booking, or upcoming <code>Confirmed</code> booking and raises a clear <code>ValueError</code>.",
            "<b>Auto-sync:</b> <code>sync_bike_status()</code> preserves <code>Maintenance</code>; otherwise sets <code>Rented</code> (if any Active booking), <code>Booked</code> (if any Confirmed booking), or <code>Available</code>.",
        ],
        snippet=(
            "if bike_id == clean_query or clean_query in model:\n"
            "    results.append(bike)\n\n"
            "if validated['status'] == 'Available':\n"
            "    if blockers['active']:\n"
            "        raise ValueError('Cannot mark as Available while active rental(s) exist')"
        ),
        ui_note="<code>views/bike_inventory.py</code> wraps these functions into 5 tabs: <b>View Inventory</b>, <b>Add Bike</b>, <b>Search Bikes</b>, <b>Update Bike</b> (shows booking-lock warning banners), and <b>Availability Overview</b> (KPI cards, category table, stacked Plotly chart, and Booked/Rented/Maintenance split).",
    )

    # ===== 3. MODULE B - CUSTOMERS =====
    add_module_section(
        story, styles,
        title="3. Module B (Part 1) — Customer Management",
        file_path="modules/customers.py",
        overview=(
            "Handles customer validation, unique registration, multi-field search, updates, "
            "and building each customer's complete rental &amp; payment history by joining "
            "bookings, transactions, and bikes."
        ),
        how_it_works=[
            "<b>Validation:</b> Requires non-empty ID, full name, and phone (7–15 digits after stripping punctuation). Optional email is validated using a regex pattern.",
            "<b>Case-insensitive uniqueness:</b> Rejects duplicate <code>customer_id</code> values regardless of capitalization.",
            "<b>Multi-field search:</b> <code>search_customers()</code> concatenates ID, name, phone, and email into one lowercased string and performs substring matching.",
            "<b>Rental history join:</b> <code>get_customer_rental_history()</code> indexes transactions by <code>booking_id</code> and bikes by <code>bike_id</code> using dictionaries (O(1) lookup), then returns history sorted newest-first.",
        ],
        snippet=(
            "tx_by_booking = {str(t['booking_id']).lower(): t for t in transactions}\n"
            "bike_by_id = {str(b['bike_id']).lower(): b for b in bikes}\n"
            "history.sort(key=lambda item: str(item.get('start_time', '')), reverse=True)"
        ),
        ui_note="Rendered inside the <b>Customers</b> tab of <code>views/rental_processing.py</code> with a side-by-side registration form, searchable customer table, and customer rental history selector.",
    )

    # ===== 4. MODULE B - RENTALS =====
    add_module_section(
        story, styles,
        title="4. Module B (Part 2) — Bookings, Overlap Check &amp; Payments",
        file_path="modules/rentals.py",
        overview=(
            "The core transactional engine of EcoRide. It computes rental charges, prevents "
            "double-booking using half-open interval math, manages booking lifecycle transitions, "
            "records payments separately in <code>transactions.json</code>, and keeps bike status synchronized."
        ),
        how_it_works=[
            "<b>Charge formula:</b> <code>calculate_rental_charge(rate, hours)</code> returns <code>round(rate * hours, 2)</code>; rejects negative rates or non-positive durations.",
            "<b>Half-open interval overlap:</b> <code>intervals_overlap(a1, a2, b1, b2)</code> returns <code>a1 &lt; b2 and b1 &lt; a2</code>. Adjacent bookings (e.g., 10:00–12:00 and 12:00–14:00) do <b>not</b> conflict.",
            "<b>Create booking:</b> Verifies unique Booking ID, existing customer &amp; bike, non-Maintenance status, valid datetime/duration, and zero conflicts. Creates both a booking record and a matching transaction record, then calls <code>sync_bike_status()</code>.",
            "<b>Start / Complete / Cancel:</b> <code>start_rental()</code> moves <code>Confirmed → Active</code> (bike → <code>Rented</code>). <code>complete_rental()</code> moves to <code>Completed</code>, updates payment status/method, and releases the bike. <code>cancel_booking()</code> sets status to <code>Cancelled</code>, marks Pending transactions as <code>Failed</code>, and releases the bike only if no other active/confirmed booking exists.",
        ],
        snippet=(
            "def intervals_overlap(start_a, end_a, start_b, end_b) -> bool:\n"
            "    a1, a2 = parse_datetime(start_a), parse_datetime(end_a)\n"
            "    b1, b2 = parse_datetime(start_b), parse_datetime(end_b)\n"
            "    return a1 < b2 and b1 < a2"
        ),
        ui_note="<code>views/rental_processing.py</code> provides 5 tabs: <b>Customers</b>, <b>New Booking</b> (with live green INR charge preview and real-time overlap check), <b>Active &amp; Upcoming</b> (Start / Complete / Cancel with confirmation checkbox), <b>All Bookings</b>, and <b>Booking Details &amp; History</b>.",
    )

    # ===== 5. MODULE C - ANALYTICS =====
    add_module_section(
        story, styles,
        title="5. Module C — Rental Analytics Engine",
        file_path="modules/analytics.py",
        overview=(
            "Computes every KPI, leaderboard, and monthly trend table dynamically from the real "
            "records on disk using Python dictionaries and Pandas DataFrames—zero hardcoded values."
        ),
        how_it_works=[
            "<b>Date-range scoping:</b> <code>filter_bookings_by_date_range()</code> keeps bookings whose <code>start_time</code> date falls inside <code>[start_date, end_date]</code>.",
            "<b>Strict revenue rule:</b> <code>_realised_amount_for_booking()</code> returns <code>0.0</code> unless <code>booking.status == 'Completed'</code> <b>AND</b> <code>transaction.payment_status == 'Paid'</code>. Pending, Failed, and Cancelled records are strictly excluded.",
            "<b>Top 3 bikes &amp; ties:</b> Sorts by <code>(-completed_rentals, -realised_revenue, bike_id)</code> and sets an explicit <code>is_tied</code> boolean column whenever multiple bikes share the same count.",
            "<b>Most popular category:</b> Returns <i>all</i> categories tied for the highest completed rental count.",
            "<b>Monthly &amp; customer aggregations:</b> Builds <code>monthly_stats</code>, <code>monthly_category_stats</code>, and <code>frequent_customers</code> DataFrames ready for Plotly charts and Module D reports.",
        ],
        snippet=(
            "if booking.get('status') != 'Completed':\n"
            "    return 0.0\n"
            "tx = tx_map.get(key)\n"
            "if not tx or tx.get('payment_status') != 'Paid':\n"
            "    return 0.0\n"
            "return round(float(tx.get('amount', 0.0)), 2)"
        ),
        ui_note="<code>views/rental_analytics.py</code> renders date-range pickers, 4 KPI cards, 4 interactive Plotly charts (Top 3 Bikes, Category Popularity, Monthly Completed Rentals with integer y-ticks, Monthly Revenue), Frequent Customers table, and a Metric Definitions expander.",
    )

    # ===== 6. MODULE D - STORAGE =====
    add_module_section(
        story, styles,
        title="6. Module D (Part 1) — Local CSV &amp; JSON Storage",
        file_path="modules/storage.py",
        overview=(
            "Manages all file I/O for the four separated files inside <code>data/</code>: "
            "<code>bikes.csv</code>, <code>customers.json</code>, <code>bookings.json</code>, "
            "and <code>transactions.json</code>. Built to prevent data loss and recover cleanly from bad input."
        ),
        how_it_works=[
            "<b>Safe initialization:</b> <code>initialize_data_files()</code> creates <code>data/</code> and only creates files that are missing—it <b>never</b> overwrites existing records on restart.",
            "<b>Atomic writes:</b> <code>_atomic_write_text()</code> writes to a temporary sibling file, sets readable <code>0644</code> permissions, and swaps it into place with <code>os.replace()</code> so crashes cannot leave half-written files.",
            "<b>Graceful recovery:</b> Malformed JSON, empty files, missing fields, negative prices, and duplicate IDs are caught and returned inside a <code>warnings</code> list instead of crashing the app.",
            "<b>Unified API:</b> <code>load_all_data()</code> and <code>save_all_data()</code> load/persist all four files together cleanly.",
        ],
        snippet=(
            "fd, temp_path = tempfile.mkstemp(dir=str(target.parent))\n"
            "with os.fdopen(fd, 'w', encoding='utf-8', newline='') as handle:\n"
            "    handle.write(content)\n"
            "os.chmod(temp_path, 0o644)\n"
            "os.replace(temp_path, target)"
        ),
        ui_note="Used transparently by every mutating UI action (auto-save on create/update/cancel/complete) and surfaced directly inside <b>D. Reports &amp; Data → Data Files &amp; Persistence</b>.",
    )

    # ===== 7. MODULE D - REPORTS =====
    add_module_section(
        story, styles,
        title="7. Module D (Part 2) — Monthly Reports &amp; Exports",
        file_path="modules/reports.py",
        overview=(
            "Reuses <code>compute_analytics()</code> to produce filtered monthly rental &amp; revenue "
            "reports (with optional category breakdown) and converts tables/dicts into downloadable "
            "UTF-8 CSV and JSON byte streams."
        ),
        how_it_works=[
            "<b>Single source of truth:</b> Calls <code>compute_analytics()</code> instead of duplicating revenue/duration math, guaranteeing reports always match Dashboard and Analytics.",
            "<b>Month filtering:</b> Filters both <code>summary_df</code> and <code>category_df</code> to <code>selected_month</code> (or keeps all months for <code>'All'</code>).",
            "<b>Weighted average duration:</b> Computes overall average duration as <code>sum(avg_dur × count) / sum(count)</code> so months with more rentals are weighted accurately.",
            "<b>Export helpers:</b> <code>dataframe_to_csv_bytes()</code> and <code>records_to_json_bytes()</code> return in-memory UTF-8 bytes directly compatible with <code>st.download_button</code>.",
        ],
        snippet=(
            "def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:\n"
            "    return df.to_csv(index=False).encode('utf-8')\n\n"
            "def records_to_json_bytes(records) -> bytes:\n"
            "    return (json.dumps(records, indent=2) + '\\n').encode('utf-8')"
        ),
        ui_note="<code>views/reports_data.py</code> renders 3 tabs: <b>Monthly Reports &amp; Export</b>, <b>Data Files &amp; Persistence</b> (file sizes, Save All, Reload, direct downloads of all 4 data files, raw preview), and <b>Demo Environment</b> (checkbox-gated Reset/Clear).",
    )

    # ===== 8. DASHBOARD & STYLES =====
    add_module_section(
        story, styles,
        title="8. Home Dashboard &amp; UI Theme",
        file_path="views/dashboard.py",
        overview=(
            "<code>views/dashboard.py</code> renders the EcoRide home screen with 8 live KPI cards, "
            "3 quick-action navigation buttons, 2 interactive Plotly charts, and the latest 8 bookings. "
            "<code>views/styles.py</code> provides the cohesive green-and-white CSS, card helpers, "
            "status pill badges, and unified Plotly theme."
        ),
        how_it_works=[
            "<b>Live aggregation:</b> Calls <code>get_fleet_summary(bikes)</code>, <code>compute_analytics(...)</code>, and <code>get_enriched_bookings(...)</code> on every render so KPIs stay 100% in sync.",
            "<b>Quick-action buttons:</b> Each button calls the <code>navigate_to()</code> callback passed from <code>app.py</code>, jumping directly to the relevant module and hinting which tab to open.",
            "<b>Native bordered containers:</b> Uses <code>st.container(border=True)</code> around charts and tables instead of split HTML <code>&lt;div&gt;</code> tags so Streamlit renders clean white cards with zero stray empty boxes.",
            "<b>Plotly theme:</b> <code>apply_plotly_theme()</code> places legends cleanly below charts, uses categorical month axes, and enforces EcoRide's emerald color palette.",
        ],
        snippet=(
            "if st.button('Add Bike', type='primary', width='stretch'):\n"
            "    navigate_to('A. Bike Inventory', {'inventory_tab': 'Add Bike'})\n\n"
            "with st.container(border=True):\n"
            "    st.plotly_chart(fig_rev, width='stretch')"
        ),
        ui_note="Also paired with <code>views/help_about.py</code> (4 bordered reference cards explaining formulas, architecture, and the quick walkthrough).",
    )

    # ===== 9. DEMO DATA DEEP-DIVE =====
    add_module_section(
        story, styles,
        title="9. Demo Data — How We Created &amp; Linked All 4 Files",
        file_path="modules/demo_data.py",
        overview=(
            "<code>modules/demo_data.py</code> builds a realistic, clearly labelled <code>[DEMO]</code> "
            "dataset spanning <b>September–December 2026</b> so every dashboard KPI, chart, tie-break, "
            "pending exclusion, cancellation rule, and monthly report can be demonstrated immediately. "
            "Crucially, demo data is <b>never</b> auto-written on normal app restarts—it is only saved "
            "when explicitly invoked during initial setup or via the confirmation-gated Reset button."
        ),
        how_it_works=[
            "<b>12 Bikes (<code>bikes.csv</code>):</b> Covers 6 categories (Electric Bike, Gearless Scooter, Mountain Bike, Hybrid, City Commuter, Road Bike) across all 4 statuses: <b>7 Available</b>, <b>2 Booked</b> (<code>BK-103</code>, <code>BK-110</code>), <b>1 Rented</b> (<code>BK-102</code>), and <b>2 Maintenance</b> (<code>BK-106</code>, <code>BK-112</code>).",
            "<b>8 Customers (<code>customers.json</code>):</b> Every name ends with <code>[DEMO]</code> so evaluators immediately recognize sample records. Includes one customer without an email (<code>CUS-107</code>) to prove optional email handling works.",
            "<b>17 Bookings (<code>bookings.json</code>):</b> Carefully crafted to exercise every branch of the code: <b>13 Completed</b> across 4 months (Sep: 3, Oct: 3, Nov: 4, Dec: 3), <b>1 Cancelled</b> (<code>BKG-1006</code>), <b>1 Active</b> (<code>BKG-1015</code> matching <code>BK-102</code> Rented), and <b>2 Confirmed</b> (<code>BKG-1016</code>, <code>BKG-1017</code> matching <code>BK-103</code> &amp; <code>BK-110</code> Booked).",
            "<b>17 Transactions (<code>transactions.json</code>):</b> 1-to-1 link to bookings via <code>booking_id</code>. Includes <b>12 Paid</b> (total realised revenue: <b>₹4,590.00</b>), <b>4 Pending</b> (<code>TXN-1011</code> completed-but-unpaid ₹240 + 3 active/upcoming = ₹1,130.00 excluded), and <b>1 Failed</b> (<code>TXN-1006</code> cancelled ₹300 excluded).",
            "<b>Relational integrity:</b> Every <code>customer_id</code> and <code>bike_id</code> in <code>bookings.json</code> matches a real record in <code>customers.json</code> and <code>bikes.csv</code>, and every bike's initial status matches its live booking status.",
            "<b>Safe reset function:</b> <code>reset_to_demo_data(data_dir)</code> calls <code>get_demo_dataset()</code> and persists all four lists via <code>save_all_data()</code> atomically. In the UI (<code>views/reports_data.py</code>), the button stays disabled until the user ticks a confirmation checkbox.",
        ],
        snippet=(
            "def reset_to_demo_data(data_dir=None):\n"
            "    demo = get_demo_dataset()\n"
            "    save_all_data(\n"
            "        bikes=demo['bikes'], customers=demo['customers'],\n"
            "        bookings=demo['bookings'], transactions=demo['transactions'],\n"
            "        data_dir=data_dir,\n"
            "    )\n"
            "    return demo"
        ),
        ui_note="Triggered only from <b>D. Reports &amp; Data → Demo Environment</b> after checking the safety confirmation box. Normal restarts call <code>load_all_data()</code> from <code>modules/storage.py</code>, which preserves user edits.",
    )

    # ===== 10. TESTS & VIVA Q&A =====
    story.append(Paragraph("10. Automated Tests &amp; Viva Q&amp;A", styles["h1"]))
    test_tbl = [
        ["Test File", "Count", "What It Proves"],
        ["tests/test_inventory.py", "5", "Unique IDs, negative price rejection, exact-ID/partial-model search, booking-safety lock, category stats"],
        ["tests/test_rentals.py", "5", "Charge formula, overlap vs adjacent intervals, validation, cancel bike-release logic, complete &amp; maintenance lock"],
        ["tests/test_analytics.py", "3", "Empty datasets, excluding Pending/Failed/Cancelled from revenue, tie detection, date filtering"],
        ["tests/test_storage_reports.py", "3", "Auto-init without overwrite, malformed JSON/CSV recovery, monthly report &amp; CSV/JSON export"],
    ]
    story.append(make_table(test_tbl, col_widths=[5.0 * cm, 1.4 * cm, 10.6 * cm]))

    story.append(Paragraph("Quick Hackathon Viva Q&amp;A", styles["h2"]))
    qa = [
        ("Why did you separate business logic into <code>modules/</code> and UI into <code>views/</code>?", "So every rule (charge calculation, overlap check, revenue filtering) can be unit-tested directly with pytest without launching a browser."),
        ("How do you prevent double-booking a bike?", "Half-open interval comparison: <code>start1 &lt; end2 and start2 &lt; end1</code> across all Confirmed/Active bookings for that bike. Back-to-back rides do not conflict."),
        ("Why doesn't a cancelled or pending booking increase revenue?", "<code>_realised_amount_for_booking()</code> strictly checks both <code>booking.status == 'Completed'</code> and <code>transaction.payment_status == 'Paid'</code>."),
        ("How do you protect CSV/JSON files from corruption?", "Atomic temp-file writes followed by <code>os.replace()</code>, plus schema validation and warning collection on load."),
        ("Does restarting the app reset my data?", "No. <code>initialize_data_files()</code> only creates missing files and never overwrites existing records with demo data."),
    ]
    for q, a in qa:
        story.append(Paragraph(f"<b>Q: {q}</b><br/>{a}", styles["body"]))

    doc.build(story, onFirstPage=header_footer, onLaterPages=header_footer)
    return out


if __name__ == "__main__":
    p = generate_code_pdf()
    print(f"Generated: {p} ({p.stat().st_size:,} bytes)")
