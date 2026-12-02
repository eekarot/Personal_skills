# Changelog

## v2.0.2

- Packaging: the app template moved from the directory `assets/app-template/` to a single archive `assets/app-template.zip`, because skill platforms such as WorkBuddy only accept two directory levels (root / one subdirectory / files). The archive has no wrapper folder, so extracting it into a project directory yields the project root directly.
- SKILL.md step 2 now documents the exact extraction commands (`Expand-Archive` on Windows, `unzip` elsewhere) plus a post-extract sanity check, instead of "copy the contents of `assets/app-template/`".
- README documents the new layout and the extract-then-run flow. No runtime behaviour changed.
- SKILL.md frontmatter now carries the metadata the WorkBuddy uploader requires: `version`, `display_name`, `display_name_en`, `description_zh`, `description_en`, alongside the existing `name` and `description`.

## v2.0.1

- Fixed `setup` being destructive and non-idempotent: `fs.cp(..., { force: true })` went through `fs.rm` and, in sandboxes that intercept deletion, aborted mid-copy and removed the already-copied `vision_wasm_internal.js`. It now copies file by file with `copyFile`, so re-running it is safe.
- Hardened `check`: it now requires all four MediaPipe WASM files with a minimum size instead of accepting any single `.wasm`. A partially copied `public/wasm` now fails `npm run check` instead of failing later when the camera starts.
- Fixed blank thumbnails in the photo story panel on first render: they use the retained blob URL instead of `texture.image.src`, which is still undefined while the texture loads.
- Fixed the "开启摄像头 / 添加照片" buttons being covered by the gesture guide panel at mid window heights (about 620–860 px tall, e.g. 1024×600, 1280×700, 1366×768). The intro block now paints above the panel and compacts on short viewports.
- Updated SKILL.md with the concrete v2 control behaviour, a stricter completion checklist, and new troubleshooting entries.

## v2.0.0

- Added four switchable visual themes: classic gold, evergreen, ice blue, and cyberpunk.
- Added photo story editor with editable captions, file-modified-time/name sorting, manual ordering, photo removal, and automatic slideshow playback.
- Added local scene recording with MP4 when supported by the browser and WebM fallback.
- Added local 5-second animated GIF export with gifenc.
- Story captions are rendered inside the Three.js scene so they appear in exported media.
- Updated the shared Skill instructions for non-technical users and all three target agents.

## v1.0.0

- Initial gesture-controlled 3D particle Christmas tree, MediaPipe hand tracking, and photo ornaments.
