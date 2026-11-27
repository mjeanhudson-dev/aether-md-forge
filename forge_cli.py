#!/usr/bin/env python3
"""Aether MD Forge CLI.

python -B forge_cli.py batch FILE... --preset ai-intake --lod lod1 --out out.md [--plate p.agp.png] [--html o.html] [--json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import intake, normalizer  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="forge_cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("batch")
    b.add_argument("files", nargs="+")
    b.add_argument("--preset", default="ai-intake", choices=sorted(normalizer.PRESETS))
    b.add_argument("--lod", default="full", choices=["full", "lod1"])
    b.add_argument("--no-scrub", action="store_true")
    b.add_argument("--out", required=True)
    b.add_argument("--plate")
    b.add_argument("--html")
    b.add_argument("--font", default="system", choices=["system", "editorial", "mono"])
    b.add_argument("--theme", default="dark", choices=sorted(normalizer.THEMES) + ["light"])
    b.add_argument("--spell", default="review", choices=["review", "auto", "off"])
    b.add_argument("--json", action="store_true")
    a = ap.parse_args()
    try:
        res = normalizer.forge(a.files, a.preset, a.lod, scrub=not a.no_scrub, spell_mode=a.spell)
    except (intake.IntakeError, ValueError) as e:
        sys.stderr.write(f"[FORGE EXIT-2] {e}\n")
        return 2
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(res["markdown"], encoding="utf-8")
    summary = {"out": str(out), "files": len(res["files"]), "token_estimate": res["token_estimate"],
               "sha256": res["sha256"], "syntax_diagnostics": len(res["diagnostics"]),
               "spell_suggestions": len(res["spell"]), "variables": len(res["variables"]),
               "redactions": res["redactions"]}
    if a.plate:
        summary["plate"] = normalizer.export_agp_plate(res, a.plate)
    if a.html:
        Path(a.html).write_text(normalizer.export_offline_html(res, a.font, a.theme), encoding="utf-8")
        summary["html"] = a.html
    print(json.dumps(summary, indent=2) if a.json else f"forged {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
