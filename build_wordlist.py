#!/usr/bin/env python3
"""Build engine/wordlist.txt from English prose already on this machine (stdlib docs + docstrings).

Words seen at least twice are kept. No network, no installs.
"""
import ast
import re
import sysconfig
from collections import Counter
from pathlib import Path

WORD = re.compile(r"[a-z]{3,}")


def main() -> None:
    lib = Path(sysconfig.get_paths()["stdlib"])
    counts: Counter = Counter()
    topics = lib / "pydoc_data" / "topics.py"
    if topics.is_file():
        counts.update(WORD.findall(topics.read_text(encoding="utf-8", errors="ignore").lower()))
    for p in list(lib.glob("*.py")) + list(lib.glob("*/*.py")):
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="ignore"))
        except (SyntaxError, ValueError, OSError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(node)
                if doc:
                    counts.update(WORD.findall(doc.lower()))
    words = sorted(w for w, c in counts.items() if c >= 2 and len(w) <= 24)
    out = Path(__file__).resolve().parent / "engine" / "wordlist.txt"
    out.write_text("\n".join(words), encoding="utf-8")
    print(f"wrote {out} ({len(words):,} words)")


if __name__ == "__main__":
    main()
