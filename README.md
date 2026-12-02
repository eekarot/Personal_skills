# Personal Skills

我自己的 Agent 技能集合。每个技能都是一个独立目录，可单独打包成 zip 上传到 WorkBuddy / Claude / Codex 等支持 `SKILL.md` 的平台。

技能按标签分组，点击技能名进入目录看细节；表格由 `npm run catalog` 从各技能 `SKILL.md` 自动生成，不要手改。

## 技能总表

<!-- SKILLS:START -->
共 **2** 个技能。

### `career`

| 技能 | 一句话 | 版本 | 标签 | 目录 |
| --- | --- | --- | --- | --- |
| **简历与面试教练**<br><sub>Resume & Interview Coach</sub> | 解析 DOCX、PDF 与图片简历，诊断问题、按目标岗位改写经历，并生成可编辑的 Word/PDF；可选做公司调研与面试准备，全程不虚构经历。 | 1.0.2 | career · document · python | [`resume-interview-coach`](skills/resume-interview-coach) |

### `webapp`

| 技能 | 一句话 | 版本 | 标签 | 目录 |
| --- | --- | --- | --- | --- |
| **手势圣诞树**<br><sub>Christmas Gesture Tree</sub> | 在本机用手势（握拳、张手、捏合）驱动一棵 3D 粒子圣诞树，支持四套主题、照片故事和本地视频/GIF 导出，全程离线运行、不上传摄像头画面。 | 2.0.2 | webapp · video | [`christmas-gesture-tree`](skills/christmas-gesture-tree) |
<!-- SKILLS:END -->

## 怎么用

**给平台上传：** 打包出单个技能

```bash
npm run pack christmas-gesture-tree
# → dist/christmas-gesture-tree-v2.0.2.zip，直接上传
```

**本地直接跑某个技能：** 进目录看它的 `README.md`，技能内部会说明依赖与启动方式。

**新增/修改技能后：** 跑一遍校验，让目录和索引保持一致

```bash
npm run validate   # 检查 frontmatter、命名、目录层级
npm run catalog    # 刷新 README 表格与 catalog.json
```

## 目录约定

```
Personal_skills/
├── README.md            技能总表（自动生成）
├── catalog.json         机器可读索引
├── CONTRIBUTING.md      新增技能的规范与步骤
├── scripts/             validate / catalog / pack 三个零依赖脚本
├── skills/
│   └── <slug>/          一个技能一个目录，slug = SKILL.md 的 name
│       ├── SKILL.md     唯一入口：frontmatter + 工作流
│       ├── README.md    给人看：做什么、怎么跑、限制
│       ├── CHANGELOG.md 版本变更
│       ├── assets/      随包分发的静态资源
│       └── references/  排错、设计说明等长文档
├── dist/                打包产物（git 忽略，走 Release 分发）
└── .github/workflows/   CI：推送即校验
```

三条硬约束（平台限制，不是风格偏好）：

1. 技能目录名 = `SKILL.md` 的 `name`，必须是 kebab-case ASCII。
2. 技能包内最多两级：根目录文件，或「一个子目录 + 文件」。更深的源码请收进 `assets/*.zip`。
3. `SKILL.md` frontmatter 必填：`name`、`version`、`display_name`、`display_name_en`、`description_zh`、`description_en`。

## 常用命令

| 命令 | 作用 |
| --- | --- |
| `npm run validate` | 校验所有技能（命名、字段、层级、重名、体积） |
| `npm run catalog` | 重新生成 `catalog.json` 与上面的表格 |
| `npm run pack <slug>` | 打包单个技能到 `dist/` |
| `npm run pack:all` | 打包全部技能 |

脚本零依赖，只需要 Node.js 18+，不需要 `npm install`。

## 新增技能

见 [CONTRIBUTING.md](./CONTRIBUTING.md)。
