"""Exercise the command line on disposable copies without a release checkout."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CheckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".check-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for filename in ("README.md", "check.py", "SOURCES.csv", "studies.json"):
            shutil.copyfile(ROOT / filename, self.root / filename)
        shutil.copytree(ROOT / "studies", self.root / "studies")

    def run_check(self, *args, expected=1):
        result = subprocess.run([sys.executable, "-B", "check.py", *args], cwd=self.root,
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=30)
        self.assertEqual(result.returncode, expected, result.stdout)
        return result.stdout

    def replace(self, name, old, new):
        path = self.root / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def test_default_checks_packs_and_marks_skips(self):
        output = self.run_check(expected=0)
        self.assertIn("PASS row-gaps", output)
        self.assertIn("SKIPPED afm-thermal-drift", output)
        self.assertIn("SKIPPED cascades", output)

    def test_changed_data(self):
        with (self.root / "studies/row-gaps/data/scores.csv").open("ab") as stream:
            stream.write(b"\n")
        self.assertIn("scores.csv: SHA-256 mismatch", self.run_check())

    def test_rehashed_data_still_fails_arithmetic(self):
        path = self.root / "studies/twinlitho/data/summary.csv"
        old = hashlib.sha256(path.read_bytes()).hexdigest()
        lines = path.read_bytes().splitlines(keepends=True)
        path.write_bytes(b"".join(line.replace(b"1087168", b"1087169") if line.startswith(b"joint,")
                                  else line for line in lines))
        self.replace("SOURCES.csv", old, hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertIn("extra says 198016, computed 198017", self.run_check())

    def test_changed_registry(self):
        self.replace("studies.json", '"value": 130,', '"value": 131,')
        self.assertIn("model_gradual says 131, computed 130", self.run_check())

    def test_changed_overview(self):
        self.replace("README.md", "130/144", "131/144")
        self.assertIn("README.md: model_gradual printed 131", self.run_check())

    def test_changed_detail_even_when_correct_count_is_elsewhere(self):
        self.replace("studies/row-gaps/README.md", "112/112", "108/112")
        self.assertIn("studies/row-gaps/README.md: wins printed 108", self.run_check())

    def test_changed_prose_result(self):
        self.replace("studies/tip-wear/README.md", "caught 58/144", "caught 38/144")
        self.replace("studies/twinlitho/README.md", "23.29%", "32.29%")
        output = self.run_check()
        self.assertIn("passed and caught 58/144.", output)
        self.assertIn("saved 23.29% of gross waste", output)

    def test_wrong_pin(self):
        studies = json.loads((self.root / "studies.json").read_text())["studies"]
        # Detached test HEADs supply revision IDs without creating commits or running a release.
        for study in studies:
            if study["status"] != "released":
                continue
            repo = self.root / study["id"]
            subprocess.run(["git", "init", "--quiet", repo], check=True)
            (repo / ".git/HEAD").write_text(study["commit"] + "\n")
            for filename in ("studies.json", "README.md"):
                self.replace(filename, study["commit"], "a" * 40)
        output = self.run_check("--repos", ".")
        for study in studies:
            if study["status"] == "released":
                self.assertIn(f"FAIL {study['id']}: HEAD {study['commit']}, pinned commit", output)


if __name__ == "__main__":
    unittest.main()
