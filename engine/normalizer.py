"""Compile 1-10 mixed files into AI-ready Markdown, plus .agp.png and offline HTML export."""
from __future__ import annotations

import ast
import hashlib
import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from . import intake, spell_engine, syntax_lint

PRESETS = {"ai-intake", "sprint-spec", "executive-reader", "obsidian-note"}
LANG_BY_EXT = {
    ".py": "python", ".js": "javascript", ".mjs": "javascript", ".ts": "typescript", ".tsx": "tsx",
    ".json": "json", ".csv": "csv", ".html": "html", ".toml": "toml", ".yaml": "yaml", ".yml": "yaml",
    ".sql": "sql", ".ps1": "powershell", ".sh": "bash", ".css": "css", ".xml": "xml", ".ini": "ini",
    ".jsx": "jsx", ".c": "c", ".cpp": "cpp", ".h": "c", ".hpp": "cpp", ".cs": "csharp", ".java": "java",
    ".go": "go", ".rs": "rust", ".rb": "ruby", ".php": "php", ".swift": "swift", ".kt": "kotlin", ".r": "r",
    ".lua": "lua", ".dart": "dart", ".vue": "vue", ".svelte": "svelte", ".scss": "scss", ".less": "less",
    ".bat": "bat", ".cmd": "bat", ".tsv": "tsv", ".jsonl": "json", ".ndjson": "json", ".diff": "diff",
    ".patch": "diff", ".graphql": "graphql", ".proto": "protobuf", ".tf": "hcl", ".hcl": "hcl", ".svg": "xml",
    ".htm": "html", ".tex": "latex", ".rst": "rst",
}


def infer_lang(code: str) -> str:
    s = code.strip()
    if s.startswith(("{", "[")):
        try:
            json.loads(s)
            return "json"
        except ValueError:
            pass
    if re.search(r"^\s*(def |class |import |from \w+ import )", s, re.M):
        return "python"
    if re.search(r"^\s*(\$env:|Get-|Set-|New-)\w*", s, re.M):
        return "powershell"
    if re.search(r"^\s*(SELECT|INSERT|CREATE TABLE|WITH)\b", s, re.I | re.M):
        return "sql"
    if re.search(r"\b(const|let|function|=>)\b", s):
        return "javascript"
    if re.search(r"^\s*(#!/bin/|echo |cd |ls )", s, re.M):
        return "bash"
    return "text"


def repair_markdown(text: str, normalize_punctuation: bool = True) -> str:
    text = text.replace("\r\n", "\n")
    if normalize_punctuation:
        text = text.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
        text = text.replace("\u2014", ", ").replace("\u2013", "-")
    lines = text.split("\n")
    out: List[str] = []
    in_fence = False
    fence_start = -1
    for line in lines:
        if line.lstrip().startswith("```"):
            if not in_fence:
                in_fence = True
                fence_start = len(out)
                out.append(line.rstrip())
            else:
                in_fence = False
                out.append("```")
            continue
        out.append(line if in_fence else line.rstrip())
    if in_fence:
        out.append("```")
    # label bare fences
    i = 0
    while i < len(out):
        if out[i].strip() == "```":
            j = i + 1
            while j < len(out) and out[j].strip() != "```":
                j += 1
            if j < len(out):
                out[i] = "```" + infer_lang("\n".join(out[i + 1:j]))
                i = j
        i += 1
    text = "\n".join(out)
    text = _align_tables(text)
    text = re.sub(r"^[*+] ", "- ", text, flags=re.M)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def _align_tables(text: str) -> str:
    lines = text.split("\n")
    out: List[str] = []
    i = 0
    in_fence = False
    while i < len(lines):
        ln = lines[i]
        if ln.lstrip().startswith("```"):
            in_fence = not in_fence
        if not in_fence and ln.strip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            block = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                block.append(lines[i])
                i += 1
            rows = [[c.strip() for c in r.strip().strip("|").split("|")] for r in block]
            n = max(len(r) for r in rows)
            rows = [r + [""] * (n - len(r)) for r in rows]
            widths = [max(3, max(len(r[c]) for k, r in enumerate(rows) if k != 1)) for c in range(n)]
            for k, r in enumerate(rows):
                if k == 1:
                    out.append("| " + " | ".join("-" * widths[c] for c in range(n)) + " |")
                else:
                    out.append("| " + " | ".join(r[c].ljust(widths[c]) for c in range(n)) + " |")
            continue
        out.append(ln)
        i += 1
    return "\n".join(out)


def normalize_headings(text: str) -> str:
    """Demote every heading so the compiled document keeps a single H1."""
    out, in_fence = [], False
    for ln in text.split("\n"):
        if ln.lstrip().startswith("```"):
            in_fence = not in_fence
        m = None if in_fence else re.match(r"^(#{1,6})\s+(.*)$", ln)
        if m:
            out.append("#" * min(6, len(m.group(1)) + 2) + " " + m.group(2).strip())
        else:
            out.append(ln)
    return "\n".join(out)


def py_symbols(text: str) -> List[Dict[str, Any]]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    rows = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            rows.append({"symbol": node.name, "kind": "class", "signature": f"class {node.name}", "line": node.lineno})
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    rows.append({"symbol": f"{node.name}.{sub.name}", "kind": "method",
                                 "signature": f"({', '.join(a.arg for a in sub.args.args)})", "line": sub.lineno})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            rows.append({"symbol": node.name, "kind": "function",
                         "signature": f"({', '.join(a.arg for a in node.args.args)})", "line": node.lineno})
    return rows


def _fence(code: str, lang: str) -> str:
    tick = "```"
    while tick in code:
        tick += "`"
    return f"{tick}{lang}\n{code.rstrip()}\n{tick}"


def forge(items: List[Any], preset: str = "ai-intake", lod: str = "full", scrub: bool = True,
          spell_mode: str = "review", max_files: int = 10, normalize_punctuation: bool = True) -> Dict[str, Any]:
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset: {preset}")
    if spell_mode not in spell_engine.SPELL_MODES:
        raise ValueError(f"Unknown spell mode: {spell_mode}")
    records = intake.load_files(items, max_files)
    raw_tokens = max(1, sum(len(r["text"]) for r in records) // 4)
    diagnostics: List[Dict[str, Any]] = []
    redactions = 0
    sections: List[str] = []
    spell_applied: List[Dict[str, Any]] = []
    vocab = spell_engine.build_vocab(records) if spell_mode == "auto" else set()
    for rec in records:
        if spell_mode == "auto" and spell_engine.is_prose(rec):
            rec["text"], fixes, _ = spell_engine.auto_correct_text(rec["text"], vocab)
            spell_applied += [dict(f, file=rec["name"]) for f in fixes]
        diagnostics += syntax_lint.check_syntax(rec)
        body = rec["text"]
        if scrub:
            body, n = syntax_lint.airlock_redact(body)
            redactions += n
        rec["scrubbed"] = body
        title = f"### {rec['name']}"
        meta = f"`{rec['kind']}` · {rec['bytes']:,} bytes · sha256 `{rec['sha256'][:12]}`"
        if rec["kind"] == "text" and rec["ext"] in (".md", ".txt"):
            content = normalize_headings(repair_markdown(body, normalize_punctuation))
            content = re.sub(r"^(#{3,6}) ", lambda m: "#" * min(6, len(m.group(1)) + 1) + " ", content, flags=re.M)
        elif rec["kind"] == "text":
            lang = LANG_BY_EXT.get(rec["ext"]) or infer_lang(body)
            parts = []
            syms = py_symbols(body) if rec["ext"] == ".py" else []
            if syms:
                parts.append("| Symbol | Kind | Signature | Line |\n| --- | --- | --- | --- |\n" + "\n".join(
                    f"| `{s['symbol']}` | {s['kind']} | `{s['signature']}` | {s['line']} |" for s in syms))
            if lod == "full" or not syms:
                parts.append(_fence(body, lang))
            content = "\n\n".join(parts)
        else:
            content = repair_markdown(body, normalize_punctuation)
            content = normalize_headings(content)
        sections.append(f"{title}\n\n{meta}\n\n{content.strip()}")
    diagnostics_spell = [] if spell_mode == "off" else spell_engine.spell_check(records)
    variables = syntax_lint.extract_variables(records)

    toc = "\n".join(f"- [{r['name']}](#{re.sub(r'[^a-z0-9]+', '-', r['name'].lower()).strip('-')})" for r in records)
    var_table = "_None found._"
    if variables:
        var_table = "| Variable | Kind | Sources | Count | Status |\n| --- | --- | --- | ---: | --- |\n" + "\n".join(
            f"| `{v['name']}` | {v['pattern_kind']} | {', '.join(v['sources'])} | {v['count']} | {v['status']} |"
            for v in variables)
    syn_errors = sum(1 for d in diagnostics if d["severity"] == "error")
    fixed_n = sum(f["count"] for f in spell_applied)
    summary = (f"- Syntax diagnostics: **{len(diagnostics)}** ({syn_errors} errors)\n"
               f"- Spelling suggestions: **{len(diagnostics_spell)}**"
               f"{f' (auto-fixed {fixed_n})' if fixed_n else ''}\n"
               f"- Airlock redactions: **{redactions}**")
    if diagnostics:
        summary += "\n\n" + "\n".join(f"- `{d['file']}:{d['line']}` {d['kind']}: {d['message']}" for d in diagnostics[:50])

    body = (f"# Aether Intake: {', '.join(r['name'] for r in records[:3])}"
            f"{' +' + str(len(records) - 3) + ' more' if len(records) > 3 else ''}\n\n"
            f"## Contents\n\n{toc}\n\n## AI Intake Variables\n\n{var_table}\n\n"
            f"## Diagnostics Summary\n\n{summary}\n\n## Sources\n\n" + "\n\n".join(sections) + "\n")
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    front = ("---\nschema: aether.intake.v1\n"
             f"preset: {preset}\nlod: {lod}\nauthor: Eloquent\n"
             f"source_count: {len(records)}\ntoken_estimate: {max(1, len(body) // 4)}\n"
             f"airlock_redactions: {redactions}\nsha256_prefix: {digest[:12]}\n"
             f"generated_at: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\n---\n\n")
    markdown = front + body
    return {
        "markdown": markdown, "preset": preset, "lod": lod, "sha256": digest,
        "token_estimate": max(1, len(markdown) // 4), "diagnostics": diagnostics,
        "spell": diagnostics_spell, "variables": variables, "redactions": redactions,
        "spell_applied": spell_applied, "spell_mode": spell_mode, "raw_token_estimate": raw_tokens,
        "files": [{"name": r["name"], "kind": r["kind"], "bytes": r["bytes"], "sha256": r["sha256"]} for r in records],
    }


def analyze_markdown(text: str, spell_mode: str = "review") -> Dict[str, Any]:
    """Live analysis of the editor buffer; every offset and line refers to `text` itself."""
    if spell_mode not in spell_engine.SPELL_MODES:
        raise ValueError(f"Unknown spell mode: {spell_mode}")
    rec = {"name": "editor", "ext": ".md", "kind": "text", "text": text}
    lines = text.split("\n")
    starts = [0]
    for ln in lines[:-1]:
        starts.append(starts[-1] + len(ln) + 1)
    syntax = []
    for d in syntax_lint.check_syntax(rec):
        i = min(max(d["line"], 1), len(lines)) - 1
        syntax.append({"line": i + 1, "start": starts[i], "end": starts[i] + len(lines[i]), "severity": d["severity"],
                       "kind": d["kind"], "message": d["message"], "fixable": d["kind"] == "unclosed-fence"})
    spell = []
    if spell_mode != "off":
        spell = spell_engine.spell_check_markdown(text, "review", dedupe=False)["issues"][:300]
    variables = [v for v in syntax_lint.extract_variables([rec]) if v["name"] != "REDACTED_SECRET"]
    return {"syntax": syntax, "spell": spell, "variables": variables, "token_estimate": max(1, len(text) // 4)}


def export_agp_plate(result: Dict[str, Any], out_png: str) -> Dict[str, Any]:
    codec = intake.load_robp()
    if codec is None:
        raise intake.IntakeError("robp_codec.py not found; set AETHER_ROBP_DIR")
    slots = [{"id": "R01", "verb": "SYNTH_ACT", "target_archetype": "cover_hero",
              "topic": "AI intake brief", "optical_hint": f"{len(result['files'])} source files, "
              f"{result['token_estimate']} est. tokens", "vault_key": "intake"}]
    for i, f in enumerate(result["files"][:5], 2):
        slots.append({"id": f"R0{i}", "verb": "LOCK_CTX", "target_archetype": f["kind"],
                      "topic": f["name"][:44], "optical_hint": f"{f['bytes']:,} bytes sha {f['sha256'][:10]}"})
    payload = {"meta": {"project_title": "Aether MD Forge Intake"}, "slots": slots,
               "tables": {"files": result["files"], "variables": [
                   {"name": v["name"], "kind": v["pattern_kind"], "count": v["count"]} for v in result["variables"]]},
               "markdown": result["markdown"]}
    tmp = Path(out_png).with_suffix(".payload.json")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(payload), encoding="utf-8")
    try:
        info = codec.pack_carrier(tmp, Path(out_png))
    finally:
        tmp.unlink(missing_ok=True)
    return info


def _md_to_html(md: str) -> str:
    out: List[str] = []
    buf: List[str] = []
    rows: List[List[str]] = []
    items: List[str] = []
    in_code = False

    def flush() -> None:
        nonlocal rows, items
        if rows:
            sep = len(rows) > 1 and all(re.fullmatch(r":?-{3,}:?", c) for c in rows[1])
            head, body = (rows[0], rows[2:]) if sep else (None, rows)
            t = "<table>"
            if head:
                t += "<thead><tr>" + "".join(f"<th>{html.escape(c)}</th>" for c in head) + "</tr></thead>"
            t += "<tbody>" + "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>"
                                     for r in body) + "</tbody></table>"
            out.append(t)
            rows = []
        if items:
            out.append("<ul>" + "".join(f"<li>{html.escape(i)}</li>" for i in items) + "</ul>")
            items = []

    for ln in md.split("\n"):
        if ln.startswith("```"):
            flush()
            if in_code:
                out.append(f"<pre><code>{html.escape(chr(10).join(buf))}</code></pre>")
                buf, in_code = [], False
            else:
                in_code = True
            continue
        if in_code:
            buf.append(ln)
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", ln)
        if m:
            flush()
            n = len(m.group(1))
            out.append(f"<h{n}>{html.escape(m.group(2))}</h{n}>")
        elif ln.startswith("|"):
            if items:
                flush()
            rows.append([c.strip() for c in ln.strip().strip("|").split("|")])
        elif ln.startswith("- "):
            if rows:
                flush()
            items.append(ln[2:])
        elif ln.strip():
            flush()
            out.append(f"<p>{html.escape(ln)}</p>")
        else:
            flush()
    flush()
    return "\n".join(out)


FONT_STACKS = {
    "system": "-apple-system, 'SF Pro Text', 'Segoe UI', system-ui, sans-serif",
    "editorial": "'Bricolage Grotesque', 'Segoe UI', system-ui, sans-serif",
    "mono": "'Red Hat Mono', ui-monospace, Consolas, monospace",
}


THEMES = {
    "dark": ("#0C0E12", "#F5F5F7", "#98989D"),
    "paperwhite": ("#FBFBF9", "#1D1D1F", "#5C5C61"),
    "sticky-yellow": ("#FFF9C4", "#3B3200", "#6B5B00"),
    "sticky-mint": ("#E8F6EC", "#0F3320", "#3F6B52"),
    "sticky-sky": ("#E6F2FE", "#0B2A4A", "#3D5F82"),
    "sticky-lavender": ("#F3EAFC", "#2E1450", "#644C86"),
    "sticky-peach": ("#FFF0E6", "#4A2108", "#7C4F30"),
    "sepia": ("#F4ECD8", "#3B2F1A", "#6E5D3E"),
}


def export_offline_html(result: Dict[str, Any], font: str = "system", theme: str = "dark") -> str:
    bg, fg, mut = THEMES.get("paperwhite" if theme == "light" else theme, THEMES["dark"])
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' "
            f"content='width=device-width,initial-scale=1'><title>Aether MD Forge</title><style>"
            f"body{{margin:0;background:{bg};color:{fg};font:16px/1.6 {FONT_STACKS.get(font, FONT_STACKS['system'])}}}"
            f"main{{max-width:820px;margin:0 auto;padding:48px 24px}}h1,h2,h3{{letter-spacing:-.02em}}"
            f"pre{{background:rgba(127,127,127,.14);padding:14px;border-radius:12px;overflow:auto}}"
            f"code{{font-family:ui-monospace,Consolas,monospace;font-size:13px}}td{{padding:4px 12px;border-bottom:1px solid {mut}55}}"
            f"p,li{{color:{fg}}}</style></head><body><main>{_md_to_html(result['markdown'])}</main></body></html>")
