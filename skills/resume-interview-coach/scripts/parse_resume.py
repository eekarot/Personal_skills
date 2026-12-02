#!/usr/bin/env python3
"""Extract text from DOCX, text-based/scanned PDF, and common image formats."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def _extract_docx(path: Path) -> dict[str, Any]:
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError("缺少 python-docx，请运行 pip install -r requirements.txt") from exc

    doc = Document(str(path))
    blocks = []
    # Preserve paragraph/table order as stored in the DOCX body.
    from docx.text.paragraph import Paragraph
    from docx.table import Table

    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(child, doc)
            text = para.text.strip()
            if text:
                blocks.append({"type": "paragraph", "text": text})
        elif tag == "tbl":
            table = Table(child, doc)
            rows = []
            for row in table.rows:
                cells = [cell.text.strip().replace("\n", " / ") for cell in row.cells]
                if any(cells):
                    rows.append(cells)
            if rows:
                blocks.append({"type": "table", "rows": rows})

    text_parts = []
    for block in blocks:
        if block["type"] == "paragraph":
            text_parts.append(block["text"])
        else:
            text_parts.extend([" | ".join(row) for row in block["rows"]])

    return {
        "source_type": "docx",
        "pages": [],
        "blocks": blocks,
        "text": "\n".join(text_parts),
        "extraction_warnings": []
    }


def _rapid_ocr(image) -> tuple[str, list[str]]:
    warnings = []
    try:
        from rapidocr_onnxruntime import RapidOCR
    except Exception:
        return "", ["RapidOCR 未安装。运行 pip install -r requirements-ocr.txt，或使用 Agent 视觉能力识别。"]

    try:
        import numpy as np
        import PIL.Image
        if isinstance(image, PIL.Image.Image):
            image = np.array(image.convert("RGB"))
        engine = RapidOCR()
        result, _ = engine(image)
        lines = []
        for item in result or []:
            # RapidOCR commonly returns [box, text, score].
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                lines.append(str(item[1]))
        return "\n".join(lines), warnings
    except Exception as exc:
        return "", [f"OCR 执行失败：{exc}"]


def _extract_image(path: Path, do_ocr: bool) -> dict[str, Any]:
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("缺少 Pillow，请运行 pip install -r requirements.txt") from exc

    image = Image.open(path).convert("RGB")
    warnings = []
    text = ""
    if do_ocr:
        text, warnings = _rapid_ocr(image)
    else:
        warnings.append("未执行 OCR。可使用 --ocr，或让支持视觉能力的 Agent 直接读取图片。")

    return {
        "source_type": "image",
        "pages": [{"page": 1, "text": text}],
        "blocks": [],
        "text": text,
        "image": {"width": image.width, "height": image.height},
        "extraction_warnings": warnings
    }


def _extract_pdf(path: Path, do_ocr: bool) -> dict[str, Any]:
    try:
        # PyMuPDF >= 1.24 exposes the modern module name; `fitz` is a legacy
        # alias that already warns and is scheduled for removal.
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError as exc:
            raise RuntimeError("缺少 PyMuPDF，请运行 pip install -r requirements.txt") from exc

    doc = fitz.open(str(path))
    pages = []
    warnings = []
    for index, page in enumerate(doc, start=1):
        text = page.get_text("text").strip()
        if len(text) < 20 and do_ocr:
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            try:
                from PIL import Image
                import io
                image = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
                ocr_text, ocr_warnings = _rapid_ocr(image)
                if ocr_text:
                    text = ocr_text
                warnings.extend([f"第 {index} 页：{w}" for w in ocr_warnings])
            except Exception as exc:
                warnings.append(f"第 {index} 页 OCR 失败：{exc}")
        elif len(text) < 20:
            warnings.append(f"第 {index} 页文本较少，可能是扫描页；可使用 --ocr。")
        pages.append({"page": index, "text": text})

    return {
        "source_type": "pdf",
        "pages": pages,
        "blocks": [],
        "text": "\n\n".join(f"[第 {p['page']} 页]\n{p['text']}" for p in pages),
        "page_count": len(doc),
        "extraction_warnings": warnings
    }


def extract_file(path: Path, do_ocr: bool = False) -> dict[str, Any]:
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"输入文件不存在：{path}")
    ext = path.suffix.lower()
    if ext == ".docx":
        result = _extract_docx(path)
    elif ext == ".pdf":
        result = _extract_pdf(path, do_ocr)
    elif ext in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}:
        result = _extract_image(path, do_ocr)
    else:
        raise ValueError(f"暂不支持该文件格式：{ext}。支持 DOCX、PDF、PNG、JPG、JPEG、WEBP、TIF、BMP。")

    result["source_file"] = str(path.resolve())
    result["file_name"] = path.name
    result["text_length"] = len(result.get("text", ""))
    if not result.get("text", "").strip():
        result["extraction_warnings"].append("没有提取到可用文本；请检查文件或使用 Agent 视觉能力复核。")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="解析 DOCX、PDF 或图片简历并输出 JSON")
    parser.add_argument("input", help="简历文件路径")
    parser.add_argument("--output", help="JSON 输出路径；不指定时输出到标准输出")
    parser.add_argument("--ocr", action="store_true", help="对图片和疑似扫描 PDF 执行 RapidOCR")
    args = parser.parse_args()

    try:
        result = extract_file(Path(args.input), args.ocr)
        payload = json.dumps(result, ensure_ascii=False, indent=2)
        if args.output:
            out = Path(args.output)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(payload, encoding="utf-8")
            print(f"已写入：{out.resolve()}")
            print(f"提取字符数：{result['text_length']}")
            if result["extraction_warnings"]:
                print("警告：" + "；".join(result["extraction_warnings"]))
        else:
            print(payload)
        return 0
    except Exception as exc:
        print(f"解析失败：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
