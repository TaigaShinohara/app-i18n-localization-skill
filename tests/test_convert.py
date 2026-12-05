import json
import unittest
import xml.etree.ElementTree as ET

from helpers import CatalogCase
import convert_catalog as c


class AndroidTests(CatalogCase):
    def convert(self, *extra):
        out = self.root / "res"
        code, text = self.run_main(c, ["android", str(self.msgs), str(out), *extra])
        return code, text, out

    def strings(self, out, folder):
        return ET.parse(out / folder / "strings.xml").getroot()

    def test_folders_for_scripts_and_regions(self):
        self.write("en", {"k": "x"})
        for loc in ["pt-BR", "zh-Hans-CN", "zh-Hant", "es-419", "fil"]:
            self.write(loc, {"k": "y"})
        code, text, out = self.convert()
        self.assertEqual(code, 0, text)
        got = sorted(p.name for p in out.iterdir())
        self.assertEqual(got, sorted(
            ["values", "values-pt-rBR", "values-b+zh+Hans+CN", "values-b+zh+Hant", "values-b+es+419", "values-fil"]))

    def test_pseudo_locales_excluded(self):
        self.write("en", {"k": "x"})
        self.write("en-XA", {"k": "[x]"})
        code, text, out = self.convert()
        self.assertFalse((out / "values-en-rXA").exists())

    def test_plural_becomes_plurals(self):
        self.write("en", {"n": "You have {count, plural, one {# item} other {# items}} left"})
        self.write("ja", {"n": "残り{count, plural, other {# 件}}"})
        code, text, out = self.convert()
        self.assertEqual(code, 0, text)
        en = self.strings(out, "values").find("plurals")
        items = {i.get("quantity"): i.text for i in en}
        self.assertEqual(items["one"], "You have %1$d item left")
        self.assertEqual(items["other"], "You have %1$d items left")
        ja = self.strings(out, "values-ja").find("plurals")
        self.assertEqual([i.get("quantity") for i in ja], ["other"])

    def test_unconvertible_is_skipped_not_written_raw(self):
        self.write("en", {"a": "{n, plural, =0 {none} other {# x}}",
                          "b": "{g, select, a {x} other {y}}", "ok": "fine"})
        code, text, out = self.convert()
        self.assertEqual(code, 1)
        self.assertEqual(text.count("SKIPPED"), 2)
        names = [e.get("name") for e in self.strings(out, "values")]
        self.assertEqual(names, ["ok"])
        code, _, _ = self.convert("--allow-unconverted")
        self.assertEqual(code, 0)

    def test_argument_order_follows_source_in_every_locale(self):
        self.write("en", {"k": "Hello {name}, you have {count} messages"})
        self.write("ja", {"k": "{count}件のメッセージがあります、{name}さん"})
        code, text, out = self.convert()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.strings(out, "values-ja").find("string").text, "%2$s件のメッセージがあります、%1$sさん")

    def test_escaping(self):
        self.write("en", {"a": "It''s 100% {x}", "b": "100% sure", "c": "@home", "d": 'Say "hi"\nnow'})
        code, text, out = self.convert()
        self.assertEqual(code, 0, text)
        by = {e.get("name"): e for e in self.strings(out, "values")}
        self.assertEqual(by["a"].text, "It\\'s 100%% %1$s")
        self.assertEqual(by["b"].text, "100% sure")
        self.assertEqual(by["b"].get("formatted"), "false")
        self.assertEqual(by["c"].text, "\\@home")
        self.assertEqual(by["d"].text, 'Say \\"hi\\"\\nnow')

    def test_name_collision_and_java_keyword(self):
        self.write("en", {"A.b": "x", "a.B": "y", "new": "z"})
        code, text, out = self.convert()
        self.assertEqual(code, 1)
        self.assertIn("both become", text)
        self.assertIn("Java keyword", text)

    def test_invalid_icu_is_skipped(self):
        self.write("en", {"bad": "{oops", "ok": "fine"})
        code, text, out = self.convert()
        self.assertEqual(code, 1)
        self.assertIn("SKIPPED: en: bad", text)


class ChromeTests(CatalogCase):
    def convert(self, *extra):
        out = self.root / "_locales"
        code, text = self.run_main(c, ["chrome", str(self.msgs), str(out), *extra])
        return code, text, out

    def test_locale_mapping(self):
        self.write("en", {"k": "x"})
        for loc in ["zh-Hans-CN", "zh-Hant", "pt-BR", "es-419", "pt", "xx"]:
            self.write(loc, {"k": "y"})
        code, text, out = self.convert()
        self.assertEqual(sorted(p.name for p in out.iterdir()),
                         ["en", "es_419", "pt_BR", "zh_CN", "zh_TW"])
        self.assertEqual(code, 1)
        self.assertIn("pt:", text)

    def test_dollar_and_placeholders(self):
        self.write("en", {"k": "Only $5, {name} and {Name2}"})
        code, text, out = self.convert()
        self.assertEqual(code, 0, text)
        entry = json.loads((out / "en" / "messages.json").read_text())["k"]
        self.assertEqual(entry["message"], "Only $$5, $NAME$ and $NAME2$")
        self.assertEqual(entry["placeholders"], {"name": {"content": "$1"}, "Name2": {"content": "$2"}})

    def test_placeholder_order_is_source_order(self):
        self.write("en", {"k": "{a} then {b}"})
        self.write("ja", {"k": "{b}の後に{a}"})
        code, text, out = self.convert()
        ja = json.loads((out / "ja" / "messages.json").read_text())["k"]
        self.assertEqual(ja["placeholders"]["a"]["content"], "$1")
        self.assertEqual(ja["placeholders"]["b"]["content"], "$2")

    def test_plural_skipped_and_notes_become_description(self):
        self.write("en", {"p": "{n, plural, one {# a} other {# b}}", "q": "x"})
        self.write(None, {"q": "context"}, name="_notes.json")
        code, text, out = self.convert()
        self.assertEqual(code, 1)
        data = json.loads((out / "en" / "messages.json").read_text())
        self.assertEqual(list(data), ["q"])
        self.assertEqual(data["q"]["description"], "context")

    def test_key_collision(self):
        self.write("en", {"a.b": "x", "a-b": "y"})
        code, text, out = self.convert()
        self.assertEqual(code, 1)
        self.assertIn("both become", text)


if __name__ == "__main__":
    unittest.main()
