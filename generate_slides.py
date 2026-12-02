# -*- coding: utf-8 -*-

import os
import json
import subprocess
from dotenv import load_dotenv
from google import genai

# ---------------------------------------------------------
# 1. AYARLAR VE API İSTEMCİLERİ
# ---------------------------------------------------------
load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise RuntimeError("Missing env vars. Ensure GEMINI_API_KEY is set in .env")

client = genai.Client(api_key=GEMINI_API_KEY)
CHAT_MODEL = "models/gemini-2.5-flash"

# ---------------------------------------------------------
# 2. KÜME VE SLAYT İÇERİĞİ ÜRETİMİ (İNGİLİZCE PROMPT & RAG'SIZ)
# ---------------------------------------------------------
def load_clusters():
    try:
        with open("report.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return [
            {"cluster_id": 0, "population": 23, "strengths": [{"course_name": "Mathematics"}], "weaknesses": [{"course_name": "Data"}]},
            {"cluster_id": 1, "population": 19, "strengths": [{"course_name": "Physics"}], "weaknesses": [{"course_name": "Algorithms"}]},
            {"cluster_id": 2, "population": 8, "strengths": [{"course_name": "Electronics"}], "weaknesses": [{"course_name": "Math"}]}
        ]

def get_cluster_schemas(index: int) -> str:
    if index == 0:
        return """
        You have 2 different slide templates: "C1_L1" and "C1_L2".
        SCHEMA C1_L1: {"type": "C1_L1", "data": {"title": "Title", "subtitle": "Subtitle", "intro": "MAX 120 CHARACTERS summary", "cards": [{"label": "SHORT", "formula": "SHORT", "note": "MAX 40 CHARACTERS"}], "chart": {"title": "Chart Title", "series_name": "Series", "labels": ["1","2","3","4","5","6","7","8","9","10","11"], "values": [0.1, ... 11 float values]}, "annotation": "MAX 100 CHARACTERS", "min_label": "SHORT"}}
        SCHEMA C1_L2: {"type": "C1_L2", "data": {"title": "Title", "subtitle": "Subtitle", "intro": "MAX 120 CHARACTERS", "regimes": [{"title": "SHORT", "formula": "SHORT", "desc": "MAX 40 CHARACTERS", "col": "C0392B"}], "chart": {"title": "Chart Title", "labels": ["1","2","3","4","5","6","7"], "s1_name": "S1", "s1_vals": [...], "s2_name": "S2", "s2_vals": [...], "s3_name": "S3", "s3_vals": [...]}, "footnote": "MAX 100 CHARACTERS"}}
        """
    elif index == 1:
        return """
        You have 2 different slide templates: "C2_L1" and "C2_L2".
        SCHEMA C2_L1: {"type": "C2_L1", "data": {"title": "Title", "subtitle": "Subtitle", "scene": "MAX 150 CHARACTERS Analogy", "items": [{"emoji": "🚀", "label": "SHORT", "sub": "MAX 40 CHARACTERS"}], "valley": "Footnote text (written under the arc)"}}
        SCHEMA C2_L2: {"type": "C2_L2", "data": {"title": "Title", "subtitle": "Subtitle", "trap": "MAX 150 CHARACTERS", "cards": [{"title": "SHORT", "desc": "MAX 80 CHARACTERS", "tip": "MAX 50 CHARACTERS", "col": "3A9E60"}], "chart": {"title": "Chart Title", "labels": ["1","2","3","4","5","6","7","8"], "s1_name": "S1", "s1_vals": [...], "s2_name": "S2", "s2_vals": [...]}, "caption": "MAX 100 CHARACTERS"}}
        """
    else:
        return """
        You have 2 different slide templates: "C3_L1" and "C3_L2".
        SCHEMA C3_L1: {"type": "C3_L1", "data": {"title": "Title", "subtitle": "Subtitle", "framing": "MAX 100 CHARACTERS", "code": ["Line 1", "Line 2", "... EXACTLY 10 LINES OF CODE"], "nodes": [{"label": "SHORT", "sub": "MAX 30 CHARACTERS"}], "flow_anno": "MAX 100 CHARACTERS"}}
        SCHEMA C3_L2: {"type": "C3_L2", "data": {"title": "Title", "subtitle": "Subtitle", "var_framing": "MAX 120 CHARACTERS", "rows": [["S1", "S2", "S3", "S4", "S5"]], "footnote": "MAX 100 CHARACTERS", "signals": [{"icon": "📉", "title": "SHORT", "desc": "MAX 40 CHARACTERS"}]}}
        """

def generate_slide_for_cluster(cluster, topic_query, index):
    prompt = f"""
    You are an advanced Instructional Designer. 
    IMPORTANT: ALL slide content (titles, subtitles, descriptions, labels, etc.) MUST BE GENERATED IN ENGLISH.
    
    CRITICAL RULE: The user has requested slides about the following topic: "{topic_query}".
    You MUST use your OWN EXTENSIVE INTERNAL KNOWLEDGE to explain this topic in depth, provide examples, definitions, and create highly educational slides. 

    The content does NOT FIT well into boxes. Therefore, you must TRUNCATE texts to make them very short (STRICTLY ADHERE to the Character Limits).
    If there is too much content to teach, generate MULTIPLE SLIDES (JSON objects) instead of squeezing it all into one.

    Student Profile: Strengths: {', '.join([s['course_name'] for s in cluster.get('strengths', [])])} | Weaknesses: {', '.join([w['course_name'] for w in cluster.get('weaknesses', [])])}

    Templates and Rules:
    {get_cluster_schemas(index)}

    Adapt charts and codes to the topic. If the topic is theoretical, charts can represent conceptual complexities or theoretical bounds.

    RETURN ONLY A JSON ARRAY. Example Format:
    [
      {{ "type": "...", "data": {{...}} }},
      {{ "type": "...", "data": {{...}} }}
    ]
    """
    resp = client.models.generate_content(model=CHAT_MODEL, contents=prompt, config={"response_mime_type": "application/json"})
    try:
        return json.loads(resp.text)
    except Exception as e:
        print(f"Hata: JSON parse edilemedi. Cluster {cluster['cluster_id']}.")
        return []

# ---------------------------------------------------------
# 3. NODE.JS PPTX TEMPLATE
# ---------------------------------------------------------
def build_and_run_js(all_slides_data, base_filename="Slide"):
    # Dosya adını güvenli hale getir
    safe_filename = "".join(c for c in base_filename if c.isalnum() or c in (' ', '_', '-')).rstrip()
    if not safe_filename:
        safe_filename = "Slide"
    filename = f"{safe_filename.replace(' ', '_')}_slides.pptx"

    flat_slides = []
    for cluster_slides in all_slides_data:
        if isinstance(cluster_slides, list):
            flat_slides.extend(cluster_slides)
        else:
            flat_slides.append(cluster_slides)

    json_dump = json.dumps(flat_slides, ensure_ascii=False)

    js_code = f"""
const pptxgen = require("pptxgenjs");
const AI_DATA = {json_dump};

const C1 = {{ bg: "F7F5F2", panel: "EDEAE4", accent: "5B7FA6", accentAlt: "3D6B9A", dark: "2C2C2C", muted: "7A7A7A", mid: "CFC9BF" }};
const C2 = {{ bg: "F4F1EB", panel: "E8E2D6", accent: "5C7A5E", accentAlt: "3D5C3F", dark: "2B2B2B", muted: "787066", mid: "C8BEA8" }};
const C3 = {{ bg: "F2F4F8", panel: "E5E9F0", accent: "4A5FA8", accentAlt: "2E4A96", dark: "1E2435", muted: "697590", mid: "C5CCD9", code: "DDE2EC" }};

async function main() {{
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9";
  pres.title = "Personalized Slides";

  AI_DATA.forEach((slideObj, index) => {{
    if (!slideObj || !slideObj.type || !slideObj.data) return;
    const type = slideObj.type;
    const d = slideObj.data;
    const s = pres.addSlide();
    const pageNum = `${{index + 1}} / ${{AI_DATA.length}}`;

    // ─────────────────────────────────────────────────────
    // C1_L1 — Slate & Cream / Formula Cards + Line Chart
    // ─────────────────────────────────────────────────────
    if (type === 'C1_L1') {{
      s.background = {{ color: C1.bg }};
      s.addShape(pres.shapes.RECTANGLE, {{ x: 0, y: 0, w: 0.1, h: 5.625, fill: {{ color: C1.accent }}, line: {{ color: C1.accent }} }});
      s.addShape(pres.shapes.RECTANGLE, {{ x: 8.58, y: 0.22, w: 1.24, h: 0.36, fill: {{ color: C1.panel }}, line: {{ color: C1.mid }} }});
      s.addText(pageNum, {{ x: 8.58, y: 0.22, w: 1.24, h: 0.36, fontSize: 7.5, color: C1.muted, align: "center", bold: true }});

      s.addText(d.title || "", {{ x: 0.35, y: 0.22, w: 8.0, h: 0.68, fontSize: 38, bold: true, color: C1.dark, fontFace: "Calibri" }});
      s.addText(d.subtitle || "", {{ x: 0.35, y: 0.9, w: 8.0, h: 0.35, fontSize: 14, color: C1.accent, italic: true, fontFace: "Calibri" }});
      s.addShape(pres.shapes.RECTANGLE, {{ x: 0.32, y: 1.28, w: 4.6, h: 0.14, fill: {{ color: C1.mid }}, line: {{ color: C1.mid }} }});
      s.addText(d.intro || "", {{ x: 0.35, y: 1.3, w: 4.52, h: 0.9, fontSize: 9.5, color: C1.dark, fontFace: "Calibri" }});

      if (d.cards) d.cards.forEach((c, i) => {{
        if (i > 2) return;
        const y = 2.34 + i * 0.98;
        s.addShape(pres.shapes.RECTANGLE, {{ x: 0.32, y, w: 4.6, h: 0.84, fill: {{ color: C1.panel }}, line: {{ color: C1.mid }} }});
        s.addShape(pres.shapes.RECTANGLE, {{ x: 0.32, y, w: 0.07, h: 0.84, fill: {{ color: C1.accent }}, line: {{ color: C1.accent }} }});
        s.addText(c.label || "", {{ x: 0.55, y: y + 0.06, w: 4.2, h: 0.22, fontSize: 9, color: C1.muted, bold: true, charSpacing: 2 }});
        s.addText(c.formula || "", {{ x: 0.55, y: y + 0.28, w: 4.2, h: 0.3, fontSize: 15, color: C1.accentAlt, bold: true, fontFace: "Consolas" }});
        s.addText(c.note || "", {{ x: 0.55, y: y + 0.6, w: 4.2, h: 0.2, fontSize: 9.5, color: C1.muted }});
      }});

      if (d.chart && d.chart.values) {{
        s.addChart(pres.ChartType.line, [{{ name: d.chart.series_name || "Data", labels: d.chart.labels || ["1"], values: d.chart.values }}], {{
          x: 5.0, y: 1.25, w: 4.6, h: 3.0,
          chartColors: [C1.accent],
          chartArea: {{ fill: {{ color: C1.bg }}, roundedCorners: false }},
          plotArea: {{ fill: {{ color: C1.bg }} }},
          lineSize: 2.5, lineSmooth: true, showLegend: false,
          showTitle: true, title: d.chart.title || "", titleColor: C1.dark, titleFontSize: 11,
          catAxisLabelColor: C1.muted, valAxisLabelColor: C1.muted,
          valGridLine: {{ color: C1.mid, size: 0.5 }}, catGridLine: {{ style: "none" }}
        }});
      }}
      s.addShape(pres.shapes.RECTANGLE, {{ x: 5.0, y: 4.32, w: 4.6, h: 0.82, fill: {{ color: C1.panel }}, line: {{ color: C1.mid }} }});
      s.addText(d.annotation || "", {{ x: 5.1, y: 4.35, w: 4.38, h: 0.72, fontSize: 9, color: C1.dark }});
      s.addText(d.min_label || "", {{ x: 7.0, y: 5.18, w: 1.5, h: 0.28, fontSize: 10, color: "2E8B57", bold: true }});
    }}

    // ─────────────────────────────────────────────────────
    // C1_L2 — Slate & Cream / Regime Cards + Multi-Line Chart
    // ─────────────────────────────────────────────────────
    else if (type === 'C1_L2') {{
      s.background = {{ color: C1.bg }};
      s.addShape(pres.shapes.RECTANGLE, {{ x: 0, y: 0, w: 0.1, h: 5.625, fill: {{ color: C1.accent }}, line: {{ color: C1.accent }} }});
      s.addShape(pres.shapes.RECTANGLE, {{ x: 8.58, y: 0.22, w: 1.24, h: 0.36, fill: {{ color: C1.panel }}, line: {{ color: C1.mid }} }});
      s.addText(pageNum, {{ x: 8.58, y: 0.22, w: 1.24, h: 0.36, fontSize: 7.5, color: C1.muted, align: "center", bold: true }});

      s.addText(d.title || "", {{ x: 0.35, y: 0.22, w: 8.0, h: 0.65, fontSize: 34, bold: true, color: C1.dark }});
      s.addText(d.subtitle || "", {{ x: 0.35, y: 0.88, w: 8.0, h: 0.35, fontSize: 13, color: C1.accent, italic: true }});
      s.addShape(pres.shapes.RECTANGLE, {{ x: 0.32, y: 1.28, w: 4.7, h: 0.88, fill: {{ color: C1.panel }}, line: {{ color: C1.mid }} }});
      s.addText(d.intro || "", {{ x: 0.44, y: 1.32, w: 4.48, h: 0.8, fontSize: 9, color: C1.dark }});

      if (d.regimes) d.regimes.forEach((r, i) => {{
        if (i > 2) return;
        const y = 2.3 + i * 1.0;
        s.addShape(pres.shapes.RECTANGLE, {{ x: 0.32, y, w: 4.7, h: 0.88, fill: {{ color: C1.panel }}, line: {{ color: C1.mid }} }});
        s.addShape(pres.shapes.RECTANGLE, {{ x: 0.32, y, w: 0.07, h: 0.88, fill: {{ color: r.col || "C0392B" }}, line: {{ color: r.col || "C0392B" }} }});
        s.addText(r.title || "", {{ x: 0.56, y: y + 0.08, w: 4.3, h: 0.26, fontSize: 13, color: r.col || "C0392B", bold: true }});
        s.addText(r.formula || "", {{ x: 0.56, y: y + 0.34, w: 4.3, h: 0.26, fontSize: 12, color: C1.dark, bold: true, fontFace: "Consolas" }});
        s.addText(r.desc || "", {{ x: 0.56, y: y + 0.62, w: 4.3, h: 0.22, fontSize: 9.5, color: C1.muted }});
      }});

      if (d.chart) {{
        s.addChart(pres.ChartType.line, [
          {{ name: d.chart.s1_name || "S1", labels: d.chart.labels || [], values: d.chart.s1_vals || [] }},
          {{ name: d.chart.s2_name || "S2", labels: d.chart.labels || [], values: d.chart.s2_vals || [] }},
          {{ name: d.chart.s3_name || "S3", labels: d.chart.labels || [], values: d.chart.s3_vals || [] }},
        ], {{
          x: 5.1, y: 1.3, w: 4.5, h: 3.6,
          chartColors: ["C0392B", "27884A", "C07A1A"],
          chartArea: {{ fill: {{ color: C1.bg }}, roundedCorners: false }},
          plotArea: {{ fill: {{ color: C1.bg }} }},
          lineSize: 2, lineSmooth: false,
          showLegend: true, legendPos: "b", legendFontSize: 9,
          showTitle: true, title: d.chart.title || "", titleColor: C1.dark, titleFontSize: 11,
          valGridLine: {{ color: C1.mid, size: 0.5 }}, catGridLine: {{ style: "none" }}
        }});
      }}
      s.addShape(pres.shapes.RECTANGLE, {{ x: 5.1, y: 5.0, w: 4.5, h: 0.42, fill: {{ color: C1.panel }}, line: {{ color: C1.mid }} }});
      s.addText(d.footnote || "", {{ x: 5.2, y: 5.02, w: 4.3, h: 0.38, fontSize: 8.5, color: C1.muted, italic: true }});
    }}

    // ─────────────────────────────────────────────────────
    // C2_L1 — Sage & Linen / Story Arc (shape-drawn, no images)
    // ─────────────────────────────────────────────────────
    else if (type === 'C2_L1') {{
      s.background = {{ color: C2.bg }};
      s.addShape(pres.shapes.RECTANGLE, {{ x: 0, y: 0, w: 10, h: 0.09, fill: {{ color: C2.accent }}, line: {{ color: C2.accent }} }});
      s.addShape(pres.shapes.RECTANGLE, {{ x: 8.58, y: 0.2, w: 1.24, h: 0.36, fill: {{ color: C2.panel }}, line: {{ color: C2.mid }} }});
      s.addText(pageNum, {{ x: 8.58, y: 0.2, w: 1.24, h: 0.36, fontSize: 7.5, color: C2.muted, align: "center", bold: true }});

      s.addText(d.title || "", {{ x: 0.5, y: 0.22, w: 7.5, h: 0.65, fontSize: 38, bold: true, color: C2.dark, fontFace: "Georgia" }});
      s.addText(d.subtitle || "", {{ x: 0.5, y: 0.88, w: 7.5, h: 0.36, fontSize: 14, color: C2.accent, italic: true, fontFace: "Georgia" }});

      // Scene / analogy box
      s.addShape(pres.shapes.RECTANGLE, {{ x: 0.38, y: 1.28, w: 3.9, h: 1.0, fill: {{ color: C2.panel }}, line: {{ color: C2.mid }} }});
      s.addText(d.scene || "", {{ x: 0.5, y: 1.32, w: 3.7, h: 0.92, fontSize: 9.5, color: C2.dark, fontFace: "Georgia", italic: true }});

      // ── Story arc drawn with LINE segments (no images) ──
      // Horizontal baseline
      s.addShape(pres.shapes.LINE, {{ x: 4.7, y: 4.9, w: 4.8, h: 0, line: {{ color: C2.mid, width: 1.0 }} }});

      // Arc path: rises to peak at index 4, then descends
      const arcPoints = [
        [4.7, 4.9], [5.1, 4.3], [5.5, 3.6], [5.9, 3.1],
        [6.3, 2.8], [6.7, 2.95], [7.1, 3.4], [7.5, 3.9], [7.9, 4.4], [8.5, 4.9]
      ];
      for (let i = 0; i < arcPoints.length - 1; i++) {{
        const [x1, y1] = arcPoints[i];
        const [x2, y2] = arcPoints[i + 1];
        s.addShape(pres.shapes.LINE, {{
          x: x1, y: y1, w: x2 - x1, h: y2 - y1,
          line: {{ color: C2.accentAlt, width: 2.5 }}
        }});
      }}

      // Peak marker dot
      s.addShape(pres.shapes.OVAL, {{ x: 6.16, y: 2.66, w: 0.28, h: 0.28, fill: {{ color: C2.accent }}, line: {{ color: C2.accentAlt }} }});

      // Dotted vertical drop line from peak to baseline
      for (let yy = 3.0; yy < 4.85; yy += 0.18) {{
        s.addShape(pres.shapes.LINE, {{ x: 6.3, y: yy, w: 0, h: 0.1, line: {{ color: C2.mid, width: 0.75 }} }});
      }}

      // Stage labels: Setup, Climax, Resolution
      s.addText("Setup",      {{ x: 4.5,  y: 5.05, w: 1.0, h: 0.28, fontSize: 8.5, color: C2.muted, align: "center", italic: true, fontFace: "Georgia" }});
      s.addText("Climax",     {{ x: 5.9,  y: 2.35, w: 1.0, h: 0.28, fontSize: 8.5, color: C2.muted, align: "center", italic: true, fontFace: "Georgia" }});
      s.addText("Resolution", {{ x: 8.1,  y: 5.05, w: 1.3, h: 0.28, fontSize: 8.5, color: C2.muted, align: "center", italic: true, fontFace: "Georgia" }});

      // Valley label (below arc center)
      s.addText(d.valley || "", {{ x: 5.7, y: 5.35, w: 2.7, h: 0.28, fontSize: 10, color: C2.accentAlt, align: "center", fontFace: "Georgia" }});

      // Item cards (left column)
      if (d.items) d.items.forEach((item, i) => {{
        if (i > 2) return;
        const y = 2.4 + i * 0.92;
        s.addShape(pres.shapes.RECTANGLE, {{ x: 0.4, y, w: 3.9, h: 0.78, fill: {{ color: C2.panel }}, line: {{ color: C2.mid }} }});
        s.addText(item.emoji || "🔹", {{ x: 0.5, y: y + 0.14, w: 0.5, h: 0.45, fontSize: 20, align: "center" }});
        s.addText(item.label || "", {{ x: 1.1, y: y + 0.08, w: 3.0, h: 0.3, fontSize: 12, color: C2.dark, bold: true, fontFace: "Georgia" }});
        s.addText(item.sub || "", {{ x: 1.1, y: y + 0.42, w: 3.0, h: 0.28, fontSize: 10, color: C2.accent, italic: true }});
      }});
    }}

    // ─────────────────────────────────────────────────────
    // C2_L2 — Sage & Linen / Trap Cards + Dual Line Chart
    // ─────────────────────────────────────────────────────
    else if (type === 'C2_L2') {{
      s.background = {{ color: C2.bg }};
      s.addShape(pres.shapes.RECTANGLE, {{ x: 0, y: 0, w: 10, h: 0.09, fill: {{ color: C2.accent }}, line: {{ color: C2.accent }} }});
      s.addShape(pres.shapes.RECTANGLE, {{ x: 8.58, y: 0.2, w: 1.24, h: 0.36, fill: {{ color: C2.panel }}, line: {{ color: C2.mid }} }});
      s.addText(pageNum, {{ x: 8.58, y: 0.2, w: 1.24, h: 0.36, fontSize: 7.5, color: C2.muted, align: "center", bold: true }});

      s.addText(d.title || "", {{ x: 0.5, y: 0.22, w: 7.5, h: 0.65, fontSize: 34, bold: true, color: C2.dark, fontFace: "Georgia" }});
      s.addText(d.subtitle || "", {{ x: 0.5, y: 0.88, w: 7.5, h: 0.36, fontSize: 14, color: C2.accent, italic: true, fontFace: "Georgia" }});
      s.addShape(pres.shapes.RECTANGLE, {{ x: 0.4, y: 1.3, w: 4.3, h: 0.82, fill: {{ color: C2.panel }}, line: {{ color: C2.mid }} }});
      s.addText(d.trap || "", {{ x: 0.52, y: 1.34, w: 4.08, h: 0.74, fontSize: 9.5, color: C2.dark, fontFace: "Georgia", italic: true }});

      if (d.cards) d.cards.forEach((c, i) => {{
        if (i > 1) return;
        const y = 2.24 + i * 1.48;
        s.addShape(pres.shapes.RECTANGLE, {{ x: 0.4, y, w: 4.3, h: 1.4, fill: {{ color: C2.panel }}, line: {{ color: C2.mid }} }});
        s.addShape(pres.shapes.RECTANGLE, {{ x: 0.4, y, w: 0.07, h: 1.4, fill: {{ color: c.col || "3A9E60" }}, line: {{ color: c.col || "3A9E60" }} }});
        s.addText(c.title || "", {{ x: 0.6, y: y + 0.06, w: 4.0, h: 0.32, fontSize: 12, color: c.col || "3A9E60", bold: true }});
        s.addText(c.desc || "", {{ x: 0.6, y: y + 0.42, w: 4.0, h: 0.62, fontSize: 10.5, color: C2.dark, fontFace: "Georgia" }});
        s.addText(c.tip || "", {{ x: 0.6, y: y + 1.04, w: 4.0, h: 0.28, fontSize: 9, color: C2.muted, italic: true }});
      }});

      if (d.chart) {{
        s.addChart(pres.ChartType.line, [
          {{ name: d.chart.s1_name || "A", labels: d.chart.labels || [], values: d.chart.s1_vals || [] }},
          {{ name: d.chart.s2_name || "B", labels: d.chart.labels || [], values: d.chart.s2_vals || [] }}
        ], {{
          x: 5.0, y: 1.3, w: 4.6, h: 3.4,
          chartColors: ["C0392B", C2.accent],
          chartArea: {{ fill: {{ color: C2.bg }}, roundedCorners: false }},
          plotArea: {{ fill: {{ color: C2.bg }} }},
          lineSize: 2, lineSmooth: true,
          showLegend: true, legendPos: "b", legendFontSize: 9,
          showTitle: true, title: d.chart.title || "", titleColor: C2.dark, titleFontSize: 11,
          valGridLine: {{ color: C2.mid, size: 0.5 }}, catGridLine: {{ style: "none" }}
        }});
      }}
      s.addShape(pres.shapes.RECTANGLE, {{ x: 5.0, y: 4.78, w: 4.6, h: 0.54, fill: {{ color: C2.panel }}, line: {{ color: C2.mid }} }});
      s.addText(d.caption || "", {{ x: 5.1, y: 4.81, w: 4.38, h: 0.48, fontSize: 8.5, color: C2.dark, italic: true, fontFace: "Georgia" }});
    }}

    // ─────────────────────────────────────────────────────
    // C3_L1 — Smoke & Indigo / Code Block + Flow Nodes
    // ─────────────────────────────────────────────────────
    else if (type === 'C3_L1') {{
      s.background = {{ color: C3.bg }};
      s.addShape(pres.shapes.RECTANGLE, {{ x: 0, y: 0, w: 10, h: 0.07, fill: {{ color: C3.accent }}, line: {{ color: C3.accent }} }});
      s.addShape(pres.shapes.RECTANGLE, {{ x: 8.58, y: 0.2, w: 1.24, h: 0.36, fill: {{ color: C3.panel }}, line: {{ color: C3.mid }} }});
      s.addText(pageNum, {{ x: 8.58, y: 0.2, w: 1.24, h: 0.36, fontSize: 7.5, color: C3.muted, align: "center", bold: true }});

      s.addText(d.title || "", {{ x: 0.5, y: 0.22, w: 7.5, h: 0.65, fontSize: 38, bold: true, color: C3.dark, fontFace: "Calibri" }});
      s.addText(d.subtitle || "", {{ x: 0.5, y: 0.88, w: 7.5, h: 0.35, fontSize: 13, color: C3.accent, italic: true }});
      s.addShape(pres.shapes.RECTANGLE, {{ x: 0.38, y: 1.1, w: 4.45, h: 0.6, fill: {{ color: C3.panel }}, line: {{ color: C3.mid }} }});
      s.addText(d.framing || "", {{ x: 0.5, y: 1.13, w: 4.22, h: 0.54, fontSize: 9, color: C3.dark }});

      s.addShape(pres.shapes.RECTANGLE, {{ x: 0.38, y: 1.76, w: 4.45, h: 3.6, fill: {{ color: C3.code }}, line: {{ color: C3.mid }} }});
      if (d.code) {{
        const cCols = ["5C3D9E", "2E6B9A", C3.dark, C3.dark, C3.dark, C3.dark, C3.dark, C3.dark, C3.accent, C3.muted];
        d.code.forEach((line, i) => {{
          if (i > 9) return;
          s.addText(line || "", {{ x: 0.58, y: 1.9 + i * 0.33, w: 4.1, h: 0.3, fontSize: 10.5, color: cCols[i], fontFace: "Consolas", bold: (i === 8) }});
        }});
      }}

      if (d.nodes) {{
        const nx = 5.2, nw = 4.4, nh = 0.56;
        d.nodes.forEach((n, i) => {{
          if (i > 4) return;
          const ny = 1.1 + i * 0.68;
          const isLast = (i === d.nodes.length - 1);
          s.addShape(pres.shapes.RECTANGLE, {{ x: nx, y: ny, w: nw, h: nh, fill: {{ color: C3.panel }}, line: {{ color: isLast ? C3.accent : C3.mid, width: isLast ? 1.5 : 0.5 }} }});
          s.addText(n.label || "", {{ x: nx + 0.14, y: ny + 0.05, w: nw - 0.2, h: 0.26, fontSize: 12, color: C3.dark, bold: true }});
          s.addText(n.sub || "", {{ x: nx + 0.14, y: ny + 0.31, w: nw - 0.2, h: 0.2, fontSize: 9, color: C3.muted, fontFace: "Consolas" }});
          if (!isLast) s.addShape(pres.shapes.LINE, {{ x: nx + nw / 2, y: ny + nh, w: 0, h: 0.12, line: {{ color: C3.accent, width: 1.5 }} }});
        }});
      }}
      s.addShape(pres.shapes.RECTANGLE, {{ x: 5.2, y: 4.56, w: 4.4, h: 0.72, fill: {{ color: C3.panel }}, line: {{ color: C3.mid }} }});
      s.addText(d.flow_anno || "", {{ x: 5.32, y: 4.59, w: 4.18, h: 0.66, fontSize: 8.5, color: C3.dark }});
    }}

    // ─────────────────────────────────────────────────────
    // C3_L2 — Smoke & Indigo / Variable Table + Signal Cards
    // ─────────────────────────────────────────────────────
    else if (type === 'C3_L2') {{
      s.background = {{ color: C3.bg }};
      s.addShape(pres.shapes.RECTANGLE, {{ x: 0, y: 0, w: 10, h: 0.07, fill: {{ color: C3.accent }}, line: {{ color: C3.accent }} }});
      s.addShape(pres.shapes.RECTANGLE, {{ x: 8.58, y: 0.2, w: 1.24, h: 0.36, fill: {{ color: C3.panel }}, line: {{ color: C3.mid }} }});
      s.addText(pageNum, {{ x: 8.58, y: 0.2, w: 1.24, h: 0.36, fontSize: 7.5, color: C3.muted, align: "center", bold: true }});

      s.addText(d.title || "", {{ x: 0.5, y: 0.22, w: 7.5, h: 0.65, fontSize: 34, bold: true, color: C3.dark, fontFace: "Calibri" }});
      s.addText(d.subtitle || "", {{ x: 0.5, y: 0.88, w: 7.5, h: 0.35, fontSize: 13, color: C3.accent, italic: true }});

      s.addShape(pres.shapes.RECTANGLE, {{ x: 0.38, y: 1.1, w: 9.24, h: 0.62, fill: {{ color: C3.panel }}, line: {{ color: C3.mid }} }});
      s.addText(d.var_framing || "", {{ x: 0.52, y: 1.14, w: 9.0, h: 0.54, fontSize: 9.5, color: C3.dark }});

      if (d.rows) {{
        const cx = [0.38, 2.0, 3.68, 4.8, 5.92];
        const cw = [1.58, 1.65, 1.08, 1.08, 3.7];
        d.rows.forEach((row, ri) => {{
          if (ri > 3) return;
          const ry = 1.82 + ri * 0.54;
          s.addShape(pres.shapes.RECTANGLE, {{ x: 0.38, y: ry, w: 9.24, h: 0.54, fill: {{ color: ri === 0 ? C3.panel : (ri % 2 === 0 ? "E8ECF5" : C3.bg) }}, line: {{ color: C3.mid, width: 0.3 }} }});
          if (ri !== 0) s.addShape(pres.shapes.RECTANGLE, {{ x: 0.38, y: ry, w: 1.55, h: 0.54, fill: {{ color: "D1D8EE" }}, line: {{ color: "D1D8EE" }} }});
          row.forEach((cell, ci) => {{
            s.addText(cell || "", {{ x: cx[ci], y: ry, w: cw[ci], h: 0.54, fontSize: ri === 0 ? 10.5 : 11, color: (ri === 0) ? C3.accent : (ci === 0 ? C3.accentAlt : C3.dark), bold: (ri === 0 || ci === 0), align: "center", valign: "middle" }});
          }});
        }});
      }}
      s.addText(d.footnote || "", {{ x: 0.38, y: 4.07, w: 9.24, h: 0.36, fontSize: 8.5, color: C3.muted, italic: true }});

      if (d.signals) d.signals.forEach((sig, i) => {{
        if (i > 2) return;
        const sx = 0.38 + i * 3.2;
        s.addShape(pres.shapes.RECTANGLE, {{ x: sx, y: 4.5, w: 2.95, h: 0.96, fill: {{ color: C3.panel }}, line: {{ color: C3.mid }} }});
        s.addText(sig.icon || "💡", {{ x: sx + 0.12, y: 4.56, w: 0.48, h: 0.44, fontSize: 18, align: "center" }});
        s.addText(sig.title || "", {{ x: sx + 0.65, y: 4.56, w: 2.2, h: 0.3, fontSize: 11.5, color: C3.accentAlt, bold: true }});
        s.addText(sig.desc || "", {{ x: sx + 0.14, y: 4.9, w: 2.7, h: 0.5, fontSize: 10, color: C3.dark }});
      }});
    }}

  }});

  await pres.writeFile({{ fileName: "{filename}" }});
  console.log("Slayt Başarıyla Üretildi: {filename} ✓");
}}

main().catch(console.error);
"""

    with open("_temp_generator.js", "w", encoding="utf-8") as f:
        f.write(js_code)

    print("\n[Node.js] pptxgenjs çalıştırılıyor ve slaytlar çiziliyor...")
    subprocess.run(["node", "_temp_generator.js"], check=True)
    os.remove("_temp_generator.js")

# ---------------------------------------------------------
# 4. ANA ÇALIŞTIRMA DÖNGÜSÜ (RAG YOK, SADECE GEMINI)
# ---------------------------------------------------------
if __name__ == "__main__":
    clusters = load_clusters()

    while True:
        q = input("\nHangi konu hakkında slayt oluşturmak istersiniz? (Çıkmak için boş bırakın)\nÖrn: 'Rice's Theorem nedir?'\n> ").strip()
        if not q:
            break

        print(f"\n🧠 Sadece Gemini'ın bilgi birikimi ile '{q}' konusu için slaytlar hazırlanıyor...")

        all_slides_data = []
        for index, cluster in enumerate(clusters[:3]):
            print(f"Cluster {cluster['cluster_id']} için slayt sayfaları üretiliyor...")
            slide_array = generate_slide_for_cluster(cluster, q, index)
            if slide_array:
                all_slides_data.append(slide_array)

        build_and_run_js(all_slides_data, base_filename=q)