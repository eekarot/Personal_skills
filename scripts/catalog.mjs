#!/usr/bin/env node
import { readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { ROOT, listFiles, listSkillDirs, readSkill } from './lib.mjs';

const entries = [];

for (const slug of listSkillDirs()) {
  let skill;
  try {
    skill = readSkill(slug);
  } catch (error) {
    console.warn(`跳过 ${slug}: ${error.message}`);
    continue;
  }
  const { data } = skill;
  entries.push({
    name: data.name ?? slug,
    version: String(data.version ?? ''),
    display_name: data.display_name ?? '',
    display_name_en: data.display_name_en ?? '',
    description_zh: data.description_zh ?? '',
    description_en: data.description_en ?? '',
    tags: Array.isArray(data.tags) ? data.tags : [],
    path: `skills/${slug}`,
    files: listFiles(skill.dir, { skip: ['node_modules', 'dist', '.git'] }).length,
  });
}

entries.sort((a, b) => a.name.localeCompare(b.name));

// Deliberately no timestamp: the file must be byte-identical on every run so CI
// can tell "catalog is stale" apart from "catalog was just regenerated".
writeFileSync(
  path.join(ROOT, 'catalog.json'),
  `${JSON.stringify({ count: entries.length, skills: entries }, null, 2)}\n`,
);

const byTag = new Map();
for (const entry of entries) {
  const primary = entry.tags[0] || 'uncategorized';
  if (!byTag.has(primary)) byTag.set(primary, []);
  byTag.get(primary).push(entry);
}

const lines = [`共 **${entries.length}** 个技能。`, ''];
for (const [tag, list] of [...byTag.entries()].sort((a, b) => a[0].localeCompare(b[0]))) {
  lines.push(`### \`${tag}\``, '');
  lines.push('| 技能 | 一句话 | 版本 | 标签 | 目录 |');
  lines.push('| --- | --- | --- | --- | --- |');
  for (const entry of list) {
    const oneLine = (entry.description_zh || entry.description_en || '').replace(/\|/g, '\\|');
    const tags = entry.tags.length ? entry.tags.join(' · ') : '—';
    lines.push(
      `| **${entry.display_name}**<br><sub>${entry.display_name_en}</sub> | ${oneLine} | ${entry.version} | ${tags} | [\`${entry.name}\`](${entry.path}) |`,
    );
  }
  lines.push('');
}

const readmePath = path.join(ROOT, 'README.md');
const readme = readFileSync(readmePath, 'utf8');
const table = lines.join('\n').trimEnd();
const updated = readme.replace(
  /<!-- SKILLS:START -->[\s\S]*?<!-- SKILLS:END -->/,
  `<!-- SKILLS:START -->\n${table}\n<!-- SKILLS:END -->`,
);
writeFileSync(readmePath, updated);

console.log(`✓ catalog.json 已更新：${entries.length} 个技能`);
console.log(`✓ README.md 表格${readme === updated ? '无变化' : '已刷新'}（${byTag.size} 个标签分组）`);
