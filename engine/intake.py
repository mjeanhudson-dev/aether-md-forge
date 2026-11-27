"""Intake: accept 1-10 mixed files from disk paths or base64 payloads."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List

MAX_FILES = 10
MAX_TEXT_BYTES = 10 * 1024 * 1024
MAX_MEMBER_BYTES = 20 * 1024 * 1024
TEXT_EXTS = {
    ".md", ".txt", ".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".json", ".csv", ".tsv", ".html", ".htm",
    ".toml", ".yaml", ".yml", ".sql", ".ps1", ".sh", ".bat", ".cmd", ".css", ".scss", ".less", ".xml", ".ini",
    ".cfg", ".conf", ".properties", ".env", ".gitignore", ".dockerignore", ".editorconfig", ".log", ".jsonl",
    ".ndjson", ".diff", ".patch", ".graphql", ".proto", ".tf", ".hcl", ".svg", ".rst", ".tex",
    ".c", ".cpp", ".h", ".hpp", ".cs", ".java", ".go", ".rs", ".rb", ".php", ".swift", ".kt", ".r", ".lua",
    ".dart", ".vue", ".svelte",
}
DB_EXTS = {".sqlite3", ".db", ".sqlite"}
OFFICE_KINDS = {".docx": "docx", ".pptx": "pptx", ".xlsx": "xlsx", ".zip": "archive", ".rtf": "rtf", ".pdf": "pdf"}
W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
S_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


class IntakeError(ValueError):
    pass


def _robp_dirs() -> List[Path]:
    dirs = [Path(__file__).resolve().parent.parent]
    env = os.environ.get("AETHER_ROBP_DIR")
    if env:
        dirs.insert(0, Path(env))
    dirs.append(Path("F:/"))
    return dirs


def load_robp():
    """Import robp_codec from the project dir, AETHER_ROBP_DIR, or F:\\ (read-only)."""
    for d in _robp_dirs():
        if (d / "robp_codec.py").is_file():
            if str(d) not in sys.path:
                sys.path.insert(0, str(d))
            import robp_codec  # type: ignore
            return robp_codec
    return None


def _describe_sqlite(path: Path) -> str:
    uri = f"{path.resolve().as_uri()}?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5)
    try:
        con.execute("PRAGMA query_only = ON;")
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        out = [f"SQLite database `{path.name}` ({len(tables)} tables)", ""]
        for t in tables:
            cols = [r[1] for r in con.execute(f'PRAGMA table_info("{t}")')]
            n = con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            out.append(f"### {t} ({n} rows)")
            out.append("")
            out.append("| " + " | ".join(cols) + " |")
            out.append("| " + " | ".join("---" for _ in cols) + " |")
            for row in con.execute(f'SELECT * FROM "{t}" LIMIT 10'):
                cells = [str(v).replace("|", "\\|").replace("\n", " ")[:60] for v in row]
                out.append("| " + " | ".join(cells) + " |")
            out.append("")
        return "\n".join(out)
    finally:
        con.close()


def _describe_plate(path: Path) -> str:
    codec = load_robp()
    if codec is None:
        raise IntakeError("robp_codec.py not found; cannot unpack .agp.png")
    envelope, sha = codec.verify_and_unpack(path)
    body = json.dumps(envelope.get("payload", envelope), indent=2, ensure_ascii=False)
    return f"ROBP plate `{path.name}` (sha256 {sha[:16]})\n\n```json\n{body}\n```"


def _member(z: zipfile.ZipFile, name: str) -> bytes:
    if z.getinfo(name).file_size > MAX_MEMBER_BYTES:
        raise IntakeError(f"{name}: member too large")
    return z.read(name)


def _cell(s: Any) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def _docx(raw: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        root = ET.fromstring(_member(z, "word/document.xml"))
    out = []
    for p in root.iter(W_NS + "p"):
        text = "".join(t.text or "" for t in p.iter(W_NS + "t")).strip()
        if not text:
            continue
        style = p.find(f"{W_NS}pPr/{W_NS}pStyle")
        sid = style.get(W_NS + "val", "") if style is not None else ""
        m = re.match(r"Heading(\d)", sid)
        if m:
            text = "#" * min(6, int(m.group(1))) + " " + text
        elif sid == "Title":
            text = "# " + text
        out.append(text)
    return "\n\n".join(out)


def _pptx(raw: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        slides = sorted((int(m.group(1)), n) for n in z.namelist()
                        if (m := re.fullmatch(r"ppt/slides/slide(\d+)\.xml", n)))
        out = []
        for num, name in slides:
            root = ET.fromstring(_member(z, name))
            paras = ["".join(t.text or "" for t in p.iter(A_NS + "t")).strip() for p in root.iter(A_NS + "p")]
            paras = [p for p in paras if p]
            body = "\n".join(("" if i == 0 else "- ") + p for i, p in enumerate(paras))
            out.append(f"## Slide {num}\n\n{body}" if body else f"## Slide {num}\n\n_No text._")
    return "\n\n".join(out)


def _col(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref or "A").group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _xlsx(raw: bytes, max_rows: int = 100) -> str:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        shared: List[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(_member(z, "xl/sharedStrings.xml"))
            shared = ["".join(t.text or "" for t in si.iter(S_NS + "t")) for si in root.iter(S_NS + "si")]
        sheets = sorted((int(m.group(1)), n) for n in z.namelist()
                        if (m := re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", n)))
        out = []
        for num, name in sheets:
            root = ET.fromstring(_member(z, name))
            rows, width, total = [], 0, 0
            for row in root.iter(S_NS + "row"):
                total += 1
                if len(rows) >= max_rows:
                    continue
                cells: Dict[int, str] = {}
                for c in row.iter(S_NS + "c"):
                    v = c.find(S_NS + "v")
                    if c.get("t") == "s" and v is not None and v.text and int(v.text) < len(shared):
                        val = shared[int(v.text)]
                    elif c.get("t") == "inlineStr":
                        val = "".join(t.text or "" for t in c.iter(S_NS + "t"))
                    else:
                        val = v.text if v is not None and v.text else ""
                    cells[_col(c.get("r", ""))] = val
                if cells:
                    width = max(width, max(cells) + 1)
                    rows.append(cells)
            out.append(f"## Sheet {num}")
            if not rows:
                out.append("_Empty sheet._")
                continue
            lines = []
            for i, cells in enumerate(rows):
                lines.append("| " + " | ".join(_cell(cells.get(k, "")) for k in range(width)) + " |")
                if i == 0:
                    lines.append("| " + " | ".join("---" for _ in range(width)) + " |")
            out.append("\n".join(lines))
            if total > max_rows:
                out.append(f"_Truncated: showing {max_rows} of {total} rows._")
    return "\n\n".join(out)


def _looks_text(raw: bytes) -> bool:
    head = raw[:8192]
    if b"\x00" in head:
        return False
    try:
        head.decode("utf-8")
        return True
    except UnicodeDecodeError as e:
        if e.start >= len(head) - 3:
            return True
    return sum(1 for b in head if b in (9, 10, 13) or 32 <= b < 127) / len(head) > 0.9


def _archive(raw: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        lines = ["| Path | Bytes |", "| --- | ---: |"]
        lines += [f"| `{_cell(i.filename)}` | {i.file_size:,} |" for i in infos[:100]]
        if len(infos) > 100:
            lines.append(f"\n_Showing 100 of {len(infos)} entries._")
        budget, shown = 64 * 1024, 0
        for i in infos:
            if shown >= 5 or i.file_size > budget:
                continue
            data = z.read(i)
            if not _looks_text(data):
                continue
            budget -= len(data)
            shown += 1
            lang = Path(i.filename).suffix.lstrip(".") or "text"
            body = data.decode("utf-8", errors="replace").replace("\r\n", "\n").rstrip()
            lines.append(f"\n#### {i.filename}\n\n```{lang}\n{body}\n```")
    return "\n".join(lines)


def _rtf(raw: bytes) -> str:
    t = raw.decode("latin-1")
    t = re.sub(r"\{\\(?:fonttbl|colortbl|stylesheet|info)(?:[^{}]|\{[^{}]*\})*\}", "", t)
    t = re.sub(r"\{\\\*[^{}]*\}", "", t)
    t = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: bytes.fromhex(m.group(1)).decode("cp1252", "replace"), t)
    t = re.sub(r"\\u(-?\d+)\??", lambda m: chr(int(m.group(1)) % 65536), t)
    t = re.sub(r"\\(?:par|line)d?\b ?", "\n", t)
    t = re.sub(r"\\tab\b ?", "\t", t)
    t = re.sub(r"\\([\\{}])", lambda m: "\x00" + m.group(1), t)
    t = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", t)
    t = t.replace("{", "").replace("}", "").replace("\x00", "")
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def _pdf(name: str, raw: bytes, sha: str) -> str:
    try:
        from pypdf import PdfReader  # type: ignore
        pages = [p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages]
        text = "\n\n".join(f"## Page {i}\n\n{t.strip()}" for i, t in enumerate(pages, 1) if t.strip())
        if text:
            return text
    except Exception:  # pypdf missing or unreadable: fall back to a metadata card
        pass
    n = len(re.findall(rb"/Type\s*/Page[^s]", raw))
    return _binary_card(name, raw, sha, f"PDF text not extracted (install pypdf for text). Estimated pages: {n}.")


def _binary_card(name: str, raw: bytes, sha: str, note: str = "") -> str:
    rows = [("File", f"`{name}`"), ("Type", Path(name).suffix.lower() or "unknown"),
            ("Bytes", f"{len(raw):,}"), ("SHA-256", f"`{sha[:16]}`")]
    try:
        from PIL import Image  # type: ignore
        with Image.open(io.BytesIO(raw)) as im:
            rows.append(("Dimensions", f"{im.width} x {im.height}"))
    except Exception:  # not an image Pillow can read
        pass
    out = "| Field | Value |\n| --- | --- |\n" + "\n".join(f"| {k} | {v} |" for k, v in rows)
    return out + (f"\n\n_{note}_" if note else "\n\n_Binary file: metadata only._")


def _tmp(raw: bytes, suffix: str, path: Path | None) -> Path:
    if path is not None:
        return path
    fd, p = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    Path(p).write_bytes(raw)
    return Path(p)


def _text(name: str, raw: bytes) -> str:
    if len(raw) > MAX_TEXT_BYTES:
        raise IntakeError(f"{name}: exceeds {MAX_TEXT_BYTES} byte text limit")
    return raw.decode("utf-8", errors="replace").replace("\r\n", "\n")


def _record(name: str, raw: bytes, path: Path | None) -> Dict[str, Any]:
    ext = Path(name).suffix.lower()
    sha = hashlib.sha256(raw).hexdigest()
    rec: Dict[str, Any] = {"name": name, "ext": ext, "bytes": len(raw), "sha256": sha, "kind": "text", "text": ""}
    if name.lower().endswith(".agp.png"):
        rec["kind"] = "plate"
        rec["text"] = _describe_plate(_tmp(raw, ".agp.png", path))
    elif ext in DB_EXTS:
        rec["kind"] = "sqlite"
        rec["text"] = _describe_sqlite(_tmp(raw, ext, path))
    elif ext in OFFICE_KINDS:
        rec["kind"] = OFFICE_KINDS[ext]
        try:
            if ext == ".docx":
                rec["text"] = _docx(raw)
            elif ext == ".pptx":
                rec["text"] = _pptx(raw)
            elif ext == ".xlsx":
                rec["text"] = _xlsx(raw)
            elif ext == ".zip":
                rec["text"] = _archive(raw)
            elif ext == ".rtf":
                rec["text"] = _rtf(raw)
            else:
                rec["text"] = _pdf(name, raw, sha)
        except (zipfile.BadZipFile, KeyError, ET.ParseError, IntakeError):
            rec["kind"] = "binary"
            rec["text"] = _binary_card(name, raw, sha, "Could not read this file's structure; metadata only.")
    elif ext in TEXT_EXTS:
        rec["text"] = _text(name, raw)
    elif _looks_text(raw):
        rec["text"] = _text(name, raw)
    else:
        rec["kind"] = "binary"
        rec["text"] = _binary_card(name, raw, sha)
    return rec


def load_files(items: List[Any], max_files: int = MAX_FILES) -> List[Dict[str, Any]]:
    """items: path strings or {'name':..., 'content_b64':...} dicts."""
    if not items:
        raise IntakeError("No files provided")
    if len(items) > max_files:
        raise IntakeError(f"Too many files: {len(items)} > {max_files}")
    out = []
    for it in items:
        if isinstance(it, dict):
            raw = base64.b64decode(it["content_b64"])
            out.append(_record(str(it["name"]), raw, None))
        else:
            p = Path(it).expanduser()
            if not p.is_file():
                raise IntakeError(f"File not found: {p}")
            out.append(_record(p.name, p.read_bytes(), p))
    return out
