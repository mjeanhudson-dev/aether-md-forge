import base64
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine import intake, normalizer, spell_engine, syntax_lint  # noqa: E402

FAKE_KEY = "sk-" + "A1b2C3d4E5f6G7h8I9j0"


def b64(name, text):
    return {"name": name, "content_b64": base64.b64encode(text.encode()).decode()}


class ForgeTests(unittest.TestCase):
    def test_ten_files_ok_eleven_rejected(self):
        ten = [b64(f"n{i}.txt", "hello world") for i in range(10)]
        self.assertEqual(len(intake.load_files(ten)), 10)
        with self.assertRaises(intake.IntakeError):
            intake.load_files(ten + [b64("x.txt", "hi")])

    def test_syntax_errors_have_lines(self):
        recs = intake.load_files([b64("bad.py", "x = 1\ndef f(:\n  pass\n"), b64("bad.json", '{"a": 1,}')])
        d = syntax_lint.check_syntax(recs[0]) + syntax_lint.check_syntax(recs[1])
        kinds = {x["kind"] for x in d}
        self.assertEqual(kinds, {"python-syntax", "json-syntax"})
        self.assertTrue(all(x["line"] >= 1 for x in d))

    def test_markdown_embedded_block_lines(self):
        rec = intake.load_files([b64("a.md", "# T\n\n```json\n{\"a\": 1,}\n```\n")])[0]
        d = syntax_lint.check_syntax(rec)
        self.assertEqual(d[0]["line"], 4)

    def test_variables(self):
        recs = intake.load_files([b64("a.md", "Use {{API_KEY}} and REPLACE_WITH_TOKEN then ${HOME_DIR} <TARGET> TODO: fix")])
        names = {v["name"] for v in syntax_lint.extract_variables(recs)}
        self.assertTrue({"API_KEY", "REPLACE_WITH_TOKEN", "HOME_DIR", "TARGET", "TODO"} <= names)

    def test_spell_no_false_positives_and_catches_typos(self):
        text = ("Use `snake_case_name` with zTXt and SQLite plus BigQuery on Cloudflare at "
                "https://x.dev/path and C:\\tmp\\file.txt and camelCaseName and --flag-name.\n"
                "This sentense has a teh mistake.")
        recs = intake.load_files([b64("a.md", text)])
        words = {i["word"].lower() for i in spell_engine.spell_check(recs)}
        self.assertIn("sentense", words)
        self.assertIn("teh", words)
        for ok in ("snake", "ztxt", "sqlite", "bigquery", "cloudflare", "camelcasename", "flag"):
            self.assertNotIn(ok, words)

    def test_airlock(self):
        user = os.environ.get("USERNAME", "someone")
        text = f"key {FAKE_KEY} path C:\\Users\\{user}\\x"
        self.assertTrue(syntax_lint.airlock_scan(text))
        out, n = syntax_lint.airlock_redact(text)
        self.assertGreaterEqual(n, 2)
        self.assertNotIn(FAKE_KEY, out)
        self.assertNotIn(f"Users\\{user}", out)

    def test_table_and_fence_repair(self):
        md = "# A\n\n| a | b |\n|-|-|\n| longer cell | x |\n\n```\ndef f():\n    return 1\n"
        out = normalizer.repair_markdown(md)
        self.assertIn("```python", out)
        self.assertEqual(out.count("```"), 2)
        rows = [ln for ln in out.split("\n") if ln.startswith("|")]
        self.assertEqual(len({len(r) for r in rows}), 1)

    def test_forge_single_h1_and_scrub(self):
        res = normalizer.forge([b64("n.md", f"# One\n\n## Two\n\nsecret {FAKE_KEY}\n"),
                                b64("c.py", "def f(a):\n    return a\n")], lod="lod1")
        h1 = [ln for ln in res["markdown"].split("\n") if ln.startswith("# ")]
        self.assertEqual(len(h1), 1)
        self.assertNotIn(FAKE_KEY, res["markdown"])
        self.assertIn("| `f` |", res["markdown"])
        self.assertTrue(res["markdown"].startswith("---\nschema: aether.intake.v1"))

    def test_sqlite_readonly(self):
        d = tempfile.mkdtemp()
        p = Path(d) / "t.sqlite3"
        con = sqlite3.connect(p)
        con.execute("create table t(a int, b text)")
        con.execute("insert into t values (1,'x')")
        con.commit()
        con.close()
        rec = intake.load_files([str(p)])[0]
        self.assertIn("### t (1 rows)", rec["text"])

    @unittest.skipIf(intake.load_robp() is None, "robp_codec not available")
    def test_plate_roundtrip(self):
        res = normalizer.forge([b64("n.md", "# One\n\nhello\n")])
        out = Path(tempfile.mkdtemp()) / "x.agp.png"
        info = normalizer.export_agp_plate(res, str(out))
        self.assertEqual(info["status"], "packed")
        rec = intake.load_files([str(out)])[0]
        self.assertEqual(rec["kind"], "plate")


class UniversalTests(unittest.TestCase):
    @staticmethod
    def zipb(files):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for n, c in files.items():
                z.writestr(n, c)
        return buf.getvalue()

    def item(self, name, raw):
        return {"name": name, "content_b64": base64.b64encode(raw).decode()}

    def test_office_and_unknown_files(self):
        W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        A = "http://schemas.openxmlformats.org/drawingml/2006/main"
        S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        docx = self.zipb({"word/document.xml": f'<w:document xmlns:w="{W}"><w:body><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Title Here</w:t></w:r></w:p><w:p><w:r><w:t>Body text</w:t></w:r></w:p></w:body></w:document>'})
        pptx = self.zipb({"ppt/slides/slide1.xml": f'<p:sld xmlns:p="p" xmlns:a="{A}"><a:p><a:r><a:t>Deck Title</a:t></a:r></a:p><a:p><a:r><a:t>Point one</a:t></a:r></a:p></p:sld>'})
        xlsx = self.zipb({"xl/sharedStrings.xml": f'<sst xmlns="{S}"><si><t>Name</t></si><si><t>Val</t></si></sst>',
                          "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{S}"><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row><row r="2"><c r="A2"><v>7</v></c></row></sheetData></worksheet>'})
        zp = self.zipb({"a.txt": "hello from zip"})
        rtf = rb"{\rtf1\ansi{\fonttbl{\f0 Arial;}}\f0 Hello \b world\b0\par}"
        recs = intake.load_files([self.item("a.docx", docx), self.item("b.pptx", pptx), self.item("c.xlsx", xlsx),
                                  self.item("d.zip", zp), self.item("e.rtf", rtf), self.item("f.custom", b"just text"),
                                  self.item("g.bin", b"\x00\x01\x02\xff" * 10), self.item("bad.docx", b"not a zip")])
        by = {r["name"]: r for r in recs}
        self.assertIn("# Title Here", by["a.docx"]["text"])
        self.assertIn("## Slide 1", by["b.pptx"]["text"])
        self.assertIn("| Name | Val |", by["c.xlsx"]["text"])
        self.assertIn("hello from zip", by["d.zip"]["text"])
        self.assertIn("Hello", by["e.rtf"]["text"])
        self.assertNotIn("Arial", by["e.rtf"]["text"])
        self.assertEqual(by["f.custom"]["kind"], "text")
        self.assertEqual(by["g.bin"]["kind"], "binary")
        self.assertEqual(by["bad.docx"]["kind"], "binary")
        res = normalizer.forge([self.item("a.docx", docx), self.item("f.custom", b"x = 1")])
        self.assertIn("Title Here", res["markdown"])

    def test_auto_spell_keeps_code(self):
        vocab = spell_engine.build_vocab([])
        text = "Teh sentense is wrong. Keep `teh` and https://x.dev/teh.\n```\nteh recieve\n```\n"
        out, applied, _ = spell_engine.auto_correct_text(text, vocab)
        self.assertTrue(out.startswith("The sentence is wrong."))
        self.assertIn("`teh`", out)
        self.assertIn("teh recieve", out)
        self.assertEqual(spell_engine.spell_check_markdown(text, "review")["text"], text)
        res = normalizer.forge([b64("n.md", "Teh sentense here.\n")], spell_mode="auto")
        self.assertTrue(res["spell_applied"])
        self.assertIn("The sentence here.", res["markdown"])
        self.assertGreater(res["raw_token_estimate"], 0)

    def test_themes_and_prefs_validation(self):
        for t in normalizer.THEMES:
            self.assertIn(normalizer.THEMES[t][0], normalizer.export_offline_html({"markdown": "# a"}, "system", t))
        old = spell_engine.PREFS_PATH
        spell_engine.PREFS_PATH = Path(tempfile.mkdtemp()) / "p.json"
        try:
            p = spell_engine.save_prefs({"spell_mode": "bogus", "theme": "sticky-mint", "evil": 1})
            self.assertEqual(p["spell_mode"], "review")
            self.assertEqual(p["theme"], "sticky-mint")
            self.assertNotIn("evil", p)
        finally:
            spell_engine.PREFS_PATH = old

    def test_js_typo_parity(self):
        import re
        js = (Path(__file__).resolve().parent.parent / "ui" / "app.js").read_text(encoding="utf-8")
        m = re.search(r"var TYPOS = (\{.*?\});", js)
        self.assertIsNotNone(m)
        self.assertEqual(json.loads(m.group(1)), spell_engine.COMMON_TYPOS)


class LiveEditorTests(unittest.TestCase):
    def test_js_code_symbols_and_suffix_matching(self):
        recs = intake.load_files([b64("a.js", "function fetchUserProfile(authToken) { return zorbleFlux; }")])
        syms = spell_engine.code_symbols(recs)
        self.assertTrue({"fetch", "user", "profile", "zorble", "flux"} <= syms)
        vocab = {"use", "run", "sing"}
        self.assertTrue(spell_engine._known("used", vocab))
        self.assertTrue(spell_engine._known("runs", vocab))
        self.assertFalse(spell_engine._known("singing", {"s"}))

    def test_scrubbed_context_has_no_secret(self):
        secret = "sk-" + "Zz9Yy8Xx7Ww6Vv5Uu4Tt"
        res = normalizer.forge([b64("n.md", f"token {secret} and a teh typo\n")], scrub=True)
        self.assertNotIn(secret, json.dumps(res["spell"]))
        self.assertNotIn(secret, res["markdown"])

    def test_analyze_offsets_and_frontmatter(self):
        text = "---\nschema: aether.intake.v1\nsha256_prefix: abcdef\n---\n\nThis teh word.\n\n```python\nteh = 1\n```\n\nTeh end.\n"
        res = normalizer.analyze_markdown(text)
        words = [(s["word"], text[s["start"]:s["end"]], s["line"]) for s in res["spell"]]
        self.assertEqual(words, [("teh", "teh", 6), ("Teh", "Teh", 12)])
        self.assertEqual(normalizer.analyze_markdown(text, "off")["spell"], [])
        bad = normalizer.analyze_markdown("a\n```json\n{\"a\": 1,}\n```\n\n```py\nx\n")
        kinds = {s["kind"] for s in bad["syntax"]}
        self.assertTrue({"json-syntax", "unclosed-fence"} <= kinds)
        self.assertTrue(all(0 <= s["start"] <= s["end"] for s in bad["syntax"]))

    def test_pref_schema_types_and_reset(self):
        old = spell_engine.PREFS_PATH
        spell_engine.PREFS_PATH = Path(tempfile.mkdtemp()) / "p.json"
        try:
            p = spell_engine.save_prefs({"word_wrap": False, "editor_font_size": 99, "max_files": "7",
                                         "show_toasts": 1, "copy_mode": "full", "scrub": False})
            self.assertFalse(p["word_wrap"])
            self.assertEqual(p["editor_font_size"], 22)
            self.assertEqual(p["max_files"], 10)
            self.assertTrue(p["show_toasts"])
            self.assertEqual(p["copy_mode"], "full")
            self.assertFalse(p["scrub"])
            spell_engine.PREFS_PATH.write_text('{"word_wrap": "yes", "theme": "sepia"}', encoding="utf-8")
            q = spell_engine.load_prefs()
            self.assertTrue(q["word_wrap"])
            self.assertEqual(q["theme"], "sepia")
            self.assertEqual(spell_engine.reset_prefs(), spell_engine.PREF_DEFAULTS)
        finally:
            spell_engine.PREFS_PATH = old

    def test_html_tables_and_lists_grouped(self):
        out = normalizer._md_to_html("| a | b |\n| --- | --- |\n| 1 | 2 |\n| 3 | 4 |\n\n- x\n- y\n")
        self.assertEqual(out.count("<table>"), 1)
        self.assertIn("<thead>", out)
        self.assertEqual(out.count("<ul>"), 1)
        self.assertEqual(out.count("<li>"), 2)

    def test_max_files_and_punctuation_flag(self):
        with self.assertRaises(intake.IntakeError):
            intake.load_files([b64(f"n{i}.txt", "x") for i in range(3)], max_files=2)
        res = normalizer.forge([b64("a.md", "He said \u201chi\u201d \u2014 ok\n")], normalize_punctuation=False)
        self.assertIn("\u201chi\u201d", res["markdown"])

    def test_v23_ctx_menu_guard(self):
        root = Path(__file__).resolve().parent.parent
        js = (root / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertIn("if (t.closest('#ctxMenu'))", js)
        self.assertLess(js.index("if (t.closest('#ctxMenu'))"), js.index("ctx.hidden = true;", js.index("document.addEventListener('mousedown'")))

    # app.py is the Windows desktop shell: it loads msvcrt and kernel32/user32/shell32
    # at import time, so it can only be imported on Windows.
    @unittest.skipUnless(sys.platform == "win32", "app.py is the Windows desktop shell")
    def test_v23_win32_identity(self):
        import ctypes
        import importlib.util
        root = Path(__file__).resolve().parent.parent
        spec = importlib.util.spec_from_file_location("forge_app", root / "app.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.APP_ID, "Eloquent.AetherMDForge")
        self.assertEqual(ctypes.sizeof(mod._PROPVARIANT), 24)
        self.assertIsNotNone(mod._u32.SendMessageW.argtypes)
        self.assertIsNotNone(mod._u32.LoadImageW.argtypes)
        self.assertEqual(mod._set_app_user_model_id(), 0)


if __name__ == "__main__":
    unittest.main()
