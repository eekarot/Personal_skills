# 新增一个技能

## 1. 建目录

```bash
mkdir -p skills/<slug>
```

`<slug>` 用 kebab-case ASCII，只含小写字母、数字、连字符（例：`map-motion`、`christmas-gesture-tree`）。它就是技能的唯一标识：目录名、`SKILL.md` 的 `name`、打包出的 zip 名三者必须一致。

## 2. 写 SKILL.md

frontmatter 六个字段缺一不可，缺了平台上会直接报「解析失败」：

```yaml
---
name: <slug>
version: 1.0.0
display_name: 中文展示名
display_name_en: English Display Name
description_zh: 一句话说明（中文，给用户看，写清做什么、有什么限制）
description_en: One-line summary in English.
tags: [video, webapp]
description: 面向 Agent 的触发描述：什么场景下应该用这个技能、能做什么。
---
```

- `tags` 可选，决定它在总表里归到哪一组；不填会进 `uncategorized`。
- `description`（不带后缀）是给 Codex / pi 之类按语义匹配技能的加载器看的，写清「什么时候用」。
- 正文只写 Agent 要做的事：环境检查、步骤、约束、排错。面向人类的说明放 `README.md`。

## 3. 目录层级

**打包后最多两级更深。** 允许：

```
skills/<slug>/SKILL.md
skills/<slug>/references/troubleshooting.md   ✅ 二级目录 + 文件
```

不允许：

```
skills/<slug>/assets/template/src/main.ts     ❌ 三级目录
```

源码型技能（前端工程、脚本目录）把深层内容压成一个内层包，运行时解压：

```
skills/<slug>/assets/app-template.zip         ✅
```

并在 `SKILL.md` 里写明解压命令与解压后的自检项。参考 `skills/christmas-gesture-tree/`。

## 4. 自检

```bash
npm run validate      # 必须 0 错误
npm run catalog       # 刷新 README 表格与 catalog.json
npm run pack <slug>   # 生成 dist/<slug>-v<version>.zip
```

拿到 zip 后建议真跑一遍：解压 → 按 README 步骤启动 → 确认可用，再提交。

## 5. 提交

```bash
git add skills/<slug> README.md catalog.json
git commit -m "feat(<slug>): v<version> — 一句话说明"
```

- 不要提交 `node_modules/`、`dist/`、`public/`（模型、构建产物）。
- 不要提交 `dist/*.zip`：分发包挂到 GitHub Release。
- 改了技能记得同步 `version` 和它的 `CHANGELOG.md`；同一版本号内只做打包/文档层面的修正。

## 版本与发布

1. 升 `SKILL.md` 与技能内 `package.json` 的 `version`
2. `npm run validate && npm run catalog && npm run pack <slug>`
3. 提交并推 tag：`git tag <slug>-v<version> && git push origin <slug>-v<version>`
4. CI 会在 tag 上自动打包并把 zip 挂到 Release
