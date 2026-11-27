"""Code-aware offline spell checker (stdlib only)."""
from __future__ import annotations

import ast
import functools
import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Set

LEXICON_PATH = Path.home() / ".aether_md_forge_lexicon.json"
PREFS_PATH = Path.home() / ".aether_md_forge_prefs.json"
SPELL_MODES = {"review", "auto", "off"}
THEME_IDS = {"dark", "paperwhite", "sticky-yellow", "sticky-mint", "sticky-sky", "sticky-lavender",
             "sticky-peach", "sepia"}
PREF_SCHEMA = {
    "theme": ("enum", THEME_IDS, "dark"),
    "spell_mode": ("enum", SPELL_MODES, "review"),
    "font": ("enum", {"system", "editorial", "mono"}, "system"),
    "preset": ("enum", {"ai-intake", "sprint-spec", "executive-reader", "obsidian-note"}, "ai-intake"),
    "lod": ("enum", {"full", "lod1"}, "full"),
    "copy_mode": ("enum", {"clean", "full", "sources", "prompt"}, "clean"),
    "default_view": ("enum", {"markdown", "split", "preview", "diagnostics"}, "markdown"),
    "dont_ask_spell": ("bool", None, False),
    "scrub": ("bool", None, True),
    "auto_forge": ("bool", None, True),
    "auto_copy_on_forge": ("bool", None, False),
    "auto_fix_typing": ("bool", None, True),
    "show_medium_spell": ("bool", None, True),
    "word_wrap": ("bool", None, True),
    "show_sidebar": ("bool", None, True),
    "show_inspector": ("bool", None, True),
    "show_issues_dock": ("bool", None, True),
    "strip_frontmatter_copy": ("bool", None, True),
    "strip_diagnostics_copy": ("bool", None, True),
    "show_toasts": ("bool", None, True),
    "normalize_punctuation": ("bool", None, True),
    "editor_font_size": ("int", (11, 22), 13),
    "max_files": ("int", (1, 25), 10),
}
PREF_DEFAULTS = {k: v[2] for k, v in PREF_SCHEMA.items()}
_PREFS_LOCK = threading.Lock()

# Common English plus software terms. Anything seen in the dropped code is added at runtime.
BASE_WORDS = set("""
a about above across act actually add added after again against all also always am an and any are as at
back be because been before being below between both but by can cannot case change check code come
could create data day did do does done down each end even every file first for from get give go good
had has have he her here how i if in into is it its just keep know last let like line list look made
make many may me more most much must my need new no not now of on one only or other our out over own
per put read right run said same see set she should so some such take than that the their them then
there these they this those through to too true under up us use used using very want was way we well
were what when where which while who will with without work would write you your
able add adds also api app apps args array async await base bash binary bit bits block blocks body
bool boolean branch buffer build builds bundle byte bytes cache call calls card cards chain chart
check checks child class classes clean client close cloud cluster column columns command commands
commit compile compiler config configure connect console contact content context control convert
copy core count create credential credentials cron current custom daemon dashboard database dataset
debug default define delete deploy deployment design detail details develop developer device dict
directory display docker document documentation domain download draft driver drop dump edge editor
element email enable encode endpoint engine entry env environment error errors event events exact
example exit export extension external extract fail failed failure feature features field fields
filter final find fix flag flags flow folder font fonts format frame frontend function functions
generate global graph group guide handle handler hash header headers health helper hook host hosting
html http https id image images import index info init input install instance interface internal
item items json key keys kind label language latest layer layout level library license limit link
links load local lock log logic login mac mail main manage manager manifest map markdown match
memory merge message messages meta method metric metrics migrate mode model module modules monitor
name namespace native network next node nodes note notes object objects offline online open option
options output package page pages parse parser password path paths payload pipeline plan platform
plugin policy port post prefix preview private process production profile project projects prompt
protocol provider public publish pull push query queue quota range rate raw record records redirect
reference registry release remote remove render repo report request requests require required
resource resources response result results return review root route router row rows rule rules
runtime safe sample save scan schema scope screen script scripts search section secret secrets
secure security select send server service services session settings setup shell show sign signal
site size slot slots snapshot source sources space spec specification sprint stack stage standard
start state static status step stop storage store stream string strings structure style styles
summary support sync syntax system table tables tag tags target task tasks template test tests text
theme thread time timeout title token tokens tool tools trace track transfer tree trigger type types
update upload url user users valid validate validation value values variable variables vault
version view views visual wal web webhook website window windows worker workers workflow workspace
zone
bigquery cloudflare dnssec ztxt sqlite oauth webos robp antigravity squarespace pywebview swiftui
jsonrpc json-rpc merkle gemini claude github gitlab stripe resend kubernetes terraform nginx
postgres mysql redis kafka graphql grpc websocket sse npm pnpm pip pypi toml yaml csv png jpeg webp
svg pdf pptx lod kppc stdio ndjson mcp llm llms vlm gpu cpu ram ssd vscode powershell wsl ansi utf
unicode ascii regex regexp async asyncio tkinter pillow pyarrow arrow ipc deflate crc sha hmac tls
ssl cdn dns mx spf dkim dmarc cname ttl cron cors csrf xss sql orm cli gui ui ux eloquent aether
prism prismatic forge hud lexicon tombstone tombstones airlock contactor shunt stage0 apex
""".split())

WORD_RE = re.compile(r"[A-Za-z][A-Za-z']{2,}")
STRIP_RES = [
    re.compile(r"^```.*?^```[ \t]*$", re.S | re.M),
    re.compile(r"`[^`\n]+`"),
    re.compile(r"https?://\S+"),
    re.compile(r"(?:[A-Za-z]:)?[\\/][\w.\\/-]+"),
    re.compile(r"\b[0-9a-fA-F]{8,}\b"),
    re.compile(r"--[A-Za-z][\w-]*"),
    re.compile(r"\b\w*[_\d]\w*\b"),
    re.compile(r"\b[a-z]+[A-Z]\w*\b"),
    re.compile(r"\b[A-Z][a-z]+[A-Z]\w*\b"),
    re.compile(r"\b[A-Z0-9]{2,}\b"),
    re.compile(r"\]\([^)\s]*\)"),
    re.compile(r"\b[\w-]+\.[A-Za-z0-9]{1,5}\b"),
]
FRONTMATTER_RE = re.compile(r"\A---\n.*?\n---[ \t]*(?:\n|\Z)", re.S)


def load_user_lexicon() -> Set[str]:
    try:
        return {w.lower() for w in json.loads(LEXICON_PATH.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return set()


def add_to_lexicon(word: str) -> None:
    if not isinstance(word, str) or not re.fullmatch(r"[A-Za-z][A-Za-z'-]{1,40}", word):
        raise ValueError("Invalid lexicon word")
    words = sorted(load_user_lexicon() | {word.lower()})
    LEXICON_PATH.write_text(json.dumps(words), encoding="utf-8")


def get_lexicon() -> List[str]:
    return sorted(load_user_lexicon())


def clear_lexicon() -> None:
    LEXICON_PATH.write_text("[]", encoding="utf-8")


def code_symbols(records: List[Dict[str, Any]]) -> Set[str]:
    syms: Set[str] = set()
    for rec in records:
        if rec["ext"] == ".py":
            try:
                tree = ast.parse(rec["text"])
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                for attr in ("name", "id", "arg", "attr"):
                    v = getattr(node, attr, None)
                    if isinstance(v, str):
                        syms.update(p.lower() for p in re.split(r"[_\W]+", v) if p)
        elif rec["kind"] == "text" and rec["ext"] not in (".md", ".txt"):
            for tok in re.findall(r"[A-Za-z][A-Za-z0-9_]*", rec["text"][:200_000]):
                syms.update(p.lower() for p in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", tok) if len(p) > 1)
    return syms


def _edit_le2(a: str, b: str) -> int:
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def suggest(word: str, vocab: Set[str], limit: int = 3) -> List[str]:
    w = word.lower()
    scored = []
    for cand in vocab:
        if cand[:1] != w[:1] and len(w) < 5:
            continue
        d = _edit_le2(w, cand)
        if d <= 2:
            scored.append((d, abs(len(cand) - len(w)), cand))
    scored.sort()
    return [c for _, _, c in scored[:limit]]


EXTRA_WORDS = set("""
etc ok okay yes also about after again almost already although among another anyone anything around
away because become before began being believe best better big both bring built came certain clear
close comes common complete consider continue create current decide different doing during easy either
else enough entire especially everything example exactly fast feel few find finish follow found full
future gave general getting given goes going gone great happen having help high however idea important
include instead keep kind large later learn least less light likely little long looking lot lots main
mean might mind move name nearly never next nothing number often once open others part people perhaps
place plain point possible probably problem provide quick quite rather real really reason remember
result save second seem seems several simple simply since small something sometimes soon start still
sure takes tell thing things think though thought three together took try trying turn understand until
upon usually wait whole whether within without wrote year yet
""".split())

COMMON_TYPOS: Dict[str, str] = {
    "teh": "the", "recieve": "receive", "recieved": "received", "seperate": "separate", "definately": "definitely",
    "occured": "occurred", "untill": "until", "beleive": "believe", "acheive": "achieve",
    "enviroment": "environment", "arguement": "argument", "neccessary": "necessary", "occurence": "occurrence",
    "sucessful": "successful", "tommorow": "tomorrow", "writting": "writing", "sentense": "sentence",
    "compatable": "compatible", "stucture": "structure", "induviduals": "individuals", "clumbsy": "clumsy",
    "assecible": "accessible", "intigrations": "integrations", "coppy": "copy", "thier": "their", "adn": "and",
    "taht": "that", "wiht": "with", "becuase": "because", "fucntion": "function", "retunr": "return",
    "improt": "import", "varible": "variable", "docuemnt": "document", "langauge": "language",
    "availble": "available", "diffrent": "different", "realy": "really", "wierd": "weird",
    "goverment": "government", "independant": "independent", "refered": "referred", "persistant": "persistent",
    "priviledge": "privilege", "existance": "existence", "commited": "committed", "maintainance": "maintenance",
    "anad": "and", "ect": "etc", "alot": "a lot", "accomodate": "accommodate", "adress": "address",
    "begining": "beginning", "calender": "calendar", "collegue": "colleague", "comming": "coming",
    "dependancy": "dependency", "excersize": "exercise", "foward": "forward", "freind": "friend",
    "happend": "happened", "immediatly": "immediately", "knowlege": "knowledge", "liason": "liaison",
    "mispell": "misspell", "noticable": "noticeable", "occassion": "occasion", 
    "reccomend": "recommend", "relevent": "relevant", "succesful": "successful", "supposidly": "supposedly",
    "tihs": "this", "truely": "truly", "wich": "which", "wheather": "whether",
    "writeing": "writing", "yeild": "yield", "paramter": "parameter", "paramters": "parameters",
}


def _match_case(orig: str, repl: str) -> str:
    if len(orig) > 1 and orig.isupper():
        return repl.upper()
    if orig[:1].isupper():
        return repl[:1].upper() + repl[1:]
    return repl


def _coerce_pref(key: str, v: Any):
    kind, arg, _ = PREF_SCHEMA[key]
    if kind == "enum":
        return v if isinstance(v, str) and v in arg else None
    if kind == "bool":
        return v if isinstance(v, bool) else None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return max(arg[0], min(arg[1], int(round(v))))


def load_prefs() -> Dict[str, Any]:
    try:
        data = json.loads(PREFS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    out = dict(PREF_DEFAULTS)
    if isinstance(data, dict):
        for k, v in data.items():
            if k in PREF_SCHEMA:
                c = _coerce_pref(k, v)
                if c is not None:
                    out[k] = c
    return out


def _write_prefs(prefs: Dict[str, Any]) -> None:
    tmp = PREFS_PATH.with_name(PREFS_PATH.name + ".tmp")
    tmp.write_text(json.dumps(prefs), encoding="utf-8")
    os.replace(tmp, PREFS_PATH)


def save_prefs(updates: Dict[str, Any]) -> Dict[str, Any]:
    with _PREFS_LOCK:
        cur = load_prefs()
        for k, v in (updates or {}).items():
            if k in PREF_SCHEMA:
                c = _coerce_pref(k, v)
                if c is not None:
                    cur[k] = c
        _write_prefs(cur)
        return cur


def reset_prefs() -> Dict[str, Any]:
    with _PREFS_LOCK:
        _write_prefs(dict(PREF_DEFAULTS))
        return dict(PREF_DEFAULTS)


def is_prose(rec: Dict[str, Any]) -> bool:
    return (rec["kind"] == "text" and rec["ext"] in (".md", ".txt")) or rec["kind"] in ("docx", "pptx", "rtf")


def _mask(text: str) -> str:
    blank = lambda m: re.sub(r"[^\n]", " ", m.group(0))  # noqa: E731
    masked = FRONTMATTER_RE.sub(blank, text, count=1)
    for pat in STRIP_RES:
        masked = pat.sub(blank, masked)
    return masked


def _known(lw: str, vocab: Set[str]) -> bool:
    if lw in vocab:
        return True
    return any(lw.endswith(s) and len(lw) > len(s) + 1 and lw[:-len(s)] in vocab
               for s in ("s", "es", "ed", "ing", "ly", "d"))


def _classify(w: str, vocab: Set[str], memo: Dict[str, Any]):
    lw = w.lower()
    if lw in memo:
        return memo[lw]
    sugg = suggest(w, vocab)
    fix = COMMON_TYPOS.get(lw)
    if fix:
        sugg = [fix] + [s for s in sugg if s != fix]
        best, conf = fix, "high"
    else:
        best = sugg[0] if sugg else None
        d1 = [c for c in sugg if _edit_le2(lw, c) == 1]
        conf = "high" if (best and len(d1) == 1 and d1[0] == best and len(lw) >= 5 and w[:1].islower()) else "medium"
    memo[lw] = (sugg, best, conf)
    return memo[lw]


def _scan(text: str, vocab: Set[str], dedupe: bool = True) -> List[Dict[str, Any]]:
    lex = load_user_lexicon()
    masked = _mask(text)
    memo: Dict[str, Any] = {}
    seen: Set[str] = set()
    out: List[Dict[str, Any]] = []
    for m in WORD_RE.finditer(masked):
        w = m.group(0).strip("'")
        lw = w.lower()
        if lw in lex:
            continue
        if not (lw in COMMON_TYPOS) and _known(lw, vocab):
            continue
        if dedupe and lw in seen:
            continue
        seen.add(lw)
        sugg, best, conf = _classify(w, vocab, memo)
        out.append({"word": w, "start": m.start(), "end": m.start() + len(w), "line": masked.count("\n", 0, m.start()) + 1,
                    "suggestions": sugg[:3], "best": best, "confidence": conf})
    return out


def _public(issue: Dict[str, Any], name: str, lines: List[str]) -> Dict[str, Any]:
    ctx = lines[issue["line"] - 1].strip()[:100] if issue["line"] <= len(lines) else ""
    return {"file": name, "line": issue["line"], "word": issue["word"], "suggestions": issue["suggestions"],
            "context": ctx, "best": issue["best"], "confidence": issue["confidence"],
            "start": issue["start"], "end": issue["end"]}


def check_text(name: str, text: str, vocab: Set[str]) -> List[Dict[str, Any]]:
    lines = text.split("\n")
    return [_public(i, name, lines) for i in _scan(text, vocab)]


def auto_correct_text(text: str, vocab: Set[str], mode: str = "auto"):
    """Return (text, applied, remaining). Only high-confidence prose typos change; code/URLs/paths are masked."""
    issues = _scan(text, vocab, dedupe=False)
    fixable = [i for i in issues if i["confidence"] == "high" and i["best"]]
    if mode != "auto":
        fixable = []
    applied: Dict[str, Dict[str, Any]] = {}
    out = text
    for i in sorted(fixable, key=lambda x: x["start"], reverse=True):
        repl = _match_case(i["word"], i["best"])
        out = out[:i["start"]] + repl + out[i["end"]:]
        e = applied.setdefault(i["word"].lower(), {"original": i["word"], "replacement": repl, "count": 0})
        e["count"] += 1
    done = {id(i) for i in fixable}
    seen: Set[str] = set()
    remaining = []
    lines = text.split("\n")
    for i in issues:
        if id(i) in done or i["word"].lower() in seen:
            continue
        seen.add(i["word"].lower())
        remaining.append(_public(i, "", lines))
    return out, list(applied.values()), remaining


@functools.lru_cache(maxsize=1)
def load_wordlist() -> frozenset:
    try:
        return frozenset((Path(__file__).resolve().parent / "wordlist.txt").read_text(encoding="utf-8").split())
    except OSError:
        return frozenset()


def build_vocab(records: List[Dict[str, Any]]) -> Set[str]:
    vocab = set(BASE_WORDS) | EXTRA_WORDS | load_wordlist() | load_user_lexicon() | code_symbols(records)
    for rec in records:
        if rec["ext"] == ".py":
            for m in re.finditer(r"[A-Za-z_][A-Za-z0-9_]*", rec["text"]):
                vocab.update(p.lower() for p in re.split(r"[_\d]+", m.group(0)) if len(p) > 1)
    return vocab


def spell_check(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    vocab = build_vocab(records)
    issues: List[Dict[str, Any]] = []
    for rec in records:
        if is_prose(rec):
            issues += check_text(rec["name"], rec.get("scrubbed", rec["text"]), vocab)
    return issues


def spell_check_markdown(text: str, mode: str = "review", dedupe: bool = True) -> Dict[str, Any]:
    if mode not in SPELL_MODES:
        raise ValueError(f"Unknown spell mode: {mode}")
    if mode == "off":
        return {"text": text, "applied": [], "issues": []}
    vocab = build_vocab([])
    if mode == "review":
        lines = text.split("\n")
        return {"text": text, "applied": [], "issues": [_public(i, "", lines) for i in _scan(text, vocab, dedupe)]}
    new, applied, remaining = auto_correct_text(text, vocab, mode)
    return {"text": new, "applied": applied, "issues": remaining}
