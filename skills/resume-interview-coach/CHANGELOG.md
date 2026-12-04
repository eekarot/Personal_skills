# Changelog

## v1.2.0

- **补充信息清单**：新增 `scripts/build_gaps.py` + `references/gaps-format.md`。
  信息补充从"提问卷"改成"给填空句"——脚本定位缺锚点的要点、判定缺哪一格
  （规模/结果/方法/难点）、按经历轮流排序、硬上限 5 条；填空句由模型写，
  交付前 `--check` 拦截残留占位符。清单开头必须先说"现在就能投"，
  每条给精确/区间/模糊三档梯度，避免把人逼去编数字。
- **锚点判定修正**：原先按单位关键词匹配，`版式` 里的「版」、`线下门店` 的「店」
  会被当成数量，导致纯职责句被误判为有锚点、拿不到追问。改为"数字 + 单位"成对
  出现，并拆成结果/规模/方法/难点四维（`detect_anchors` / `missing_anchor`）。
  后果是同一份简历的锚点比例从虚高的 3/8 回到真实的 0/8。
- **门禁增至四条**：新增 `gaps.md` 无占位符检查。
- 测试 22 → 32。

## v1.1.0

- **内容质检**：新增 `scripts/lint_resume_content.py`，在生成 DOCX 之前拦住
  四类真实事故——照抄原文（逐条算句子相似度，>60% 报错）、空话
  （"负责…工作""具备…能力"）、事实漂移（原文没有的强主张词）、
  事实丢失（原文的数字/奖项/手机号/邮箱在新简历里消失）。同时产出
  `revision_comparison.md`（原文 → 新文 → 改动理由）。退出码 1 表示不得交付。
- **亮点方法论**：新增 `references/resume-rewriting-playbook.md`，给出
  "规模 / 难点 / 方法 / 结果"四类补充维度和 12 组 before/after 对照。
  没有它，模型在"不得虚构"的约束下只能把原句换词。
- **流程门禁**：`SKILL.md` 第 4 步给出 6 个最小追问，第 8 步前置三条门禁
  （事实台账、lint error=0、对照表已填），完成前检查改成可执行命令。
- **模板库**：`templates/*.docx` 删除（从未被代码引用，"视觉版"因此形同虚设）。
  模板改为 `scripts/resume_styles.py` 里的 7 个样式档案：`ats-classic`、
  `ats-compact`、`ats-serif`、`ats-accent`、`ats-sectioned`、`visual-band`、
  `visual-sidebar`，每个带 `ats_level` 声明（safe/medium/risky）。
  `--style ats` / `--style visual` 保留为别名。
- **版面**：日期改用右对齐 tab stop（原来是用 4 个空格拼出来的，每条日期起始位置都不一样）；
  小节标题加 `keep_with_next`（原来"其他信息"标题会留在上一页、内容翻页）；
  页面显式设为 A4（python-docx 默认 Letter，导致 tab 位和页数全偏）；
  溢出时按 `fit_scales` 降一档字号，不再静默多出一页残行。
- **`validate_output.py`**：新增版面校验（A4、safe 样式不得含表格/图片、
  日期右对齐 tab、标题孤行、最小字号、估算页数），`--render` 可调本机
  LibreOffice 取真实页数。
- **`parse_resume.py`**：多栏 PDF（左栏+右栏）不再按原始文本顺序输出，
  改为按列重排并给出警告；另外在板块标题少于 3 个时告警。
- **`generate_samples.py`**：一条命令渲染全部样式到 `docs/samples/`，
  并断言"所有样式的内容一致，只允许版式不同"。
- 测试从 2 个 smoke test 扩到 19 个，覆盖上述每一条约束。

## v1.0.3

- Fixed Chinese text rendering as tofu boxes (口口口) in the generated DOCX.
  `run.font.name` only writes `w:ascii`/`w:hAnsi`, so every CJK run fell back to
  whatever font the viewer substituted; the six section headings set it directly
  and lost the Chinese font entirely. Fonts are now applied through a helper that
  always writes `w:eastAsia` (微软雅黑) plus `w:lang w:eastAsia="zh-CN"` on the
  Normal style and on every heading run.

## v1.0.2

- `generate_resume.py` now renders date ranges as `2023.09 – 2027.06` instead of
  joining them with the generic ` | ` separator, which read like a table artifact
  on the page. Applies to education, work experience and project entries.

## v1.0.1

- Frontmatter rewritten as a flat, single-line mapping with the fields the skill
  platforms actually parse: `version`, `display_name`, `display_name_en`,
  `description_zh`, `description_en`, plus `tags`. The previous `metadata.version`
  nesting, `compatibility` block and `>` block scalars were invisible to the
  WorkBuddy uploader, which rejected the package.
- Requirements that used to live in `compatibility` are now a "环境要求" section in
  SKILL.md: install `requirements.txt`, run `scripts/setup_check.py`, and treat
  LibreOffice / RapidOCR / web search as optional and consent-gated.
- `parse_resume.py` and `validate_output.py` import `pymupdf` first and fall back
  to the legacy `fitz` alias, which already emits a deprecation warning on
  PyMuPDF >= 1.24 and is scheduled for removal.

## v1.0.0

- Initial release: DOCX / PDF / image resume parsing, diagnosis, general and
  JD-targeted rewriting, editable DOCX generation in ATS and visual styles,
  optional PDF export via LibreOffice, and consent-gated interview preparation.
