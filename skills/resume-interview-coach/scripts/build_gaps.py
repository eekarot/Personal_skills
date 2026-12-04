#!/usr/bin/env python3
"""从质检结果生成「补充信息清单」（gaps.md）。

设计分工：
- 脚本负责确定性的部分——哪些要点缺锚点、缺哪一格、按收益排序、编号、统一措辞。
  （这些手写极容易漏条或排序不一致，而且漏了没人发现。）
- 填空句（`<!--FILL: ...-->` 里那句）由调用者写。它要贴合具体经历，
  硬套模板会生成「__ 款产品」这种别扭句子。

用法：
    python scripts/build_gaps.py --resume resume_output/resume_general.json \\
        --source resume_output/parsed_resume.json --output resume_output/gaps.md

    # 交付前检查填空句是否都已写好（有残留则退出码 1）
    python scripts/build_gaps.py --check resume_output/gaps.md

清单硬上限 5 条（MAX_GAPS）：超过 5 条的清单完成率会断崖下跌，
缺口多于 5 条时只保留收益最高的 5 条，其余在文件末尾集中列出，不展开格式。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lint_resume_content import (  # noqa: E402
    GAP_PRIORITY,
    MIN_ANCHOR_RATIO,
    _load_source,
    lint,
    missing_anchor,
)

MAX_GAPS = 5
REQUIRED_GAPS = 2
FILL_MARKER = "<!--FILL"

# 缺口类型：按招聘方的关注度排序，也决定「必答」优先给谁。
GAP_TYPES = {
    "结果": {
        "ask": "**缺的是**：结果 —— 这件事后来怎么样了？被采用、被沿用，还是只交了作业。",
        "gradients": [
            ("被采用", "「上线后门店一直在用」"),
            ("被沿用", "「后来同组做同类图都照这个版式」"),
            ("记不清", "「交上去了，有没有沿用我不清楚」"),
        ],
    },
    "规模": {
        "ask": "**缺的是**：规模 —— 招聘方想知道几款 / 几条 / 几家 / 什么量级。",
        "gradients": [
            ("精确", "「12 条」「3 款」「8 家门店」，填你手上的真实数量"),
            ("区间", "「3 个月，每周 1–2 条」「做了十来版」"),
            ("模糊量级", "「两三千粉左右」「二十来家」也够用"),
        ],
    },
    "方法": {
        "ask": "**缺的是**：方法 —— 有没有沉淀成模板 / 规范 / 流程？后来谁在用？",
        "gradients": [
            ("有文件", "「整理了一份字幕样式和命名规范，组里 3 个人在用」"),
            ("有人接手", "「做完交接过一次，新人照着走」"),
            ("只有口头", "「没落成文档，只在组内口头同步」"),
        ],
    },
    "难点": {
        "ask": "**缺的是**：难点 —— 最麻烦的地方是什么？限制条件下你怎么取舍。",
        "gradients": [
            ("具体冲突", "「限时 15 秒，客户要求塞进 3 个卖点，我砍到 2 个」"),
            ("约束条件", "「素材只有门店实拍，没有棚拍预算」"),
            ("记不清", "「时间太久，细节记不清了」"),
        ],
    },
}
TYPE_ORDER = {name: index for index, name in enumerate(GAP_PRIORITY)}

REQUIRED_NOTE = "【必答】"
OPTIONAL_NOTE = "【建议】"

_ENTRY_LOCATION = re.compile(
    r"^(work_experience|project_experience)\[(\d+)\]\.(highlights|responsibilities|results)\[(\d+)\]$"
)
_SECTION_LABEL = {"work_experience": "工作经历", "project_experience": "项目经历"}
_BULLET_IDEOGRAPH = "①②③④⑤⑥⑦⑧⑨⑩"


def _describe_location(resume: dict[str, Any], location: str) -> str:
    """把 `work_experience[1].highlights[2]` 变成人能读的定位。"""
    match = _ENTRY_LOCATION.match(location)
    if not match:
        return location
    section, entry_index, _field, bullet_index = match.groups()
    entries = resume.get(section) or []
    entry = entries[int(entry_index) - 1] if int(entry_index) <= len(entries) else {}
    if not isinstance(entry, dict):
        entry = {}
    name = entry.get("company") or entry.get("name") or entry.get("title") or ""
    position = entry.get("position") or entry.get("role") or ""
    parts = [_SECTION_LABEL.get(section, section)]
    if name:
        parts.append(str(name))
    if position:
        parts.append(str(position))
    parts.append(f"第 {bullet_index} 条")
    return " · ".join(parts)


def collect_gaps(resume: dict[str, Any], source_text: str) -> list[dict[str, Any]]:
    """从质检结果里取出所有「缺锚点」的要点，按收益排序。"""
    result = lint(resume, source_text)
    texts = {item["location"]: item["text"] for item in result["comparisons"]}
    gaps = []
    for order, issue in enumerate(result["issues"]):
        if issue["check"] != "缺锚点":
            continue
        location = issue["location"]
        text = texts.get(location)
        if not text:
            continue
        gap_type = missing_anchor(text) or "规模"
        gaps.append(
            {
                "location": location,
                "label": _describe_location(resume, location),
                "text": text,
                "type": gap_type,
                "order": order,
            }
        )
    gaps = _interleave_by_entry(gaps)
    for index, gap in enumerate(gaps):
        gap["required"] = index < REQUIRED_GAPS
    return gaps, result


def _entry_key(location: str) -> str:
    """同一段经历/项目的缺口归一组，排序时用来保证每段经历都被问到。"""
    match = re.match(r"^([a-z_]+\[\d+\])", location)
    return match.group(1) if match else "summary"


def _interleave_by_entry(gaps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按经历轮流取一条。

    只按缺口类型排序的话，一段经历有 5 条要点就会把清单占满，另一段经历
    一条问题都问不到——用户补完回到简历上，才发现半边身子没补。
    """
    buckets: dict[str, list[dict[str, Any]]] = {}
    for gap in gaps:
        buckets.setdefault(_entry_key(gap["location"]), []).append(gap)
    ordered: list[dict[str, Any]] = []
    while any(buckets.values()):
        for key in list(buckets):
            if buckets[key]:
                ordered.append(buckets[key].pop(0))
    return ordered


def render_gaps(resume: dict[str, Any], result: dict[str, Any], gaps: list[dict[str, Any]]) -> str:
    anchor_issue = next((i for i in result["issues"] if i["check"] == "锚点比例"), None)
    total = len(gaps)
    shown = gaps[:MAX_GAPS]
    hidden = gaps[MAX_GAPS:]
    required = sum(1 for gap in shown if gap["required"])
    optional = len(shown) - required
    current = re.search(r"(\d+/\d+)", anchor_issue["message"]) if anchor_issue else None
    current_ratio = current.group(1) if current else "0/0"

    lines = [
        f"# 补充信息清单（{len(shown)} 条，约 3 分钟）",
        "",
        "> 这份简历现在就能投，下面这些是可选的升级项。",
        '> 补一条 = 一条要点从「职责描述」变成「有证据的战绩」。',
        '> 答不上来就写「跳过」。我不会替你编数字——编了面试第一轮就会被问穿。',
        "",
        f"- 缺口总数：{total}；本清单展开 {len(shown)} 条（必答 {required} / 建议 {optional}），"
        + (f"另有 {len(hidden)} 条列在末尾" if hidden else "全部在此"),
    ]
    if anchor_issue:
        lines.append(f"- 现状：{anchor_issue['message']}")
    lines += ["", "---", ""]

    for index, gap in enumerate(shown):
        mark = _BULLET_IDEOGRAPH[index] if index < len(_BULLET_IDEOGRAPH) else f"({index + 1})"
        note = REQUIRED_NOTE if gap["required"] else OPTIONAL_NOTE
        spec = GAP_TYPES[gap["type"]]
        lines += [
            f"## {mark} {gap['label']}　{note}",
            "",
            f"简历上现在是：**{gap['text']}**",
            "",
            spec["ask"],
            "**补上之后**：这条会从「职责描述」变成「有证据的战绩」。",
            "",
            "请在这句里填空：",
            "",
            f"> {FILL_MARKER}: {gap['text']}-->",
            "",
            "说不出精确数字，用下面任一种也算数：",
            "",
        ]
        lines += [f"- {label}：{example}" for label, example in spec["gradients"]]
        lines += ["", "---", ""]

    if hidden:
        lines += [
            f"## 另有 {len(hidden)} 条缺口未展开",
            "",
            "补完上面这些再看要不要弄：",
            "",
        ]
        lines += [f"- {gap['label']}：{gap['text']}" for gap in hidden]
        lines += ["", "---", ""]

    lines += [
        "## 交回方式",
        "",
        f"把上面 {len(shown)} 条填空后的句子直接贴回来就行，不用整理格式。",
        "我会更新事实台账（`resume_facts.json`，标 `user_provided`）、重跑质检，再出一版。",
        "",
        f"目标：锚点比例从 {current_ratio} 提到 {MIN_ANCHOR_RATIO:.0%} 以上。",
        "",
    ]
    return "\n".join(lines)


def check_filled(path: Path) -> int:
    """交付前检查：不允许带占位符出门。"""
    if not path.exists():
        print(f"找不到文件：{path}", file=sys.stderr)
        return 1
    text = path.read_text(encoding="utf-8")
    pending = text.count(FILL_MARKER)
    if pending:
        print(f"未完成：还有 {pending} 处填空句没写（搜索 {FILL_MARKER}）", file=sys.stderr)
        return 1
    print(f"检查通过：{path.name} 里的填空句都已写好")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="生成补充信息清单 gaps.md")
    parser.add_argument("--resume", help="resume_general.json 或 resume_targeted.json")
    parser.add_argument("--source", help="parse_resume.py 产出的 parsed_resume.json，用来跑质检")
    parser.add_argument("--output", help="输出的 gaps.md 路径")
    parser.add_argument("--check", metavar="GAPS_MD", help="检查句中的填空是否都已写好")
    args = parser.parse_args()

    if args.check:
        return check_filled(Path(args.check))
    if not args.resume or not args.output:
        parser.error("需要 --resume 与 --output")

    import json

    resume = json.loads(Path(args.resume).read_text(encoding="utf-8"))
    source_text = _load_source(Path(args.source)) if args.source else ""
    gaps, result = collect_gaps(resume, source_text)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    if not gaps:
        output.write_text("# 补充信息清单\n\n本次没有缺口：所有要点都已含锚点，无需补充。\n",
                          encoding="utf-8")
        print(f"已写入：{output}（无缺口）")
        return 0

    output.write_text(render_gaps(resume, result, gaps), encoding="utf-8")
    shown = min(len(gaps), MAX_GAPS)
    print(f"已写入：{output}")
    print(f"缺口 {len(gaps)} 条，展开 {shown} 条；下一步为 {shown} 处 {FILL_MARKER} 写填空句")
    return 0


if __name__ == "__main__":
    sys.exit(main())
