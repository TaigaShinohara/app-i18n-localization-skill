import unittest

from helpers import CatalogCase  # noqa: F401  (sets sys.path)
import _icu


class IcuParserTests(unittest.TestCase):
    def roundtrip(self, text):
        self.assertEqual(_icu.serialize(_icu.parse(text)), text)

    def test_apostrophe_and_quoted_brace(self):
        nodes = _icu.parse("It''s '{literal}' done")
        self.assertEqual(_icu.arg_names(nodes), set())
        self.assertEqual(nodes[0].value, "It's {literal} done")

    def test_lone_apostrophe_is_literal(self):
        self.assertEqual(_icu.parse("don't")[0].value, "don't")

    def test_nested_plural_inside_select(self):
        nodes = _icu.parse("{g, select, male {{n, plural, one {# a} other {# b}}} other {x}}")
        self.assertEqual(_icu.arg_names(nodes), {"g", "n"})
        self.assertEqual(_icu.structure_problems(nodes), [])

    def test_missing_other_in_nested_block_is_found(self):
        nodes = _icu.parse("{g, select, a {{n, plural, one {x}}} other {y}}")
        problems = _icu.structure_problems(nodes)
        self.assertEqual(len(problems), 1)
        self.assertIn("'n'", problems[0])

    def test_errors(self):
        for bad in ["{a", "a}", "{a, bogus, x}", "{a, plural}", "{a,}", "{ }"]:
            with self.assertRaises(_icu.IcuError, msg=bad):
                _icu.parse(bad)

    def test_roundtrip(self):
        self.roundtrip("Hello {name}, {n, plural, one {# item} other {# items}}")
        self.roundtrip("{v, number, percent} done")
        self.roundtrip("It''s fine")

    def test_pound_only_in_plural(self):
        self.assertEqual(_icu.parse("# items")[0].value, "# items")

    def test_arg_order(self):
        nodes = _icu.parse("{b} {a} {b} {n, plural, other {{c}}}")
        self.assertEqual(_icu.arg_order(nodes), ["b", "a", "n", "c"])


if __name__ == "__main__":
    unittest.main()
