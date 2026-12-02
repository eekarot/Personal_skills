#!/usr/bin/env node
import { existsSync, readFileSync, statSync } from 'node:fs';
import path from 'node:path';
import {
  FORBIDDEN_DIRS,
  FORBIDDEN_FILES,
  OPTIONAL_FIELDS,
  REQUIRED_FIELDS,
  listFiles,
  listSkillDirs,
  packageDepth,
  readSkill,
} from './lib.mjs';

const SLUG_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const VERSION_RE = /^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/;

const errors = [];
const warnings = [];
const seen = new Map();
const rows = [];

for (const slug of listSkillDirs()) {
  const where = `skills/${slug}`;
  const fail = (message) => errors.push(`${where}: ${message}`);
  const warn = (message) => warnings.push(`${where}: ${message}`);

  if (!SLUG_RE.test(slug)) fail(`目录名必须是 kebab-case ASCII（当前 "${slug}"）`);
  if (seen.has(slug)) fail(`与 ${seen.get(slug)} 重名`);

  let skill;
  try {
    skill = readSkill(slug);
  } catch (error) {
    fail(error.message);
    continue;
  }
  const { data, body } = skill;
  for (const problem of skill.problems ?? []) fail(problem);

  for (const field of REQUIRED_FIELDS) {
    if (!data[field]) fail(`缺少必填字段 ${field}`);
  }
  for (const key of Object.keys(data)) {
    if (!REQUIRED_FIELDS.includes(key) && !OPTIONAL_FIELDS.includes(key)) {
      warn(`未知字段 ${key}（会保留，但不会被索引）`);
    }
  }
  if (data.name && data.name !== slug) fail(`frontmatter name="${data.name}" 必须等于目录名 "${slug}"`);
  if (data.name && seen.has(data.name)) fail(`name "${data.name}" 与其他技能重复`);
  else if (data.name) seen.set(data.name, where);
  if (data.version && !VERSION_RE.test(String(data.version))) fail(`version "${data.version}" 不是合法的 x.y.z`);
  if (data.tags && !Array.isArray(data.tags)) fail('tags 必须是行内数组，例如 tags: [video, webapp]');
  if (!body || body.replace(/^#.*$/gm, '').trim().length < 80) warn('SKILL.md 正文过短，Agent 可能缺少工作流说明');

  const files = listFiles(skill.dir, { skip: FORBIDDEN_DIRS });
  if (!files.includes('SKILL.md')) fail('缺少 SKILL.md');
  for (const forbidden of FORBIDDEN_DIRS) {
    if (existsSync(path.join(skill.dir, forbidden))) fail(`不得提交 ${forbidden}/`);
  }
  for (const file of files) {
    if (FORBIDDEN_FILES.includes(path.basename(file))) fail(`不得包含 ${file}`);
    const stat = statSync(path.join(skill.dir, file));
    if (stat.size > 8 * 1024 * 1024) warn(`${file} 有 ${(stat.size / 1024 / 1024).toFixed(1)} MB，考虑放进 assets/ 并挂 Release`);
  }

  const depth = packageDepth(files);
  if (depth > 1) {
    const offenders = files.filter((file) => file.split('/').length - 1 > 1).slice(0, 3);
    fail(`打包后最深 ${depth} 级，超过 2 级上限（例如 ${offenders.join(', ')}）；请把深层内容收进 assets/*.zip`);
  }

  const readme = path.join(skill.dir, 'README.md');
  if (!existsSync(readme)) warn('建议提供 README.md（用法与限制）');

  rows.push({
    slug,
    version: String(data.version ?? '-'),
    name: data.display_name ?? '-',
    en: data.display_name_en ?? '-',
    tags: Array.isArray(data.tags) ? data.tags : [],
    depth,
    files: files.length,
  });
}

if (!rows.length) errors.push('skills/ 下没有任何技能');

if (errors.length) {
  console.error(`✗ 校验失败，共 ${errors.length} 个问题：`);
  for (const error of errors) console.error(`  - ${error}`);
  if (warnings.length) {
    console.error(`\n提示（${warnings.length}）：`);
    for (const warning of warnings) console.error(`  - ${warning}`);
  }
  process.exit(1);
}

console.log(`✓ 校验通过：${rows.length} 个技能`);
for (const row of rows) {
  console.log(
    `  ${row.slug.padEnd(28)} v${row.version.padEnd(8)} 最深 ${row.depth} 级  ${String(row.files).padStart(3)} 文件  [${row.tags.join(', ') || '无标签'}]`,
  );
}
if (warnings.length) {
  console.log(`\n提示（${warnings.length}）：`);
  for (const warning of warnings) console.log(`  - ${warning}`);
}

const readmeRoot = readFileSync(new URL('../README.md', import.meta.url), 'utf8');
if (!readmeRoot.includes('<!-- SKILLS:START -->')) {
  console.log('\n提示：根 README.md 缺少 <!-- SKILLS:START --> 标记，catalog 无法自动更新表格');
}
