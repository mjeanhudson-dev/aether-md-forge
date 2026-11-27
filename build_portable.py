#!/usr/bin/env python3
"""Bundle ui/ into one self-contained dist/Aether-MD-Forge-Portable.html (no CDN)."""
import base64
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UI = ROOT / "ui"


def data_uri(p: Path, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode("ascii")


def main() -> None:
    css = (UI / "app.css").read_text(encoding="utf-8")
    css = css.replace("url(assets/BricolageGrotesque-Bold.woff2)", f"url({data_uri(UI / 'assets' / 'BricolageGrotesque-Bold.woff2', 'font/woff2')})")
    css = css.replace("url(assets/RedHatMono-Regular.woff2)", f"url({data_uri(UI / 'assets' / 'RedHatMono-Regular.woff2', 'font/woff2')})")
    css = css.replace("url(assets/prism-drop-backdrop.jpg)", f"url({data_uri(UI / 'assets' / 'prism-drop-backdrop.jpg', 'image/jpeg')})")
    js = re.sub(r"</script", r"<\\/script", (UI / "app.js").read_text(encoding="utf-8"), flags=re.I)
    html = (UI / "index.html").read_text(encoding="utf-8")
    logo = data_uri(UI / "assets" / "aether-forge-logo.svg", "image/svg+xml")
    html = html.replace("assets/aether-forge-logo.svg", logo)
    html = html.replace('<link rel="stylesheet" href="app.css">', f"<style>{css}</style>")
    html = html.replace('<script src="app.js"></script>', f"<script>{js}</script>")
    out = ROOT / "dist" / "Aether-MD-Forge-Portable.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html, encoding="utf-8")
    ext = re.findall(r"""(?:src|href)=["']https?://""", html)
    print(f"built {out} ({out.stat().st_size:,} bytes, external refs: {len(ext)})")


if __name__ == "__main__":
    main()
