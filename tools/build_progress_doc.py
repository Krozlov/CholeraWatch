from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT

source = Path(__file__).resolve().parents[1] / "paper" / "PROJECT_PROGRESS_REPORT.md"
output = source.with_suffix(".docx")
text = source.read_text(encoding="utf-8")

doc = Document()
section = doc.sections[0]
section.top_margin = Inches(0.75)
section.bottom_margin = Inches(0.7)
section.left_margin = Inches(0.8)
section.right_margin = Inches(0.8)

styles = doc.styles
styles["Normal"].font.name = "Arial"
styles["Normal"].font.size = Pt(10)
styles["Normal"].paragraph_format.space_after = Pt(5)
styles["Title"].font.name = "Arial"
styles["Title"].font.size = Pt(28)
styles["Title"].font.color.rgb = RGBColor(20, 67, 90)
styles["Heading 1"].font.color.rgb = RGBColor(20, 67, 90)
styles["Heading 2"].font.color.rgb = RGBColor(0, 116, 128)

header = section.header.paragraphs[0]
header.text = "CHOLERAWATCH  |  PROJECT PROGRESS REPORT"
header.style = "Caption"
footer = section.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
footer.add_run("CholeraWatch • Progress report • 30 November 2026")


def clean(value):
    return value.replace("**", "").replace("`", "")


lines = text.splitlines()
first_title = True
i = 0
while i < len(lines):
    line = lines[i].strip()
    if not line or line == "---":
        i += 1
        continue
    if line.startswith("**Status date:**") or line.startswith("**Project:**") or line.startswith("**Proposal reviewed:**") or line.startswith("**Status tracker:**"):
        para = doc.add_paragraph()
        para.paragraph_format.space_after = Pt(2)
        para.add_run(clean(line))
        i += 1
        continue
    if line.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            row = [cell.strip() for cell in lines[i].strip().strip("|").split("|")]
            i += 1
            if not all(set(cell) <= set("-: ") for cell in row):
                rows.append(row)
        if rows:
            table = doc.add_table(rows=0, cols=len(rows[0]))
            table.style = "Light Shading Accent 1"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            for row_index, values in enumerate(rows):
                cells = table.add_row().cells
                for column, value in enumerate(values):
                    cells[column].text = clean(value)
                    cells[column].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                if row_index == 0:
                    for cell in cells:
                        for run in cell.paragraphs[0].runs:
                            run.bold = True
            doc.add_paragraph()
        continue
    if line.startswith("# "):
        if first_title:
            para = doc.add_paragraph(style="Title")
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            para.add_run(clean(line[2:]))
            first_title = False
        else:
            doc.add_heading(clean(line[2:]), level=1)
    elif line.startswith("## "):
        doc.add_heading(clean(line[3:]), level=1)
    elif line.startswith("### "):
        doc.add_heading(clean(line[4:]), level=2)
    elif line.startswith("- "):
        doc.add_paragraph(clean(line[2:]), style="List Bullet")
    elif line[:1].isdigit() and ". " in line:
        doc.add_paragraph(clean(line.split(". ", 1)[1]), style="List Number")
    else:
        doc.add_paragraph(clean(line))
    i += 1

doc.save(output)
print(output)
