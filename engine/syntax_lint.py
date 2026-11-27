"""Syntax checks, AI-intake variable extraction, and secret/OS-path airlock."""
from __future__ import annotations

import ast
import json
import re
from collections import OrderedDict
from typing import Any, Dict, List, Tuple

FENCE_RE = re.compile(r"^```([A-Za-z0-9_+-]*)[ \t]*\n(.*?)^```[ \t]*$", re.S | re.M)

SECRET_PATTERNS: List[Tuple[str, "re.Pattern[str]"]] = [
    ("sk_key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("github_pat", re.compile(r"\bgh[opusr]_[0-9A-Za-z_]{16,}|github_pat_[0-9A-Za-z_]{16,}")),
    ("gcp_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}")),
    ("google_client_secret", re.compile(r"\bGOCSPX-[0-9A-Za-z_-]{12,}")),
    ("google_oauth_access", re.compile(r"\bya29\.[0-9A-Za-z._-]{16,}")),
    ("slack_token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{12,}")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("bearer_token", re.compile(r"(?i)\bbearer[ \t]+[A-Za-z0-9._~+/=-]{16,}")),
    ("private_key_pem", re.compile(r"-----BEGIN (?:[A-Z ]*PRIVATE KEY)-----")),
    ("assigned_secret", re.compile(
        r"(?i)\b(?:client_secret|api_key|access_token|refresh_token|password)\b[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9._/+=-]{12,}[\"']?")),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("uri_credentials", re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:[^/\s@]+@[^\s]+")),
    ("generic_secret", re.compile(r"\bsecret_[A-Za-z0-9_-]{16,}")),
]
WIN_HOME_RE = re.compile(r"(?i)[A-Za-z]:[/\\]Users[/\\][A-Za-z0-9._-]+")
POSIX_HOME_RE = re.compile(r"(?<![\w/])/(?:Users|home)/[A-Za-z0-9._-]+")


def airlock_scan(text: str) -> List[Dict[str, Any]]:
    hits = []
    for label, pat in SECRET_PATTERNS:
        n = len(pat.findall(text))
        if n:
            hits.append({"rule": label, "count": n})
    for label, pat in (("windows_home_path", WIN_HOME_RE), ("posix_home_path", POSIX_HOME_RE)):
        n = len(pat.findall(text))
        if n:
            hits.append({"rule": label, "count": n})
    return hits


def airlock_redact(text: str) -> Tuple[str, int]:
    total = 0
    for _, pat in SECRET_PATTERNS:
        text, n = pat.subn("<REDACTED_SECRET>", text)
        total += n
    text, n = WIN_HOME_RE.subn("~", text)
    total += n
    text, n = POSIX_HOME_RE.subn("~", text)
    total += n
    return text, total


def _check_block(lang: str, code: str, base_line: int, name: str) -> List[Dict[str, Any]]:
    diags: List[Dict[str, Any]] = []
    lang = lang.lower()
    if lang in ("python", "py"):
        try:
            ast.parse(code)
        except SyntaxError as e:
            diags.append({"file": name, "line": base_line + (e.lineno or 1) - 1, "severity": "error",
                          "kind": "python-syntax", "message": e.msg})
    elif lang == "json":
        try:
            json.loads(code)
        except json.JSONDecodeError as e:
            diags.append({"file": name, "line": base_line + e.lineno - 1, "severity": "error",
                          "kind": "json-syntax", "message": e.msg})
    elif lang in ("javascript", "js", "typescript", "ts", "sql", "powershell", "ps1"):
        stack, pairs = [], {")": "(", "]": "[", "}": "{"}
        for ln, line in enumerate(code.split("\n"), 1):
            for ch in re.sub(r"(\"[^\"\n]*\"|'[^'\n]*'|`[^`]*`)", "", line):
                if ch in "([{":
                    stack.append((ch, ln))
                elif ch in pairs:
                    if not stack or stack[-1][0] != pairs[ch]:
                        diags.append({"file": name, "line": base_line + ln - 1, "severity": "warning",
                                      "kind": "unbalanced-delimiter", "message": f"unexpected '{ch}'"})
                        return diags
                    stack.pop()
        if stack:
            ch, ln = stack[-1]
            diags.append({"file": name, "line": base_line + ln - 1, "severity": "warning",
                          "kind": "unbalanced-delimiter", "message": f"unclosed '{ch}'"})
    return diags


def check_syntax(rec: Dict[str, Any]) -> List[Dict[str, Any]]:
    name, text, ext = rec["name"], rec["text"], rec["ext"]
    diags: List[Dict[str, Any]] = []
    if rec["kind"] != "text":
        return diags
    if ext == ".py":
        diags += _check_block("python", text, 1, name)
    elif ext == ".json":
        diags += _check_block("json", text, 1, name)
    elif ext in (".js", ".mjs", ".ts", ".tsx"):
        diags += _check_block("javascript", text, 1, name)
    if ext in (".md", ".txt"):
        if text.count("```") % 2:
            diags.append({"file": name, "line": 1, "severity": "error", "kind": "unclosed-fence",
                          "message": "odd number of ``` fences"})
        for m in FENCE_RE.finditer(text):
            base = text.count("\n", 0, m.start(2)) + 1
            diags += _check_block(m.group(1), m.group(2), base, name)
    return diags


VAR_PATTERNS = [
    ("mustache", re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}\}")),
    ("angle", re.compile(r"<([A-Z][A-Z0-9_]{2,})>")),
    ("replace_with", re.compile(r"\b(REPLACE_WITH_[A-Z0-9_]+)\b")),
    ("env", re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")),
    ("todo", re.compile(r"\b(TODO|FIXME)\b:?")),
]


def extract_variables(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    found: "OrderedDict[Tuple[str, str], Dict[str, Any]]" = OrderedDict()
    for rec in records:
        if rec["kind"] != "text":
            continue
        for kind, pat in VAR_PATTERNS:
            for m in pat.finditer(rec["text"]):
                key = (kind, m.group(1))
                e = found.setdefault(key, {"name": m.group(1), "pattern_kind": kind,
                                           "sources": [], "count": 0, "status": "unbound"})
                e["count"] += 1
                if rec["name"] not in e["sources"]:
                    e["sources"].append(rec["name"])
    return list(found.values())
