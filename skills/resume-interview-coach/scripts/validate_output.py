#!/usr/bin/env python3
"""Integrity and layout checks for generated DOCX/PDF files.

`valid` keeps the old meaning: the file opens and has real text. Layout problems
are reported as warnings so a caller can see them without the file being
rejected outright — except for the checks that would break ATS parsing, which
are errors in the report text.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from docx import Document
from docx.shared import Pt

from resume_styles import (
    SECTION_TITLES,
    content_width_in,
    fit_height_pt,
    get_profile,
    paragraph_height_pt,
    resolve_style,
)
from export_pdf import find_libreoffice
import subprocess
import tempfile

MIN_FONT_PT = 8.0
TAB_TOLERANCE_IN = 0.12


def _heading_titles() -> set[str]:
    return set(SECTION_TITLES.values())


def _check_docx_layout(path: Path, style: str | None) -> dict:
    report: dict = {"warnings": [], "layout": {}}
    profile = get_profile(style)
    doc = Document(str(path))
    width = content_width_in(profile)
    titles = _heading_titles()

    section = doc.sections[0]
    page_ok = abs(section.page_width.inches - 8.27) < 0.02 and abs(section.page_height.inches - 11.69) < 0.02
    report["layout"]["page"] = "A4" if page_ok else (
        f"{section.page_width.inches:.2f}x{section.page_height.inches:.2f}in")
    if not page_ok:
        report["warnings"].append(
            f"页面尺寸不是 A4（{report['layout']['page']}），日期右对齐 tab 位和页数估算会偏移")

    tables = doc.element.body.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tbl")
    drawings = doc.element.body.findall(".//{http://schemas.openxmlformats.org/drawingml/2006/main}blip")
    report["layout"]["tables"] = len(tables)
    report["layout"]["images"] = len(drawings)
    if profile["ats_level"] == "safe" and (tables or drawings):
        report["warnings"].append(
            f"该样式声明为 ATS safe，但文档含 {len(tables)} 个表格 / {len(drawings)} 张图片，"
            "部分招聘系统会解析错行")

    body_width = width
    if len(tables) and profile["layout"] == "sidebar":
        first = tables[0]
        columns = first.findall(
            ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}gridCol")
        if columns:
            sidebar_widths = [int(c.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}w")) / 1440
                              for c in columns]
            body_width = max(sidebar_widths) - 0.16

    tabs_ok = tabs_total = 0
    misplaced = []
    min_size = 99.0
    head_body = list(doc.paragraphs)
    heading_orphan = bool(head_body and head_body[-1].text.strip() in titles)

    # 段落宽度决定 tab 位该落在哪里：正文用整幅宽度，侧栏里要按列宽算，
    # 否则侧栏条目的日期对齐永远不会被检查到。
    targets: list[tuple[object, float]] = [(p, body_width) for p in head_body]
    if profile["layout"] == "sidebar" and len(tables):
        grid = tables[0].findall(
            ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}gridCol")
        column_widths = [int(col.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}w")) / 1440
                         for col in grid]
        for row in doc.tables[0].rows:
            for index, cell in enumerate(row.cells):
                cell_width = (column_widths[index] if index < len(column_widths) else body_width) - 0.16
                targets.extend((p, cell_width) for p in cell.paragraphs)

    for position, (paragraph, paragraph_width) in enumerate(targets):
        text = paragraph.text.strip()
        if "	" in paragraph.text:
            tabs_total += 1
            stops = paragraph.paragraph_format.tab_stops
            right = [s for s in stops if s.alignment == 2]  # WD_TAB_ALIGNMENT.RIGHT == 2
            if right and abs(right[0].position.inches - paragraph_width) <= 0.5:
                tabs_ok += 1
            else:
                misplaced.append(text or f"段落 #{position + 1}")
        if text in titles:
            continue
        for run in paragraph.runs:
            if run.font.size is not None and run.text.strip():
                min_size = min(min_size, run.font.size.pt)

    report["layout"]["date_tabs"] = f"{tabs_ok}/{tabs_total}"
    if tabs_total and tabs_ok != tabs_total:
        report["warnings"].append(
            f"{tabs_total - tabs_ok} 个条目的日期没有右对齐 tab 位：" + "；".join(misplaced[:3]))
    if heading_orphan:
        report["warnings"].append("文档以小节标题结尾（标题孤行），说明标题和它的内容被拆到了两页")
    report["layout"]["min_font_pt"] = round(min_size, 1) if min_size < 99 else None
    if min_size < MIN_FONT_PT:
        report["warnings"].append(f"最小字号 {min_size:.1f}pt，低于 {MIN_FONT_PT}pt 可读性阈值")

    estimate = _estimate_from_docx(doc, profile, body_width)
    report["layout"]["estimated_pages"] = estimate
    if estimate > profile["max_pages"]:
        report["warnings"].append(
            f"估算 {estimate} 页，超出该样式 {profile['max_pages']} 页上限（估算值，非渲染结果）")
    return report


def _estimate_from_docx(doc, profile, body_width: float) -> int:
    trace: list[float] = []
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        size = profile["body"]["size"]
        for run in paragraph.runs:
            if run.font.size is not None:
                size = max(size, run.font.size.pt) if text in SECTION_TITLES.values() else run.font.size.pt
                break
        fmt = paragraph.paragraph_format
        before = fmt.space_before.pt if fmt.space_before is not None else 0.0
        after = fmt.space_after.pt if fmt.space_after is not None else 0.0
        left = fmt.left_indent.inches if fmt.left_indent is not None else 0.0
        trace.append(paragraph_height_pt(text, size, max(body_width - left, 1.0), before, after,
                                         profile["body"]["line_spacing"]))
    usable = fit_height_pt(profile)
    pages, filled = 1, 0.0
    for height in trace:
        if filled + height > usable:
            pages += 1
            filled = height
        else:
            filled += height
    return pages


def _rendered_pages(path: Path) -> int | None:
    executable = find_libreoffice()
    if not executable:
        return None
    with tempfile.TemporaryDirectory(prefix="resume_check_") as temp_dir:
        proc = subprocess.run(
            [executable, "--headless", "--convert-to", "pdf", "--outdir", temp_dir, str(path.resolve())],
            capture_output=True, text=True, timeout=180)
        pdf = Path(temp_dir) / (path.stem + ".pdf")
        if proc.returncode != 0 or not pdf.exists():
            return None
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        with fitz.open(str(pdf)) as doc:
            return len(doc)


def validate(path: Path, style: str | None = None) -> dict:
    report = {
        "file": str(path.resolve()),
        "exists": path.exists(),
        "size_bytes": path.stat().st_size if path.exists() else 0,
        "valid": False,
        "style": resolve_style(style),
        "warnings": [],
    }
    if not path.exists():
        report["warnings"].append("文件不存在")
        return report
    if path.stat().st_size < 500:
        report["warnings"].append("文件体积异常偏小，请检查生成过程")
        return report

    ext = path.suffix.lower()
    if ext == ".docx":
        try:
            doc = Document(str(path))
            text = "\n".join(p.text for p in doc.paragraphs)
            for table in doc.tables:
                text += "\n" + "\n".join(cell.text for row in table.rows for cell in row.cells)
            if len(text.strip()) < 10:
                report["warnings"].append("DOCX 文本内容过少")
            if "姓名" == text.strip():
                report["warnings"].append("文档可能仍是空白模板")
            report["text_characters"] = len(text.strip())
            report["valid"] = len(text.strip()) >= 10
            layout = _check_docx_layout(path, style)
            report["layout"] = layout["layout"]
            report["warnings"].extend(layout["warnings"])
        except Exception as exc:
            report["warnings"].append(f"DOCX 无法读取：{exc}")
    elif ext == ".pdf":
        try:
            try:
                import pymupdf as fitz
            except ImportError:
                import fitz
            doc = fitz.open(str(path))
            text = "\n".join(page.get_text("text") for page in doc)
            report["page_count"] = len(doc)
            report["text_characters"] = len(text.strip())
            if not text.strip():
                report["warnings"].append("PDF 未提取到文本；如果是图片型 PDF，请人工检查页面")
            if len(doc) > 1:
                last = doc[-1].get_text("text").strip()
                if len([line for line in last.splitlines() if line.strip()]) < 3:
                    report["warnings"].append("末页内容少于 3 行，属于残页，建议压缩回 1 页")
            report["valid"] = len(doc) > 0 and path.stat().st_size > 500
        except Exception as exc:
            report["warnings"].append(f"PDF 无法读取：{exc}")
    else:
        report["warnings"].append("当前仅支持验证 DOCX 和 PDF")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="验证输出的 DOCX/PDF 文件")
    parser.add_argument("file")
    parser.add_argument("--style", help="生成时使用的样式 id，用于版面校验；默认 ats-classic")
    parser.add_argument("--render", action="store_true",
                        help="用本机 LibreOffice 真实渲染并统计页数（更准，但更慢）")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    path = Path(args.file)
    result = validate(path, args.style)
    if args.render and path.suffix.lower() == ".docx":
        pages = _rendered_pages(path)
        if pages is None:
            result["warnings"].append("未找到 LibreOffice，无法真实渲染；页数为估算值")
        else:
            result["layout"] = result.get("layout", {})
            result["layout"]["rendered_pages"] = pages
            if pages > get_profile(args.style)["max_pages"]:
                result["warnings"].append(
                    f"真实渲染 {pages} 页，超出该样式 {get_profile(args.style)['max_pages']} 页上限")
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("验证结果：" + ("通过" if result["valid"] else "未通过"))
        print("文件：" + result["file"])
        print("大小：" + str(result["size_bytes"]) + " bytes")
        print("样式：" + result["style"])
        for key, value in (result.get("layout") or {}).items():
            print(f"版面·{key}：{value}")
        for warning in result["warnings"]:
            print("警告：" + warning)
    return 0 if result["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
