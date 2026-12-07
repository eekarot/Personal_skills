#!/usr/bin/env python3
"""Content lint for an optimized resume JSON.

Checks the things a human reviewer keeps missing:
- bullets that are just the original sentence with a new verb (copy-paste rewrites)
- bullets with no anchor (no number, no scale, no deliverable, no difficulty)
- empty filler phrases
- strong claims (独立/主导/统筹) that appear without support in the source
- facts that existed in the original resume but vanished from the new one
  (numbers, awards, phone number, email)

Exit code is 1 when at least one `error` is found, so a skill workflow can gate
on it before generating the DOCX.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import difflib
import json
import re
import sys
from pathlib import Path
from typing import Any

SIMILARITY_LIMIT = 0.60
# 原文只有十几个字的短事实句（"负责品类调研""完成抖音账号视频剪辑"）本身没多少
# 可改写的空间，按 60% 判会把合法改写也拦住；短句只在几乎逐字复制时才报警。
SHORT_SENTENCE_CHARS = 20
SHORT_SENTENCE_LIMIT = 0.85
MAX_BULLET_CHARS = 45
MAX_SUMMARY_CHARS = 100
MIN_ANCHOR_RATIO = 0.8

STRONG_CLAIMS = ("独立", "主导", "统筹", "牵头", "全流程", "全权", "从0到1", "主持")

EMPTY_PHRASES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"负责[^，。；]{0,8}工作"), "负责…工作"),
    (re.compile(r"参与[^，。；]{0,8}(相关|等)"), "参与…相关/等"),
    (re.compile(r"具备[^，。；]{0,10}能力"), "具备…能力"),
    (re.compile(r"协助完成[^，。；]{0,10}等"), "协助完成…等"),
    (re.compile(r"认真|积极|良好|优秀|一定程度|相关工作"), "自我评价词"),
    (re.compile(r"学习能力强|沟通能力强|抗压能力"), "无证据的自我评价"),
]

# 锚点分四维，缺哪一维决定该问用户什么（见 build_gaps.py）。
# 判定必须"数字 + 单位"成对出现：只按单位关键词匹配会把「版式」「门店」「个人」
# 当成数量，于是「协助优化版式」这种纯职责句被误判为有锚点。
ANCHOR_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("结果", re.compile(r"获(?!得|取)|获奖|获评|荣获|评为|采用|沿用|上线|验收|复购|转化")),
    ("规模", re.compile(
        r"\d+\s*(?:条|个|次|人|家|款|套|版|场|篇|屏|张|轮|周|天|小时|门店|粉丝|万|%|GB|MB|SKU)"
        r"|(?:前|近|约)\s*\d+\s*%"
        r"|(?:多|数|数十|上百|近半)\s*(?:个|家|款|条|次|人)"
        r"|全国|大区",
        re.IGNORECASE)),
    ("方法", re.compile(r"模板|规范|流程|脚本|复用|清单|标准|SOP|文档")),
    ("难点", re.compile(r"难度|限制|压缩|超时|返工|来不及|冲突|预算|只有一个")),
]
ANCHOR_DIMENSIONS = tuple(name for name, _ in ANCHOR_PATTERNS)
YEAR_LIKE = re.compile(r"^(19|20)\d\d(\.\d+)?$")
YEAR_IN_TEXT = re.compile(r"(19|20)\d\d(?:\.\d+)?(?:年)?")

# 日期、电话、邮箱里的数字不是人事数据，先剥离再比对，否则 2001-03-15 会被拆成 03 和 15。
NON_FACT_NUMBERS = re.compile(
    r"第\s*\d+\s*页"
    r"|1[3-9]\d{9}"
    r"|1\d{2}-\d{4}-\d{4}"
    r"|\d{4}[-/]\d{1,2}[-/]\d{1,2}(?!\d)"
    r"|(?:19|20)\d\d\s*[-–—.]\s*\d{1,2}(?!\d)"
    r"|[\w.+-]+@[\w-]+\.[\w.]+"
)

AWARD_KEYWORDS = (
    "优秀干事", "奖学金", "一等奖", "二等奖", "三等奖", "优秀学生",
    "优秀毕业生", "优秀奖", "冠军", "亚军", "季军",
)


def _norm(text: str) -> str:
    return re.sub(r"[\s，。；、：:,.!？?·\-—–|/()（）\[\]【】\"'“”‘’]", "", text)


def _similarity(a: str, b: str) -> float:
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return 0.0
    return difflib.SequenceMatcher(None, na, nb).ratio()


def source_sentences(source_text: str) -> list[str]:
    parts = re.split(r"[。；;\n]", source_text)
    seen: list[str] = []
    for part in parts:
        text = part.strip(" \t\r❖•-—")
        if len(_norm(text)) >= 6 and text not in seen:
            seen.append(text)
    return seen


def source_windows(sentences: list[str]) -> list[str]:
    """相邻两句拼成的窗口。

    原文里"完成抖音账号视频剪辑；独立完成广告短视频剪辑……"这种分号句，
    按句子比对时每个短句都能单独放过（短句阈值 85%），但把两个短句原样拼成
    一条要点，正是"合并句子造成信息膨胀"的典型手法，必须能被抓到。
    """
    return [sentences[i] + sentences[i + 1] for i in range(len(sentences) - 1)]


def best_source_match(text: str, sentences: list[str]) -> tuple[str, float]:
    best, score = "", 0.0
    for sentence in sentences:
        ratio = _similarity(text, sentence)
        if ratio > score:
            best, score = sentence, ratio
    return best, score


def detect_anchors(text: str) -> set[str]:
    """返回这条要点已经具备哪些锚点维度（结果 / 规模 / 方法 / 难点）。"""
    return {name for name, pattern in ANCHOR_PATTERNS if pattern.search(text)}


# 追问顺序与"价值顺序"不同：规模几乎人人都答得出，结果常常答不出。
# 先问最可能被回答的那一格，用户才不会在第一题就卡住。
GAP_PRIORITY = ("规模", "结果", "方法", "难点")


def missing_anchor(text: str) -> str:
    """返回下一个该问的锚点维度；四项都有则返回空串。"""
    present = detect_anchors(text)
    for name in GAP_PRIORITY:
        if name not in present:
            return name
    return ""


def has_anchor(text: str) -> bool:
    return bool(detect_anchors(text))


def empty_phrases(text: str) -> list[str]:
    return [label for pattern, label in EMPTY_PHRASES if pattern.search(text)]


def _numbers(text: str) -> set[str]:
    found = set()
    for token in re.findall(r"\d+(?:\.\d+)?%?", NON_FACT_NUMBERS.sub(" ", text)):
        if YEAR_LIKE.match(token):
            continue
        found.add(token)
    return found


def _resume_strings(data: Any) -> list[str]:
    out: list[str] = []
    if isinstance(data, dict):
        for value in data.values():
            out.extend(_resume_strings(value))
    elif isinstance(data, list):
        for value in data:
            out.extend(_resume_strings(value))
    elif isinstance(data, str):
        out.append(data)
    return out


def _iter_entries(data: dict[str, Any]):
    """Yield (location, text) for the strings that carry achievement claims."""
    summary = data.get("summary")
    if isinstance(summary, str) and summary.strip():
        yield "summary", summary.strip()
    for index, item in enumerate(data.get("work_experience") or [], start=1):
        if not isinstance(item, dict):
            continue
        for position, bullet in enumerate(item.get("highlights") or [], start=1):
            if isinstance(bullet, str) and bullet.strip():
                yield f"work_experience[{index}].highlights[{position}]", bullet.strip()
    for index, item in enumerate(data.get("project_experience") or [], start=1):
        if not isinstance(item, dict):
            continue
        for field in ("responsibilities", "results", "highlights"):
            for position, bullet in enumerate(item.get(field) or [], start=1):
                if isinstance(bullet, str) and bullet.strip():
                    yield f"project_experience[{index}].{field}[{position}]", bullet.strip()


def lint(resume: dict[str, Any], source_text: str) -> dict[str, Any]:
    sentences = source_sentences(source_text)
    candidates = sentences + source_windows(sentences)
    source_all = "".join(sentences)
    resume_text = "\n".join(_resume_strings(resume))
    issues: list[dict[str, str]] = []
    comparisons: list[dict[str, Any]] = []

    def add(level: str, check: str, location: str, message: str, detail: str = "") -> None:
        issues.append(
            {"level": level, "check": check, "location": location, "message": message, "detail": detail}
        )

    entries = list(_iter_entries(resume))
    anchor_total = anchor_ok = 0

    for location, text in entries:
        matched, ratio = best_source_match(text, candidates)
        comparisons.append(
            {"location": location, "text": text, "source": matched, "similarity": round(ratio, 3)}
        )

        limit = (SIMILARITY_LIMIT if len(_norm(matched)) >= SHORT_SENTENCE_CHARS
                 else SHORT_SENTENCE_LIMIT)
        if location != "summary" and ratio > limit:
            add(
                "error", "原文依赖", location,
                f"与原文相似度 {ratio:.0%}，超过 {limit:.0%}；只换了措辞，没有增加信息",
                matched,
            )

        if location == "summary":
            if len(text) > MAX_SUMMARY_CHARS:
                add("warn", "简介长度", location, f"{len(text)} 字，建议 ≤ {MAX_SUMMARY_CHARS} 字")
        else:
            if len(text) > MAX_BULLET_CHARS:
                add("warn", "要点长度", location, f"{len(text)} 字，建议 ≤ {MAX_BULLET_CHARS} 字")
            anchor_total += 1
            if has_anchor(text):
                anchor_ok += 1
            else:
                add("warn", "缺锚点", location, f"缺「{missing_anchor(text) or '锚点'}」：读起来像职责清单，补不上一格就删掉这条")

        for label in empty_phrases(text):
            add("error", "空话", location, f"命中空话表达：{label}")

        for word in STRONG_CLAIMS:
            if word not in text:
                continue
            if matched and word in matched:
                add(
                    "review", "强主张词", location,
                    f"含强主张词「{word}」，请确认它的修饰对象没有从原句扩大",
                    matched,
                )
            elif word in source_all:
                # 原文别处有这个词，但本文最相似的句子没有：多半是合并句子时
                # 把修饰范围扩大了（"独立完成 A；完成 B" → "独立负责 B 和 A"）。
                add(
                    "review", "强主张词范围", location,
                    f"强主张词「{word}」出现在原文别处，但最相似的句子不含它；请确认修饰对象没有被扩大",
                    matched,
                )
            else:
                add(
                    "error", "事实漂移", location,
                    f"含原文没有的强主张词「{word}」；除非用户确认，否则必须降级",
                    matched,
                )

    if anchor_total and anchor_ok / anchor_total < MIN_ANCHOR_RATIO:
        add(
            "warn", "锚点比例", "resume",
            f"含锚点要点 {anchor_ok}/{anchor_total}，建议 ≥ {MIN_ANCHOR_RATIO:.0%}",
        )

    # 同一段经历里重复动词太多，读起来像流水账。
    for index, item in enumerate(resume.get("work_experience") or [], start=1):
        if not isinstance(item, dict):
            continue
        bullets = [b for b in (item.get("highlights") or []) if isinstance(b, str)]
        starts = [b.strip()[:2] for b in bullets if b.strip()]
        for verb in ("参与", "负责"):
            if starts.count(verb) >= 3:
                add(
                    "warn", "动词重复", f"work_experience[{index}]",
                    f"「{verb}」开头出现 {starts.count(verb)} 次，建议换成具体动作动词",
                )

    # 简介里塞技能清单 = 与"专业技能"节重复。
    skill_names = []
    for skill in resume.get("skills") or []:
        if isinstance(skill, dict):
            skill_names.extend(str(i) for i in (skill.get("items") or []))
        elif isinstance(skill, str):
            skill_names.append(skill)
    summary = resume.get("summary") if isinstance(resume.get("summary"), str) else ""
    hits = [name for name in skill_names if len(name) >= 2 and name in summary]
    if len(hits) >= 3:
        add("warn", "简介重复技能", "summary", f"简介里出现 {len(hits)} 个技能名：{'、'.join(hits[:5])}")

    # 事实保全：原文有的数字/奖项/联系方式不能悄悄消失。
    source_numbers = _numbers(source_text)
    resume_numbers = _numbers(resume_text)
    for number in sorted(source_numbers - resume_numbers):
        add("error", "事实丢失", "resume", f"原文中的数字「{number}」在新简历里消失")

    for keyword in AWARD_KEYWORDS:
        if keyword in source_text and keyword not in resume_text:
            add("error", "事实丢失", "resume", f"原文中的奖项「{keyword}」在新简历里消失")

    for label, pattern in (("手机号", r"1[3-9]\d{9}|1\d{2}-\d{4}-\d{4}"), ("邮箱", r"[\w.+-]+@[\w-]+\.[\w.]+")):
        for value in re.findall(pattern, source_text):
            if value not in resume_text:
                add("error", "事实丢失", label, f"原文中的{label}「{value}」在新简历里消失")

    errors = sum(1 for issue in issues if issue["level"] == "error")
    warns = sum(1 for issue in issues if issue["level"] == "warn")
    reviews = sum(1 for issue in issues if issue["level"] == "review")
    return {
        "generated_at": _dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "similarity_limit": SIMILARITY_LIMIT,
        "issues": issues,
        "comparisons": comparisons,
        "counts": {"error": errors, "warn": warns, "review": reviews},
        "passed": errors == 0,
    }


def render_report(result: dict[str, Any]) -> str:
    counts = result["counts"]
    verdict = "通过" if result["passed"] else "未通过（存在 error，禁止直接生成交付版）"
    lines = [
        "# 内容质检报告",
        "",
        f"- 生成时间：{result['generated_at']}",
        f"- 结论：**{verdict}**",
        f"- error {counts['error']} / warn {counts['warn']} / 待人工确认 {counts['review']}",
        f"- 相似度阈值：{result['similarity_limit']:.0%}",
        "",
        "## 问题清单",
        "",
    ]
    if not result["issues"]:
        lines.append("无问题。")
    else:
        order = {"error": 0, "review": 1, "warn": 2}
        for issue in sorted(result["issues"], key=lambda i: order.get(i["level"], 3)):
            lines.append(f"- **[{issue['level']}] {issue['check']}** @ `{issue['location']}`")
            lines.append(f"  - {issue['message']}")
            if issue.get("detail"):
                lines.append(f"  - 原句参考：{issue['detail']}")
    lines.extend(["", "## 逐条对照", "", "| 位置 | 新文案 | 原文最相似句 | 相似度 |", "| --- | --- | --- | --- |"])
    for item in result["comparisons"]:
        text = item["text"].replace("|", "\\|")
        source = item["source"].replace("|", "\\|") or "（无匹配）"
        lines.append(f"| `{item['location']}` | {text} | {source} | {item['similarity']:.0%} |")
    lines.append("")
    return "\n".join(lines)


def render_comparison(result: dict[str, Any]) -> str:
    lines = [
        "# 修订对照表",
        "",
        "> 供用户核对：每条新文案都应对应原文或用户明确补充的事实。",
        "> 「改动理由」需要写清楚补了什么事实、删了什么空话；留空即视为未经确认。",
        "",
        "| # | 原文（最相似句） | 新文案 | 相似度 | 改动理由 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for index, item in enumerate(result["comparisons"], start=1):
        source = (item["source"] or "（原文中没有对应句，属于用户补充信息）").replace("|", "\\|")
        text = item["text"].replace("|", "\\|")
        lines.append(
            f"| {index} | {source} | {text} | {item['similarity']:.0%} | <!-- 待补充 --> |"
        )
    lines.extend(
        [
            "",
            "## 事实丢失核对",
            "",
            "| 原文事实 | 是否保留 | 说明 |",
            "| --- | --- | --- |",
        ]
    )
    lost = [i for i in result["issues"] if i["check"] == "事实丢失"]
    if not lost:
        lines.append("| — | 是 | 未发现丢失 |")
    for issue in lost:
        lines.append(f"| {issue['message']} | 否 | 需要补回或说明删除原因 |")
    lines.append("")
    return "\n".join(lines)


def _load_source(path: Path) -> str:
    if path.suffix.lower() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and "text" in payload:
            return str(payload["text"])
        return json.dumps(payload, ensure_ascii=False)
    return path.read_text(encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="检查优化后简历是否存在照抄、空话、事实漂移和事实丢失")
    parser.add_argument("--resume", required=True, help="优化后的简历 JSON")
    parser.add_argument("--source", required=True, help="parse_resume.py 输出的 JSON，或原始文本文件")
    parser.add_argument("--output", help="输出目录，写入 lint_report.md 和 revision_comparison.md")
    args = parser.parse_args()

    try:
        resume = json.loads(Path(args.resume).read_text(encoding="utf-8"))
        if not isinstance(resume, dict):
            raise ValueError("简历 JSON 顶层必须是对象。")
        source_text = _load_source(Path(args.source))
        result = lint(resume, source_text)
        report = render_report(result)
        comparison = render_comparison(result)
        if args.output:
            out = Path(args.output)
            out.mkdir(parents=True, exist_ok=True)
            (out / "lint_report.md").write_text(report, encoding="utf-8")
            (out / "revision_comparison.md").write_text(comparison, encoding="utf-8")
            print(f"已写入：{(out / 'lint_report.md').resolve()}")
            print(f"已写入：{(out / 'revision_comparison.md').resolve()}")
            print("提示：请为 revision_comparison.md 的「改动理由」逐条填写；"
                  "重跑本命令会清空已填内容，所以放在最后一次 lint 之后填。")
        else:
            print(report)
        counts = result["counts"]
        print(f"结论：{'通过' if result['passed'] else '未通过'}（error {counts['error']} / warn {counts['warn']} / review {counts['review']}）")
        return 0 if result["passed"] else 1
    except Exception as exc:
        print(f"质检失败：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
