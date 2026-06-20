from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.units import cm
import csv, os
from datetime import datetime


# =========================
# PDF REPORT
# =========================
def generate_pdf(violations: list, output_path="violations/report.pdf"):
    os.makedirs("violations", exist_ok=True)

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        topMargin=1.5*cm,
        bottomMargin=1.5*cm,
        leftMargin=2*cm,
        rightMargin=2*cm
    )

    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(
        "SpeedWatch — Violation Report",
        ParagraphStyle("t", fontSize=18, fontName="Helvetica-Bold")
    ))

    speeds = [v.get("speed", 0) for v in violations]

    summary = [
        ["Total Violations", str(len(violations))],
        ["Average Speed", f"{round(sum(speeds)/len(speeds),1) if speeds else 0} km/h"],
        ["Max Speed", f"{round(max(speeds),1) if speeds else 0} km/h"],
    ]

    table1 = Table(summary)
    table1.setStyle(TableStyle([
        ("GRID", (0,0), (-1,-1), 0.5, colors.grey)
    ]))

    story.append(table1)
    story.append(Spacer(1, 0.5*cm))

    story.append(Paragraph("Violation Details", styles["Heading2"]))

    rows = [["ID", "Type", "Speed", "Limit", "Over", "License Plate"]]

    for v in violations:
        speed = v.get("speed", 0)
        limit = v.get("limit", 0)

        rows.append([
            v.get("id", "NA"),
            v.get("type", ""),
            round(speed, 1),
            limit,
            round(speed - limit, 1),
            v.get("plate", "N/A")
        ])

    table2 = Table(rows)
    table2.setStyle(TableStyle([
        ("GRID", (0,0), (-1,-1), 0.5, colors.black),
        ("BACKGROUND", (0,0), (-1,0), colors.darkblue),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
    ]))

    story.append(table2)

    doc.build(story)
    return output_path


# =========================
# CSV REPORT
# =========================
def generate_csv(violations: list, output_path="violations/violations.csv"):
    os.makedirs("violations", exist_ok=True)

    with open(output_path, "w", newline="") as f:
        writer = csv.writer(f)

        writer.writerow(["id", "type", "speed", "limit", "over_by", "frame_id", "license_plate"])

        for v in violations:
            speed = v.get("speed", 0)
            limit = v.get("limit", 0)

            writer.writerow([
                v.get("id", "NA"),
                v.get("type", ""),
                round(speed, 1),
                limit,
                round(speed - limit, 1),
                v.get("frame_id", ""),
                v.get("plate", "N/A")
            ])

    return output_path
