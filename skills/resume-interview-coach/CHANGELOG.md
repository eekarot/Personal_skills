# Changelog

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
