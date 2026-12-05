import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "app-i18n-localization-skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))


class CatalogCase(unittest.TestCase):
    """Each test gets a temp dir with a messages/ folder."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.msgs = self.root / "messages"
        self.msgs.mkdir()

    def write(self, locale, data, name=None):
        path = self.msgs / (name or f"{locale}.json")
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def run_main(self, module, argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = module.main(argv)
        return code, buf.getvalue()
