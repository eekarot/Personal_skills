# Resume & Interview Coach

一个面向 WorkBuddy、Codex、pi 等 Agent 的本地优先简历优化 Skill。支持 DOCX、PDF、PNG、JPG 输入，通用简历优化、JD 定向优化，以及经用户授权后的公司调研和面试准备。

## 功能

- 解析 Word、PDF 和图片简历
- 诊断个人简介、工作经历、项目经历、技能和版面
- 通过追问补充真实经历，不虚构成果
- 根据招聘 JD 分析岗位要求与候选人证据
- 生成可编辑 Word 简历，内置 7 种样式（ATS 家族 5 种 + 视觉家族 2 种）
- 改写质检：拦住照抄原文、空话、事实漂移和事实丢失
- 使用本机 LibreOffice 将 Word 转为 PDF
- 用户明确同意后，联网研究公司业务和公开面试经验
- 生成面试题、参考答案、追问和学习建议

## 目录结构

```text
resume-interview-coach/
├── SKILL.md
├── README.md
├── LICENSE
├── CHANGELOG.md
├── requirements.txt
├── requirements-ocr.txt
├── references/
│   ├── resume-principles.md
│   ├── resume-writing-rules.md
│   ├── resume-rewriting-playbook.md   ← 怎么写“亮点”（对照示例 + 硬指标）
│   ├── gaps-format.md             ← 补充信息清单的格式与写法（填空式，不写问卷）
│   ├── job-matching-rules.md
│   ├── interview-generation.md
│   └── fact-integrity-rules.md
├── scripts/
│   ├── setup_check.py
│   ├── parse_resume.py            ← 多栏 PDF 按列重排 + 结构告警
│   ├── lint_resume_content.py     ← 内容质检（退出码 1 = 不得交付）
│   ├── build_gaps.py              ← 生成补充信息清单 gaps.md（--check 查残留占位符）
│   ├── resume_styles.py           ← 样式档案（模板都在这里，改版式不改这个之外的代码）
│   ├── generate_resume.py         ← 按档案渲染 + 1 页优先自适应
│   ├── generate_samples.py        ← 用样例简历渲染全部样式，供选型
│   ├── export_pdf.py
│   └── validate_output.py         ← 版面校验（日期对齐/标题孤行/字号/页数）
├── schemas/
│   ├── resume.schema.json
│   ├── job.schema.json
│   └── interview.schema.json
├── docs/samples/                  ← 每个样式的样张（generate_samples.py 产出）
└── tests/
    ├── sample_resume.json
    ├── test_resume_tool.py
    └── test_resume_quality.py
```

> 旧版本的 `templates/*.docx` 已被删除：那两个文件从未被代码引用，导致“视觉版”实际与 ATS 版几乎一模一样。模板现在只是一份数据（`scripts/resume_styles.py`），不要再引入第二套模板机制。

所有目录均为根目录下的二级目录，未使用更深层的工程目录。

## 环境要求

- Python 3.10 或更高版本
- Word 解析和生成：`python-docx`
- PDF 解析：PyMuPDF
- 图片读取：Pillow
- 图片/扫描 PDF OCR：可选 RapidOCR
- PDF 导出：可选 LibreOffice（系统程序，不是 Python 包）
- Agent：需要本地文件访问和 Python/终端执行能力

## 安装

### 1. 安装 Python 依赖

在 Skill 根目录执行：

```bash
python -m pip install -r requirements.txt
```

如果需要本地 OCR：

```bash
python -m pip install -r requirements-ocr.txt
```

### 2. 检查环境

```bash
python scripts/setup_check.py
```

### 3. PDF 导出

安装 LibreOffice，并确保 `soffice` 可从 PATH 调用。Windows 用户也可以设置环境变量 `LIBREOFFICE_PATH` 指向 `soffice.exe`。

如果没有 LibreOffice，仍然可以生成 DOCX；PDF 导出脚本会给出明确错误，不会生成伪文件。

## 安装到 Agent

将整个 `resume-interview-coach` 文件夹作为一个 Skill 安装，不要只复制 `SKILL.md`，因为解析和生成需要 `scripts/`、`schemas/` 等文件。

- **Codex**：可放入项目级 `.agents/skills/` 或用户级 Skills 目录。请按当前 Codex 版本的 Skill 安装说明确认实际扫描路径。
- **pi**：可放入项目级 `.agents/skills/` 或 pi 当前配置的 Skills 目录。
- **WorkBuddy**：如果桌面版支持本地 Skill 导入，可将整个文件夹压缩为 ZIP 后导入；Code CLI 环境请按当前版本的 Skill 目录约定放置。

不同宿主对 Skill 发现、工具权限、终端执行和联网搜索的支持可能不同。核心 `SKILL.md` 是通用指令；如果宿主不能执行本地脚本或没有 Web Search，需要在宿主侧启用相应能力。不要假设 Skill 自身能绕过宿主权限。

## 快速使用

### 解析简历

```bash
python scripts/parse_resume.py "D:/resume/my_resume.docx" --output "resume_output/parsed_resume.json"
```

支持 `.docx`、`.pdf`、`.png`、`.jpg`、`.jpeg`。

扫描 PDF 和图片需要 OCR 依赖：

```bash
python scripts/parse_resume.py "D:/resume/scan.pdf" --output "resume_output/parsed_resume.json" --ocr
```

如果 OCR 不可用，脚本会在 JSON 中写入警告。可改用 Agent 的视觉能力，不要把空文本当作解析成功。

解析结果可能包含两类结构警告，必须读：

- `检测到多栏版式，已按列重排`：原文是双栏/侧栏排版，已按列重排，但板块归属仍需人工核对。
- `只识别到 N 个板块标题`：简历结构可能没被完整提取。

### 内容质检（生成之前）

```bash
python scripts/lint_resume_content.py \
  --resume "resume_output/resume_general.json" \
  --source "resume_output/parsed_resume.json" \
  --output "resume_output"
```

产出 `lint_report.md` 和 `revision_comparison.md`。退出码 1 表示存在 error（照抄原文、空话、事实漂移、事实丢失），此时不要生成交付版。

### 生成 Word 简历

先让 Agent 根据解析内容和用户确认信息，构造符合 `schemas/resume.schema.json` 的 JSON，再执行：

```bash
python scripts/generate_resume.py --list-styles
python scripts/generate_resume.py \
  --input "resume_output/candidate_profile.json" \
  --output "resume_output/resume_general.docx" \
  --style ats-classic
```

`--style` 兼容旧值：`ats` → `ats-classic`，`visual` → `visual-band`。

### 样式一览

| id | 家族 | ATS 风险 | 照片 | 适用场景 |
| --- | --- | --- | --- | --- |
| `ats-classic` | ats | safe | 否 | 默认，通用与网申 |
| `ats-compact` | ats | safe | 否 | 校招、内容多要压 1 页 |
| `ats-serif` | ats | safe | 否 | 国企、公务员、传统行业 |
| `ats-accent` | ats | medium | 否 | 互联网，比 classic 醒目 |
| `ats-sectioned` | ats | medium | 否 | 技能/证书多，底部两列呈现 |
| `visual-band` | visual | medium | 否 | 设计/新媒体岗，导 PDF 投递 |
| `visual-sidebar` | visual | risky | 是 | 深色侧栏版式，**只投 PDF，不用于网申** |

- 生成器会按 `fit_scales` 自动降一档字号保持 1 页，并报 `估算页数`。
- 想要看所有样式长什么样：

```bash
python scripts/generate_samples.py
```

样张写入 `docs/samples/`（有 LibreOffice 时同时输出 PDF），并会校验“所有样式的内容完全一致，只允许版式不同”。

### 导出 PDF

```bash
python scripts/export_pdf.py --input "resume_output/resume_general.docx" --output "resume_output/resume_general.pdf"
```

### 验证文件

```bash
python scripts/validate_output.py "resume_output/resume_general.docx" --style ats-classic
python scripts/validate_output.py "resume_output/resume_general.docx" --style ats-classic --render
```

版面校验包括：A4 页面、声明为 safe 的样式不得含表格/图片、日期右对齐 tab 位、小节标题不与内容分页、最小字号、页数。`--render` 会用本机 LibreOffice 真实渲染并统计页数（更准，需要 LibreOffice）。

## 重要数据约定

简历结构由 `schemas/resume.schema.json` 定义。顶层字段包括：

- `personal_info`
- `summary`
- `education`
- `work_experience`
- `project_experience`
- `skills`
- `certificates`
- `additional`

所有事实必须来自原始简历或用户明确补充。没有证据的数字、职责、技术、成果不得生成。

## 隐私说明

- 文件处理脚本默认在本地运行，不会主动上传文件。
- Agent 调用的模型可能是云端模型；简历内容是否发送给模型服务商取决于宿主和模型配置。
- 联网面试研究必须先取得用户明确同意。
- 不要把用户的电话、邮箱、身份证号、住址等个人信息放进搜索查询。
- 默认不向第三方简历网站上传候选人文件。

## 测试

```bash
python -m unittest discover -s tests -v
```

## 当前版本边界

- PDF 解析以文字层提取为主；扫描件需 OCR。
- 图片 OCR 质量受分辨率、倾斜、背景和字体影响，必须人工或视觉复核。
- Word 生成是“单栏或侧栏”的结构化重排，不复刻原简历的像素级设计（照片、二维码需在生成后自行补充）。
- 样式 = `scripts/resume_styles.py` 里的档案；没有 docx 占位符模板，也不会有。
- 内容质检是启发式检查（句子相似度、锚点、数字保全），不能替代用户确认。
- 页数在无 LibreOffice 时是估算值（按行高和字宽推算，留 3% 余量），不是渲染结果。
- PDF 导出依赖本机 LibreOffice。
- JD 匹配分数是解释性诊断，不是实际招聘通过率预测。
- 公司和面试经验研究依赖宿主 Agent 的联网搜索能力。
