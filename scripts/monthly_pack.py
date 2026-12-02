"""Monthly review pack: four slides for the sales leadership meeting.

    1. Headline KPIs         orders, revenue, collections, churn and commission
    2. Hierarchy view        achievement by province, the districts behind it
    3. Campaign result       the Fibre Upgrade campaign, before, during and after
    4. Risks                 fibre losses in the south, Eastern collections, December outlook

Built with python-pptx from the marts and the model results, with native
PowerPoint charts so the numbers stay editable. A PDF copy is made with
LibreOffice when it is installed, so the pack can be read on GitHub.
Called from scripts.build_reports.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pandas as pd
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from analytics.config import PROJECT_ROOT
from analytics.data import load, load_all

REPORTS_DIR = PROJECT_ROOT / "reports"

# The Power BI report's colours, so the pack and the report look like one product.
INK, MUTED, GRID = RGBColor(0x19, 0x19, 0x19), RGBColor(0x59, 0x59, 0x59), RGBColor(0xD9, 0xD9, 0xD9)
PANEL = RGBColor(0xF3, 0xF4, 0xF6)
BLUE, ORANGE, AQUA, GREY = (RGBColor(0x25, 0x7D, 0xE0), RGBColor(0xF4, 0x72, 0x30),
                            RGBColor(0x00, 0xB8, 0x94), RGBColor(0xA9, 0xAF, 0xB7))
FONT = "Calibri"

SLIDE_W, SLIDE_H = 13.333, 7.5
MARGIN = 0.5
CONTENT_W = SLIDE_W - 2 * MARGIN


# -- small building blocks --------------------------------------------------------

def text(slide, x, y, w, h, content, size=14, bold=False, colour=INK, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP):
    """A text box with no inner margin. content is a string or a list of (text, size, bold, colour) lines."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = anchor
    lines = content if isinstance(content, list) else [(content, size, bold, colour)]
    for i, (line, line_size, line_bold, line_colour) in enumerate(lines):
        paragraph = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        paragraph.alignment = align
        run = paragraph.add_run()
        run.text = line
        run.font.name, run.font.size, run.font.bold = FONT, Pt(line_size), line_bold
        run.font.color.rgb = line_colour
    return box


def card(slide, x, y, w, h, fill=PANEL):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.adjustments[0] = 0.06
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def stat_card(slide, x, y, w, h, label, value, note, value_colour=INK):
    card(slide, x, y, w, h)
    text(slide, x + 0.2, y + 0.18, w - 0.4, 0.3, label, size=12, colour=MUTED)
    text(slide, x + 0.2, y + 0.48, w - 0.4, 0.6, value, size=30, bold=True, colour=value_colour)
    text(slide, x + 0.2, y + h - 0.5, w - 0.4, 0.4, note, size=11, colour=MUTED)


def slide_frame(prs, number: int, kicker: str, title: str, notes: str):
    """Title-only slide with the kicker above the title and the footer below."""
    slide = prs.slides.add_slide(prs.slide_layouts[5])   # Title Only
    title_shape = slide.shapes.title
    title_shape.left, title_shape.top = Inches(MARGIN), Inches(0.72)
    title_shape.width, title_shape.height = Inches(CONTENT_W), Inches(0.75)
    frame = title_shape.text_frame
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = MSO_ANCHOR.TOP
    frame.text = title
    paragraph = frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.LEFT
    for run in paragraph.runs:
        run.font.name, run.font.size, run.font.bold = FONT, Pt(36), True
        run.font.color.rgb = INK
    text(slide, MARGIN, 0.38, CONTENT_W, 0.3, kicker.upper(), size=12, bold=True, colour=BLUE)
    text(slide, MARGIN, SLIDE_H - 0.45, 10, 0.25,
         "NexaTel Lanka · Enterprise division · Monthly sales review · All data is simulated",
         size=10, colour=MUTED)
    text(slide, SLIDE_W - MARGIN - 1, SLIDE_H - 0.45, 1, 0.25, f"{number} / 4", size=10, colour=MUTED,
         align=PP_ALIGN.RIGHT)
    slide.notes_slide.notes_text_frame.text = notes
    return slide


def style_chart(chart, title: str, legend: bool):
    chart.font.name, chart.font.size = FONT, Pt(11)
    chart.font.color.rgb = MUTED
    chart.has_title = True
    chart.chart_title.text_frame.text = title
    title_run = chart.chart_title.text_frame.paragraphs[0].runs[0]
    title_run.font.size, title_run.font.bold, title_run.font.color.rgb = Pt(14), True, INK
    chart.has_legend = legend
    if legend:
        chart.legend.position = XL_LEGEND_POSITION.TOP
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(11)


def quiet_axes(chart, value_format: str | None = None, show_values: bool = True):
    value_axis = chart.value_axis
    value_axis.has_major_gridlines = show_values
    if show_values:
        value_axis.major_gridlines.format.line.color.rgb = GRID
        value_axis.major_gridlines.format.line.width = Pt(0.75)
    value_axis.format.line.fill.background()
    value_axis.visible = show_values
    if value_format:
        value_axis.tick_labels.number_format = value_format
        value_axis.tick_labels.number_format_is_linked = False
    category_axis = chart.category_axis
    category_axis.format.line.color.rgb = GRID
    category_axis.has_major_gridlines = False


def colour_series(series, colour):
    series.format.fill.solid()
    series.format.fill.fore_color.rgb = colour


def line_series(series, colour, width=2.25):
    series.smooth = False
    series.format.line.color.rgb = colour
    series.format.line.width = Pt(width)
    series.marker.style = 8   # circle
    series.marker.size = 6
    series.marker.format.fill.solid()
    series.marker.format.fill.fore_color.rgb = colour
    series.marker.format.line.color.rgb = colour


# -- the figures ------------------------------------------------------------------------

def gather(month: pd.Timestamp) -> dict:
    tables = load_all(["kpi_hierarchy_month", "fact_sales_orders", "campaign_results", "commission_monthly",
                       "fact_invoices", "fact_disconnections", "dim_customer"])
    kpi = tables["kpi_hierarchy_month"]
    company = kpi[kpi["hierarchy_level"].eq("All regions")].set_index("month_start").sort_index()
    provinces = kpi[kpi["hierarchy_level"].eq("Province")]
    districts = kpi[kpi["hierarchy_level"].eq("District") & kpi["month_start"].eq(month)]
    commission = tables["commission_monthly"]
    commission = commission[commission["month_start"].eq(month)]

    orders = tables["fact_sales_orders"]
    fibre = orders[orders["product_code"].eq("BFIB")]
    fibre_monthly = fibre.groupby([fibre["order_date"].dt.to_period("M").dt.to_timestamp(), "order_type"]).size()
    fibre_monthly = fibre_monthly.unstack(fill_value=0).loc[month - pd.DateOffset(months=6):month]

    district_of = tables["dim_customer"].set_index("customer_id")["district_name"]
    invoices, lost = tables["fact_invoices"], tables["fact_disconnections"]

    def fibre_churn(south: bool) -> pd.Series:
        def mask(frame):
            return frame["product_code"].eq("BFIB") & frame["customer_id"].map(district_of).isin(
                ["Galle", "Matara"]).eq(south)
        base = invoices[mask(invoices)].groupby("invoice_date").size()
        left = lost[mask(lost)]
        left = left.groupby(left["disconnection_date"].dt.to_period("M").dt.to_timestamp()).size()
        return (left.reindex(base.index, fill_value=0) / base * 100).loc["2026-01-01":month]

    others = provinces[~provinces["province_name"].eq("Eastern")].groupby("month_start")[["collected", "revenue"]].sum()
    eastern = provinces[provinces["province_name"].eq("Eastern")].set_index("month_start")["collection_pct"]
    scores = load("churn_scores", schema="ML")
    return {
        "company": company, "month": company.loc[month], "year_ago": company.loc[month - pd.DateOffset(years=1)],
        "previous": company.loc[month - pd.DateOffset(months=1)],
        "provinces": provinces[provinces["month_start"].eq(month)].set_index("province_name"),
        "districts": districts.set_index("district_name"),
        "commission": commission,
        "campaign": tables["campaign_results"].set_index("campaign_id").loc["CMP03"],
        "fibre_monthly": fibre_monthly,
        "south_churn": fibre_churn(True), "other_churn": fibre_churn(False),
        "eastern_collection": eastern.sort_index().loc["2026-03-01":month],
        "other_collection": (others["collected"] / others["revenue"] * 100).sort_index().loc["2026-03-01":month],
        "scores": scores,
    }


# -- the slides ----------------------------------------------------------------------------

def headline_slide(prs, f: dict, month: pd.Timestamp):
    m, ago, prev = f["month"], f["year_ago"], f["previous"]
    revenue_growth = m["revenue"] / ago["revenue"] - 1
    commission = f["commission"]
    held_back = int((commission["payout_pct"] < 100).sum())
    slide = slide_frame(
        prs, 1, f"Monthly sales review · {month:%B %Y}",
        f"{month:%B}: on target, revenue up {revenue_growth:.0%}",
        f"Orders {m['sales_units']:.0f} against {m['target_units']:.0f}. Revenue {m['revenue'] / 1e6:.1f}m, "
        f"{revenue_growth:.1%} above {month:%B} last year. Collection is provisional: {month:%B} invoices fall "
        "due on the 1st of the next month, after this data ends.")
    text(slide, MARGIN, 1.5, CONTENT_W, 0.35,
         f"{m['sales_units']:.0f} orders against a target of {m['target_units']:.0f}, after "
         f"{prev['achievement_pct']:.0f}% in {month - pd.DateOffset(months=1):%B}. Churn and collections "
         "are steady overall; the risks are local (slide 4).", size=16, colour=MUTED)

    cards = [
        ("Orders against target", f"{m['achievement_pct']:.1f}%",
         f"{m['sales_units']:.0f} of {m['target_units']:.0f} orders"),
        ("Revenue (LKR)", f"{m['revenue'] / 1e6:.1f}m", f"{revenue_growth:+.1%} on {month:%b} {month.year - 1}"),
        ("Collected on time", f"{m['collection_pct']:.1f}%", "provisional until 1 December"),
        ("Churn", f"{m['churn_rate_pct']:.2f}%", f"{m['disconnections']:.0f} lines; {ago['churn_rate_pct']:.2f}% a year ago"),
        ("Commission (LKR)", f"{commission['commission'].sum() / 1e6:.2f}m",
         f"{held_back} held back by collections"),
    ]
    width, gap = (CONTENT_W - 4 * 0.2) / 5, 0.2
    for i, (label, value, note) in enumerate(cards):
        stat_card(slide, MARGIN + i * (width + gap), 2.1, width, 1.55, label, value, note)

    history = f["company"].loc[month - pd.DateOffset(months=11):month]
    data = CategoryChartData()
    data.categories = [f"{d:%b %y}" for d in history.index]
    data.add_series("Orders", history["sales_units"].tolist())
    data.add_series("Target", history["target_units"].tolist())
    chart = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(MARGIN), Inches(3.9),
                                   Inches(CONTENT_W), Inches(2.95), data).chart
    style_chart(chart, "Orders against target, last 12 months", legend=True)
    quiet_axes(chart, "#,##0")
    plot = chart.plots[0]
    plot.gap_width, plot.overlap = 60, -10
    colour_series(plot.series[0], BLUE)
    colour_series(plot.series[1], GREY)
    labels = plot.series[0].data_labels
    labels.show_value, labels.position = True, XL_LABEL_POSITION.OUTSIDE_END
    labels.font.size, labels.font.color.rgb = Pt(10), MUTED


def hierarchy_slide(prs, f: dict, month: pd.Timestamp):
    provinces = f["provinces"].sort_values("achievement_pct")
    districts = f["districts"]
    weakest = districts.sort_values("achievement_pct").iloc[0]
    best = districts.sort_values("achievement_pct", ascending=False).head(3)
    on_target = int((districts["achievement_pct"] >= 100).sum())
    leaders = f["provinces"].sort_values("achievement_pct", ascending=False).head(2).index.tolist()
    slide = slide_frame(
        prs, 2, f"Hierarchy view · {month:%B %Y}",
        f"{leaders[0]} and {leaders[1]} led; {weakest.name} lags",
        f"{on_target} of {len(districts)} districts met target. {weakest.name} sold {weakest['sales_units']:.0f} "
        f"orders against {weakest['target_units']:.0f}: its channel partner left at the end of June and its "
        "account managers still carry full targets.")

    data = CategoryChartData()
    data.categories = provinces.index.tolist()
    data.add_series("Achievement", (provinces["achievement_pct"] / 100).round(4).tolist(), number_format="0%")
    chart = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(MARGIN), Inches(1.55), Inches(7.3),
                                   Inches(4.95), data).chart
    style_chart(chart, "Orders against target by province", legend=False)
    quiet_axes(chart, "0%", show_values=False)
    plot = chart.plots[0]
    plot.gap_width = 55
    series = plot.series[0]
    colour_series(series, BLUE)
    for i, value in enumerate(provinces["achievement_pct"]):
        point = series.points[i]
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = BLUE if value >= 100 else ORANGE
    labels = series.data_labels
    labels.show_value, labels.position = True, XL_LABEL_POSITION.OUTSIDE_END
    labels.number_format, labels.number_format_is_linked = "0%", False
    labels.font.size, labels.font.color.rgb = Pt(11), MUTED
    text(slide, MARGIN, 6.6, 7.3, 0.25, "Blue: at or above target · orange: below target", size=10, colour=MUTED)

    x, w = 8.2, SLIDE_W - MARGIN - 8.2
    stat_card(slide, x, 1.6, w, 1.45, "Districts at or above target", f"{on_target} of {len(districts)}",
              f"{int((districts['achievement_pct'] < 70).sum())} below 70%, where commission stops")
    card(slide, x, 3.25, w, 1.75)
    text(slide, x + 0.2, 3.43, w - 0.4, 1.45, [
        (f"{weakest.name}: {weakest['sales_units']:.0f} orders against {weakest['target_units']:.0f}", 16, True,
         ORANGE),
        ("No channel partner since June. Its three account managers keep full targets and earn no commission. "
         "Decision needed: a new partner, or move the accounts.", 13, False, INK),
    ])
    card(slide, x, 5.2, w, 1.65)
    best_lines = ", ".join(f"{name} {row['achievement_pct']:.0f}%" for name, row in best.iterrows())
    text(slide, x + 0.2, 5.38, w - 0.4, 1.35, [
        ("Strongest districts", 16, True, BLUE),
        (f"{best_lines}. Their account managers are the ones to pair with Kurunegala and Colombo.", 13, False,
         INK),
    ])


def campaign_slide(prs, f: dict, month: pd.Timestamp):
    c = f["campaign"]
    monthly = f["fibre_monthly"]
    after = monthly.loc[month].sum()
    before_avg = c["orders_before"] / c["campaign_months"]
    slide = slide_frame(
        prs, 3, "Campaign result · Fibre Upgrade, September to October",
        "Fibre Upgrade: more orders, flat revenue",
        f"Orders +{c['order_change_pct']:.1f}% against +{c['other_products_change_pct']:.1f}% for other "
        f"products, so about {c['net_lift_pts']:.0f} points came from the campaign. New MRR "
        f"{c['mrr_change_pct']:+.1f}%. Discount {c['monthly_discount_given'] / 1e6:.2f}m a month. "
        f"{month:%B} fell back to {after:.0f} orders.")

    data = CategoryChartData()
    data.categories = [f"{d:%b}" for d in monthly.index]
    data.add_series("New lines", monthly["New"].tolist())
    data.add_series("Upgrades from wireless", monthly["Upgrade"].tolist())
    chart = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, Inches(MARGIN), Inches(1.55), Inches(7.3),
                                   Inches(4.65), data).chart
    style_chart(chart, "Business Fibre orders per month", legend=True)
    quiet_axes(chart, "#,##0")
    plot = chart.plots[0]
    plot.gap_width = 55
    for series, colour, label_colour in ((plot.series[0], BLUE, RGBColor(0xFF, 0xFF, 0xFF)),
                                         (plot.series[1], AQUA, INK)):
        colour_series(series, colour)
        labels = series.data_labels
        labels.show_value, labels.position = True, XL_LABEL_POSITION.CENTER
        labels.font.size, labels.font.color.rgb = Pt(10), label_colour
    text(slide, MARGIN, 6.3, 7.3, 0.55, [
        ("Campaign: 20% off Business Fibre in September and October.", 12, False, MUTED),
        ("Upgrades: wireless broadband customers moving to fibre.", 12, False, MUTED),
    ])

    x, w = 8.2, SLIDE_W - MARGIN - 8.2
    rows = [
        (f"+{c['order_change_pct']:.0f}%", "fibre orders",
         f"other products +{c['other_products_change_pct']:.0f}%, so about {c['net_lift_pts']:.0f} points from the campaign", BLUE),
        (f"{c['upgrades_during']:.0f}", "upgrades", f"against {c['upgrades_before']:.0f} in the two months before", BLUE),
        (f"{c['mrr_change_pct']:+.1f}%", "new fibre revenue",
         f"discounts cost LKR {c['monthly_discount_given'] / 1e6:.2f}m a month", ORANGE),
        (f"{after:.0f}", f"orders in {month:%B}", f"back below the {before_avg:.0f} a month before the campaign", ORANGE),
    ]
    top, height, gap = 1.6, 1.08, 0.17
    for i, (value, label, note, colour) in enumerate(rows):
        y = top + i * (height + gap)
        card(slide, x, y, w, height)
        text(slide, x + 0.2, y + 0.12, 1.55, 0.8, value, size=28, bold=True, colour=colour, anchor=MSO_ANCHOR.MIDDLE)
        text(slide, x + 1.85, y + 0.14, w - 2.05, 0.82,
             [(label[0].upper() + label[1:], 14, True, INK), (note, 12, False, MUTED)], anchor=MSO_ANCHOR.MIDDLE)


def risk_slide(prs, f: dict, month: pd.Timestamp):
    scores = f["scores"]
    expected = scores["churn_probability"].sum()
    at_risk = (scores["churn_probability"] * scores["monthly_bill"]).sum()
    high = int(scores["risk_band"].eq("High").sum())
    east_now = f["eastern_collection"].iloc[-1]
    south_now = f["south_churn"].iloc[-1]
    slide = slide_frame(
        prs, 4, "Risks · December outlook",
        "Two risks: southern fibre, Eastern payments",
        f"Galle and Matara fibre churn has been {f['south_churn'].loc['2026-08-01':].min():.0f}-"
        f"{f['south_churn'].loc['2026-08-01':].max():.0f}% a month since August, against under 1% elsewhere. "
        f"Eastern collected {east_now:.0f}% on time in {month:%B}, against about "
        f"{f['other_collection'].iloc[-1]:.0f}% elsewhere. The churn model expects {expected:.0f} disconnections "
        f"in December, with LKR {at_risk / 1e6:.2f}m of monthly revenue at risk.")

    def line_chart(x, title, categories, first, second, names, value_format, minimum=None):
        data = CategoryChartData()
        data.categories = categories
        data.add_series(names[0], [round(v / 100, 4) for v in first], number_format=value_format)
        data.add_series(names[1], [round(v / 100, 4) for v in second], number_format=value_format)
        chart = slide.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(x), Inches(1.55), Inches(6.05),
                                       Inches(3.3), data).chart
        style_chart(chart, title, legend=True)
        quiet_axes(chart, value_format)
        if minimum is not None:   # a rate chart: start where the movement is visible
            chart.value_axis.minimum_scale = minimum
        line_series(chart.plots[0].series[0], ORANGE)
        line_series(chart.plots[0].series[1], GREY, width=1.75)
        return chart

    south, other = f["south_churn"], f["other_churn"]
    line_chart(MARGIN, "Fibre churn, % of lines a month", [f"{d:%b}" for d in south.index],
               south.tolist(), other.reindex(south.index).tolist(), ["Galle and Matara", "Rest of the country"],
               "0%")
    east, rest = f["eastern_collection"], f["other_collection"]
    line_chart(MARGIN + 6.05 + 0.2, "Bills paid by the due date", [f"{d:%b}" for d in east.index],
               east.tolist(), rest.reindex(east.index).tolist(), ["Eastern Province", "Other provinces"], "0%",
               minimum=0.6)

    width, gap, y = (CONTENT_W - 3 * 0.2) / 4, 0.2, 5.1
    cards = [
        ("Expected disconnections", f"{expected:.0f}", "in December, all regions"),
        ("Monthly revenue at risk", f"LKR {at_risk / 1e6:.2f}m", "chance of leaving x monthly bill"),
        ("Retention watchlist", f"{high:,} lines", "the riskiest 10%, in Power BI"),
    ]
    for i, (label, value, note) in enumerate(cards):
        stat_card(slide, MARGIN + i * (width + gap), y, width, 1.75, label, value, note, value_colour=ORANGE)
    x = MARGIN + 3 * (width + gap)
    card(slide, x, y, width, 1.75)
    text(slide, x + 0.2, y + 0.18, width - 0.4, 1.45, [
        ("Actions this month", 14, True, INK),
        (f"Retention calls to Galle and Matara fibre customers ({south_now:.0f}% churn in {month:%B}).", 12, False, INK),
        ("Eastern: chase September to November invoices.", 12, False, INK),
    ])


def build_monthly_pack(month: pd.Timestamp) -> Path:
    figures = gather(month)
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)
    prs.core_properties.title = f"Monthly sales review, {month:%B %Y}"
    # The default template names its own author as last editor; replace it.
    prs.core_properties.author = prs.core_properties.last_modified_by = "Sales analytics"
    headline_slide(prs, figures, month)
    hierarchy_slide(prs, figures, month)
    campaign_slide(prs, figures, month)
    risk_slide(prs, figures, month)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / f"monthly_review_{month:%Y-%m}.pptx"
    prs.save(path)
    export_pdf(path)
    return path


def export_pdf(path: Path) -> Path | None:
    """A PDF copy for reading on GitHub, if LibreOffice is installed."""
    soffice = shutil.which("soffice") or next(
        (str(p) for p in (Path("C:/Program Files/LibreOffice/program/soffice.exe"),) if p.is_file()), None)
    if soffice is None:
        print("LibreOffice not found: no PDF copy made.")
        return None
    subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(path.parent), str(path)],
                   check=True, capture_output=True, timeout=300)
    return path.with_suffix(".pdf")
