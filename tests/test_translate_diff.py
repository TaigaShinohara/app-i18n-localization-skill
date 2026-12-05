import json
import unittest

from helpers import CatalogCase
import translate_diff as t


class TranslateDiffTests(CatalogCase):
    def setUp(self):
        super().setUp()
        self.write("en", {"home": {"title": "Home", "welcome": "Hi {name}"}, "ok": "OK"})
        self.write("ja", {"home": {"title": "ホーム"}})

    def run_t(self, *argv):
        return self.run_main(t, [*argv, "--dir", str(self.msgs)])

    def imp(self, translations, locale="ja"):
        f = self.root / "in.json"
        f.write_text(json.dumps({"locale": locale, "translations": translations}), encoding="utf-8")
        return self.run_t("import", str(f))

    def test_status_and_export_only_pending(self):
        code, out = self.run_t("status", "--locale", "ja")
        self.assertIn("pending 2", out)
        self.assertIn("untracked 1", out)
        self.assertEqual(self.run_t("status", "--check")[0], 1)
        out_file = self.root / "o.json"
        self.run_t("export", "--locale", "ja", "--out", str(out_file))
        keys = [i["key"] for i in json.loads(out_file.read_text())["items"]]
        self.assertEqual(keys, ["home.welcome", "ok"])

    def test_import_validates_and_rebuilds_structure(self):
        code, out = self.imp({"home.welcome": "{name}さん、こんにちは", "ok": "{bad}"})
        self.assertEqual(code, 1)
        self.assertIn("REJECTED: ok", out)
        ja = json.loads((self.msgs / "ja.json").read_text(encoding="utf-8"))
        self.assertEqual(ja["home"]["welcome"], "{name}さん、こんにちは")
        self.assertNotIn("ok", ja)
        self.assertEqual(list(ja["home"]), ["title", "welcome"])

    def test_stale_after_source_change_and_review_flow(self):
        self.run_t("adopt", "--locale", "ja")
        self.imp({"home.welcome": "{name}さん", "ok": "OK"})
        self.assertEqual(self.run_t("status", "--check")[0], 0)
        self.run_t("review", "--locale", "ja", "--prefix", "home.")
        lock = json.loads((self.msgs / "_lock.json").read_text())["locales"]["ja"]
        self.assertEqual(lock["home.welcome"]["status"], "reviewed")
        self.assertEqual(lock["ok"]["status"], "machine")
        self.write("en", {"home": {"title": "Home", "welcome": "Welcome back, {name}"}, "ok": "OK"})
        code, out = self.run_t("status", "--check")
        self.assertEqual(code, 1)
        self.assertIn("stale: home.welcome", out)

    def test_note_change_marks_stale(self):
        self.run_t("adopt", "--locale", "ja")
        self.write(None, {"home": {"title": "Page title, noun"}}, name="_notes.json")
        self.assertIn("stale: home.title", self.run_t("status")[1])

    def test_cannot_overwrite_source_and_prune(self):
        with self.assertRaises(SystemExit):
            self.imp({"ok": "x"}, locale="en")
        self.write("ja", {"home": {"title": "ホーム"}, "old": "古い"})
        self.assertIn("orphan 1", self.run_t("status")[1])
        self.run_t("prune", "--locale", "ja")
        ja = json.loads((self.msgs / "ja.json").read_text(encoding="utf-8"))
        self.assertNotIn("old", ja)


if __name__ == "__main__":
    unittest.main()
