import { readFileSync, readdirSync, statSync, existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const SKILLS_DIR = path.join(ROOT, 'skills');
export const DIST_DIR = path.join(ROOT, 'dist');

/** Files a skill folder must never ship. */
export const FORBIDDEN_DIRS = ['node_modules', 'dist', '.git'];
export const FORBIDDEN_FILES = ['.gitattributes', '.DS_Store', 'Thumbs.db'];

export const REQUIRED_FIELDS = [
  'name',
  'version',
  'display_name',
  'display_name_en',
  'description_zh',
  'description_en',
];

export const OPTIONAL_FIELDS = ['description', 'tags', 'author', 'license', 'requires'];

/**
 * Minimal frontmatter reader for the flat `key: value` subset we allow.
 * Supports double/single quoted scalars and inline arrays: `tags: [a, b]`.
 * Multi-line block scalars are intentionally unsupported — keep SKILL.md flat.
 */
export function parseFrontmatter(text, file = 'SKILL.md') {
  const normalized = text.replace(/^\uFEFF/, '');
  const match = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?/.exec(normalized);
  if (!match) throw new Error(`${file}: 缺少 frontmatter（文件必须以 --- 开头）`);

  const data = {};
  const problems = [];
  const lines = match[1].split(/\r?\n/);
  lines.forEach((raw, index) => {
    const lineNumber = index + 2;
    if (!raw.trim() || raw.trim().startsWith('#')) return;
    // Indented lines mean nested maps / block scalars. We require a flat mapping:
    // a nested `metadata: { version: ... }` would otherwise look like a top-level
    // `version` and hide the fact that the platform cannot see it.
    if (/^[ \t]+\S/.test(raw)) {
      problems.push(`第 ${lineNumber} 行是缩进内容（嵌套映射或多行标量），frontmatter 只支持单行 key: value`);
      return;
    }
    const kv = /^([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$/.exec(raw.trim());
    if (!kv) {
      problems.push(`第 ${lineNumber} 行不是 key: value 形式：${raw.trim().slice(0, 40)}`);
      return;
    }
    const key = kv[1];
    let value = kv[2].trim();
    if (value === '>' || value === '|' || value === '>-' || value === '|-') {
      problems.push(`第 ${lineNumber} 行 ${key} 使用了多行标量（${value}），请改写成单行`);
      return;
    }
    if (value.startsWith('[') && value.endsWith(']')) {
      data[key] = value
        .slice(1, -1)
        .split(',')
        .map((item) => item.trim().replace(/^["']|["']$/g, ''))
        .filter(Boolean);
    } else if ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'"))) {
      data[key] = value.slice(1, -1);
    } else {
      data[key] = value;
    }
  });

  return { data, body: normalized.slice(match[0].length), problems };
}

/** Recursively list files with paths relative to `dir`, using forward slashes. */
export function listFiles(dir, { skip = [] } = {}) {
  const out = [];
  const walk = (current) => {
    for (const entry of readdirSync(current, { withFileTypes: true })) {
      const full = path.join(current, entry.name);
      if (entry.isDirectory()) {
        if (skip.includes(entry.name)) continue;
        walk(full);
      } else if (entry.isFile()) {
        out.push(path.relative(dir, full).split(path.sep).join('/'));
      }
    }
  };
  walk(dir);
  return out.sort();
}

export function listSkillDirs() {
  if (!existsSync(SKILLS_DIR)) return [];
  return readdirSync(SKILLS_DIR, { withFileTypes: true })
    .filter((entry) => entry.isDirectory() && !entry.name.startsWith('.'))
    .map((entry) => entry.name)
    .sort();
}

export function readSkill(slug) {
  const dir = path.join(SKILLS_DIR, slug);
  const skillFile = path.join(dir, 'SKILL.md');
  if (!existsSync(skillFile)) throw new Error(`skills/${slug}/SKILL.md 不存在`);
  const { data, body, problems } = parseFrontmatter(readFileSync(skillFile, 'utf8'), `skills/${slug}/SKILL.md`);
  return { slug, dir, data, body, problems };
}

/** Maximum packaged depth: files at the skill root, or one subdirectory deep. */
export function packageDepth(files) {
  return files.reduce((max, rel) => Math.max(max, rel.split('/').length - 1), 0);
}

export function isExecutable(rel) {
  return rel.endsWith('.sh');
}

export function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

export function statSafe(file) {
  try {
    return statSync(file);
  } catch {
    return null;
  }
}
