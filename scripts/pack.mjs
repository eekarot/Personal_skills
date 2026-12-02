#!/usr/bin/env node
import { readFileSync, statSync } from 'node:fs';
import path from 'node:path';
import { DIST_DIR, formatBytes, isExecutable, listFiles, listSkillDirs, packageDepth, readSkill } from './lib.mjs';
import { writeZip } from './zip.mjs';

const args = process.argv.slice(2);
const all = args.includes('--all') || args.length === 0 || args.every((arg) => arg.startsWith('--'));
const wrap = args.includes('--wrap');
const targets = args.filter((arg) => !arg.startsWith('--'));
const available = listSkillDirs();

const selected = all ? available : targets;
if (!selected.length) {
  console.error('用法：node scripts/pack.mjs [--all | <slug> ...]');
  process.exit(1);
}

const unknown = selected.filter((slug) => !available.includes(slug));
if (unknown.length) {
  console.error(`未知技能：${unknown.join(', ')}`);
  console.error(`可用技能：${available.join(', ')}`);
  process.exit(1);
}

let failed = 0;
for (const slug of selected) {
  const skill = readSkill(slug);
  const name = String(skill.data.name ?? slug);
  const version = String(skill.data.version ?? '0.0.0');
  const files = listFiles(skill.dir, { skip: ['node_modules', 'dist', '.git'] });

  if (packageDepth(files) > 1) {
    console.error(`✗ ${slug}: 最深 ${packageDepth(files)} 级，超过 2 级上限，先跑 npm run validate`);
    failed += 1;
    continue;
  }

  const entries = files
    .filter((rel) => !['.gitattributes', '.DS_Store', 'Thumbs.db'].includes(path.basename(rel)))
    .map((rel) => ({
      name: wrap ? `${name}/${rel}` : rel,
      data: readFileSync(path.join(skill.dir, rel)),
      mode: isExecutable(rel) ? 0o755 : 0o644,
    }));

  const outFile = path.join(DIST_DIR, `${name}-v${version}${wrap ? '-wrapped' : ''}.zip`);
  const result = writeZip(outFile, entries);
  const size = statSync(outFile).size;
  console.log(`✓ ${name}-v${version}.zip  ${String(result.entries).padStart(2)} 文件  ${formatBytes(size)}`);
}

if (failed) {
  console.error(`\n${failed} 个技能打包失败`);
  process.exit(1);
}
console.log(`\n产物目录：dist/`);
