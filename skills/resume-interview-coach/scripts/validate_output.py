#!/usr/bin/env python3
"""Basic integrity checks for generated DOCX/PDF files."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def validate(path: Path) -> dict:
    report = {
        "file": str(path.resolve()),
        "exists": path.exists(),
        "size_bytes": path.stat().st_size if path.exists() else 0,
        "valid": False,
        "warnings": []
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
            from docx import Document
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
            report["valid"] = len(doc) > 0 and path.stat().st_size > 500
        except Exception as exc:
            report["warnings"].append(f"PDF 无法读取：{exc}")
    else:
        report["warnings"].append("当前仅支持验证 DOCX 和 PDF")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="验证输出的 DOCX/PDF 文件")
    parser.add_argument("file")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = validate(Path(args.file))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("验证结果：" + ("通过" if result["valid"] else "未通过"))
        print("文件：" + result["file"])
        print("大小：" + str(result["size_bytes"]) + " bytes")
        for warning in result["warnings"]:
            print("警告：" + warning)
    return 0 if result["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
