import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from verify import EXPECTED, verify


class ExampleVerifierTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(EXPECTED.read_bytes())

    def check(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            path = Path(folder) / "predictions.json"
            path.write_text(json.dumps(self.data), encoding="utf-8")
            verify(path)

    def test_supported_backends(self):
        for backend in ("reference", "native"):
            with self.subTest(backend=backend):
                self.data["backend"] = backend
                self.check()

    def test_unknown_backend(self):
        self.data["backend"] = "unknown"
        with self.assertRaisesRegex(ValueError, "backend"):
            self.check()

    def test_site_tolerance(self):
        site = self.data["outputs"]["direct"]["sites"][0]
        for key in ("x_px", "y_px", "score"):
            with self.subTest(key=key):
                original = site[key]
                site[key] = original + 5e-6
                self.check()
                site[key] = original + 2e-5
                with self.assertRaisesRegex(ValueError, f"differs in {key}"):
                    self.check()
                site[key] = original
