import json
import unittest

from helpers import CatalogCase
import _icu
import pseudo_localize as p


class PseudoTests(CatalogCase):
    def test_tags_urls_and_tokens_survive(self):
        text = 'See <a href="https://example.com/help">help</a> %1$s $NAME$'
        out = p.pseudo(text)
        self.assertIn('<a href="https://example.com/help">', out)
        self.assertIn("</a>", out)
        self.assertIn("%1$s", out)
        self.assertIn("$NAME$", out)
        self.assertIn("hēlp", out)

    def test_icu_stays_valid_and_variables_intact(self):
        text = "Hi {name}, {n, plural, one {# item} other {# items}} It''s"
        out = p.pseudo(text)
        nodes = _icu.parse(out)
        self.assertEqual(_icu.arg_names(nodes), {"name", "n"})
        self.assertEqual(_icu.structure_problems(nodes), [])
        self.assertIn("ïtēmš", out)

    def test_cli_and_invalid_source(self):
        src = self.write("en", {"a": {"b": "Open {x}"}, "n": 5})
        dst = self.msgs / "en-XA.json"
        self.assertEqual(self.run_main(p, [str(src), str(dst)])[0], 0)
        data = json.loads(dst.read_text(encoding="utf-8"))
        self.assertEqual(data["n"], 5)
        self.assertIn("{x}", data["a"]["b"])
        bad = self.write("bad", {"a": "{oops"})
        self.assertEqual(self.run_main(p, [str(bad), str(dst)])[0], 1)

    def test_pseudo_passes_validator(self):
        import validate_locales as v
        src = self.write("en", {"a": "Hi {name}", "b": "<b>x</b> {n, plural, one {# a} other {# b}}"})
        self.run_main(p, [str(src), str(self.msgs / "en-XA.json")])
        code, out = self.run_main(v, [str(self.msgs)])
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
