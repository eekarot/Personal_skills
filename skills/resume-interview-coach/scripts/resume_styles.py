#!/usr/bin/env python3
"""Resume style profiles.

A profile is pure data: fonts, sizes, colours, spacing, layout family and the
ATS risk declaration. `generate_resume.py` renders from it and never hard-codes
a number; `validate_output.py` reads the same profile to check the result.

Adding a template = adding an entry to STYLE_PROFILES. Do not add a second
rendering mechanism (e.g. placeholder injection into a .docx): the previous
version shipped two `templates/*.docx` files that no code ever used, and the
"visual" style was silently identical to the ATS one.
"""
from __future__ import annotations

import math
from typing import Any

PAGE_WIDTH_IN = 8.27   # A4
PAGE_HEIGHT_IN = 11.69

# 行高系数：实测微软雅黑在 Word 里的单倍行高约 1.72 em（用 A4 渲染结果反推，
# 见 tests/test_resume_quality.py 的页数用例）。按 1.32 em 估算会把 2 页算成 1 页。
LINE_HEIGHT_FACTOR_CJK = 1.72
LINE_HEIGHT_FACTOR_LATIN = 1.30

# 估算留 1% 余量即可：实测 Word 渲染与估算相差 < 1%，3% 余量会把刚好 1 页的
# 简历误报成 2 页。真正的跨渲染器风险靠 validate_output.py --render 兜底。
PAGE_SAFETY = 0.99

BASE: dict[str, Any] = {
    "family": "ats",
    "ats_level": "safe",          # safe | medium | risky
    "supports_photo": False,
    "layout": "stack",            # stack | sidebar
    "max_pages": 1,
    "audience": "",
    "notes": "",
    "margins": {"top": 0.6, "bottom": 0.6, "left": 0.7, "right": 0.7},
    "fonts": {"latin": "Aptos", "east_asia": "微软雅黑"},
    "name": {"size": 18, "bold": True, "color": None, "align": "center", "space_after": 3},
    "contact": {"size": 8.5, "color": None, "align": "center", "space_after": 6},
    "heading": {
        "size": 10.5, "bold": True, "color": None, "space_before": 9, "space_after": 4,
        "border": {"sz": 6, "color": "BFBFBF"}, "shading": None, "left_bar": None, "indent": 0.0,
    },
    "entry": {"size": 9.5, "date_size": 9.0, "date_italic": True, "date_color": "595959",
               "space_before": 4, "space_after": 1},
    "body": {"size": 9.5, "space_after": 3, "line_spacing": 1.05},
    "bullet": {"space_after": 2, "indent": 0.18},
    "label": {"size": 8.5, "italic": True},
    "header_band": None,
    "sidebar": None,
    "two_col_tail": False,
    "fit_scales": [1.0, 0.96, 0.92],
    "section_order": ["summary", "education", "work", "project", "skills", "certificates", "additional"],
}

SECTION_TITLES = {
    "summary": "个人简介",
    "education": "教育背景",
    "work": "工作经历",
    "project": "项目经历",
    "skills": "专业技能",
    "certificates": "证书与资质",
    "additional": "其他信息",
}


def _merge(base: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    merged = {}
    for key, value in base.items():
        if key in overrides and isinstance(value, dict) and isinstance(overrides[key], dict):
            merged[key] = {**value, **overrides[key]}
        elif key in overrides:
            merged[key] = overrides[key]
        else:
            merged[key] = dict(value) if isinstance(value, dict) else value
    for key, value in overrides.items():
        merged.setdefault(key, value)
    return merged


STYLE_PROFILES: dict[str, dict[str, Any]] = {
    "ats-classic": _merge(BASE, {
        "audience": "通用、网申、ATS 解析",
        "notes": "单栏，标题加粗+下细线，日期右对齐",
    }),
    "ats-compact": _merge(BASE, {
        "audience": "校招、经历多想压进 1 页",
        "notes": "9pt 正文、无标题装饰、间距最紧",
        "margins": {"top": 0.5, "bottom": 0.5, "left": 0.65, "right": 0.65},
        "heading": {"size": 10, "space_before": 7, "space_after": 3, "border": None},
        "entry": {"size": 9.2, "date_size": 8.8, "space_before": 3, "space_after": 1},
        "body": {"size": 9.0, "space_after": 2, "line_spacing": 1.0},
        "bullet": {"space_after": 1, "indent": 0.16},
        "fit_scales": [1.0, 0.97],
    }),
    "ats-serif": _merge(BASE, {
        "audience": "国企、公务员、传统行业",
        "notes": "标题宋体，无彩色，姓名居中",
        "fonts": {"latin": "Times New Roman", "east_asia": "宋体"},
        "heading": {"size": 11, "border": {"sz": 8, "color": "000000"}},
    }),
    "ats-accent": _merge(BASE, {
        "ats_level": "medium",
        "audience": "互联网、希望比 classic 醒目",
        "notes": "标题左侧 3pt 色块 + 姓名用主色，正文仍为纯文本",
        "name": {"color": "1F5B91"},
        "heading": {"color": "1F5B91", "left_bar": {"sz": 18, "color": "1F5B91"}, "indent": 0.08},
    }),
    "ats-sectioned": _merge(BASE, {
        "ats_level": "medium",
        "audience": "技能/证书多、想省空间",
        "notes": "技能与证书用底部两列表格呈现，表格会被 ATS 解析，故记为 medium",
        "two_col_tail": True,
    }),
    "visual-band": _merge(BASE, {
        "family": "visual",
        "ats_level": "medium",
        "audience": "设计/新媒体岗，导出 PDF 投递",
        "notes": "顶部色带承载姓名与联系方式，标题带底色块",
        "margins": {"top": 0.5, "bottom": 0.55, "left": 0.7, "right": 0.7},
        "header_band": {"fill": "1F5B91", "text": "FFFFFF", "sub_text": "DCE9F5"},
        "heading": {"shading": "1F5B91", "color": "FFFFFF", "border": None, "indent": 0.06},
        "name": {"size": 20},
        "body": {"size": 9.5, "space_after": 3, "line_spacing": 1.05},
    }),
    "visual-sidebar": _merge(BASE, {
        "family": "visual",
        "ats_level": "risky",
        "supports_photo": True,
        "layout": "sidebar",
        "audience": "设计岗内推/作品集配套，只投 PDF",
        "notes": "左侧深色栏放照片/联系方式/技能，右侧放经历；含表格，网申系统不要用",
        "margins": {"top": 0.45, "bottom": 0.45, "left": 0.5, "right": 0.5},
        "sidebar": {
            "width": 2.15,
            "fill": "1F2A44",
            "text": "FFFFFF",
            "muted": "C9D3E3",
            "photo_width": 1.05,
        },
        "name": {"size": 16, "align": "left", "color": "FFFFFF"},
        "contact": {"size": 8.5, "align": "left", "color": "C9D3E3", "space_after": 4},
        "heading": {"size": 10, "border": None, "shading": None, "space_before": 8},
        "entry": {"size": 9.5, "date_size": 9.0, "space_before": 4},
        "body": {"size": 9.2, "space_after": 2, "line_spacing": 1.0},
        "bullet": {"space_after": 1.5, "indent": 0.16},
        "section_order": ["education", "work", "project", "additional"],
        "left_sections": ["summary", "skills", "certificates"],
        "fit_scales": [1.0, 0.96],
    }),
}

ALIASES = {"ats": "ats-classic", "visual": "visual-band"}
DEFAULT_STYLE = "ats-classic"


def resolve_style(name: str | None) -> str:
    key = (name or DEFAULT_STYLE).strip()
    key = ALIASES.get(key, key)
    if key not in STYLE_PROFILES:
        raise ValueError(f"未知样式：{name}。可选：{', '.join(STYLE_PROFILES)}")
    return key


def get_profile(name: str | None) -> dict[str, Any]:
    return STYLE_PROFILES[resolve_style(name)]


def style_catalog() -> list[dict[str, Any]]:
    return [{"id": key, **value} for key, value in STYLE_PROFILES.items()]


def content_width_in(profile: dict[str, Any]) -> float:
    margins = profile["margins"]
    return PAGE_WIDTH_IN - margins["left"] - margins["right"]


def usable_height_pt(profile: dict[str, Any]) -> float:
    margins = profile["margins"]
    return (PAGE_HEIGHT_IN - margins["top"] - margins["bottom"]) * 72


def text_width_pt(text: str, size_pt: float) -> float:
    width = 0.0
    for char in text:
        code = ord(char)
        if code > 0x2E80:            # CJK / 全角
            width += size_pt
        elif char == " ":
            width += size_pt * 0.28
        else:
            width += size_pt * 0.55
    return width


def estimate_lines(text: str, size_pt: float, width_in: float) -> int:
    usable = width_in * 72
    if usable <= 0 or not text:
        return 1
    return max(1, math.ceil(text_width_pt(text, size_pt) / usable - 1e-6))


def line_height_factor(text: str) -> float:
    return LINE_HEIGHT_FACTOR_CJK if any(ord(c) > 0x2E80 for c in text) else LINE_HEIGHT_FACTOR_LATIN


def paragraph_height_pt(text: str, size_pt: float, width_in: float,
                        space_before: float = 0.0, space_after: float = 0.0,
                        line_spacing: float = 1.0) -> float:
    lines = estimate_lines(text, size_pt, width_in)
    return lines * size_pt * line_height_factor(text) * line_spacing + space_before + space_after


def fit_height_pt(profile: dict[str, Any]) -> float:
    return usable_height_pt(profile) * PAGE_SAFETY


def estimate_pages(traces, profile: dict[str, Any]) -> int:
    """Estimate page count from one trace (stack layout) or several (sidebar).

    侧栏版式左右两栏是并排的，把两栏高度相加会把 1 页算成 2 页，
    所以传多组 trace 时取各栏页数的最大值。
    """
    if traces and isinstance(traces[0], (int, float)):
        traces = [traces]
    usable = fit_height_pt(profile)
    worst = 1
    for trace in traces:
        pages, filled = 1, 0.0
        for height in trace:
            if filled + height > usable:
                pages += 1
                filled = height
            else:
                filled += height
        worst = max(worst, pages)
    return worst
