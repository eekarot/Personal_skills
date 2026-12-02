import { deflateRawSync } from 'node:zlib';
import { mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';

const CRC_TABLE = (() => {
  const table = new Int32Array(256);
  for (let i = 0; i < 256; i += 1) {
    let c = i;
    for (let k = 0; k < 8; k += 1) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    table[i] = c;
  }
  return table;
})();

function crc32(buffer) {
  let crc = 0xffffffff;
  for (let i = 0; i < buffer.length; i += 1) {
    crc = CRC_TABLE[(crc ^ buffer[i]) & 0xff] ^ (crc >>> 8);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function dosDateTime(date) {
  const time = ((date.getHours() << 11) | (date.getMinutes() << 5) | Math.floor(date.getSeconds() / 2)) & 0xffff;
  const day = (((date.getFullYear() - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate()) & 0xffff;
  return { time, day };
}

function localHeader(entry, { time, day }) {
  const header = Buffer.alloc(30);
  header.writeUInt32LE(0x04034b50, 0);
  header.writeUInt16LE(20, 4);
  header.writeUInt16LE(0x0800, 6);
  header.writeUInt16LE(entry.method, 8);
  header.writeUInt16LE(time, 10);
  header.writeUInt16LE(day, 12);
  header.writeUInt32LE(entry.crc, 14);
  header.writeUInt32LE(entry.compressed.length, 18);
  header.writeUInt32LE(entry.raw.length, 22);
  header.writeUInt16LE(Buffer.byteLength(entry.name), 26);
  header.writeUInt16LE(0, 28);
  return Buffer.concat([header, Buffer.from(entry.name, 'utf8'), entry.compressed]);
}

function centralHeader(entry, { time, day }) {
  const header = Buffer.alloc(46);
  header.writeUInt32LE(0x02014b50, 0);
  header.writeUInt16LE((3 << 8) | 30, 4);
  header.writeUInt16LE(20, 6);
  header.writeUInt16LE(0x0800, 8);
  header.writeUInt16LE(entry.method, 10);
  header.writeUInt16LE(time, 12);
  header.writeUInt16LE(day, 14);
  header.writeUInt32LE(entry.crc, 16);
  header.writeUInt32LE(entry.compressed.length, 20);
  header.writeUInt32LE(entry.raw.length, 24);
  header.writeUInt16LE(Buffer.byteLength(entry.name), 28);
  header.writeUInt16LE(0, 30);
  header.writeUInt16LE(0, 32);
  header.writeUInt16LE(0, 34);
  header.writeUInt16LE(0, 36);
  header.writeUInt32LE((entry.mode & 0o777) << 16, 38);
  header.writeUInt32LE(entry.offset, 42);
  return Buffer.concat([header, Buffer.from(entry.name, 'utf8')]);
}

/**
 * Write a ZIP archive with forward-slash paths and explicit Unix modes.
 * `entries` is `[{ name, data, mode }]`; names must be relative and POSIX-style.
 */
export function writeZip(outFile, entries, { now = new Date() } = {}) {
  const stamp = dosDateTime(now);
  const prepared = entries
    .map((entry) => {
      if (entry.name.includes('\\')) throw new Error(`ZIP 条目必须用正斜杠：${entry.name}`);
      const raw = Buffer.isBuffer(entry.data) ? entry.data : Buffer.from(entry.data);
      const deflated = deflateRawSync(raw, { level: 9 });
      const useStore = deflated.length >= raw.length;
      return {
        name: entry.name,
        raw,
        method: useStore ? 0 : 8,
        compressed: useStore ? raw : deflated,
        crc: crc32(raw),
        mode: entry.mode ?? 0o644,
      };
    })
    .sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));

  const chunks = [];
  let offset = 0;
  for (const entry of prepared) {
    entry.offset = offset;
    const block = localHeader(entry, stamp);
    chunks.push(block);
    offset += block.length;
  }

  const centralStart = offset;
  for (const entry of prepared) {
    const block = centralHeader(entry, stamp);
    chunks.push(block);
    offset += block.length;
  }

  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(0, 4);
  end.writeUInt16LE(0, 6);
  end.writeUInt16LE(prepared.length, 8);
  end.writeUInt16LE(prepared.length, 10);
  end.writeUInt32LE(offset - centralStart, 12);
  end.writeUInt32LE(centralStart, 16);
  end.writeUInt16LE(0, 20);
  chunks.push(end);

  const archive = Buffer.concat(chunks);
  mkdirSync(path.dirname(outFile), { recursive: true });
  writeFileSync(outFile, archive);
  return { bytes: archive.length, entries: prepared.length };
}
