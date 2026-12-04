#!/usr/bin/env python3
"""Generate an editable DOCX resume from normalized resume JSON.

All visual decisions live in `resume_styles.py`; this module only renders.
Rendering records an estimated height for every paragraph so the generator can
tell whether the result still fits the profile's `max_pages` and step down the
profile's `fit_scales` instead of silently spilling one orphan line onto page 2.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from resume_styles import (
    DEFAULT_STYLE,
    PAGE_HEIGHT_IN,
    PAGE_WIDTH_IN,
    SECTION_TITLES,
    content_width_in,
    estimate_pages,
    get_profile,
    paragraph_height_pt,
    resolve_style,
    style_catalog,
    usable_height_pt,
)

ALIGN = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
         "right": WD_ALIGN_PARAGRAPH.RIGHT}
CELL_MARGIN_IN = 0.08


# ---------------------------------------------------------------- fonts / XML
def _set_rfonts(rpr, profile: dict[str, Any]) -> None:
    fonts = profile["fonts"]
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:ascii"), fonts["latin"])
    rfonts.set(qn("w:hAnsi"), fonts["latin"])
    rfonts.set(qn("w:eastAsia"), fonts["east_asia"])
    rfonts.set(qn("w:cs"), fonts["latin"])


def _apply_fonts(style, profile: dict[str, Any]) -> None:
    # East Asian font must be set explicitly. Setting only font.name writes
    # w:ascii/w:hAnsi, so CJK runs fall back to whatever the viewer picks and
    # renderers without that fallback show tofu boxes (口口口) instead of text.
    style.font.name = profile["fonts"]["latin"]
    rpr = style.element.get_or_add_rPr()
    _set_rfonts(rpr, profile)
    lang = rpr.find(qn("w:lang"))
    if lang is None:
        lang = OxmlElement("w:lang")
        rpr.append(lang)
    lang.set(qn("w:eastAsia"), "zh-CN")


def _apply_run_fonts(run, profile: dict[str, Any]) -> None:
    _set_rfonts(run._element.get_or_add_rPr(), profile)


def _bottom_border(paragraph, spec: dict[str, Any]) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(spec["sz"]))
    bottom.set(qn("w:space"), str(spec.get("space", 1)))
    bottom.set(qn("w:color"), spec["color"])
    pbdr.append(bottom)
    ppr.append(pbdr)


def _left_bar(paragraph, spec: dict[str, Any]) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    pbdr = ppr.find(qn("w:pBdr"))
    if pbdr is None:
        pbdr = OxmlElement("w:pBdr")
        ppr.append(pbdr)
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), str(spec["sz"]))
    left.set(qn("w:space"), str(spec.get("space", 4)))
    left.set(qn("w:color"), spec["color"])
    pbdr.append(left)


def _shade(element_pr, fill: str) -> None:
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    element_pr.append(shd)


def _shade_paragraph(paragraph, fill: str) -> None:
    _shade(paragraph._p.get_or_add_pPr(), fill)


def _shade_cell(cell, fill: str) -> None:
    _shade(cell._tc.get_or_add_tcPr(), fill)


def _table_no_borders(table) -> None:
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "none")
        element.set(qn("w:sz"), "0")
        borders.append(element)
    table._tbl.tblPr.append(borders)


def _fixed_layout(table) -> None:
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    table._tbl.tblPr.append(layout)


# ----------------------------------------------------------------- rendering
def _first_paragraph(container):
    paragraphs = container.paragraphs
    if len(paragraphs) == 1 and not paragraphs[0].text and not paragraphs[0].runs:
        return paragraphs[0]
    return container.add_paragraph()


def _record(trace: list[float], text: str, size: float, width: float,
            before: float = 0.0, after: float = 0.0, spacing: float = 1.0) -> None:
    trace.append(paragraph_height_pt(text, size, width, before, after, spacing))


def _add_text(container, text: str, profile, trace, width, scale=1.0,
              size_key: str = "body", bold: bool = False, italic: bool = False,
              color: str | None = None, align: str | None = None,
              space_after: float | None = None) -> None:
    spec = profile[size_key]
    size = spec["size"] * scale
    after = (spec.get("space_after", profile["body"]["space_after"])
             if space_after is None else space_after) * scale
    p = _first_paragraph(container)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(after)
    if align:
        p.alignment = ALIGN[align]
    run = p.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    _apply_run_fonts(run, profile)
    _record(trace, text, size, width, 0.0, after, profile["body"]["line_spacing"])


def _add_heading(container, title: str, profile, trace, width, scale=1.0,
                 color: str | None = None, shaded_text_color: str | None = None) -> None:
    spec = profile["heading"]
    size = spec["size"] * scale
    p = _first_paragraph(container)
    fmt = p.paragraph_format
    fmt.space_before = Pt(spec["space_before"] * scale)
    fmt.space_after = Pt(spec["space_after"] * scale)
    fmt.keep_with_next = True
    if spec.get("indent"):
        fmt.left_indent = Inches(spec["indent"])
    run = p.add_run(title)
    run.bold = spec["bold"]
    run.font.size = Pt(size)
    _apply_run_fonts(run, profile)
    if spec.get("shading"):
        _shade_paragraph(p, spec["shading"])
        run.font.color.rgb = RGBColor.from_string(shaded_text_color or "FFFFFF")
    elif color or spec.get("color"):
        run.font.color.rgb = RGBColor.from_string(color or spec["color"])
    if spec.get("border"):
        _bottom_border(p, spec["border"])
    if spec.get("left_bar"):
        _left_bar(p, spec["left_bar"])
    _record(trace, title, size, width, spec["space_before"] * scale, spec["space_after"] * scale)


def _add_entry(container, left: str, right: str, profile, trace, width, scale=1.0,
               color: str | None = None, date_color: str | None = None) -> None:
    spec = profile["entry"]
    size = spec["size"] * scale
    date_size = spec["date_size"] * scale
    p = _first_paragraph(container)
    fmt = p.paragraph_format
    fmt.space_before = Pt(spec["space_before"] * scale)
    fmt.space_after = Pt(spec["space_after"] * scale)
    fmt.keep_with_next = True
    fmt.tab_stops.add_tab_stop(Inches(width), WD_TAB_ALIGNMENT.RIGHT)
    head = p.add_run(left)
    head.bold = True
    head.font.size = Pt(size)
    _apply_run_fonts(head, profile)
    if color:
        head.font.color.rgb = RGBColor.from_string(color)
    if right:
        tail = p.add_run("\t" + right)
        tail.italic = spec["date_italic"]
        tail.font.size = Pt(date_size)
        tail.font.color.rgb = RGBColor.from_string(date_color or spec["date_color"])
        _apply_run_fonts(tail, profile)
    _record(trace, left + "    " + right, size, width,
            spec["space_before"] * scale, spec["space_after"] * scale)


def _add_bullet(container, text: str, profile, trace, width, scale=1.0,
                color: str | None = None) -> None:
    spec = profile["bullet"]
    size = profile["body"]["size"] * scale
    after = spec["space_after"] * scale
    indent = spec["indent"]
    if color:
        # 深色底上的项目符号要手动上色，List Bullet 的编号字符不吃 run 颜色。
        p = _first_paragraph(container)
        fmt = p.paragraph_format
        fmt.left_indent = Inches(indent)
        fmt.first_line_indent = Inches(-indent)
        fmt.space_after = Pt(after)
        marker = p.add_run("·\u2002")
        marker.font.size = Pt(size)
        marker.font.color.rgb = RGBColor.from_string(color)
        _apply_run_fonts(marker, profile)
        run = p.add_run(text)
        run.font.size = Pt(size)
        run.font.color.rgb = RGBColor.from_string(color)
        _apply_run_fonts(run, profile)
        rendered = "· " + text
    else:
        p = container.add_paragraph(style="List Bullet")
        fmt = p.paragraph_format
        fmt.left_indent = Inches(indent)
        fmt.first_line_indent = Inches(-indent)
        fmt.space_after = Pt(after)
        run = p.add_run(text)
        run.font.size = Pt(size)
        _apply_run_fonts(run, profile)
        rendered = "· " + text
    _record(trace, rendered, size, width, 0.0, after)


def _join(values) -> str:
    return " | ".join(_safe(v) for v in values if _safe(v))


def _safe(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    return str(value).strip()


def _date_range(start, end) -> str:
    """Render a date range as `2023.09 – 2027.06` instead of `2023.09 | 2027.06`."""
    return " – ".join([_safe(v) for v in (start, end) if _safe(v)])


# ------------------------------------------------------------------ sections
def _render_summary(container, data, profile, trace, width, scale, color=None):
    summary = _safe(data.get("summary"))
    if not summary:
        return
    _add_heading(container, SECTION_TITLES["summary"], profile, trace, width, scale, color)
    _add_text(container, summary, profile, trace, width, scale, color=color)


def _render_education(container, data, profile, trace, width, scale, color=None):
    items = data.get("education") or []
    if not items:
        return
    _add_heading(container, SECTION_TITLES["education"], profile, trace, width, scale, color)
    for item in items:
        if not isinstance(item, dict):
            continue
        left = _join([item.get("school"), item.get("degree"), item.get("major")])
        _add_entry(container, left, _date_range(item.get("start_date"), item.get("end_date")),
                   profile, trace, width, scale, color, color)
        for detail in item.get("details") or []:
            _add_bullet(container, _safe(detail), profile, trace, width, scale, color)


def _render_work(container, data, profile, trace, width, scale, color=None):
    items = data.get("work_experience") or []
    if not items:
        return
    _add_heading(container, SECTION_TITLES["work"], profile, trace, width, scale, color)
    for item in items:
        if not isinstance(item, dict):
            continue
        left = _join([item.get("company"), item.get("position"), item.get("location")])
        _add_entry(container, left, _date_range(item.get("start_date"), item.get("end_date")),
                   profile, trace, width, scale, color, color)
        for bullet in item.get("highlights") or []:
            _add_bullet(container, _safe(bullet), profile, trace, width, scale, color)


def _render_project(container, data, profile, trace, width, scale, color=None):
    items = data.get("project_experience") or []
    if not items:
        return
    _add_heading(container, SECTION_TITLES["project"], profile, trace, width, scale, color)
    for item in items:
        if not isinstance(item, dict):
            continue
        left = _join([item.get("name"), item.get("role")])
        _add_entry(container, left, _date_range(item.get("start_date"), item.get("end_date")),
                   profile, trace, width, scale, color, color)
        technologies = item.get("technologies") or []
        if technologies:
            _add_text(container, "技术/工具：" + _join(technologies), profile, trace, width, scale,
                      size_key="label", italic=True, color=color)
        if _safe(item.get("background")):
            _add_bullet(container, "背景：" + _safe(item.get("background")), profile, trace, width, scale, color)
        for value in item.get("responsibilities") or []:
            _add_bullet(container, _safe(value), profile, trace, width, scale, color)
        for value in item.get("results") or []:
            _add_bullet(container, _safe(value), profile, trace, width, scale, color)
        for value in item.get("highlights") or []:
            _add_bullet(container, _safe(value), profile, trace, width, scale, color)


def _skill_lines(data) -> list[str]:
    lines = []
    for skill in data.get("skills") or []:
        if isinstance(skill, str):
            if skill.strip():
                lines.append(skill.strip())
        elif isinstance(skill, dict):
            category = _safe(skill.get("category"))
            items = skill.get("items") or []
            line = (category + "：" if category else "") + _join(items)
            if line.strip("："):
                lines.append(line)
    return lines


def _render_skills(container, data, profile, trace, width, scale, color=None):
    lines = _skill_lines(data)
    if not lines:
        return
    _add_heading(container, SECTION_TITLES["skills"], profile, trace, width, scale, color)
    for line in lines:
        _add_bullet(container, line, profile, trace, width, scale, color)


def _render_certificates(container, data, profile, trace, width, scale, color=None):
    items = [_safe(v) for v in (data.get("certificates") or []) if _safe(v)]
    if not items:
        return
    _add_heading(container, SECTION_TITLES["certificates"], profile, trace, width, scale, color)
    for value in items:
        _add_bullet(container, value, profile, trace, width, scale, color)


def _render_additional(container, data, profile, trace, width, scale, color=None):
    items = [_safe(v) for v in (data.get("additional") or []) if _safe(v)]
    if not items:
        return
    _add_heading(container, SECTION_TITLES["additional"], profile, trace, width, scale, color)
    for value in items:
        _add_bullet(container, value, profile, trace, width, scale, color)


RENDERERS = {
    "summary": _render_summary,
    "education": _render_education,
    "work": _render_work,
    "project": _render_project,
    "skills": _render_skills,
    "certificates": _render_certificates,
    "additional": _render_additional,
}


def _render_sections(container, data, profile, keys, trace, width, scale, color=None) -> None:
    for key in keys:
        renderer = RENDERERS.get(key)
        if renderer:
            renderer(container, data, profile, trace, width, scale, color)


def _render_two_col_tail(doc, data, profile, trace, width, scale) -> None:
    """技能与证书并排（ats-sectioned）。表格会被 ATS 解析，故该档案记为 medium。"""
    if not _skill_lines(data) or not (data.get("certificates") or []):
        _render_skills(doc, data, profile, trace, width, scale)
        _render_certificates(doc, data, profile, trace, width, scale)
        return
    table = doc.add_table(rows=1, cols=2)
    table.autofit = False
    _fixed_layout(table)
    _table_no_borders(table)
    cell_width = width / 2
    for index, cell in enumerate(table.rows[0].cells):
        # 同时设置列宽（w:gridCol）和单元格宽度（w:tcW）：
        # fixed layout 下两者不一致时，不同查看器会按不同宽度渲染。
        table.columns[index].width = Inches(cell_width)
        cell.width = Inches(cell_width)
    left_width = cell_width - CELL_MARGIN_IN * 2
    _render_skills(table.rows[0].cells[0], data, profile, trace, left_width, scale)
    _render_certificates(table.rows[0].cells[1], data, profile, trace, left_width, scale)


def _render_band(doc, data, profile, trace, width, scale) -> None:
    info = data.get("personal_info") or {}
    band = profile["header_band"]
    name = _safe(info.get("name")) or "姓名"
    contact = _join([info.get("phone"), info.get("email"), info.get("location"),
                     info.get("linkedin"), info.get("website")])
    table = doc.add_table(rows=1, cols=1)
    table.autofit = False
    _table_no_borders(table)
    cell = table.rows[0].cells[0]
    table.columns[0].width = Inches(width)
    cell.width = Inches(width)
    _shade_cell(cell, band["fill"])
    inner = width - CELL_MARGIN_IN * 2
    paragraph = _first_paragraph(cell)
    paragraph.paragraph_format.space_after = Pt(profile["name"]["space_after"] * scale)
    run = paragraph.add_run(name)
    run.bold = True
    run.font.size = Pt(profile["name"]["size"] * scale)
    run.font.color.rgb = RGBColor.from_string(band["text"])
    _apply_run_fonts(run, profile)
    _record(trace, name, profile["name"]["size"] * scale, inner,
            0.0, profile["name"]["space_after"] * scale)
    if contact:
        para = cell.add_paragraph()
        para.paragraph_format.space_after = Pt(profile["contact"]["space_after"] * scale)
        line = para.add_run(contact)
        line.font.size = Pt(profile["contact"]["size"] * scale)
        line.font.color.rgb = RGBColor.from_string(band["sub_text"])
        _apply_run_fonts(line, profile)
        _record(trace, contact, profile["contact"]["size"] * scale, inner,
                0.0, profile["contact"]["space_after"] * scale)


def _render_stack(doc, data, profile, trace, scale) -> None:
    width = content_width_in(profile)
    if profile["header_band"]:
        _render_band(doc, data, profile, trace, width, scale)
        # 色带与首个标题之间留一点距离，靠首个标题的 space_before 已足够。
    else:
        info = data.get("personal_info") or {}
        name = _safe(info.get("name")) or "姓名"
        name_spec = profile["name"]
        p = doc.add_paragraph()
        p.alignment = ALIGN[name_spec["align"]]
        p.paragraph_format.space_after = Pt(name_spec["space_after"] * scale)
        run = p.add_run(name)
        run.bold = True
        run.font.size = Pt(name_spec["size"] * scale)
        if name_spec["color"]:
            run.font.color.rgb = RGBColor.from_string(name_spec["color"])
        _apply_run_fonts(run, profile)
        _record(trace, name, name_spec["size"] * scale, width, 0.0, name_spec["space_after"] * scale)

        contact = _join([info.get("phone"), info.get("email"), info.get("location"),
                         info.get("linkedin"), info.get("website")])
        if contact:
            contact_spec = profile["contact"]
            para = doc.add_paragraph()
            para.alignment = ALIGN[contact_spec["align"]]
            para.paragraph_format.space_after = Pt(contact_spec["space_after"] * scale)
            line = para.add_run(contact)
            line.font.size = Pt(contact_spec["size"] * scale)
            _apply_run_fonts(line, profile)
            _record(trace, contact, contact_spec["size"] * scale, width,
                    0.0, contact_spec["space_after"] * scale)

    if profile["two_col_tail"]:
        keys = [k for k in profile["section_order"] if k not in {"skills", "certificates"}]
        # 两列表格放在倒数第二，让"其他信息"仍收尾。
        tail_index = keys.index("additional") if "additional" in keys else len(keys)
        _render_sections(doc, data, profile, keys[:tail_index], trace, width, scale)
        _render_two_col_tail(doc, data, profile, trace, width, scale)
        _render_sections(doc, data, profile, keys[tail_index:], trace, width, scale)
    else:
        _render_sections(doc, data, profile, profile["section_order"], trace, width, scale)


def _render_sidebar(doc, data, profile, traces, scale) -> None:
    info = data.get("personal_info") or {}
    sidebar = profile["sidebar"]
    total = content_width_in(profile)
    left_width = sidebar["width"]
    right_width = total - left_width

    table = doc.add_table(rows=1, cols=2)
    table.autofit = False
    _fixed_layout(table)
    _table_no_borders(table)
    left, right = table.rows[0].cells
    table.columns[0].width = Inches(left_width)
    table.columns[1].width = Inches(right_width)
    left.width = Inches(left_width)
    right.width = Inches(right_width)
    # 深色侧栏要铺满整页，否则看起来像半截色块；预留 0.08" 避免行高把内容顶到第 2 页。
    row = table.rows[0]
    row.height = Inches(usable_height_pt(profile) / 72 - 0.08)
    row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
    _shade_cell(left, sidebar["fill"])

    inner_left = left_width - CELL_MARGIN_IN * 2
    inner_right = right_width - CELL_MARGIN_IN * 2
    text = sidebar["text"]
    trace, right_trace = traces

    photo = _safe(info.get("photo"))
    if photo and Path(photo).exists():
        para = _first_paragraph(left)
        para.paragraph_format.space_after = Pt(6 * scale)
        para.add_run().add_picture(photo, width=Inches(sidebar["photo_width"]))
        trace.append(sidebar["photo_width"] * 72 * 1.4)

    name = _safe(info.get("name")) or "姓名"
    name_spec = profile["name"]
    para = _first_paragraph(left)
    para.alignment = ALIGN[name_spec["align"]]
    para.paragraph_format.space_after = Pt(name_spec["space_after"] * scale)
    run = para.add_run(name)
    run.bold = True
    run.font.size = Pt(name_spec["size"] * scale)
    run.font.color.rgb = RGBColor.from_string(name_spec["color"])
    _apply_run_fonts(run, profile)
    _record(trace, name, name_spec["size"] * scale, inner_left,
            0.0, name_spec["space_after"] * scale)

    contact_spec = profile["contact"]
    for value in (info.get("phone"), info.get("email"), info.get("location")):
        if not _safe(value):
            continue
        para = left.add_paragraph()
        para.paragraph_format.space_after = Pt(1.5 * scale)
        line = para.add_run(_safe(value))
        line.font.size = Pt(contact_spec["size"] * scale)
        line.font.color.rgb = RGBColor.from_string(contact_spec["color"])
        _apply_run_fonts(line, profile)
        _record(trace, _safe(value), contact_spec["size"] * scale, inner_left,
                0.0, 1.5 * scale)

    _render_sections(left, data, profile, profile.get("left_sections", []),
                     trace, inner_left, scale, color=text)
    _render_sections(right, data, profile, profile["section_order"],
                     right_trace, inner_right, scale)


def _tiny_tail(doc) -> None:
    """Word 要求表格后有一个段落，否则它会自己补一个空行把简历推成 2 页。"""
    tail = doc.add_paragraph()
    fmt = tail.paragraph_format
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(0)
    fmt.line_spacing = Pt(1)
    tail.add_run("").font.size = Pt(1)


def _render(data: dict[str, Any], profile: dict[str, Any], scale: float):
    doc = Document()
    section = doc.sections[0]
    # python-docx 默认模板是 Letter，必须显式改成 A4，否则右侧 tab 位和页数估算全错位。
    section.page_width = Inches(PAGE_WIDTH_IN)
    section.page_height = Inches(PAGE_HEIGHT_IN)
    margins = profile["margins"]
    section.top_margin = Inches(margins["top"])
    section.bottom_margin = Inches(margins["bottom"])
    section.left_margin = Inches(margins["left"])
    section.right_margin = Inches(margins["right"])

    normal = doc.styles["Normal"]
    _apply_fonts(normal, profile)
    normal.font.size = Pt(profile["body"]["size"] * scale)
    normal.paragraph_format.space_after = Pt(profile["body"]["space_after"] * scale)
    normal.paragraph_format.line_spacing = profile["body"]["line_spacing"]

    trace: list[float] = []
    traces = [trace]
    if profile["layout"] == "sidebar":
        right_trace: list[float] = []
        traces.append(right_trace)
        _render_sidebar(doc, data, profile, (trace, right_trace), scale)
        _tiny_tail(doc)
    else:
        _render_stack(doc, data, profile, trace, scale)
    return doc, traces


def build_resume(data: dict[str, Any], output: Path, style: str = DEFAULT_STYLE) -> Path:
    if not isinstance(data, dict):
        raise ValueError("简历 JSON 顶层必须是对象。")
    profile = get_profile(style)
    chosen = None
    for scale in profile["fit_scales"]:
        doc, traces = _render(data, profile, scale)
        pages = estimate_pages(traces, profile)
        chosen = (doc, scale, pages)
        if pages <= profile["max_pages"]:
            break
    doc, scale, pages = chosen
    output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output))
    build_resume.last_report = {  # type: ignore[attr-defined]
        "style": resolve_style(style),
        "scale": scale,
        "estimated_pages": pages,
        "max_pages": profile["max_pages"],
    }
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="根据结构化 JSON 生成可编辑 Word 简历")
    parser.add_argument("--input", help="简历 JSON 路径")
    parser.add_argument("--output", help="输出 DOCX 路径")
    parser.add_argument("--style", default=DEFAULT_STYLE,
                        help="样式 id，见 --list-styles；兼容旧值 ats / visual")
    parser.add_argument("--list-styles", action="store_true", help="列出全部可用样式")
    args = parser.parse_args()

    if args.list_styles:
        print(f"{'id':<16}{'家族':<8}{'ATS':<8}{'照片':<6}{'页数':<6}适用场景")
        for item in style_catalog():
            photo = "是" if item["supports_photo"] else "否"
            print(f"{item['id']:<16}{item['family']:<8}{item['ats_level']:<8}"
                  f"{photo:<6}{item['max_pages']:<6}{item['audience']}")
            print(f"{'':<16}{item['notes']}")
        return 0

    if not args.input or not args.output:
        parser.error("生成简历需要 --input 和 --output（或使用 --list-styles）")
    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        output = build_resume(data, Path(args.output), args.style)
        report = getattr(build_resume, "last_report", {})
        print(f"已生成 DOCX：{output.resolve()}")
        print(f"样式：{report.get('style')}（缩放 {report.get('scale')}）")
        pages = report.get("estimated_pages")
        if pages and pages > report.get("max_pages", 1):
            print(f"警告：估算 {pages} 页，超出该样式的 {report['max_pages']} 页上限；"
                  f"请删减内容或改用更紧凑的样式，不要靠删事实换页数。", file=sys.stderr)
        return 0
    except Exception as exc:
        print(f"生成失败：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
