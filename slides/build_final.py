"""Build the final presentation deck: slides/UWI_final.pptx

Usage: ./run.sh slides/build_final.py
Every number on the slides was printed by the pipeline. Sources are noted next to each block:
eda/eda_results.md, eda/sensitivity.md, eda/ask_twice.json, queries/RESULTS_SQL.md, queries/RESULTS_MQL.md,
logs/ and the gold Parquet tables (queried here).
"""
import json

import duckdb
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_TICK_LABEL_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

OUT = "slides/UWI_final.pptx"
DATA = "data"
FOOTER = "Jiaguo Lin  ·  Urban Water Infrastructure Intelligence  ·  ADSP 32030 final project"

NAVY, BLUE, ICE, PALE = "0E2A47", "1F6F8B", "D6E6F0", "F3F7FA"
AMBER, INK, GREY, LINE, WHITE, GREEN = "E3A23B", "1A2733", "5B6B7A", "C9D6E0", "FFFFFF", "2E7D57"
CREAM = "FBEFD9"
HEAD, BODY, MONO = "Cambria", "Calibri", "Courier New"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
con = duckdb.connect()


def q(sql):
    return con.sql(sql).fetchall()


def rgb(h):
    return RGBColor.from_string(h)


# ---------- drawing helpers (same look as the check-in deck) ----------
def text(slide, x, y, w, h, runs, size=14, color=INK, font=BODY, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, spacing=None):
    """runs: a string, or a list of paragraphs; each paragraph a string or a list of (text, {opts})."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    paras = [runs] if isinstance(runs, str) else runs
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if spacing:
            p.space_after = Pt(spacing)
        for item in ([para] if isinstance(para, str) else para):
            t, o = (item, {}) if isinstance(item, str) else item
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = o.get("font", font)
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", False)
            f.color.rgb = rgb(o.get("color", color))
    return tb


def box(slide, x, y, w, h, fill=PALE, line=None, shape=MSO_SHAPE.RECTANGLE, dash=False, lw=1.0):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = 0.08
    if fill:
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(lw)
        if dash:
            s.line.dash_style = 4
    else:
        s.line.fill.background()
    st = s._element.find(qn("p:style"))
    if st is not None:
        s._element.remove(st)
    s.text_frame.text = ""
    return s


def arrow(slide, x1, y1, x2, y2, color=GREY):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(1.5)
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("h", "med")
    return c


def header(slide, kicker, title, n):
    text(slide, 0.6, 0.38, 12, 0.3, kicker.upper(), size=11, color=AMBER, bold=True)
    text(slide, 0.6, 0.66, 12.1, 0.75, title, size=27, color=NAVY, font=HEAD, bold=True)
    text(slide, 0.6, 7.05, 9, 0.25, FOOTER, size=9.5, color=GREY)
    text(slide, 11.73, 7.05, 1.0, 0.25, str(n), size=9.5, color=GREY, align=PP_ALIGN.RIGHT)


def table(slide, x, y, w, rows, col_w, size=11, head_fill=NAVY, row_h=0.36, aligns=None, highlight_rows=()):
    shp = slide.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w),
                                 Inches(row_h * len(rows)))
    tbl = shp.table
    style = tbl._tbl.tblPr.find(qn("a:tableStyleId"))
    if style is not None:
        style.text = "{5940675A-B579-460E-94D1-54222C63F5DA}"
    for j, cw in enumerate(col_w):
        tbl.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Inches(row_h)
        for j, val in enumerate(row):
            cell = tbl.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.08)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if i == 0:
                cell.fill.fore_color.rgb = rgb(head_fill)
            elif i in highlight_rows:
                cell.fill.fore_color.rgb = rgb(CREAM)
            else:
                cell.fill.fore_color.rgb = rgb(WHITE if i % 2 else PALE)
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = (aligns[j] if aligns else PP_ALIGN.LEFT)
            r = p.add_run()
            r.text = str(val)
            r.font.size = Pt(size)
            r.font.name = BODY
            r.font.bold = i == 0
            r.font.color.rgb = rgb(WHITE if i == 0 else INK)
    return tbl


def style_chart(chart, legend=False):
    chart.font.name = BODY
    chart.font.size = Pt(11)
    chart.font.color.rgb = rgb(GREY)
    chart.has_legend = legend
    if legend:
        chart.legend.position = XL_LEGEND_POSITION.TOP
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(11)
    va = chart.value_axis
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = rgb("E3EAF0")
    va.format.line.fill.background()
    va.tick_labels.font.size = Pt(10)
    ca = chart.category_axis
    ca.format.line.color.rgb = rgb(LINE)
    ca.tick_labels.font.size = Pt(11)
    ca.has_major_gridlines = False


def labels(plot, fmt="0", size=11):
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.show_value = True
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size = Pt(size)
    dl.font.color.rgb = rgb(INK)
    dl.number_format = fmt
    dl.number_format_is_linked = False


def notes(slide, s):
    slide.notes_slide.notes_text_frame.text = s


def new_slide(dark=False):
    s = prs.slides.add_slide(BLANK)
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = rgb(NAVY if dark else WHITE)
    return s


def code(slide, x, y, w, h, label, src, size=10.5):
    box(slide, x, y, w, h, fill=NAVY)
    text(slide, x + 0.2, y + 0.1, w - 0.3, 0.3, label, size=11, color=AMBER, bold=True)
    text(slide, x + 0.2, y + 0.45, w - 0.3, h - 0.5, src.split("\n"), size=size, color=ICE, font=MONO)


# ---------- numbers from the pipeline ----------
FACT = f"read_parquet('{DATA}/silver/fact_water_request/*/*.parquet', hive_partitioning = true)"
n_all = q(f"select count(*) from read_parquet('{DATA}/silver/request_nta/*/*.parquet')")[0][0]
n_water = q(f"select count(*) from {FACT}")[0][0]
assert (n_all, n_water) == (45_704_122, 1_753_618), (n_all, n_water)
# eda/eda_results.md, "Shape: all 311 vs water requests per year"
YEARS = [(2010, 2.090, 5.66), (2011, 2.011, 5.56), (2012, 1.837, 5.33), (2013, 1.888, 4.74), (2014, 2.157, 4.55),
         (2015, 2.323, 4.75), (2016, 2.409, 4.63), (2017, 2.509, 4.07), (2018, 2.760, 4.40), (2019, 2.631, 3.88),
         (2020, 2.942, 2.73), (2021, 3.221, 3.05), (2022, 3.170, 3.04), (2023, 3.225, 2.84), (2024, 3.457, 2.81),
         (2025, 3.655, 2.98)]
prio = q(f"""select ntaname, priority_score from read_parquet('{DATA}/gold/priority_v0/*.parquet')
             order by priority_score desc limit 3""")
assert [round(p[1], 1) for p in prio] == [80.2, 75.2, 74.4], prio
ask = json.load(open("eda/ask_twice.json"))
assert all(a["agree"] for a in ask), "ask_twice checks must agree before building the deck"

# =====================================================================================================
n = 0


def nxt():
    global n
    n += 1
    return n


# 1  Title
s = new_slide(dark=True)
nxt()
text(s, 0.8, 1.2, 11, 0.35, "ADSP 32030 Big Data Engineering  ·  Final project  ·  11 December 2026",
     size=13, color=AMBER, bold=True)
text(s, 0.8, 1.85, 11.5, 1.9, "Urban Water Infrastructure Intelligence", size=48, color=WHITE, font=HEAD, bold=True)
text(s, 0.8, 3.85, 10.8, 1.0,
     "Where should NYC's Department of Environmental Protection inspect first? "
     "16 years of 311 requests, rain from three gauges, and a daily cloud pipeline that keeps the answer current",
     size=19, color=ICE)
text(s, 0.8, 5.2, 6, 0.4, "Jiaguo Lin", size=18, color=WHITE, bold=True)
x = 0.8
for c in ["Spark on Dataproc", "Structured Streaming", "Parquet + DuckDB", "MongoDB Atlas", "Google Cloud"]:
    w = 0.25 + 0.105 * len(c)
    box(s, x, 5.9, w, 0.42, fill=None, line="5E7A96", shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x, 5.9, w, 0.42, c, size=12, color=ICE, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    x += w + 0.18

# 2  Business problem
s = new_slide()
header(s, "Business problem", "DEP has limited crews. Which neighbourhoods first?", nxt())
cards = [("Who", "NYC Department of Environmental Protection (DEP): the planners who send water and sewer "
                 "inspection crews"),
         ("Why it matters", "Leaks, sewer backups and flooding damage homes and erode trust in tap water. Today "
                            "each 311 ticket is handled alone, so patterns across tickets go unseen"),
         ("What changes", "A short, defensible list of neighbourhoods and blocks for proactive inspection, "
                          "updated daily, instead of reacting ticket by ticket")]
for i, (t, d) in enumerate(cards):
    x = 0.6 + i * 4.1
    box(s, x, 1.6, 3.9, 2.55, fill=PALE)
    text(s, x + 0.25, 1.8, 3.4, 2.3, [[(t, {"bold": True, "size": 18, "color": NAVY, "font": HEAD})],
                                      [(d, {"size": 13.5})]], color=INK, spacing=8)
# eda/eda_results.md: water requests per year
text(s, 0.6, 4.45, 7.3, 0.4, "The load is large and rising", size=15, color=INK, bold=True)
text(s, 0.6, 4.9, 7.3, 1.6, [
    [("1.75 M", {"bold": True, "color": AMBER, "size": 24, "font": HEAD}),
     ("  water and sewer requests since 2010", {})],
    [("80,405 in 2020 → 108,861 in 2025 → 118,177 in 2026 by 9 Nov", {})],
    [("The hard part: busy areas file more 311 requests about everything, so raw counts point at busy "
      "places, not at broken pipes.", {"color": GREY, "size": 12.5})]], size=14, color=INK, spacing=6)
box(s, 8.2, 4.45, 4.53, 2.3, fill=NAVY)
text(s, 8.45, 4.6, 4.1, 2.1, [[("Question", {"bold": True, "color": AMBER, "size": 13})],
                              [("Which neighbourhoods should DEP inspect first, once complaints are normalised "
                                "by each area's overall 311 use, and how does the list change as new "
                                "requests and storms arrive?", {"size": 15})]], color=WHITE, spacing=6)

# 3  Data sources
s = new_slide()
header(s, "Data sources", "Six public sources, 45.7 M rows, plus a daily feed of changes", nxt())
rows = [["Source", "Size or rate", "How it is obtained"],
        ["NYC 311 requests 2010–2019 and 2020–today (NYC Open Data)",
         f"{n_all / 1e6:.1f} M rows, 31.3 GB CSV", "SODA API, 203 monthly pulls, each row count checked"],
        ["311 daily changes (same API)", "about 3,000 new or changed water requests a day (3,064 on 6 Dec)",
         "Cloud Run poller, :updated_at > saved watermark"],
        ["2020 Neighbourhood Tabulation Areas (NYC DCP)", "262 polygons", "SODA API, GeoJSON"],
        ["DEP fire hydrants", "109,725 points", "SODA API"],
        ["DEP catch basins", "154,212 points", "SODA API"],
        ["NOAA GHCN-Daily rainfall", "3 gauges: Central Park, JFK, LaGuardia", "NOAA bulk files, daily"]]
table(s, 0.6, 1.55, 12.13, rows, [5.0, 3.45, 3.68], size=12.5, row_h=0.47, highlight_rows=(1, 2))
box(s, 0.6, 5.0, 5.95, 1.75, fill=PALE)
text(s, 0.85, 5.12, 5.5, 1.6, [[("Big-data rule: met twice", {"bold": True, "color": NAVY, "size": 15})],
                               [("Volume: 31.3 GB of CSV, about 106 GB as a pandas DataFrame (estimated), "
                                 "far beyond a laptop's memory.", {})],
                               [("Streaming: the daily change feed runs through Spark Structured Streaming.",
                                 {})]], size=12.5, color=INK, spacing=4)
box(s, 6.78, 5.0, 5.95, 1.75, fill=PALE)
text(s, 7.03, 5.12, 5.5, 1.6, [[("Right to use", {"bold": True, "color": NAVY, "size": 15})],
                               [("NYC Open Data is public and free under the city's Open Data Law; NOAA data is "
                                 "US-government public domain. No accounts or keys are needed to read either. "
                                 "The data is not in the repo: the README says where it comes from.", {})]],
     size=12.5, color=INK, spacing=4)

# 4  Challenges
s = new_slide()
header(s, "Data challenges", "What made the data hard, and how each problem was handled", nxt())
rows = [["Challenge", "How it was handled"],
        ["45.7 M rows will not fit in a laptop's memory", "Spark on Dataproc; typed Parquet, zstd, by year: "
                                                         "31.3 GB CSV → 3.0 GB"],
        ["Spark misread Socrata's doubled quotes", "escape='\"' and every count cross-checked with DuckDB"],
        ["Two 311 datasets; categories change over the years",
         "one rule table: 145 complaint type × descriptor pairs → 10 categories and a severity"],
        ["Timestamps shifted by UTC conversion", "stored as NYC wall-clock (TIMESTAMP_NTZ), so days are local"],
        ["Records are revised after they are filed", "keep the latest version per unique_key; the stream upserts "
                                                     "by _id"],
        ["Bad close dates: closed before created, years later", "close_flag; only valid closures count for "
                                                                "close times"],
        ["One rain gauge ended in Aug 2025", "GHCN-Daily, 3 gauges; each NTA uses its nearest gauge"],
        ["Atlas free tier: 512 MB, 32 MB sort memory", "2020 onward only, slim documents; split queries by "
                                                       "partition key"]]
table(s, 0.6, 1.55, 12.13, rows, [5.2, 6.93], size=12.5, row_h=0.56)

# 5  Architecture
s = new_slide()
header(s, "Architecture", "Five layers, from public APIs to a served answer", nxt())
layers = [("1  Sources", "NYC 311 (SODA API)  ·  NTA polygons, hydrants, catch basins  ·  NOAA rain", ICE, NAVY),
          ("2  Daily loop", "03:00 UTC Cloud Scheduler → Cloud Run poller → landing JSON in GCS  →  "
                            "03:30 UTC ephemeral Dataproc: Spark Structured Streaming", BLUE, WHITE),
          ("3  Data lake (GCS)", "bronze → silver → gold Parquet  ·  rebuilt by Dataproc uwi-batch, 3 nodes, "
                                 "about 7 minutes", NAVY, WHITE),
          ("4  Serving", "MongoDB Atlas: water_requests (since 2020, 2dsphere)  ·  nta  ·  "
                         "nta_daily_live (live windows and alerts)", GREEN, WHITE),
          ("5  Analysis", "DuckDB SQL (EDA, Q1–Q5)  ·  MQL (Q6, Q7)  ·  ask it twice  →  conclusions", ICE, NAVY)]
for i, (t, d, f, c) in enumerate(layers):
    y = 1.55 + i * 1.0
    box(s, 0.6, y, 9.4, 0.78, fill=f, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, 0.85, y, 2.3, 0.78, t, size=14, color=c, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 3.1, y, 6.8, 0.78, d, size=12, color=c, anchor=MSO_ANCHOR.MIDDLE)
    if i:
        arrow(s, 5.3, y - 0.21, 5.3, y - 0.01)
box(s, 10.3, 1.55, 2.43, 4.78, fill=CREAM)
text(s, 10.5, 1.7, 2.1, 4.6, [[("Security and cost", {"bold": True, "color": NAVY, "size": 14})],
                              [("MongoDB URI only in Secret Manager", {})],
                              [("Cloud NAT: one static IP, the only cloud address on the Atlas list", {})],
                              [("Clusters exist only while a workflow runs", {})],
                              [("$10 budget alert; free tiers and credits only", {})]],
     size=12, color=INK, spacing=8)
text(s, 0.6, 6.5, 12.1, 0.4, "Full diagram in the README (Mermaid).  Everything runs from the repo: "
     "bash cloud/deploy.sh all, then gcloud dataproc workflow-templates instantiate uwi-batch",
     size=11, color=GREY)

# 6  Why these tools
s = new_slide()
header(s, "Tool choices", "Each tool has one job, chosen for its access pattern", nxt())
tools = [("Spark on Dataproc", "Transform", "45.7 M rows and ~106 GB in memory: scale out, not up. "
                                         "Ephemeral 3-node cluster, about 7 minutes, then deleted."),
         ("Spark Structured Streaming", "Keep it live", "Daily changes, 1-day event-time windows, 2-day "
                                                        "watermark, dedupe by unique_key, alerts."),
         ("Parquet + DuckDB", "Analyse", "Columnar scans over the full history; SQL queries in 0.1–0.2 s "
                                         "on a laptop."),
         ("MongoDB Atlas", "Serve", "One document per request: upsert by _id from the stream, 2dsphere "
                                    "geo queries, window functions in MQL."),
         ("Cloud Run + Scheduler", "Ingest", "A small container polls the API daily; no server to keep "
                                             "running.")]
for i, (t, role, d) in enumerate(tools):
    y = 1.55 + i * 1.02
    box(s, 0.6, y, 12.13, 0.88, fill=PALE if i % 2 == 0 else WHITE, line=LINE)
    text(s, 0.85, y, 3.4, 0.88, t, size=15, color=NAVY, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    box(s, 4.3, y + 0.24, 1.45, 0.4, fill=AMBER, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, 4.3, y + 0.24, 1.45, 0.4, role, size=12, color=WHITE, bold=True, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, 6.0, y, 6.5, 0.88, d, size=13, color=INK, anchor=MSO_ANCHOR.MIDDLE)
text(s, 0.6, 6.7, 12.1, 0.3, "Rule of thumb: scan many rows → Parquet; look up, upsert or search near a point → "
     "Atlas.", size=12, color=GREY)

# 7  EDA shape
s = new_slide()
header(s, "EDA · shape", "Water volume is flat, but its share of 311 has halved", nxt())
cd = CategoryChartData()
cd.categories = [str(y) if i == 0 else str(y)[2:] for i, (y, a, p) in enumerate(YEARS)]
cd.add_series("Water share of all 311 (%)", [p for y, a, p in YEARS])
gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(0.6), Inches(1.55), Inches(7.4), Inches(4.0), cd)
ch = gf.chart
style_chart(ch)
ch.has_title = True
ch.chart_title.text_frame.text = "Water requests as % of all 311 requests, 2010–2025"
run = ch.chart_title.text_frame.paragraphs[0].runs[0]
run.font.size, run.font.bold, run.font.color.rgb = Pt(13), True, rgb(INK)
ser = ch.plots[0].series[0]
ser.format.line.color.rgb = rgb(BLUE)
ser.format.line.width = Pt(2.5)
ser.smooth = False
ser.marker.format.fill.solid()
ser.marker.format.fill.fore_color.rgb = rgb(BLUE)
ser.marker.format.line.color.rgb = rgb(BLUE)
for idx in (0, len(YEARS) - 1):
    dl = ser.points[idx].data_label
    dl.has_text_frame = False
    dl.show_value = True
    dl.position = XL_LABEL_POSITION.ABOVE
    dl.font.size, dl.font.bold, dl.font.color.rgb = Pt(12), True, rgb(NAVY)
ch.value_axis.minimum_scale = 0
ch.value_axis.maximum_scale = 6.5
ch.value_axis.tick_labels.number_format = '0"%"'
ch.value_axis.tick_labels.number_format_is_linked = False
text(s, 0.6, 5.75, 7.4, 1.0, [[("All 311 grew from 2.1 M to 3.7 M a year; water stayed at 80–122 k. ", {}),
                               ("Design decision: ", {"bold": True, "color": NAVY}),
                               ("rank by water requests per 1,000 of all 311 requests in the same area and month.",
                                {})]], size=13, color=INK)
box(s, 8.35, 1.55, 4.38, 5.2, fill=PALE)
text(s, 8.6, 1.7, 3.9, 5.0, [[("Shape", {"bold": True, "color": NAVY, "size": 16, "font": HEAD})],
                             [(f"{n_all:,}", {"bold": True, "size": 20}), (" 311 requests", {})],
                             [(f"{n_water:,}", {"bold": True, "size": 20}), (" water and sewer requests", {})],
                             [("10 categories; hydrants are the largest (598 k closed requests)", {})],
                             [("262 NTAs; 97.7 % of water requests fall inside one", {})],
                             [("Seasonal: hydrant requests in July average about 8× February (eda/figures)", {})]],
     size=13, color=INK, spacing=9)

# 8  EDA quality and outliers
s = new_slide()
header(s, "EDA · quality", "Missing values and outliers, and what each rule removes", nxt())
qual = [["Check (1.75 M water requests)", "Result", "Handling"],
        ["Duplicate unique_key (all 45.7 M)", "0", "keep latest version"],
        ["No coordinates", "2.28 %", "city totals only"],
        ["Not inside any NTA", "2.30 %", "left out of NTA ranking"],
        ["No ZIP code", "1.73 %", "not needed (NTA from point)"],
        ["Still open", "0.80 %", "close_flag = open"],
        ["Closed more than a year later", "0.63 %", "left out of close times"],
        ["Closed before it was created", "0.06 %", "left out of close times"],
        ["Earliest closed_date", "2005-07-18", "flagged, not trusted"]]
table(s, 0.6, 1.55, 6.3, qual, [3.0, 1.2, 2.1], size=12, row_h=0.47,
      aligns=[PP_ALIGN.LEFT, PP_ALIGN.RIGHT, PP_ALIGN.LEFT])
# eda/eda_results.md, "Hours to close by category"
cats = [("sewer backup", 2.4, 8.9), ("supply failure", 1.8, 98.5), ("hydrant", 4.1, 212.4), ("leak", 7.8, 365.9),
        ("water quality", 23.1, 570.0), ("drainage asset", 28.1, 1252.0)]
cd = CategoryChartData()
cd.categories = [c for c, a, b in cats]
cd.add_series("Median hours", [a for c, a, b in cats])
cd.add_series("90th percentile hours", [b for c, a, b in cats])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(7.2), Inches(1.85), Inches(5.53), Inches(3.9), cd)
ch = gf.chart
style_chart(ch, legend=True)
ch.plots[0].gap_width = 60
for sr, col in zip(ch.plots[0].series, [BLUE, AMBER]):
    sr.format.fill.solid()
    sr.format.fill.fore_color.rgb = rgb(col)
labels(ch.plots[0], fmt="#,##0.0", size=10)
ch.value_axis.visible = False
ch.value_axis.tick_label_position = XL_TICK_LABEL_POSITION.NONE
ch.value_axis.has_major_gridlines = False
ch.category_axis.reverse_order = True
text(s, 7.2, 1.5, 5.5, 0.35, "Hours to close, valid closures only", size=13, color=INK, bold=True)
text(s, 7.2, 5.85, 5.53, 0.9, [[("Very long tails ", {"bold": True, "color": NAVY}),
                               ("(hydrant p99 = 2,487 h). The score uses the median and a percentile rank, "
                                "never the mean.", {})]], size=12.5, color=INK)

# 9  EDA rain
s = new_slide()
header(s, "EDA · what surprised me", "Heavy rain brings 4× the storm complaints, for two days", nxt())
cd = CategoryChartData()
cd.categories = ["Same day", "Next day", "Two days later"]
cd.add_series("Dry day (4,035 days)", (71.1, 78.7, 88.8))
cd.add_series("Some rain (1,906)", (102.7, 101.5, 88.4))
cd.add_series("Heavy rain ≥ 1 in (230)", (312.1, 188.0, 120.4))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.6), Inches(1.55), Inches(7.7), Inches(4.9), cd)
ch = gf.chart
style_chart(ch, legend=True)
ch.plots[0].gap_width = 70
ch.plots[0].overlap = -5
for sr, col in zip(ch.plots[0].series, ["A9BCCB", "5D93B0", NAVY]):
    sr.format.fill.solid()
    sr.format.fill.fore_color.rgb = rgb(col)
labels(ch.plots[0])
text(s, 0.6, 6.5, 7.7, 0.3, "Storm-related requests per day (flooding, sewer backup, drainage), city-wide, "
     "2010 – Nov 2026, Central Park gauge", size=10.5, color=GREY)
box(s, 8.65, 1.55, 4.08, 2.2, fill=NAVY)
text(s, 8.9, 1.7, 3.6, 2.0, [[("29 September 2023", {"bold": True, "color": AMBER, "size": 13})],
                             [("5.48 in", {"bold": True, "size": 34, "font": HEAD})],
                             [("at Central Park, 8.05 in at JFK", {"size": 13})],
                             [("storm requests 112 → 4,318", {"bold": True, "size": 17})]],
     size=14, color=WHITE, spacing=2)
text(s, 8.65, 4.05, 4.08, 2.7, [[("Shaped the design", {"bold": True, "color": NAVY, "size": 15})],
                                [("Rain sensitivity is one of the five priority signals.", {})],
                                [("Each NTA is judged by its nearest gauge, not Central Park alone.", {})],
                                [("The stream keeps a 2-day watermark, because complaints keep arriving for "
                                  "two days after a storm.", {})]], size=12.5, color=INK, spacing=6)

# 10  Q1 normalised
s = new_slide()
header(s, "Query Q1", "Normalising by all 311 reshuffles the ranking", nxt())
top = [("Todt Hill–Emerson Hill", "SI", 85.8, 46), ("Oakwood–Richmondtown", "SI", 83.9, 91),
       ("Jamaica Estates–Holliswood", "QN", 81.9, 73), ("Cambria Heights", "QN", 81.5, 98),
       ("New Dorp–Midland Beach", "SI", 80.1, 38), ("Laurelton", "QN", 80.1, 72),
       ("Great Kills–Eltingville", "SI", 73.8, 7), ("Rosedale", "QN", 72.7, 84),
       ("Westerleigh–Castleton Cnrs", "SI", 72.6, 55), ("Bay Terrace–Clearview", "QN", 72.1, 161)]
cd = CategoryChartData()
cd.categories = [f"{nm} ({b})  ·  raw #{r}" for nm, b, v, r in reversed(top)]
cd.add_series("Water requests per 1,000 311 requests", [v for nm, b, v, r in reversed(top)])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.6), Inches(1.55), Inches(7.6), Inches(5.25), cd)
ch = gf.chart
style_chart(ch)
ch.value_axis.visible = False
ch.value_axis.tick_label_position = XL_TICK_LABEL_POSITION.NONE
ch.value_axis.has_major_gridlines = False
ch.plots[0].gap_width = 45
ser = ch.plots[0].series[0]
ser.format.fill.solid()
ser.format.fill.fore_color.rgb = rgb(BLUE)
for i, (nm, b, v, r) in enumerate(reversed(top)):
    if r > 90:
        pt = ser.points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = rgb(AMBER)
labels(ch.plots[0], fmt="0.0")
ch.category_axis.tick_labels.font.size = Pt(11.5)
text(s, 8.6, 1.6, 4.1, 0.4, "Water requests per 1,000 311 requests, since 2020", size=12, color=GREY)
text(s, 8.6, 2.1, 4.1, 2.6, [[("Raw counts reward busy places. ", {"bold": True, "color": NAVY}),
                             ("Per 1,000 311 requests, Staten Island and eastern Queens lead.", {})],
                            [("Todt Hill #46 → #1, Oakwood #91 → #2, Bay Terrace #161 → #10 (amber: outside the "
                              "raw top 90).", {})]], size=14, color=INK, spacing=10)
code(s, 8.6, 4.55, 4.13, 2.25, "SQL · window ranks over a join", """rank() over (order by water desc)
  as rank_raw,
rank() over (order by 1000.0 * water
  / all_311 desc) as rank_normalised
-- gold.baseline_nta_month ⋈ dim_nta""", size=10.5)

# 11  Q2 repeats
s = new_slide()
header(s, "Query Q2 · repeat detection", "The same problem comes back to the same block", nxt())
code(s, 0.6, 1.55, 5.6, 2.55, "SQL · gaps and islands (DuckDB, 0.2 s)", """lag(created_date) over (partition by
    cell_id, category order by created_date)
-- repeat: same category, same 0.001° cell
--         (~100 m), gap <= 90 days
sum(case when gap_days <= 90 then 0 else 1 end)
  over (partition by cell_id, category
        order by created_date) as chain_no""", size=11)
text(s, 0.6, 4.4, 5.6, 1.7, [[("49 % ", {"bold": True, "color": AMBER, "size": 22, "font": HEAD}),
                              ("of water requests in the last 12 months were repeats.", {})],
                             [("Hydrants 69 %, supply failure 49 %, leaks 42 %, sewer backup 37 %.",
                               {"color": GREY, "size": 12.5})]], size=14, color=INK, spacing=4)
rows = [["Neighbourhood", "Category", "Requests", "Span"],
        ["Pomonok (QN)", "hydrant", "661", "Dec 2022 – Oct 2026"],
        ["Madison (BK)", "sewer backup", "208", "Jun – Oct 2026"],
        ["Washington Heights N (MN)", "hydrant", "162", "Jun 2025 – Sep 2026"],
        ["Soundview (BX)", "hydrant", "124", "Apr – Sep 2026"],
        ["East Harlem N (MN)", "water quality", "95", "Sep – Nov 2025"],
        ["Inwood (MN)", "water quality", "93", "Aug 2024 – Oct 2026"]]
text(s, 6.5, 1.55, 6.2, 0.35, "Longest chains still active in the last 12 months", size=13, color=INK, bold=True)
table(s, 6.5, 1.95, 6.23, rows, [2.35, 1.4, 0.95, 1.53], size=12, row_h=0.48, highlight_rows=(2,),
      aligns=[PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.RIGHT, PP_ALIGN.LEFT])
text(s, 6.5, 5.5, 6.23, 1.2, [[("Checked twice: ", {"bold": True, "color": NAVY}),
                              ("MongoDB $setWindowFields (Q6) matches Spark on 122,776 requests; repeats "
                               "60,626 vs 60,627, one record re-categorised by NYC after the snapshot.", {})]],
     size=12.5, color=INK)

# 12  Q3 rain + Q7 geo
s = new_slide()
header(s, "Queries Q3 and Q7", "Rain response by nearest gauge, and a geo check in Atlas", nxt())
rows = [["Neighbourhood", "Gauge", "Heavy-rain day", "Dry day", "Ratio"],
        ["Gravesend (West), BK", "JFK", "3.64", "0.417", "8.7×"],
        ["Flatbush (West), BK", "Central Park", "2.52", "0.315", "8.0×"],
        ["Borough Park, BK", "Central Park", "4.02", "0.542", "7.4×"],
        ["Springfield Gdns (S), QN", "JFK", "3.12", "0.426", "7.3×"],
        ["New Dorp–Midland Beach, SI", "Central Park", "5.17", "0.736", "7.0×"],
        ["Howard Beach, QN", "JFK", "4.72", "0.686", "6.9×"]]
text(s, 0.6, 1.55, 7.2, 0.35, "Q3 · storm requests per day, per NTA (DuckDB, 0.1 s)", size=13, color=INK,
     bold=True)
table(s, 0.6, 1.95, 7.2, rows, [2.75, 1.4, 1.2, 0.95, 0.9], size=12, row_h=0.47,
      aligns=[PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT])
text(s, 0.6, 5.4, 7.2, 1.3, [[("Joins three sources: ", {"bold": True, "color": NAVY}),
                             ("311 requests × NTA → nearest gauge × daily rain, on a dense NTA × day grid with "
                              "zero-filled counts. Low-lying southern Brooklyn, south-east Queens and the "
                              "Staten Island shore react most.", {})]], size=12.5, color=INK)
code(s, 8.1, 1.55, 4.63, 2.6, "MQL · Q7 $geoNear (Atlas, 2dsphere)", """{$geoNear: {near: {type: "Point",
   coordinates: [-73.8105, 40.7305]},
   distanceField: "dist_m",
   maxDistance: 150, spherical: true}},
{$group: {_id: "$category",
          requests: {$sum: 1}}}""", size=11)
text(s, 8.1, 4.35, 4.63, 2.4, [[("Within 150 m of the Pomonok hot spot, ", {}),
                               ("160 of 167", {"bold": True}),
                               (" requests are hydrant complaints, almost none are sewer or flooding.", {})],
                              [("Hydrant repeats look like an operations problem (opened or tampered hydrants), "
                                "not failing pipes.", {"color": GREY})]], size=12.5, color=INK, spacing=6)

# 13  Checked twice + performance
s = new_slide()
header(s, "Correctness and performance", "Every key number is computed twice", nxt())
rows = [["Check", "Engines", "Result"],
        ["Water requests by category, top 10 NTAs, close times", "DuckDB SQL vs MongoDB MQL", "agree (3 of 3)"],
        ["Priority score, 197 residential NTAs (Q4)", "Spark vs DuckDB SQL", "identical"],
        ["Repeat detection, 122,776 requests (Q6)", "Spark vs MQL $setWindowFields", "1 revised record"],
        ["2023 storm, day by day (Q5)", "Streaming replay vs batch", "diff = 0"],
        ["Requests within 150 m of a hot spot (Q7)", "MQL $geoNear vs SQL haversine", "agree"]]
table(s, 0.6, 1.55, 12.13, rows, [5.4, 3.9, 2.83], size=12.5, row_h=0.5)
text(s, 0.6, 4.75, 5.9, 0.35, "Mismatches found real bugs", size=14, color=NAVY, bold=True)
text(s, 0.6, 5.15, 5.9, 1.7, [["pandas stored missing NTAs as NaN in Atlas; NaN passes {$ne: null}"],
                             ["rounding before ranking in the priority score"],
                             ["5,524 records NYC revised after the snapshot"]], size=12.5, color=INK, spacing=4)
text(s, 6.83, 4.75, 5.9, 0.35, "Performance", size=14, color=NAVY, bold=True)
text(s, 6.83, 5.15, 5.9, 1.7, [["Parquet, zstd, partitioned by year: 31.3 GB → 3.0 GB"],
                              ["DuckDB queries over the Parquet layers: 0.1–0.2 s"],
                              ["Full rebuild on a 3-node Dataproc cluster: about 7 minutes"],
                              ["Atlas: project early and split by partition key to stay under 32 MB"]],
     size=12.5, color=INK, spacing=4)

# 14  Findings: tiers
s = new_slide()
header(s, "Findings", "Two neighbourhoods first, three next, the rest a watch list", nxt())
# eda/sensitivity.md: share of 2,000 random weight sets in which each NTA stays in the top 10
tiers = [("Todt Hill–Emerson Hill (SI)", 98.6, 1), ("Marine Park–Mill Basin (BK)", 85.9, 1),
         ("Springfield Gdns N–Rochdale (QN)", 72.4, 2), ("Canarsie (BK)", 70.3, 2), ("Madison (BK)", 68.9, 2),
         ("Bushwick (East) (BK)", 53.7, 3), ("Jamaica Estates (QN)", 52.5, 3), ("Park Slope (BK)", 52.5, 3),
         ("Howard Beach (QN)", 48.4, 3), ("Rosedale (QN)", 46.4, 3)]
cd = CategoryChartData()
cd.categories = [t for t, v, k in reversed(tiers)]
cd.add_series("In the top 10 (% of 2,000 weight sets)", [v for t, v, k in reversed(tiers)])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.6), Inches(1.55), Inches(7.6), Inches(5.0), cd)
ch = gf.chart
style_chart(ch)
ch.value_axis.visible = False
ch.value_axis.tick_label_position = XL_TICK_LABEL_POSITION.NONE
ch.value_axis.has_major_gridlines = False
ch.value_axis.maximum_scale = 115
ch.plots[0].gap_width = 40
ser = ch.plots[0].series[0]
for i, (t, v, k) in enumerate(reversed(tiers)):
    pt = ser.points[i]
    pt.format.fill.solid()
    pt.format.fill.fore_color.rgb = rgb({1: NAVY, 2: BLUE, 3: "A9BCCB"}[k])
labels(ch.plots[0], fmt='0"%"')
text(s, 0.6, 6.6, 7.6, 0.3, "Share of 2,000 random weight sets in which each NTA stays in the top 10",
     size=10.5, color=GREY)
for i, (t, d, f) in enumerate([("Tier 1 · inspect now", "Todt Hill and Marine Park: top 10 under 99 % and 86 % "
                                                       "of weightings", NAVY),
                               ("Tier 2 · next", "Springfield Gardens N, Canarsie, Madison: about 70 %. In "
                                                 "Madison, start with one block of repeated sewer backups", BLUE),
                               ("Watch list", "Places 6–10 trade with 11–15 about half the time: no strict "
                                              "order", "A9BCCB")]):
    y = 1.6 + i * 1.7
    box(s, 8.55, y, 0.12, 1.45, fill=f)
    text(s, 8.85, y, 3.9, 1.5, [[(t, {"bold": True, "color": NAVY, "size": 15})], [(d, {"size": 12.5})]],
         color=INK, spacing=4)

# 15  Conclusions
s = new_slide(dark=True)
nxt()
text(s, 0.6, 0.38, 12, 0.3, "CONCLUSIONS", size=11, color=AMBER, bold=True)
text(s, 0.6, 0.66, 12.1, 0.75, "What DEP should do with this", size=27, color=WHITE, font=HEAD, bold=True)
recs = [("Inspect by tier, not by raw counts", "Normalising is what drives the ranking: without the rate signal "
                                               "only 3 of the 10 stay."),
        ("Send crews to chains, not single tickets", "One Madison block filed 208 sewer backups in four months."),
        ("Route hydrants separately", "69 % of hydrant complaints in the last year are repeats, and they cluster: an operations "
                                      "problem, not pipes."),
        ("Watch the rain-sensitive south", "Southern Brooklyn and south-east Queens get 7–9× their dry-day "
                                           "level after heavy rain."),
        ("Let the pipeline keep the list current", "Every day the cloud loop adds new and changed requests to "
                                                   "Atlas and raises alerts.")]
for i, (t, d) in enumerate(recs):
    y = 1.6 + i * 0.95
    box(s, 0.6, y + 0.08, 0.42, 0.42, fill=AMBER, shape=MSO_SHAPE.OVAL)
    text(s, 0.6, y + 0.08, 0.42, 0.42, str(i + 1), size=14, color=NAVY, bold=True, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, 1.25, y, 6.6, 0.9, [[(t, {"bold": True, "size": 15, "color": WHITE})], [(d, {"size": 12})]],
         color=ICE)
text(s, 8.4, 1.6, 4.3, 0.35, "Limits and next steps", size=14, color=AMBER, bold=True)
text(s, 8.4, 2.05, 4.3, 4.6, [["311 measures reports, not failures; join DEP work orders next."],
                              ["Three gauges for a whole city; radar rainfall would sharpen the rain signal."],
                              ["Weights are a judgement call; fit them to next quarter's severe complaints."],
                              ["Not built yet: a dashboard, Claude over the MongoDB MCP server, Atlas Search."]],
     size=12.5, color=ICE, spacing=10)
text(s, 11.73, 7.05, 1.0, 0.25, str(n), size=9.5, color="8DA4BA", align=PP_ALIGN.RIGHT)

prs.save(OUT)
print("wrote", OUT, "with", len(prs.slides), "slides")
