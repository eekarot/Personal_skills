# Resume & Interview Coach

一个面向 WorkBuddy、Codex、pi 等 Agent 的本地优先简历优化 Skill。支持 DOCX、PDF、PNG、JPG 输入，通用简历优化、JD 定向优化，以及经用户授权后的公司调研和面试准备。

## 功能

- 解析 Word、PDF 和图片简历
- 诊断个人简介、工作经历、项目经历、技能和版面
- 通过追问补充真实经历，不虚构成果
- 根据招聘 JD 分析岗位要求与候选人证据
- 生成可编辑 Word 简历，支持 ATS / 视觉两种样式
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
│   ├── job-matching-rules.md
│   ├── interview-generation.md
│   └── fact-integrity-rules.md
├── scripts/
│   ├── setup_check.py
│   ├── parse_resume.py
│   ├── generate_resume.py
│   ├── export_pdf.py
│   └── validate_output.py
├── schemas/
│   ├── resume.schema.json
│   ├── job.schema.json
│   └── interview.schema.json
├── templates/
│   ├── resume_cn_ats.docx
│   └── resume_cn_visual.docx
└── tests/
    ├── sample_resume.json
    └── test_resume_tool.py
```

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

### 生成 Word 简历

先让 Agent 根据解析内容和用户确认信息，构造符合 `schemas/resume.schema.json` 的 JSON，再执行：

```bash
python scripts/generate_resume.py \
  --input "resume_output/candidate_profile.json" \
  --output "resume_output/resume_general.docx" \
  --style ats
```

视觉版：

```bash
python scripts/generate_resume.py --input "resume_output/candidate_profile.json" --output "resume_output/resume_visual.docx" --style visual
```

### 导出 PDF

```bash
python scripts/export_pdf.py --input "resume_output/resume_general.docx" --output "resume_output/resume_general.pdf"
```

### 验证文件

```bash
python scripts/validate_output.py "resume_output/resume_general.docx"
```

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
- Word 生成使用统一模板重排，不保证像素级还原原始简历。
- PDF 导出依赖本机 LibreOffice。
- JD 匹配分数是解释性诊断，不是实际招聘通过率预测。
- 公司和面试经验研究依赖宿主 Agent 的联网搜索能力。
