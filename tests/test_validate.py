import unittest

from helpers import CatalogCase
import validate_locales as v


class ValidateTests(CatalogCase):
    def go(self, *extra):
        return self.run_main(v, [str(self.msgs), *extra])

    def test_ok(self):
        self.write("en", {"a": {"b": "Hi {name}"}})
        self.write("ja", {"a": {"b": "やあ {name}"}})
        code, out = self.go()
        self.assertEqual(code, 0, out)

    def test_apostrophe_quoted_brace_is_not_a_placeholder(self):
        self.write("en", {"k": "It''s '{literal}' done"})
        self.write("ja", {"k": "完了"})
        code, out = self.go()
        self.assertEqual(code, 0, out)

    def test_nested_placeholder_missing(self):
        self.write("en", {"k": "{g, select, a {{n, plural, one {# x} other {# y}}} other {z}}"})
        self.write("ja", {"k": "{g, select, other {z}}"})
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("placeholder mismatch", out)

    def test_non_string_value_rejected(self):
        self.write("en", {"k": "x", "n": "y"})
        self.write("ja", {"k": ["x"], "n": 5})
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("must be a string", out)

    def test_unreadable_source_is_exit_2_with_reason(self):
        self.write("en", {"k": ["x"]})
        self.write("ja", {"k": "x"})
        code, out = self.go()
        self.assertEqual(code, 2)
        self.assertIn("must be a string", out)

    def test_html_tag_mismatch(self):
        self.write("en", {"k": "Click <b>here</b>"})
        self.write("ja", {"k": "ここを押す"})
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("markup tags differ", out)

    def test_russian_needs_plural_categories(self):
        self.write("en", {"k": "{n, plural, one {# file} other {# files}}"})
        self.write("ru", {"k": "{n, plural, other {# файлов}}"})
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("required by 'ru'", out)

    def test_missing_other_in_nested_block(self):
        self.write("en", {"k": "{g, select, a {{n, plural, one {x}}} other {y}}"})
        self.write("ja", {"k": "{g, select, other {y}}"})
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("no 'other'", out)

    def test_key_collision_after_flatten(self):
        self.write("en", {"a.b": "x"})
        (self.msgs / "ja.json").write_text('{"a.b": "x", "a": {"b": "y"}}', encoding="utf-8")
        code, out = self.go()
        self.assertEqual(code, 1)
        self.assertIn("collision", out)

    def test_missing_key_strict_vs_partial(self):
        self.write("en", {f"k{i}": "x" for i in range(10)})
        self.write("ja", {f"k{i}": "あ" for i in range(9)})
        self.assertEqual(self.go()[0], 1)
        code, out = self.go("--allow-missing")
        self.assertEqual(code, 0, out)
        code, out = self.go("--allow-missing", "--min-coverage", "0.95")
        self.assertEqual(code, 1)

    def test_extra_key_always_fails(self):
        self.write("en", {"a": "x"})
        self.write("ja", {"a": "あ", "b": "い"})
        self.assertEqual(self.go("--allow-missing")[0], 1)

    def test_underscore_files_are_not_locales(self):
        self.write("en", {"a": "x"})
        self.write("ja", {"a": "あ"})
        self.write(None, {"a": "note"}, name="_notes.json")
        self.write(None, {"x": 1}, name="_lock.json")
        self.assertEqual(self.go()[0], 0)

    def test_missing_source_is_usage_error(self):
        self.write("ja", {"a": "x"})
        self.assertEqual(self.go()[0], 2)

    def test_templates_pass(self):
        from pathlib import Path
        tpl = Path(__file__).resolve().parent.parent / "skills" / "app-i18n-localization-skill" / "templates" / "messages"
        code, out = self.run_main(v, [str(tpl)])
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
