"""
Office & Data Analysis Execution Helpers (file_generators.py)
Provides backend execution support for PPT Creator, Word Document Builder,
Excel & Sheets Pro, and Data Analysis Tool modes.
"""

import os
import pandas as pd
from docx import Document
from pptx import Presentation
from pptx.util import Inches, Pt


def create_ppt_from_outline(slides_data: list[dict], output_path: str = "output_presentation.pptx") -> str:
    """
    Generates a PowerPoint (.pptx) file from structured slide dictionaries.
    Each dict: {"title": str, "bullets": list[str]}
    """
    prs = Presentation()
    bullet_slide_layout = prs.slide_layouts[1]

    for slide_info in slides_data:
        slide = prs.slides.add_slide(bullet_slide_layout)
        shapes = slide.shapes
        title_shape = shapes.title
        body_shape = shapes.placeholders[1]

        title_shape.text = slide_info.get("title", "Untitled Slide")
        tf = body_shape.text_frame
        bullets = slide_info.get("bullets", [])

        for idx, bullet in enumerate(bullets):
            p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
            p.text = bullet
            p.font.size = Pt(18)

    prs.save(output_path)
    return os.path.abspath(output_path)


def create_word_doc(title: str, sections: list[dict], output_path: str = "output_document.docx") -> str:
    """
    Generates a formatted Word (.docx) document.
    Each section dict: {"heading": str, "content": str}
    """
    doc = Document()
    doc.add_heading(title, level=0)

    for sec in sections:
        if sec.get("heading"):
            doc.add_heading(sec["heading"], level=1)
        if sec.get("content"):
            doc.add_paragraph(sec["content"])

    doc.save(output_path)
    return os.path.abspath(output_path)


def create_excel_report(sheets: dict[str, pd.DataFrame], output_path: str = "output_workbook.xlsx") -> str:
    """
    Exports multiple DataFrames into a styled Excel (.xlsx) workbook.
    """
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        for sheet_name, df in sheets.items():
            df.to_excel(writer, sheet_name=sheet_name[:31], index=False)
    return os.path.abspath(output_path)


def quick_data_summary(file_path: str) -> dict:
    """
    Performs quick statistical summary on a CSV or Excel file for Data Analysis mode.
    """
    if file_path.endswith(".csv"):
        df = pd.read_csv(file_path)
    else:
        df = pd.read_excel(file_path)

    return {
        "rows": int(df.shape[0]),
        "columns": int(df.shape[1]),
        "column_names": list(df.columns),
        "missing_values": df.isnull().sum().to_dict(),
        "numeric_summary": df.describe().to_dict()
    }
