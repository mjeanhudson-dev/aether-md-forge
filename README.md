# Aether MD Forge v2.3

Chrome-free local desktop workbench (`pywebview`), single-file portable HTML edition (`dist/Aether-MD-Forge-Portable.html`), and CLI (`forge_cli.py`) for normalizing mixed file batches into clean, token-frugal AI-intake Markdown.

Built by **Eloquent** (`@mjeanhudson-dev`).

## Highlights

- **Universal Batch Drop & Paste:** Drag and drop files anywhere (or paste text directly) across code, configs, `.docx`, `.pptx`, `.xlsx`, `.zip`, `.rtf`, `.pdf` fallback, `.sqlite3` (read-only table dump), `.agp.png` (ROBP plates), and arbitrary text/binary assets.
- **Live Prose Spell & Syntax Engine:** Analyzes exact `[start, end, line]` prose offsets (skipping YAML frontmatter, fenced/inline code, URLs, and file paths), fixes typos inline or in batch (`Ask me` / `Auto-fix` / `Off`), catches JSON & unclosed-fence syntax issues, and extracts `{{mustache}}`, `<ANGLE>`, `REPLACE_WITH_*`, `${ENV}`, and `TODO`/`FIXME` intake variables.
- **Airlock Scrubber:** Redacts common API tokens, private keys, credentials, and local user home paths before formatting output or surfacing spelling contexts.
- **Fast Copy & Live Ergonomics:** Always-visible Copy split button (`Copy Clean`, `Copy Full`, `Copy Sources`, `Copy Prompt`), live issues dock directly below the editor, responsive right-click context menu with cursor-word typo fixes, Split editor/preview view, 8 sticky-note/paperwhite color themes, and 23 persisted settings.
- **Windows Native Launcher & Taskbar Identity:** Includes `launcher/AetherMDForge.cs` (`AppUserModelID = Eloquent.AetherMDForge`, embedded `.ico`) and Win32 `IPropertyStore` relaunch metadata in `app.py` so pinned taskbar/Start Menu shortcuts open standalone without grouping onto Python IDLE.

## Quick Start

### Desktop App (Python + `pywebview`)
```bash
python -B app.py
```

### Portable Single-File Edition
Open `dist/Aether-MD-Forge-Portable.html` directly in any browser (zero external requests). To rebuild after UI edits:
```bash
python -B build_portable.py
```

### CLI Batch Mode
```bash
python -B forge_cli.py batch README.md engine/intake.py --spell review --theme paperwhite
```

### Compile Windows Native Launcher & Install Shortcuts (Windows)
```powershell
& "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize+ /r:System.Windows.Forms.dll /win32icon:"ui\assets\aether-forge-icon.ico" /out:"AetherMDForge.exe" "launcher\AetherMDForge.cs"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install_shortcuts.ps1
```

## Verification

```bash
python -B -m unittest tests.test_forge_engine
node --check ui/app.js
```
