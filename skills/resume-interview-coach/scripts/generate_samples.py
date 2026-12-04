#!/usr/bin/env python3
"""Render every style profile with one sample resume so the templates can be seen.

This is the only reliable way to choose a template: a style id and a paragraph of
metadata are not enough to judge what the page looks like.

    python scripts/generate_samples.py
    python scripts/generate_samples.py --input tests/sample_resume.json --output docs/samples
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from docx import Document

from export_pdf import convert, find_libreoffice
from generate_resume import build_resume
from resume_styles import STYLE_PROFILES

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "tests" / "sample_resume.json"
DEFAULT_OUTPUT = ROOT / "docs" / "samples"


def _collect(parts: list[str]) -> str:
    """去掉项目符号和分隔符，只留下内容字符。"""
    return "".join(ch for ch in "".join(parts) if ch not in " 	· |、，。：（）()")


def _page_count(docx: Path) -> str:
    """Return the real page count when LibreOffice is available, else the estimate."""
    if find_libreoffice():
        try:
            pdf = convert(docx, docx.with_suffix(".pdf"))
            try:
                import pymupdf as fitz
            except ImportError:
                import fitz
            with fitz.open(str(pdf)) as doc:
                return str(len(doc))
        except Exception:
            pass
    return "~" + str(build_resume.last_report.get("estimated_pages", "?"))


def main() -> int:
    parser = argparse.ArgumentParser(description="用同一份样例简历渲染全部样式，供人工选型")
    parser.add_argument("--input", default=str(DEFAULT_INPUT))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()

    source = Path(args.input)
    if not source.exists():
        print(f"找不到样例简历：{source}", file=sys.stderr)
        return 2
    data = json.loads(source.read_text(encoding="utf-8"))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)

    print(f"{'样式':<16}{'家族':<8}{'ATS':<8}{'页数':<6}说明")
    for style_id, profile in STYLE_PROFILES.items():
        target = out / f"{style_id}.docx"
        build_resume(data, target, style_id)
        pages = _page_count(target)
        print(f"{style_id:<16}{profile['family']:<8}{profile['ats_level']:<8}{pages:<6}{profile['notes']}")

    # 内容一致性：模板只许改样子，不许改内容。
    # 不同版式会把联系方式拆成多行、或用不同的项目符号，所以按"字符多重集"比较：
    # 丢内容会少字符，塞内容会多字符，顺序和分隔符的差异被忽略。
    signatures = []
    for style_id in STYLE_PROFILES:
        doc = Document(str(out / f"{style_id}.docx"))
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    parts.extend(p.text for p in cell.paragraphs if p.text.strip())
        normalized = "".join(sorted(_collect(parts)))
        signatures.append((style_id, normalized, parts))
    baseline_id, baseline, _ = signatures[0]
    for style_id, signature, parts in signatures[1:]:
        if signature != baseline:
            missing = [t for t in _collect(signatures[0][2]) if t not in _collect(parts)]
            extra = [t for t in _collect(parts) if t not in _collect(signatures[0][2])]
            print(f"警告：{style_id} 与 {baseline_id} 的内容不一致"
                  f"（缺少 {len(missing)} 处，多出 {len(extra)} 处）：{missing[:3]} {extra[:3]}",
                  file=sys.stderr)
            return 1
    print(f"\n已生成 {len(STYLE_PROFILES)} 个样张：{out.resolve()}")
    print("说明：content-identical 校验通过，模板只影响版式。")
    if not find_libreoffice():
        print("提示：未找到 LibreOffice，页数为估算值；安装后可输出 PDF 样张。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
