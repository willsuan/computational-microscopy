"""Only read archived tables. Use local scratch copies for corruption checks."""

import importlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

a = importlib.import_module("across-studies.analyze")
ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "across-studies"


class ContrastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = a.collect()
        cls.main = {r["contrast"]: r for r in cls.rows if r["role"] == "main"}
        cls.text = (HERE / "ANALYSIS.md").read_text(encoding="utf-8")

    def get(self, code, **filters):
        return a.one(self.rows, contrast=code, **filters)

    def panels(self, code, role="other"):
        return [r for r in self.rows if r["role"] == role and r["contrast"] == code]

    def test_selection_is_traceable_and_exhaustive(self):
        log = list(a.selection())
        yes = [r["contrast"] for r in log if r["included"] == "yes"]
        self.assertCountEqual(yes, [r["contrast"] for r in self.rows if r["role"] == "main"])
        self.assertEqual(len(yes), 32)
        self.assertEqual(len({r["study"] for r in self.main.values()}), 7)
        self.assertEqual(sum(r["study"] == "parked" and r["included"] == "no" for r in log), 3)
        for r in log:
            self.assertEqual(r["excerpt"], (ROOT / r["document"]).read_text().splitlines()[r["line"] - 1].strip())
            self.assertTrue(r["reason"])
        for r in self.rows:
            self.assertTrue((ROOT / r["source_file"]).is_file())
            self.assertTrue(r["row_key"])
            self.assertEqual(bool(r["n"]), bool(r["n_unit"]))
            self.assertEqual(r["low"] == "", r["high"] == "")
            if r["ties"] != "":
                self.assertEqual(int(r["n"]), r["wins"] + r["ties"] + r["losses"])
            if r["role"] in ("part", "other"):
                main = self.main[r["contrast"]]
                for field in ("measure", "unit"):
                    self.assertEqual(r[field], main[field])
            self.assertEqual(r["kind"] in ("change", "repeat"), r["role"] == "other")

    def test_intervals_targets_and_direction(self):
        self.assertEqual(
            {k for k, r in self.main.items() if r["outcome"] == "gain"},
            {"T1", "T3", "T4", "T5", "T6", "G1", "H1", "H2", "H3", "P1"},
        )
        self.assertEqual({k for k, r in self.main.items() if r["outcome"] == "loss"}, {"H4", "H5", "S2", "S3"})
        self.assertEqual({k for k, r in self.main.items() if r["chosen_after_results"] == "yes"}, {"P1"})
        self.assertEqual({k for k, r in self.main.items() if a.held(r, self.panels(k))}, {"T4", "T5"})
        ahead = {k for k, r in self.main.items() if a.led(r, self.panels(k))}
        self.assertEqual(ahead, {"T3", "T4", "T5", "T6", "T8", "T9", "G5", "H2", "H8", "S5", "R1"})
        self.assertEqual(ahead - {k for k, r in self.main.items() if r["cannot_lose"] == "yes"},
                         {"T6", "G5", "H2", "S5", "R1"})
        for k, r in self.main.items():
            self.assertIn(r["met_target"], ("yes", "no", "none set"))
            self.assertIn(r["how_built"], ("mix", "learned from examples", "physical or noise model"))
            if r["low"] == "":
                self.assertIn(r["outcome"], ("better*", "worse*"))
        self.assertEqual(self.main["T1"]["met_target"], "no")
        self.assertEqual(self.main["T4"]["met_target"], "yes")
        self.assertEqual(self.main["T2"]["outcome"], "no clear difference")
        self.assertEqual(self.main["T2"]["low"], 0)
        self.assertEqual(self.main["G4"]["outcome"], "worse*")
        self.assertEqual(self.main["G4"]["wins"], 17)
        self.assertGreater(self.get("G4", measure="radial_um_mean")["difference"], 0)

    def test_construction_guarantees_have_sources_and_no_reversals(self):
        protected = {k for k, r in self.main.items() if r["cannot_lose"] == "yes"}
        self.assertEqual(protected, {"T2", "T3", "T4", "T5", "T8", "T9", "H8"})
        for k in protected:
            m = self.main[k]
            for ref in m["construction_source"].split(" + "):
                filename, lines = ref.split(":")
                source = (ROOT / "studies" / m["study"] / filename).read_text()
                self.assertGreaterEqual(len(source.splitlines()), int(lines.split("-")[0]))
            for r in [m, *self.panels(k), *self.panels(k, "part")]:
                self.assertGreaterEqual(r["difference"], 0)
                self.assertFalse(r["losses"])
        self.assertEqual(self.main["T4"]["wins"], 104)  # holders, not fault locations
        self.assertEqual(self.main["T4"]["c_value"], 820)
        self.assertEqual(Counter(r["outcome"] for r in self.panels("T4")), {"gain": 3, "same result": 2})
        self.assertEqual([r["outcome"] for r in self.panels("T5")], ["gain"] * 4)

    def test_risk_and_throughput(self):
        rates = [
            self.get("T1", panel=r["panel"], rival="thermal", measure="valid repeats") for r in self.panels("T1")
        ]
        self.assertEqual(Counter(x["outcome"] for x in rates), {"gain": 3, "loss": 2})
        for wait, rate in zip(self.panels("T1"), rates):
            self.assertEqual(wait["difference"] * rate["difference"] < 0, wait["panel"] != "regular3")
        early = self.get("T1", panel="regular1", rival="thermal", measure="early starts avoided")
        self.assertEqual((early["wins"], early["losses"]), (2, 2))
        self.assertNotEqual(early["outcome"], "same result")
        self.assertEqual(self.get("T6", panel="exact", measure="valid repeats")["outcome"], "loss")
        exact, noisy = self.panels("T3")
        self.assertEqual((exact["difference"], exact["wins"], exact["outcome"]), (4.578125, 256, "better*"))
        self.assertEqual((noisy["ties"], noisy["outcome"], noisy["low"]), (512, "same result", ""))
        self.assertEqual(self.get("T2", panel="shift1", role="other")["outcome"], "same result")

    def test_panels_and_rivals(self):
        self.assertEqual([r["kind"] for r in self.panels("G1")], ["repeat", "repeat", "change"])
        self.assertEqual([r["kind"] for r in self.panels("G2")], ["repeat"])
        self.assertEqual(self.main["G3"]["rival"], "full_256")
        self.assertEqual(self.get("G3", role="other")["rival"], "prior")
        self.assertEqual(self.get("G3", panel="disturbed", rival="full_256")["outcome"], "no clear difference")
        for k, n in {"P1": 2, "L1": 7, "H1": 9, "H2": 9, "S1": 2, "S2": 2}.items():
            self.assertEqual(len(self.panels(k, "part")), n)
        self.assertEqual([r["panel"] for r in self.panels("H2")], ["step"])
        h1 = self.panels("H1")
        self.assertEqual(Counter(r["kind"] for r in h1), {"change": 11, "repeat": 3})
        self.assertEqual(sum(r["panel"] == "step" for r in h1), 1)
        repeat = self.get("H1", panel="recovery test original mix", role="other")
        self.assertAlmostEqual(repeat["difference"], 100 * (1 - 799384 / 812208))
        self.assertGreater(repeat["low"], 0)
        self.assertEqual(self.get("H1", panel="seven_no_startup", role="part")["frames_saved"], -17120)
        self.assertEqual(
            self.get("H1", panel="seven_no_startup", rival="generous", measure="frame_saving")["frames_saved"],
            27232,
        )
        self.assertEqual(self.main["H2"]["wins"], 521)
        self.assertEqual(self.main["H2"]["n"], 19200)
        self.assertAlmostEqual(self.main["H3"]["difference"], 8.375)
        self.assertEqual(self.main["H5"]["losses"], 54)
        self.assertAlmostEqual(self.get("H4", panel="shift_changing", role="other")["low"], -9.84375)
        self.assertEqual(self.panels("L1"), [])
        self.assertEqual(self.main["L1"]["outcome"], "same result")
        self.assertIn("pairs not saved", self.main["L1"]["note"])
        self.assertEqual(self.main["L1"]["ties"], "")
        self.assertEqual(self.get("L1", rival="cal_iou", measure="gross waste saved")["outcome"], "loss")

    def test_pooled_views_and_inherited_cutoffs(self):
        for k, expected in [
            ("S1", {"gain": 1, "loss": 3, "no clear difference": 2}),
            ("S2", {"loss": 4}),
            ("S3", {"gain": 2, "loss": 7, "no clear difference": 1}),
        ]:
            self.assertEqual(Counter(r["outcome"] for r in self.panels(k)), expected)
            for r in self.panels(k):
                self.assertTrue("pooled" in r["panel"] or r["panel"].startswith("confirmation "))
                self.assertEqual(r["n_unit"], "views" if "transfer" in r["panel"] else "fields")
        self.assertAlmostEqual(self.main["S1"]["low"], -0.733000124155408)
        self.assertGreater(self.get("S2", panel="20% pooled", measure="position error saved")["low"], 0)
        self.assertAlmostEqual(self.main["S3"]["difference"], -12.143300896885084)
        self.assertAlmostEqual(self.main["S4"]["low"], -0.78125)
        self.assertEqual(self.main["S4"]["wins"], 16)
        self.assertEqual(self.main["S5"]["wins"], 378)
        self.assertEqual([r["panel"] for r in self.panels("S4")], ["A local"])
        withheld = [r for r in self.rows if "calibrated" in r["panel"]]
        self.assertEqual(len(withheld), 9)
        for r in withheld:
            self.assertEqual((r["role"], r["outcome"], r["ties"]), ("second", "both withheld", ""))

    def test_wear_and_mask_specific_results(self):
        fine = self.get("P1", role="other")
        self.assertEqual(
            (fine["rival"], fine["panel"], fine["outcome"]), ("new_freq48_level", "1 nm pooled", "worse*")
        )
        self.assertAlmostEqual(fine["difference"], -86.3958333333333)
        self.assertEqual([r["wins"] for r in self.panels("R1", "part")], [39, 20, 40, 13])
        self.assertEqual(self.main["R1"]["wins"], 112)
        self.assertEqual([r["losses"] for r in self.panels("R1")], [7, 1, 29])
        self.assertLess(self.get("R2", role="other", panel="regular0")["difference"], 0)
        self.assertEqual(self.get("R1", panel="regular1 2020-06-16", measure="PSNR", rival="pchip")["losses"], 25)

    def test_shares_require_two_interval_gains(self):
        shares = {k: a.summarize(self.rows, k)[2] for k in self.main}
        self.assertEqual(
            {k: s for k, s in shares.items() if s}, {"T1": "2.81%", "T3": "36.58%", "G1": "12.70%", "H1": "14.08%"}
        )

    def test_front_page_numbers_come_from_tables(self):
        claims, chart = a.front(self.rows)
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        a.check_front(claims, text)
        self.assertEqual([round(v[1] / v[0], 3) for _, _, v, _ in chart], [0.958, 0.004, 0.77, 0.732])
        for old, new in [("290.9", "290.8"), ("523 to 2", "523 to 3"), ("50 of 80", "51 of 80"),
                         ("only two", "only three"), ("seven studies", "eight studies")]:
            self.assertIn(old, text)
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, "README.md"):
                a.check_front(claims, text.replace(old, new, 1))
        with self.assertRaisesRegex(ValueError, "unchecked"):
            a.check_front(claims, "Saved 12% more. " + text)

    def test_figure_has_one_marker_per_result(self):
        root = ET.parse(HERE / "figure.svg").getroot()
        self.assertEqual(root.get("width"), "700")
        for code, m in self.main.items():
            row = root.find(f".//*[@id='method-{code}']")
            self.assertIn(m["method"], "".join(row.itertext()))
            markers = row.findall("{*}g")
            self.assertEqual(len(markers), 1 + len(self.panels(code)))
            for entry, mark in zip([m, *self.panels(code)], markers):
                self.assertEqual(mark.get("fill") == "white", entry["low"] == "")
                self.assertIn(entry["outcome"], "".join(mark.itertext()))

    def test_facts_can_move_and_tables_regenerate(self):
        blocks = a.tables(self.rows)
        text = self.text
        for name, table in blocks.items():
            self.assertIn(a.marked(name, table), text)
            text = text.replace(table, "placeholder")
        self.assertEqual(a.generate(text, blocks), self.text)
        facts = a.facts(self.rows)
        for phrase in facts:
            text = text.replace(phrase, "", 1)
        moved = a.generate(text, blocks) + "\n" + " ".join(reversed(facts))
        a.check_text(self.rows, moved)

    def test_missing_facts_unchecked_numbers_and_table_edits_fail(self):
        for old, new in [
            ("−0.73", "0.73"),
            ("14.08%", "15.92%"),
            ("1,408", "1,409"),
            ("**gain**", "**loss**"),
            ("97 of 384", "97 of 385"),
            ("95% interval", "90% interval"),
            ("under all four", "under all five"),
            ("<!-- /summary -->", ""),
        ]:
            self.assertIn(old, self.text)
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, "ANALYSIS.md"):
                a.check_text(self.rows, self.text.replace(old, new, 1))
        for extra in ["12", "1.2%", "five", "−3", "zero", "twenty", a.facts(self.rows)[0]]:
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "ANALYSIS.md"):
                a.check_text(self.rows, self.text + "\n" + extra)
        self.assertFalse(re.search(r"(?<!#)\b[TGHSRPL]\d+\b", self.text))

    def test_check_rejects_stale_files_without_rewriting(self):
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".check-") as folder:
            local = Path(folder) / "across-studies"
            shutil.copytree(HERE, local)
            (Path(folder) / "studies").symlink_to(ROOT / "studies", target_is_directory=True)
            shutil.copyfile(ROOT / "README.md", Path(folder) / "README.md")
            for name in ("thesis.svg", "contrasts.csv", "selection.csv", "figure.svg", "ANALYSIS.md"):
                path = local / name
                original = path.read_bytes()
                path.write_bytes(original + b"99\n")
                run = subprocess.run(
                    [sys.executable, "-B", "analyze.py", "--check"],
                    cwd=local,
                    text=True,
                    capture_output=True,
                    timeout=30,
                )
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(name, run.stderr)
                self.assertEqual(path.read_bytes(), original + b"99\n")
                path.write_bytes(original)
