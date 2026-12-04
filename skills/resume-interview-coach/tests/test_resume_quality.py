"""质量守门测试：改写质检、样式档案、版面约束。

这些用例锁住的都是真实事故：
- 改写只是换词（与原句相似度高）、空话、事实漂移、原文数字丢失
- 1 页内容被排成 2 页、日期没有右对齐、ATS 样式里混进表格/图片
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT

from generate_resume import build_resume
from lint_resume_content import lint, source_sentences
from parse_resume import _detect_column_boundary
from resume_styles import STYLE_PROFILES, content_width_in, estimate_pages, get_profile, resolve_style

SOURCE = """教育背景
某某大学｜计算机科学与技术｜本科 2015.09-2019.06
工作描述：
负责公司产品品类调研、分类梳理及生产数据统计整理。
完成抖音账号视频剪辑；独立完成广告宣传短视频剪辑、字幕、调色。
在校成绩长居前30%，获得校园志愿者优秀干事。
手机：139-0000-0000 邮箱：zhangsan@example.com
"""


def _good_resume() -> dict:
    return {
        "personal_info": {"name": "张三", "phone": "139-0000-0000", "email": "zhangsan@example.com"},
        "summary": "3 年数据整理经验，梳理过 80+ SKU 的品类表。",
        "education": [{"school": "某某大学", "degree": "本科",
                       "details": ["在校成绩前30%，获校园志愿者优秀干事"]}],
        "work_experience": [{
            "company": "示例科技", "position": "数据实习生",
            "highlights": [
                "梳理 5 大类 80+ SKU 的品类表，作为排产与订货依据",
                "独立剪出 12 条投放素材，含竖屏字幕与调色",
            ],
        }],
    }


class LintTests(unittest.TestCase):
    def test_flags_near_copy_rewrite(self):
        resume = {
            "personal_info": {"name": "张三"},
            "work_experience": [{
                "company": "示例科技", "position": "数据实习生",
                "highlights": ["负责产品品类调研、分类梳理与生产数据统计整理"],
            }],
        }
        result = lint(resume, SOURCE)
        checks = [i["check"] for i in result["issues"]]
        self.assertIn("原文依赖", checks)
        self.assertFalse(result["passed"])

    def test_short_source_clause_allows_light_rewrite(self):
        # 原文只有 6 个字的短句，改写后不该被判成照抄。
        source = "负责包装设计。完成物料输出。"
        resume = {"personal_info": {"name": "张三"},
                  "work_experience": [{"company": "示例", "position": "实习",
                                       "highlights": ["承接包装设计与版式落地"]}]}
        result = lint(resume, source)
        self.assertFalse([i for i in result["issues"] if i["check"] == "原文依赖"])

    def test_flags_rejoined_source_clauses(self):
        # 把原文两个分句原样拼成一条要点：信息量没增加，长度翻倍。
        source = "完成公司抖音账号视频剪辑；独立完成广告宣传短视频剪辑、字幕、调色，产出适配抖音平台的投放素材。"
        resume = {"personal_info": {"name": "张三"},
                  "work_experience": [{"company": "示例", "position": "实习",
                                       "highlights": ["完成公司抖音账号视频剪辑、广告宣传短视频剪辑、字幕与调色，产出抖音投放素材"]}]}
        result = lint(resume, source)
        self.assertTrue([i for i in result["issues"] if i["check"] == "原文依赖"], result["issues"])

    def test_flags_empty_phrase(self):
        resume = {
            "personal_info": {"name": "张三"},
            "summary": "具备跨部门沟通与执行落地能力。",
        }
        result = lint(resume, SOURCE)
        self.assertTrue(any(i["check"] == "空话" and i["level"] == "error" for i in result["issues"]))

    def test_flags_lost_fact(self):
        resume = {
            "personal_info": {"name": "张三", "phone": "139-0000-0000",
                              "email": "zhangsan@example.com"},
        }
        result = lint(resume, SOURCE)
        messages = " ".join(i["message"] for i in result["issues"])
        self.assertIn("30%", messages)
        self.assertIn("优秀干事", messages)

    def test_flags_unfounded_strong_claim(self):
        resume = {
            "personal_info": {"name": "张三"},
            "work_experience": [{
                "company": "示例科技", "position": "实习生",
                "highlights": ["主导 3 款包装版式改版，投入生产"],
            }],
        }
        result = lint(resume, SOURCE)
        self.assertTrue(any(i["check"] == "事实漂移" and i["level"] == "error"
                            for i in result["issues"]))

    def test_strong_claim_elsewhere_in_source_needs_review_not_error(self):
        # 原文的"独立"修饰的是包装改版，不是广告剪辑；
        # 这属于"修饰范围可能被扩大"，要人确认，不是凭空捏造（凭空捏造才是 error）。
        source = "独立完成 3 款包装改版。广告短视频剪辑。手机：139-0000-0000"
        resume = {
            "personal_info": {"name": "张三", "phone": "139-0000-0000"},
            "summary": "3 款包装版式改版经验。",
            "work_experience": [{
                "company": "示例公司", "position": "剪辑实习生",
                "highlights": ["独立完成 12 条竖屏广告剪辑，含字幕与调色"],
            }],
        }
        result = lint(resume, source)
        self.assertTrue(result["passed"], [i for i in result["issues"] if i["level"] == "error"])
        self.assertTrue(any(i["check"].startswith("强主张词") and i["level"] == "review"
                            for i in result["issues"]), result["issues"])

    def test_passes_rewritten_resume(self):
        result = lint(_good_resume(), SOURCE)
        self.assertTrue(result["passed"], [i for i in result["issues"] if i["level"] == "error"])

    def test_dates_and_phone_are_not_treated_as_lost_facts(self):
        source = "2023.09-2027.06 教育背景\n手机：139-0000-0000\n生日 2001-03-15"
        result = lint({"personal_info": {"phone": "139-0000-0000"}}, source)
        self.assertFalse([i for i in result["issues"] if i["check"] == "事实丢失"])

    def test_source_sentences_drops_short_noise(self):
        self.assertNotIn("❖", source_sentences(SOURCE))
        self.assertTrue(all(len(s) >= 6 for s in source_sentences(SOURCE)))


class StyleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp.name)
        self.sample = json.loads((ROOT / "tests" / "sample_resume.json").read_text(encoding="utf-8"))

    def tearDown(self):
        self.temp.cleanup()

    def test_legacy_style_names_still_resolve(self):
        self.assertEqual(resolve_style("ats"), "ats-classic")
        self.assertEqual(resolve_style("visual"), "visual-band")
        self.assertEqual(resolve_style(None), "ats-classic")
        with self.assertRaises(ValueError):
            resolve_style("no-such-style")

    def test_every_style_renders_and_fits_one_page(self):
        for style_id in STYLE_PROFILES:
            with self.subTest(style=style_id):
                output = self.temp_path / f"{style_id}.docx"
                build_resume(self.sample, output, style_id)
                self.assertTrue(output.exists())
                self.assertEqual(build_resume.last_report["style"], style_id)
                self.assertLessEqual(build_resume.last_report["estimated_pages"],
                                     STYLE_PROFILES[style_id]["max_pages"])

    def test_ats_safe_styles_contain_no_tables_or_images(self):
        for style_id, profile in STYLE_PROFILES.items():
            if profile["ats_level"] != "safe":
                continue
            with self.subTest(style=style_id):
                output = self.temp_path / f"{style_id}.docx"
                build_resume(self.sample, output, style_id)
                doc = Document(str(output))
                xml = doc.element.body.xml
                self.assertNotIn("<w:tbl>", xml)
                self.assertNotIn("<w:drawing>", xml)

    def test_entry_dates_use_right_aligned_tab_stop(self):
        output = self.temp_path / "tab.docx"
        build_resume(self.sample, output, "ats-classic")
        doc = Document(str(output))
        width = content_width_in(get_profile("ats-classic"))
        targets = [p for p in doc.paragraphs if "\t" in p.text]
        self.assertTrue(targets)
        for paragraph in targets:
            stops = paragraph.paragraph_format.tab_stops
            right = [s for s in stops if s.alignment == WD_TAB_ALIGNMENT.RIGHT]
            self.assertTrue(right, f"日期没有右对齐 tab：{paragraph.text[:20]}")
            self.assertAlmostEqual(right[0].position.inches, width, delta=0.5)

    def test_section_headings_stay_with_their_content(self):
        output = self.temp_path / "keep.docx"
        build_resume(self.sample, output, "ats-classic")
        doc = Document(str(output))
        headings = [p for p in doc.paragraphs if p.text.strip() in
                    {"个人简介", "教育背景", "工作经历", "项目经历", "专业技能", "证书与资质", "其他信息"}]
        self.assertTrue(headings)
        for heading in headings:
            self.assertTrue(heading.paragraph_format.keep_with_next,
                            f"小节标题没有 keep_with_next：{heading.text}")

    def test_page_is_a4(self):
        output = self.temp_path / "a4.docx"
        build_resume(self.sample, output, "ats-classic")
        section = Document(str(output)).sections[0]
        self.assertAlmostEqual(section.page_width.inches, 8.27, delta=0.02)
        self.assertAlmostEqual(section.page_height.inches, 11.69, delta=0.02)

    def test_estimate_counts_a_full_page_as_two(self):
        profile = get_profile("ats-classic")
        usable = estimate_pages([10.0] * 5, profile)
        self.assertEqual(usable, 1)
        overflowing = estimate_pages([100.0] * 8, profile)
        self.assertEqual(overflowing, 2)


class ColumnDetectionTests(unittest.TestCase):
    PAGE_WIDTH = 595.0

    @staticmethod
    def _block(x0, y0, x1, y1, text):
        return (x0, y0, x1, y1, text, 0, 0)

    def test_two_column_layout_is_detected(self):
        blocks = [self._block(40, y, 190, y + 12, "侧栏") for y in range(100, 700, 24)]
        blocks += [self._block(250, y, 550, y + 12, "正文") for y in range(100, 700, 24)]
        self.assertIsNotNone(_detect_column_boundary(blocks, self.PAGE_WIDTH))

    def test_single_column_layout_is_not_detected(self):
        blocks = [self._block(40, y, 550, y + 12, "正文") for y in range(100, 700, 24)]
        self.assertIsNone(_detect_column_boundary(blocks, self.PAGE_WIDTH))

    def test_short_line_in_single_column_is_not_a_column(self):
        blocks = [self._block(40, y, 550, y + 12, "正文") for y in range(100, 700, 24)]
        blocks.append(self._block(40, 50, 150, 62, "短标题"))
        self.assertIsNone(_detect_column_boundary(blocks, self.PAGE_WIDTH))


if __name__ == "__main__":
    unittest.main()
