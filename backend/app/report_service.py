from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


def load_analysis(run_id: str) -> dict[str, Any]:
    path = Path("output") / "runs" / run_id / "analysis_result.json"
    if not path.exists():
        raise FileNotFoundError("Analysis result not found. Run an analysis first.")
    return json.loads(path.read_text(encoding="utf-8"))


def build_html_report(data: dict[str, Any], run_id: str) -> str:
    dataset = data.get("dataset", {})
    k = data.get("kpis", {})
    q = data.get("quality", {}).get("quality_score", {})
    insights = data.get("key_insights", [])
    recs = data.get("recommendations", [])
    charts = data.get("charts", [])

    def money(v):
        return "—" if v is None else f"₹{float(v):,.0f}"

    insight_html = "".join(
        f"<li><b>{html.escape(str(i.get('title','Finding')))}</b><br>{html.escape(str(i.get('message','')))}</li>"
        for i in insights
    ) or "<li>No major insights generated.</li>"
    rec_html = "".join(
        f"<li><b>{html.escape(str(r.get('title', r.get('action','Recommendation'))))}</b><br>{html.escape(str(r.get('message', r.get('reason', r.get('action','')))))}</li>"
        for r in recs
    ) or "<li>No recommendations generated.</li>"
    chart_html = "".join(
        f"<li><a href=\"{html.escape(str(c.get('url','')))}\">{html.escape(str(c.get('title','Chart')))}</a></li>"
        for c in charts
    ) or "<li>No charts generated.</li>"

    return f"""<!doctype html>
<html><head><meta charset='utf-8'><title>Autonomous Data Analyst Report — {html.escape(run_id)}</title>
<style>body{{font-family:Arial,sans-serif;max-width:1000px;margin:40px auto;padding:0 24px;color:#172033}}h1{{margin-bottom:4px}}.muted{{color:#667085}}.grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}}.card{{border:1px solid #ddd;border-radius:12px;padding:18px;margin:18px 0}}.kpi b{{display:block;font-size:24px;margin-top:8px}}li{{margin:10px 0;line-height:1.5}}a{{color:#4f46e5}}</style></head>
<body><h1>Autonomous Data Analyst Report</h1><p class='muted'>{html.escape(str(dataset.get('filename') or 'Dataset'))} · Run {html.escape(run_id)}</p>
<div class='grid'>
<div class='card kpi'>Revenue<b>{money(k.get('revenue'))}</b></div><div class='card kpi'>Profit<b>{money(k.get('profit'))}</b></div><div class='card kpi'>Orders<b>{html.escape(str(k.get('orders','—')))}</b></div><div class='card kpi'>Margin<b>{'—' if k.get('margin_percent') is None else f"{float(k['margin_percent']):.2f}%"}</b></div></div>
<div class='card'><h2>Key Insights</h2><ol>{insight_html}</ol></div>
<div class='card'><h2>Recommendations</h2><ol>{rec_html}</ol></div>
<div class='card'><h2>Data Quality</h2><p><b>{html.escape(str(q.get('score','—')))} / 100</b> — {html.escape(str(q.get('grade','')))}</p></div>
<div class='card'><h2>Visual Analysis</h2><ul>{chart_html}</ul></div>
<div class='card'><h2>Methodology</h2><p>Results are generated from the uploaded dataset and the autonomous analysis pipeline. Statistical association is not treated as proof of causation.</p></div>
</body></html>"""


def build_pdf_report(data: dict[str, Any], run_id: str, path: str | Path) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, ListFlowable, ListItem
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(out), pagesize=A4, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    story = [Paragraph("Autonomous Data Analyst Report", styles["Title"]), Paragraph(f"Run: {run_id}", styles["Normal"]), Spacer(1, 12)]
    k = data.get("kpis", {})
    table = Table([
        ["Revenue", "Profit", "Orders", "Margin"],
        [f"₹{float(k['revenue']):,.0f}" if k.get('revenue') is not None else "—", f"₹{float(k['profit']):,.0f}" if k.get('profit') is not None else "—", str(k.get('orders','—')), f"{float(k['margin_percent']):.2f}%" if k.get('margin_percent') is not None else "—"],
    ], colWidths=[125]*4)
    table.setStyle(TableStyle([("GRID",(0,0),(-1,-1),0.5,colors.grey), ("BACKGROUND",(0,0),(-1,0),colors.lightgrey), ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold")]))
    story += [table, Spacer(1, 18), Paragraph("Key Insights", styles["Heading2"])]
    items = [ListItem(Paragraph(str(i.get("message", "")), styles["BodyText"])) for i in data.get("key_insights", [])]
    story.append(ListFlowable(items, bulletType="1"))
    story += [Spacer(1, 12), Paragraph("Recommendations", styles["Heading2"])]
    items = [ListItem(Paragraph(str(r.get("message", r.get("action", ""))), styles["BodyText"])) for r in data.get("recommendations", [])]
    story.append(ListFlowable(items, bulletType="1"))
    q = data.get("quality", {}).get("quality_score", {})
    story += [Spacer(1, 12), Paragraph(f"Data Quality: {q.get('score','—')} / 100 ({q.get('grade','')})", styles["Heading2"]), Spacer(1, 8), Paragraph("Statistical association is not proof of causation.", styles["BodyText"])]
    doc.build(story)
    return out
