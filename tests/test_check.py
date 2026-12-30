"""Exercise the command line with real packs and tiny stand-ins for the four released studies."""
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
        for filename in ("RESULTS.md", "check.py", "SOURCES.csv", "studies.json"):
            shutil.copyfile(ROOT / filename, self.root / filename)
        # The miniature releases have no source tables. Check invocation here.
        analysis = self.root / "across-studies"
        analysis.mkdir()
        (analysis / "analyze.py").write_text(
            "import sys\nassert sys.argv[1:] == ['--check']\nprint('PASS cross-study analysis')\n")
        for study in json.loads((self.root / "studies.json").read_text())["studies"]:
            if study["status"] == "evidence pack":
                path = Path("studies") / study["id"]
                shutil.copytree(ROOT / path, self.root / path)
            elif study["status"] == "released":
                folder = self.root / study["path"]
                (folder / "data").mkdir(parents=True)
                (folder / "data/result").write_bytes(b"saved")
                script = folder / study["check_command"].split()[-1]
                script.write_text("from pathlib import Path\nassert Path('data/result').is_file()\nprint('PASS')\n")
                self.manifest(folder)
        self.afm = self.root / "studies/afm-thermal-drift"

    def manifest(self, folder):
        entries = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(folder).as_posix()}\n"
                   for p in folder.rglob("*") if p.is_file() and p.name != "SHA256SUMS"]
        (folder / "SHA256SUMS").write_text("".join(entries))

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

    def test_default_checks_packs_and_manifests(self):
        output = self.run_check(expected=0)
        self.assertIn("PASS row-gaps", output)
        self.assertIn("PASS afm-thermal-drift: 2 SHA-256 hashes", output)
        self.assertNotIn("study files unchanged", output)
        self.assertIn("SKIPPED cascades", output)
        self.assertIn("PASS cross-study analysis", output)

    def test_cross_study_failure_propagates(self):
        (self.root / "across-studies/analyze.py").write_text("raise SystemExit(1)\n")
        self.assertIn("FAIL cross-study analysis", self.run_check())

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
        self.replace("RESULTS.md", "130/144", "131/144")
        self.assertIn("RESULTS.md: model_gradual printed 131", self.run_check())

    def test_changed_detail_even_when_correct_count_is_elsewhere(self):
        self.replace("studies/row-gaps/README.md", "112/112", "108/112")
        self.assertIn("studies/row-gaps/README.md: wins printed 108", self.run_check())

    def test_changed_prose_result(self):
        self.replace("studies/tip-wear/README.md", "caught 58/144", "caught 38/144")
        self.replace("studies/twinlitho/README.md", "23.29%", "32.29%")
        output = self.run_check()
        self.assertIn("passed and caught 58/144.", output)
        self.assertIn("saved 23.29% of gross waste", output)

    def test_changed_study_file(self):
        (self.afm / "data/result").write_bytes(b"other")
        self.assertIn("data/result: SHA-256 mismatch", self.run_check())

    def test_missing_study_file(self):
        (self.afm / "data/result").unlink()
        self.assertIn("missing file data/result", self.run_check())

    def test_duplicate_manifest_entry(self):
        manifest = self.afm / "SHA256SUMS"
        manifest.write_bytes(manifest.read_bytes() * 2)
        self.assertIn("SHA256SUMS: duplicate file", self.run_check())

    def test_changed_release_number(self):
        self.replace("RESULTS.md", "12.849 s", "12.848 s")
        self.assertIn("saved printed 12.848, expected 12.849", self.run_check())

    def test_changed_release_registry(self):
        self.replace("studies.json", '"value": 4096,', '"value": 4095,')
        self.assertIn("matches printed 4,096, expected 4095", self.run_check())

    def test_full_runs_in_study_folders(self):
        output = self.run_check("--full", "--python", sys.executable, expected=0)
        self.assertEqual(output.count("study files unchanged"), 4)
        self.assertIn("SKIPPED cascades", output)
        self.assertFalse(list(self.root.glob(".check-*")))

    def test_full_detects_checker_write(self):
        with (self.afm / "verify.py").open("a") as script:
            script.write("Path('data/result').write_bytes(b'other')\n")
        self.manifest(self.afm)
        self.assertIn("checker changed study files", self.run_check("--full"))


if __name__ == "__main__":
    unittest.main()
