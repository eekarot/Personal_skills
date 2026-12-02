#!/usr/bin/env python3
"""Generate an editable DOCX resume from normalized resume JSON."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

# East Asian font must be set explicitly. Setting only font.name writes
# w:ascii/w:hAnsi, so CJK runs fall back to whatever the viewer picks and
# renderers without that fallback show tofu boxes (口口口) instead of text.
LATIN_FONT = "Aptos"
EAST_ASIA_FONT = "微软雅黑"


def _apply_fonts(style) -> None:
    style.font.name = LATIN_FONT
    rpr = style.element.get_or_add_rPr()
    _set_rfonts(rpr)
    lang = rpr.find(qn("w:lang"))
    if lang is None:
        lang = OxmlElement("w:lang")
        rpr.append(lang)
    lang.set(qn("w:eastAsia"), "zh-CN")


def _set_rfonts(rpr) -> None:
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:ascii"), LATIN_FONT)
    rfonts.set(qn("w:hAnsi"), LATIN_FONT)
    rfonts.set(qn("w:eastAsia"), EAST_ASIA_FONT)
    rfonts.set(qn("w:cs"), LATIN_FONT)


def _apply_run_fonts(run) -> None:
    # A run that only sets w:ascii/w:hAnsi (what run.font.name does) loses the
    # East Asian font, so Chinese in that run renders as tofu boxes.
    _set_rfonts(run._element.get_or_add_rPr())


def _safe(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    return str(value).strip()


def _join_nonempty(values) -> str:
    return " | ".join(_safe(v) for v in values if _safe(v))


def _date_range(start, end) -> str:
    """Render a date range as `2023.09 – 2027.06` instead of `2023.09 | 2027.06`."""
    parts = [_safe(v) for v in (start, end) if _safe(v)]
    return " – ".join(parts)


def _add_section_heading(doc: Document, title: str, visual: bool) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(9)
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run(title)
    run.bold = True
    run.font.size = Pt(11 if visual else 10.5)
    _apply_run_fonts(run)
    if visual:
        run.font.color.rgb = RGBColor(31, 91, 145)


def _add_bullet(doc: Document, text: str) -> None:
    text = _safe(text)
    if not text:
        return
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.left_indent = Inches(0.18)
    p.add_run(text)


def _add_entry_title(doc: Document, left: str, right: str = "") -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(1)
    if left:
        r = p.add_run(left)
        r.bold = True
        r.font.size = Pt(9.5)
    if right:
        rr = p.add_run("    " + right)
        rr.italic = True
        rr.font.size = Pt(9)


def build_resume(data: dict[str, Any], output: Path, style: str = "ats") -> Path:
    if not isinstance(data, dict):
        raise ValueError("简历 JSON 顶层必须是对象。")

    visual = style == "visual"
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.55 if visual else 0.6)
    section.bottom_margin = Inches(0.55 if visual else 0.6)
    section.left_margin = Inches(0.7)
    section.right_margin = Inches(0.7)

    normal = doc.styles["Normal"]
    _apply_fonts(normal)
    normal.font.size = Pt(9.5)
    normal.paragraph_format.space_after = Pt(3)

    info = data.get("personal_info") or {}
    name = _safe(info.get("name")) or "姓名"
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(3)
    run = p.add_run(name)
    run.bold = True
    run.font.size = Pt(20 if visual else 18)
    if visual:
        run.font.color.rgb = RGBColor(31, 91, 145)

    contact = _join_nonempty([
        info.get("phone"), info.get("email"), info.get("location"),
        info.get("linkedin"), info.get("website")
    ])
    if contact:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(6)
        r = p.add_run(contact)
        r.font.size = Pt(8.5)

    summary = _safe(data.get("summary"))
    if summary:
        _add_section_heading(doc, "个人简介", visual)
        p = doc.add_paragraph(summary)
        p.paragraph_format.space_after = Pt(3)

    education = data.get("education") or []
    if education:
        _add_section_heading(doc, "教育经历", visual)
        for item in education:
            left = _join_nonempty([item.get("school"), item.get("degree"), item.get("major")])
            right = _date_range(item.get("start_date"), item.get("end_date"))
            _add_entry_title(doc, left, right)
            for detail in item.get("details") or []:
                _add_bullet(doc, detail)

    work = data.get("work_experience") or []
    if work:
        _add_section_heading(doc, "工作经历", visual)
        for item in work:
            left = _join_nonempty([item.get("company"), item.get("position"), item.get("location")])
            right = _date_range(item.get("start_date"), item.get("end_date"))
            _add_entry_title(doc, left, right)
            for bullet in item.get("highlights") or []:
                _add_bullet(doc, bullet)

    projects = data.get("project_experience") or []
    if projects:
        _add_section_heading(doc, "项目经历", visual)
        for item in projects:
            left = _join_nonempty([item.get("name"), item.get("role")])
            right = _date_range(item.get("start_date"), item.get("end_date"))
            _add_entry_title(doc, left, right)
            technologies = item.get("technologies") or []
            if technologies:
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(2)
                r = p.add_run("技术/工具：" + _join_nonempty(technologies))
                r.italic = True
                r.font.size = Pt(8.5)
            if _safe(item.get("background")):
                _add_bullet(doc, "项目背景：" + _safe(item.get("background")))
            for value in item.get("responsibilities") or []:
                _add_bullet(doc, value)
            for value in item.get("results") or []:
                _add_bullet(doc, value)
            for value in item.get("highlights") or []:
                _add_bullet(doc, value)

    skills = data.get("skills") or []
    if skills:
        _add_section_heading(doc, "专业技能", visual)
        for skill in skills:
            if isinstance(skill, str):
                _add_bullet(doc, skill)
            elif isinstance(skill, dict):
                category = _safe(skill.get("category"))
                items = skill.get("items") or []
                line = (category + "：" if category else "") + _join_nonempty(items)
                _add_bullet(doc, line)

    certificates = data.get("certificates") or []
    if certificates:
        _add_section_heading(doc, "证书与资质", visual)
        for value in certificates:
            _add_bullet(doc, value)

    additional = data.get("additional") or []
    if additional:
        _add_section_heading(doc, "其他信息", visual)
        for value in additional:
            _add_bullet(doc, value)

    output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output))
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="根据结构化 JSON 生成可编辑 Word 简历")
    parser.add_argument("--input", required=True, help="简历 JSON 路径")
    parser.add_argument("--output", required=True, help="输出 DOCX 路径")
    parser.add_argument("--style", choices=["ats", "visual"], default="ats")
    args = parser.parse_args()

    try:
        source = Path(args.input)
        if not source.exists():
            raise FileNotFoundError(f"找不到输入 JSON：{source}")
        data = json.loads(source.read_text(encoding="utf-8"))
        output = build_resume(data, Path(args.output), args.style)
        print(f"已生成 DOCX：{output.resolve()}")
        print(f"样式：{args.style}")
        return 0
    except Exception as exc:
        print(f"生成失败：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
