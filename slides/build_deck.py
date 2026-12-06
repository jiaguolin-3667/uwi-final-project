"""Build the Week 8 check-in deck: slides/UWI_checkin.pptx

Usage: ./run.sh slides/build_deck.py
Every number on the slides was produced by the pipeline (logs/, eda/eda_results.md, eda/ask_twice.json,
data/gold, data/stream); the ones that change when the pipeline is re-run are queried here from Parquet.
"""
import json

import duckdb
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

OUT = "slides/UWI_checkin.pptx"
DATA = "data"

NAVY, BLUE, ICE, PALE = "0E2A47", "1F6F8B", "D6E6F0", "F3F7FA"
AMBER, INK, GREY, LINE, WHITE, GREEN = "E3A23B", "1A2733", "5B6B7A", "C9D6E0", "FFFFFF", "2E7D57"
HEAD, BODY, MONO = "Cambria", "Calibri", "Courier New"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
con = duckdb.connect()


def q(sql):
    return con.sql(sql).fetchall()


def rgb(h):
    return RGBColor.from_string(h)


# ---------- drawing helpers ----------
def text(slide, x, y, w, h, runs, size=14, color=INK, font=BODY, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, spacing=None, name=None):
    """runs: a string, or a list of paragraphs; each paragraph a string or a list of (text, {opts})."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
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
        for t, o in ([(para, {})] if isinstance(para, str) else para):
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = o.get("font", font)
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", False)
            f.color.rgb = rgb(o.get("color", color))
    return tb


def box(slide, x, y, w, h, fill=PALE, line=None, shape=MSO_SHAPE.RECTANGLE, dash=False, lw=1.0, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        s.name = name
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
            s.line.dash_style = 4  # dash
    else:
        s.line.fill.background()
    st = s._element.find(qn("p:style"))
    if st is not None:
        s._element.remove(st)
    s.text_frame.text = ""
    return s


def arrow(slide, x1, y1, x2, y2, color=GREY, dash=False):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(1.5)
    if dash:
        c.line.dash_style = 4
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("h", "med")
    return c


def header(slide, kicker, title, n):
    text(slide, 0.6, 0.38, 12, 0.3, kicker.upper(), size=11, color=AMBER, bold=True)
    text(slide, 0.6, 0.66, 12.1, 0.75, title, size=27, color=NAVY, font=HEAD, bold=True)
    text(slide, 0.6, 7.05, 9, 0.25, "Jiaguo Lin  ·  Urban Water Infrastructure Intelligence  ·  Week 8 check-in",
         size=9.5, color=GREY)
    text(slide, 11.73, 7.05, 1.0, 0.25, str(n), size=9.5, color=GREY, align=PP_ALIGN.RIGHT)


def table(slide, x, y, w, rows, col_w, size=11, head_fill=NAVY, row_h=0.36, bold_first_col=False,
          aligns=None, highlight_rows=()):
    shp = slide.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w),
                                 Inches(row_h * len(rows)))
    tbl = shp.table
    tblPr = tbl._tbl.tblPr
    style = tblPr.find(qn("a:tableStyleId"))
    if style is not None:  # plain style: no banding from the default theme style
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
                cell.fill.fore_color.rgb = rgb("FBEFD9")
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
            r.font.bold = i == 0 or (bold_first_col and j == 0)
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


def notes(slide, s):
    slide.notes_slide.notes_text_frame.text = s


def new_slide(dark=False):
    s = prs.slides.add_slide(BLANK)
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = rgb(NAVY if dark else WHITE)
    return s


# ---------- numbers from the pipeline ----------
FACT = f"read_parquet('{DATA}/silver/fact_water_request/*/*.parquet', hive_partitioning = true)"
n_all = q(f"select count(*) from read_parquet('{DATA}/silver/request_nta/*/*.parquet')")[0][0]
n_water, nta_pct = q(f"select count(*), 100.0 * count(nta2020) / count(*) from {FACT}")[0]
last_created = q(f"select max(created_date) from {FACT}")[0][0]
per_year = q(f"""select year(month) y, sum(water_requests), round(100.0 * sum(water_requests) / sum(all_requests), 2)
                 from read_parquet('{DATA}/gold/baseline_nta_month/*.parquet') group by 1 order by 1""")
storm = q(f"""with s as (select *, row_number() over (partition by day, nta2020, category order by batch_id desc) rn
                         from read_parquet('{DATA}/stream/nta_daily/*.parquet')
                         where day between '2023-09-27' and '2023-10-01')
              select day, sum(requests) filter (where category in ('flooding','sewer_backup','drainage_asset')),
                     count_if(alert) from s where rn = 1 group by 1 order by 1""")
batch = dict(q(f"""select created_date::date, count(*) from {FACT}
                   where created_date >= '2023-09-27' and created_date < '2023-10-02' and nta2020 is not null
                   and category in ('flooding','sewer_backup','drainage_asset') group by 1"""))
rain = dict(q(f"select day, precip_in from read_parquet('{DATA}/gold/weather_daily/*.parquet') "
              f"where day between '2023-09-27' and '2023-10-01'"))
prio = q(f"""select ntaname, boroname, water_12m, water_per_1k_311, repeat_share, rain_ratio, priority_score
             from read_parquet('{DATA}/gold/priority_v0/*.parquet') order by priority_score desc limit 5""")
n_prio = q(f"select count(*) from read_parquet('{DATA}/gold/priority_v0/*.parquet')")[0][0]
ask = json.load(open("eda/ask_twice.json"))
assert all(a["agree"] for a in ask), "ask_twice checks must agree before building the deck"
assert all(batch[d] == s for d, s, _ in storm), "streaming replay no longer matches batch"
storm_29 = [s for d, s, _ in storm if str(d) == "2023-09-29"][0]
storm_28 = [s for d, s, _ in storm if str(d) == "2023-09-28"][0]

# =====================================================================================================
# 1  Title
s = new_slide(dark=True)
text(s, 0.8, 1.2, 11, 0.35, "ADSP 32030 Big Data Engineering  ·  Final project check-in  ·  17 November 2026",
     size=13, color=AMBER, bold=True)
text(s, 0.8, 1.85, 11.5, 1.9, "Urban Water Infrastructure Intelligence", size=48, color=WHITE, font=HEAD, bold=True)
text(s, 0.8, 3.55, 10.5, 1.0,
     "Ranking NYC neighbourhoods for DEP water and sewer maintenance from 16 years of 311 requests, "
     "daily live updates and hourly rainfall", size=19, color=ICE)
text(s, 0.8, 5.1, 6, 0.4, "Jiaguo Lin", size=18, color=WHITE, bold=True)
chips = ["Spark", "Structured Streaming", "Parquet + DuckDB", "MongoDB Atlas"]
x = 0.8
for c in chips:
    w = 0.25 + 0.105 * len(c)
    box(s, x, 5.85, w, 0.42, fill=None, line="5E7A96", shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x, 5.85, w, 0.42, c, size=12, color=ICE, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    x += w + 0.18
notes(s, "Project: which NYC neighbourhoods should DEP inspect first for water and sewer problems. "
         "This check-in shows the data model, the pipeline that is already running on the full 311 history, "
         "the first two findings, and what is left before 11 December.")

# 2  Where it stands
s = new_slide()
header(s, "Status", "The pipeline runs end to end on the full history", 2)
cards = [
    (f"{n_all / 1e6:.1f}M", "311 requests, 2010 to " + last_created.strftime("%-d %b %Y"),
     "31.3 GB raw CSV in 203 monthly API pulls, each row count checked against the API"),
    (f"{n_water / 1e6:.2f}M", "DEP water and sewer requests",
     f"{nta_pct:.1f}% placed in one of 262 neighbourhoods (NTA 2020) by point-in-polygon"),
    ("4.6×", "storm complaints on heavy-rain days",
     "Flooding, sewer backup and catch-basin requests on days with ≥ 1 in of rain vs dry days"),
    ("0", "differences, streaming vs batch",
     "Replaying the 29 Sep 2023 storm through Structured Streaming gives the batch counts, day by day"),
]
for i, (big, label, sub) in enumerate(cards):
    x = 0.6 + i * 3.08
    box(s, x, 1.75, 2.88, 3.35, fill=PALE, name=f"card{i}")
    text(s, x + 0.25, 1.95, 2.4, 1.0, big, size=46, color=NAVY if i != 2 else AMBER, font=HEAD, bold=True)
    text(s, x + 0.25, 3.0, 2.4, 0.65, label, size=15, color=INK, bold=True)
    text(s, x + 0.25, 3.7, 2.4, 1.3, sub, size=12, color=GREY)
box(s, 0.6, 5.45, 12.13, 1.2, fill=NAVY)
text(s, 0.9, 5.45, 11.6, 1.2, [[("Question  ", {"bold": True, "color": AMBER}),
                               ("Which neighbourhoods should DEP inspect first, once complaint volume is "
                                "normalised for how much each area uses 311, and how does that change as new "
                                "requests and storms arrive?", {"color": WHITE})]],
     size=16, anchor=MSO_ANCHOR.MIDDLE)
notes(s, "Four numbers that are all produced by code that has run. 45.7 million rows is all 311 requests, not only "
         "water: they are the denominator for normalising. The streaming check is the strongest evidence that the "
         "stream logic is right: it reproduces the batch answer.")

# 3  Architecture
s = new_slide()
header(s, "What is built", "Architecture: a batch medallion pipeline and a streaming path", 3)
text(s, 0.6, 1.5, 4, 0.3, "BATCH  ·  full history", size=11, color=BLUE, bold=True)
row1 = [("Socrata SODA API", "203 monthly CSV pulls, count-checked"), ("Raw CSV", "31.3 GB"),
        ("Spark  bronze", "typed Parquet, 3.0 GB"), ("Spark  silver", "fact + dims, 452 MB"),
        ("Spark  gold", "NTA × month, rain, priority"), ("DuckDB", "EDA and SQL")]
bw, gap, y1 = 1.78, 0.29, 1.85
for i, (t, sub) in enumerate(row1):
    x = 0.6 + i * (bw + gap)
    box(s, x, y1, bw, 0.95, fill=NAVY if i in (2, 3, 4) else ICE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    dark = i in (2, 3, 4)
    text(s, x + 0.1, y1 + 0.1, bw - 0.2, 0.75, [[(t, {"bold": True, "size": 13})], [(sub, {"size": 10.5})]],
         color=WHITE if dark else NAVY, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    if i:
        arrow(s, x - gap + 0.02, y1 + 0.475, x - 0.02, y1 + 0.475)
text(s, 0.6, 2.92, 12.1, 0.3, "Joined in silver and gold:  NTA 2020 polygons (262)  ·  DEP hydrants (109,725)  ·  "
     "catch basins (154,212)  ·  NOAA Central Park hourly precipitation", size=11, color=GREY)

text(s, 0.6, 3.45, 4, 0.3, "STREAMING  ·  daily changes", size=11, color=BLUE, bold=True)
y2 = 3.8
row2 = [(0.6, 1.78, "Poller", "SODA :updated_at > watermark, or storm replay", ICE),
        (2.67, 1.78, "Landing folder", "one JSON file per poll / hour", ICE),
        (4.74, 2.4, "Spark Structured Streaming", "dedupe, categorise, NTA lookup, 1-day windows", NAVY)]
for x, w, t, sub, f in row2:
    box(s, x, y2, w, 0.95, fill=f, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x + 0.1, y2 + 0.1, w - 0.2, 0.75, [[(t, {"bold": True, "size": 13})], [(sub, {"size": 10.5})]],
         color=WHITE if f == NAVY else NAVY, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
arrow(s, 2.4, y2 + 0.475, 2.65, y2 + 0.475)
arrow(s, 4.47, y2 + 0.475, 4.72, y2 + 0.475)
# outputs of the stream
box(s, 7.45, 3.62, 2.2, 0.55, fill=ICE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
text(s, 7.45, 3.62, 2.2, 0.55, [[("Parquet  ", {"bold": True}), ("stream tables", {})]], size=12, color=NAVY,
     align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
box(s, 7.45, 4.4, 3.6, 0.55, fill=GREEN, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
text(s, 7.45, 4.4, 3.6, 0.55, [[("MongoDB Atlas  ", {"bold": True}), ("M0", {})]], size=12, color=WHITE,
     align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
arrow(s, 7.16, 4.15, 7.43, 3.9)
arrow(s, 7.16, 4.4, 7.43, 4.67)
# gold -> Atlas (batch load)
gx = 0.6 + 4 * (bw + gap) + bw / 2
arrow(s, 10.45, y1 + 0.97, 10.45, 4.38)
text(s, 10.6, 3.55, 2.3, 0.5, "mongo/load.py: 690,674 requests\nsince 2020 + 262 NTA docs", size=10, color=GREY)
# Next
text(s, 0.6, 5.3, 6, 0.3, "NEXT  ·  by 11 December", size=11, color=AMBER, bold=True)
nxt = [("Cloud Run + Scheduler", "poller runs daily after the 02:37 UTC refresh"),
       ("Dataproc", "same Spark jobs on GCP"),
       ("Streamlit dashboard", "map, weight sliders, live alerts"),
       ("Claude + MongoDB MCP", "questions answered from Atlas"),
       ("Atlas Search", "search descriptors and resolutions")]
for i, (t, sub) in enumerate(nxt):
    x = 0.6 + i * 2.47
    box(s, x, 5.65, 2.3, 1.05, fill=None, line=AMBER, dash=True, lw=1.25, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x + 0.12, 5.7, 2.06, 0.95, [[(t, {"bold": True, "size": 12.5})], [(sub, {"size": 10.5})]],
         color=INK, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
notes(s, "Solid boxes are built and have run on the full data. Navy boxes are Spark jobs. "
         "The batch path rebuilds history; the streaming path keeps it current from the daily refresh of the "
         "311 dataset. Dashed boxes are the remaining work.")

# 4  Data model
s = new_slide()
header(s, "Data model", "One request fact table, NTA × time aggregates, one live table", 4)
dm = [["Table", "Grain: one row per", "Key", "Rows", "What it answers"],
      ["bronze.service_requests", "311 request, any agency", "unique_key", f"{n_all:,}", "Full typed history, by year"],
      ["silver.request_nta", "311 request", "unique_key", f"{n_all:,}", "All-311 denominator per NTA"],
      ["silver.fact_water_request", "DEP water / sewer request (latest version)", "unique_key", f"{n_water:,}",
       "What, where, how severe, how fast closed"],
      ["silver.dim_nta", "2020 neighbourhood (NTA)", "nta2020", "262", "Name, type, area, hydrants, catch basins"],
      ["silver.dim_descriptor", "complaint type × descriptor", "both", "145", "Category and severity (15 rules)"],
      ["gold.baseline_nta_month", "NTA × month", "nta2020, month", "51,284", "Water requests per 1,000 311"],
      ["gold.water_nta_month", "NTA × month × category", "nta2020, month, category", "288,464",
       "Volume, repeats, severe, median close time"],
      ["gold.weather_daily", "day", "day", "5,015", "Rain total, heavy-rain flag (≥ 1 in)"],
      ["gold.rain_response_nta", "NTA", "nta2020", "257", "Storm requests: heavy-rain vs dry day"],
      ["gold.priority_v0", "residential NTA", "nta2020", f"{n_prio}", "Ranked priority score"],
      ["stream.nta_daily", "day × NTA × category window", "day, nta2020, category", "live",
       "Spikes vs the area's daily average"]]
table(s, 0.6, 1.5, 12.13, dm, [2.65, 3.05, 2.15, 1.18, 3.1], size=11.5, row_h=0.4,
      aligns=[PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.RIGHT, PP_ALIGN.LEFT], highlight_rows=(3,))
text(s, 0.6, 6.42, 12.1, 0.5,
     [[("Star shape: ", {"bold": True}),
       ("the fact table joins dim_nta on nta2020 and dim_descriptor on (complaint type, descriptor); every gold "
        "table is keyed by nta2020 plus a time grain, so the dashboard joins them on one key. "
        "Repeat = same category, same ~100 m grid cell, within 90 days.", {})]], size=11.5, color=GREY)
notes(s, "The fact table is the centre. The all-311 request table exists only to normalise: an NTA with lots of "
         "311 activity of every kind will also have many water calls. Gold tables are small and keyed by NTA "
         "plus time, which is what the ranking and the dashboard need.")

# 5  Two stores
s = new_slide()
header(s, "Data model · stores", "Two stores, each doing what it is good at", 5)
box(s, 0.6, 1.55, 3.9, 4.0, fill=PALE)
text(s, 0.85, 1.75, 3.45, 4.8, [
    [("Parquet + Spark / DuckDB", {"bold": True, "size": 17, "color": NAVY, "font": HEAD})],
    [("Full 2010–2026 history, zstd, partitioned by year (3.5 GB)", {})],
    [("Scans and aggregates over 45.7M rows: normalisation, repeats, rain joins", {})],
    [("DuckDB answers EDA queries on a laptop in seconds", {})],
    [("Timestamps stored as NYC wall-clock (TIMESTAMP_NTZ) so day boundaries are local", {})]],
     size=13, color=INK, spacing=9)
box(s, 4.7, 1.55, 3.9, 4.0, fill=PALE)
text(s, 4.95, 1.75, 3.45, 4.8, [
    [("MongoDB Atlas (M0 free)", {"bold": True, "size": 17, "color": GREEN, "font": HEAD})],
    [("water_requests: 690,674 documents since 2020, _id = unique_key", {})],
    [("The stream upserts by _id, so a changed request replaces its document", {})],
    [("Indexes: 2dsphere on location, (nta2020, created), (category, created)", {})],
    [("nta: 262 documents with priority components", {})],
    [("241 MB data, 62 MB on disk: inside the 512 MB limit", {})]],
     size=13, color=INK, spacing=9)
box(s, 0.6, 5.75, 8.0, 0.9, fill="FBEFD9")
text(s, 0.85, 5.75, 7.6, 0.9, [[("Rule of thumb  ", {"bold": True, "color": NAVY}),
                               ("scan many rows → Parquet;  look up, upsert or search near a point → Atlas", {})]],
     size=13, color=INK, anchor=MSO_ANCHOR.MIDDLE)
box(s, 8.8, 1.55, 3.93, 5.1, fill=NAVY)
text(s, 9.05, 1.7, 3.5, 0.35, "water_requests  ·  one real document", size=11.5, color=AMBER, bold=True)
doc = """{
  "_id": 59456162,
  "created": "2023-09-29 09:03:42",
  "closed":  "2023-09-30 07:40:00",
  "hours_to_close": 22.61,
  "close_flag": "ok",
  "category": "flooding",
  "severity": 3,
  "complaint_type": "Sewer Maintenance",
  "descriptor": "Flooding on Street",
  "status": "Closed",
  "borough": "BROOKLYN",
  "zip": "11229",
  "nta2020": "BK1502",
  "location": { "type": "Point",
    "coordinates": [-73.9562, 40.6012] }
}"""
text(s, 9.05, 2.1, 3.6, 4.4, doc.split("\n"), size=10.5, color=ICE, font=MONO)
notes(s, "Parquet is the analytical store: cheap columnar scans of the whole history. Atlas is the serving store for "
         "per-request documents: geo queries, upserts from the stream, and later the MCP server. The free tier "
         "is 512 MB, so Atlas keeps 2020 onward with slim documents; the full history stays in Parquet.")

# 6  EDA shape and quality
s = new_slide()
header(s, "Early EDA", "Water volume is steady, but its share of 311 has halved", 6)
cd = CategoryChartData()
yrs = [r for r in per_year if r[0] <= 2025]
cd.categories = [str(r[0])[2:] if i else str(r[0]) for i, r in enumerate(yrs)]
cd.add_series("Water share of all 311 (%)", [float(r[2]) for r in yrs])
gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(0.6), Inches(1.75), Inches(6.4), Inches(3.6), cd)
ch = gf.chart
style_chart(ch)
ch.has_title = True
ch.chart_title.text_frame.text = "Water requests as % of all 311 requests, 2010–2025"
ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(13)
ch.chart_title.text_frame.paragraphs[0].runs[0].font.bold = True
ch.chart_title.text_frame.paragraphs[0].runs[0].font.color.rgb = rgb(INK)
ser = ch.plots[0].series[0]
ser.format.line.color.rgb = rgb(BLUE)
ser.format.line.width = Pt(2.5)
ser.smooth = False
ser.marker.format.fill.solid()
ser.marker.format.fill.fore_color.rgb = rgb(BLUE)
ser.marker.format.line.color.rgb = rgb(BLUE)
for idx in (0, len(yrs) - 1):
    dl = ser.points[idx].data_label
    dl.has_text_frame = False
    dl.show_value = True
    dl.position = XL_LABEL_POSITION.ABOVE
    dl.font.size = Pt(12)
    dl.font.bold = True
    dl.font.color.rgb = rgb(NAVY)
ch.value_axis.minimum_scale = 0
ch.value_axis.maximum_scale = 6.5
ch.value_axis.tick_labels.number_format = '0"%"'
ch.value_axis.tick_labels.number_format_is_linked = False
vols = [r[1] for r in yrs]
text(s, 0.6, 5.55, 6.4, 1.2, [
    [("Volume held at ", {}), (f"{min(vols) / 1e3:.0f}–{max(vols) / 1e3:.0f}k water requests a year", {"bold": True}),
     (" while all 311 grew from 2.1M to 3.7M. Raw counts follow 311 usage, so the ranking divides by "
      "all 311 requests in the same NTA and month.", {})]], size=13, color=INK)
qual = [["Check", "Result", "Handling"],
        ["Duplicate unique_key", "0 of 45.7M", "keep latest version"],
        ["No coordinates", "2.28%", "kept in city totals, no NTA"],
        ["Outside every NTA", "2.30%", "left out of NTA ranking"],
        ["Still open", "0.80%", "close_flag = open"],
        ["Closed > 1 year later", "0.63%", "left out of close times"],
        ["Closed before created", "0.06%", "left out of close times"],
        ["Earliest closed_date", "2005-07-18", "flagged, not trusted"]]
text(s, 7.35, 1.75, 5.4, 0.35, "Data quality, 1.75M water requests", size=13, color=INK, bold=True)
table(s, 7.35, 2.15, 5.38, qual, [1.95, 1.08, 2.35], size=11, row_h=0.37,
      aligns=[PP_ALIGN.LEFT, PP_ALIGN.RIGHT, PP_ALIGN.LEFT])
box(s, 7.35, 5.3, 5.38, 1.45, fill="FBEFD9")
text(s, 7.55, 5.38, 5.0, 1.3, [
    [("Fixed along the way", {"bold": True, "color": NAVY})],
    [("Spark read Socrata's doubled quotes with a backslash escape and misparsed rows; set escape='\"' and "
      "cross-checked counts with DuckDB.", {})],
    [("Timestamps were stored as UTC, shifting every day boundary by 4–5 h; now NYC wall-clock.", {})]],
     size=11, color=INK, spacing=3)
notes(s, f"The water share of 311 (in NTAs) fell from {yrs[0][2]:.1f}% to {yrs[-1][2]:.1f}% while water volume stayed flat. That is why raw "
         "counts are misleading and the ranking normalises by all 311. The quality table shows how much is "
         "lost at each rule; the two fixes in the yellow box changed results (the rain ratio moved from 3.95 to "
         "4.6 after the timestamp fix).")

# 7  Finding 1
s = new_slide()
header(s, "Finding 1", "Normalising by all 311 reshuffles the ranking", 7)
top = [("Todt Hill–Emerson Hill", "SI", 85.8, 46), ("Oakwood–Richmondtown", "SI", 83.9, 91),
       ("Jamaica Estates–Holliswood", "QN", 81.9, 73), ("Cambria Heights", "QN", 81.5, 98),
       ("New Dorp–Midland Beach", "SI", 80.1, 38), ("Laurelton", "QN", 80.1, 72),
       ("Great Kills–Eltingville", "SI", 73.8, 7), ("Rosedale", "QN", 72.7, 84),
       ("Westerleigh–Castleton Cnrs", "SI", 72.6, 55), ("Bay Terrace–Clearview", "QN", 72.1, 161)]
cd = CategoryChartData()
cd.categories = [f"{n} ({b})  ·  raw #{r}" for n, b, v, r in reversed(top)]
cd.add_series("Water requests per 1,000 311 requests", [v for n, b, v, r in reversed(top)])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.6), Inches(1.6), Inches(7.6), Inches(5.2), cd)
ch = gf.chart
style_chart(ch)
ch.has_title = False
ch.value_axis.visible = False
ch.value_axis.has_major_gridlines = False
ch.plots[0].gap_width = 45
ser = ch.plots[0].series[0]
ser.format.fill.solid()
ser.format.fill.fore_color.rgb = rgb(BLUE)
for i, (n, b, v, r) in enumerate(reversed(top)):
    if r > 90:
        pt = ser.points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = rgb(AMBER)
pl = ch.plots[0]
pl.has_data_labels = True
pl.data_labels.show_value = True
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
pl.data_labels.font.size = Pt(11)
pl.data_labels.font.color.rgb = rgb(INK)
pl.data_labels.number_format = "0.0"
pl.data_labels.number_format_is_linked = False
ch.category_axis.tick_labels.font.size = Pt(11.5)
text(s, 8.6, 1.75, 4.1, 0.4, "Water requests per 1,000 311 requests, 2020 to Nov 2026", size=12, color=GREY)
text(s, 8.6, 2.3, 4.1, 4.4, [
    [("Raw counts reward busy places. ", {"bold": True, "color": NAVY}),
     ("Per 1,000 311 requests, Staten Island and south-east Queens lead the city.", {})],
    [("Cambria Heights moves from #98 to #4, Bay Terrace from #161 to #10, Oakwood from #91 to #2 "
      "(amber bars).", {})],
    [("Only NTAs with at least 5,000 311 requests since 2020. Most leaders are low-density, mostly "
      "residential areas; why is still open: next, compare with hydrant and catch-basin counts.",
      {"color": GREY, "size": 12})]], size=14, color=INK, spacing=12)
notes(s, "Water requests per 1,000 of all 311 requests in the same neighbourhood, 2020 onward. The label shows "
         "where each area would rank on raw counts. Three of the top ten are outside the raw top 90.")

# 8  Finding 2
s = new_slide()
header(s, "Finding 2", "Heavy rain brings 4.6× the storm complaints, for two days", 8)
cd = CategoryChartData()
cd.categories = ["Same day", "Next day", "Two days later"]
cd.add_series("Dry day (3,097 days)", (68.0, 75.6, 84.4))
cd.add_series("Some rain (1,753)", (104.5, 101.3, 89.2))
cd.add_series("Heavy rain ≥ 1 in (165)", (310.6, 177.9, 114.4))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.6), Inches(1.6), Inches(7.7), Inches(5.2), cd)
ch = gf.chart
style_chart(ch, legend=True)
ch.plots[0].gap_width = 70
ch.plots[0].overlap = -5
for ser, col in zip(ch.plots[0].series, ["A9BCCB", "5D93B0", NAVY]):
    ser.format.fill.solid()
    ser.format.fill.fore_color.rgb = rgb(col)
pl = ch.plots[0]
pl.has_data_labels = True
pl.data_labels.show_value = True
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
pl.data_labels.font.size = Pt(11)
pl.data_labels.font.color.rgb = rgb(INK)
pl.data_labels.number_format = "0"
pl.data_labels.number_format_is_linked = False
ch.value_axis.tick_labels.font.size = Pt(10)
text(s, 0.6, 6.75, 7.7, 0.3, "Storm-related requests per day (flooding, sewer backup, drainage), city-wide, "
     "2010 – Aug 2025", size=10.5, color=GREY)
box(s, 8.65, 1.6, 4.08, 2.25, fill=NAVY)
text(s, 8.9, 1.75, 3.6, 2.4, [
    [("29 September 2023", {"bold": True, "color": AMBER, "size": 13})],
    [(f"{rain[__import__('datetime').date(2023, 9, 29)]:.2f} in", {"bold": True, "size": 34, "font": HEAD})],
    [("of rain at Central Park", {"size": 13})],
    [(f"storm requests {storm_28:,} → {storm_29:,}", {"bold": True, "size": 17})]],
     size=14, color=WHITE, spacing=2)
text(s, 8.65, 4.2, 4.08, 2.3, [
    [("Most rain-sensitive NTAs", {"bold": True, "color": NAVY})],
    [("heavy-rain day vs dry day, storm requests", {"color": GREY, "size": 11.5})],
    [("Flatbush (West)–Ditmas Park   8.2×", {})],
    [("Gravesend (West)   8.1×", {})],
    [("Borough Park   7.5×", {})],
    [("New Dorp–Midland Beach   7.1×", {})]], size=13.5, color=INK, spacing=4)
notes(s, "Days are classified by the Central Park daily total. On a heavy-rain day the city gets 310 storm requests "
         "against 68 on a dry day, 4.6 times. The next day is still 2.6 times. This is why the priority score has "
         "a rain-sensitivity component and why the stream recomputes daily windows.")

# 9  Priority v0
s = new_slide()
header(s, "First result", "Priority score v0: five signals, one ranked list", 9)
text(s, 0.6, 1.55, 4.4, 0.35, "Weights (percentile of each signal)", size=13, color=INK, bold=True)
weights = [("Water per 1,000 311", 35), ("Repeat share", 25), ("Severe share", 20), ("Slow to close", 10),
           ("Rain sensitivity", 10)]
for i, (lab, w) in enumerate(weights):
    y = 2.05 + i * 0.62
    text(s, 0.6, y, 2.0, 0.45, lab, size=12.5, color=INK, anchor=MSO_ANCHOR.MIDDLE)
    box(s, 2.65, y + 0.08, 1.9 * w / 35, 0.3, fill=BLUE if i else NAVY)
    text(s, 2.75 + 1.9 * w / 35, y, 0.6, 0.45, f"{w}%", size=12, color=INK, bold=True, anchor=MSO_ANCHOR.MIDDLE)
text(s, 0.6, 5.3, 4.3, 1.5,
     f"Last 12 months, {n_prio} residential NTAs. Parks, cemeteries and airports are left out: a handful of "
     "requests a year put them in the top 10 by chance.", size=11.5, color=GREY)
rows = [["Neighbourhood", "Water req.", "Per 1k 311", "Repeat", "Rain ×", "Score"]]
short = {"Todt Hill-Emerson Hill-Lighthouse Hill-Manor Heights": "Todt Hill–Emerson Hill",
         "Marine Park-Mill Basin-Bergen Beach": "Marine Park–Mill Basin",
         "Springfield Gardens (North)-Rochdale Village": "Springfield Gdns N–Rochdale"}
bor = {"Staten Island": "SI", "Brooklyn": "BK", "Queens": "QN", "Manhattan": "MN", "Bronx": "BX"}
for n, b, w12, p1k, rep, rr, sc in prio:
    rows.append([f"{short.get(n, n)} ({bor[b]})", f"{w12:,}", f"{p1k:.1f}", f"{rep:.0%}", f"{rr:.1f}", f"{sc:.1f}"])
table(s, 5.3, 1.55, 7.43, rows, [3.0, 0.95, 1.0, 0.8, 0.78, 0.9], size=12.5, row_h=0.5,
      aligns=[PP_ALIGN.LEFT] + [PP_ALIGN.RIGHT] * 5)
text(s, 5.3, 4.75, 7.43, 2.0, [
    [("Reading it: ", {"bold": True, "color": NAVY}),
     ("Todt Hill leads on rate (108 per 1,000); Madison and Park Slope get there with "
      "high repeat shares (59%, 58%), which point to an asset that keeps failing at the same spot.", {})],
    [("Weights are set by hand for now. Next: a sensitivity check and sliders in the dashboard.",
      {"color": GREY})]], size=13, color=INK, spacing=8)
notes(s, "This is a first, transparent score: each signal is turned into a percentile among residential NTAs and "
         "combined with fixed weights. It is not validated yet; there is no ground-truth list of DEP repairs, so "
         "the plan is to show how sensitive the top 10 is to the weights.")

# 10  Streaming
s = new_slide()
header(s, "Streaming", "Replaying a storm through the stream gives the batch answer", 10)
steps = [("Poll", "SODA rows with :updated_at after the saved watermark (live), or one file per hour of an old "
                  "storm (replay)"),
         ("Read", "readStream.json on the landing folder, maxFilesPerTrigger = 1 to imitate arrival"),
         ("Upsert", "foreachBatch keeps the newest version per unique_key → Parquet + Atlas (by _id)"),
         ("Window", "1-day event-time windows per NTA and category, 2-day watermark, update mode"),
         ("Alert", "a day with ≥ 3 requests and ≥ 3× the NTA's daily average for that category")]
for i, (t, d) in enumerate(steps):
    y = 1.6 + i * 1.0
    c = box(s, 0.6, y + 0.05, 0.5, 0.5, fill=NAVY, shape=MSO_SHAPE.OVAL)
    text(s, 0.6, y + 0.05, 0.5, 0.5, str(i + 1), size=15, color=WHITE, bold=True, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, 1.3, y, 4.6, 0.95, [[(t, {"bold": True, "color": NAVY, "size": 14})], [(d, {"size": 12})]],
         color=INK)
rows = [["Day (2023)", "Rain (in)", "Batch", "Stream", "Alerts"]]
for d, st, al in storm:
    rows.append([d.strftime("%-d %b"), f"{rain[d]:.2f}", f"{batch[d]:,}", f"{st:,}", f"{al}"])
text(s, 6.4, 1.55, 6.3, 0.35, "Storm requests per day, replayed hour by hour", size=13, color=INK, bold=True)
table(s, 6.4, 1.95, 6.33, rows, [1.5, 1.2, 1.2, 1.2, 1.23], size=13, row_h=0.46, highlight_rows=(3,),
      aligns=[PP_ALIGN.LEFT] + [PP_ALIGN.RIGHT] * 4)
box(s, 6.4, 5.0, 6.33, 1.3, fill=PALE)
text(s, 6.65, 5.1, 5.9, 1.15, [
    [("Live mode, 10 Nov 2026", {"bold": True, "color": NAVY})],
    [("The daily refresh changed 2,631 water requests. The stream upserted them into Atlas: "
      "690,674 documents before and after, no duplicates. A second poll returns 0.", {})]],
     size=12.5, color=INK, spacing=4)
notes(s, "Replay sends the 27 September to 1 October 2023 requests in one file per hour. The final window counts "
         "equal the batch counts exactly. On the storm day 349 NTA-category windows crossed the alert rule. "
         "In live mode the same job runs once a day with Trigger.AvailableNow.")

# 11  Ask it twice
s = new_slide()
header(s, "Ask it twice", "DuckDB SQL over Parquet and MQL over Atlas give the same numbers", 11)
names = {"Water requests by category since 2020": "Water requests by category, since 2020",
         "Top 10 NTAs by water requests in 2025": "Top 10 NTAs by water requests, 2025",
         "Mean hours to close by category since 2020 (valid closures)": "Mean hours to close by category"}
rows = [["Check", "SQL total", "MQL total", "Rows", "Result"]]
for a in ask:
    fmt = "{:,.0f}" if a["sql_total"] > 5000 else "{:,.2f}"
    rows.append([names.get(a["check"], a["check"]), fmt.format(a["sql_total"]), fmt.format(a["mql_total"]),
                 str(a["rows"]), "agree" if a["agree"] else "DIFFER"])
table(s, 0.6, 1.55, 12.13, rows, [5.2, 2.0, 2.0, 1.2, 1.73], size=13, row_h=0.45,
      aligns=[PP_ALIGN.LEFT, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT, PP_ALIGN.RIGHT, PP_ALIGN.CENTER])
sql = """select nta2020, count(*) as n
from fact_water_request
where created_date >= '2025-01-01'
  and created_date <  '2026-01-01'
  and nta2020 is not null
group by 1
order by n desc, nta2020
limit 10"""
mql = """db.water_requests.aggregate([
 {$match: {created: {$gte: ISODate("2025-01-01"),
                     $lt:  ISODate("2026-01-01")},
           nta2020: {$ne: null}}},
 {$group: {_id: "$nta2020", n: {$sum: 1}}},
 {$sort:  {n: -1, _id: 1}},
 {$limit: 10}])"""
for x, w, lab, code in [(0.6, 5.0, "SQL  ·  DuckDB", sql), (5.8, 6.93, "MQL  ·  MongoDB Atlas", mql)]:
    box(s, x, 3.6, w, 2.35, fill=NAVY)
    text(s, x + 0.2, 3.68, w - 0.3, 0.3, lab, size=11, color=AMBER, bold=True)
    text(s, x + 0.2, 4.0, w - 0.3, 1.9, code.split("\n"), size=10.5, color=ICE, font=MONO)
box(s, 0.6, 6.1, 12.13, 0.75, fill="FBEFD9")
text(s, 0.85, 6.1, 11.7, 0.75, [[("It caught a real bug.  ", {"bold": True, "color": NAVY}),
                                 ("The first run differed on the top 10: 8,103 documents stored a missing NTA as "
                                  "NaN, which passes {$ne: null}. Fixed in the loader and in Atlas.", {})]],
     size=12.5, color=INK, anchor=MSO_ANCHOR.MIDDLE)
notes(s, "Three numbers computed twice, from two stores and two query languages. Totals and every row agree. "
         "The first run disagreed on one row, which led to a loader bug: pandas turned missing strings into NaN, "
         "and MongoDB stored them. Now every field is cleaned before insert.")

# 12  What isn't working + plan
s = new_slide(dark=True)
text(s, 0.6, 0.38, 12, 0.3, "WHAT IS LEFT", size=11, color=AMBER, bold=True)
text(s, 0.6, 0.66, 12.1, 0.75, "What isn't working yet, and the plan to 11 December", size=27, color=WHITE,
     font=HEAD, bold=True)
issues = [("Rain data stops on 25 Aug 2025", "NOAA LCD Central Park only; one gauge for five boroughs. "
                                             "Add recent NWS observations and JFK / LaGuardia."),
          ("Live windows count updates too", "Changed records reach back to 2020. Count only the first time a "
                                             "unique_key is seen, and drop windows behind the watermark."),
          ("Weights are hand-set", "No ground truth for DEP repairs. Show how stable the top 10 is "
                                   "when weights move."),
          ("Everything runs on a laptop", "local[*] with an 8 GB driver on 45.7M rows. "
                                          "Move the jobs and the poller to GCP."),
          ("Atlas free tier is 512 MB", "Atlas holds 2020 onward (241 MB); the full history stays in Parquet.")]
text(s, 0.6, 1.55, 6, 0.3, "Not working / open", size=13, color=AMBER, bold=True)
for i, (t, d) in enumerate(issues):
    y = 1.95 + i * 0.97
    text(s, 0.6, y, 6.0, 0.9, [[(t, {"bold": True, "size": 14, "color": WHITE})], [(d, {"size": 11.5})]],
         color=ICE)
plan = [("17 Nov", "Poller on Cloud Run + Cloud Scheduler (free tier); live dedupe fix; recent rain source"),
        ("24 Nov", "Spark jobs on Dataproc within course credits (no billing upgrade); stream refreshes "
                   "the priority score"),
        ("1 Dec", "Streamlit: map, weight sliders, live alerts. Claude + MongoDB MCP server; Atlas Search"),
        ("8 Dec", "README with architecture diagram, GitHub repo with no secrets, 10-minute recording"),
        ("11 Dec", "Submit")]
text(s, 7.1, 1.55, 5.6, 0.3, "Plan", size=13, color=AMBER, bold=True)
ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(7.25), Inches(2.1), Inches(7.25), Inches(6.2))
ln.line.color.rgb = rgb("5E7A96")
ln.line.width = Pt(1.5)
for i, (d, t) in enumerate(plan):
    y = 1.95 + i * 0.97
    box(s, 7.12, y + 0.07, 0.26, 0.26, fill=AMBER if i == 4 else ICE, shape=MSO_SHAPE.OVAL)
    text(s, 7.6, y, 5.1, 0.9, [[(d, {"bold": True, "size": 14, "color": WHITE})], [(t, {"size": 11.5})]],
         color=ICE)
text(s, 11.73, 7.05, 1.0, 0.25, "12", size=9.5, color="8DA4BA", align=PP_ALIGN.RIGHT)
notes(s, "The biggest data gap is rain: the NOAA hourly file ends in August 2025. The biggest logic gap is that "
         "live windows count updated records as if they were new. Both are fixed in the first week. "
         "Cloud runs stay on free tiers and course credits.")

prs.save(OUT)
print("wrote", OUT, "with", len(prs.slides), "slides")
