"""Synthetic CSV checks and regression tests for the cooling reader."""
from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import observed


class InputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.k = Path(self.temp.name)/"knots.csv"
        self.t = Path(self.temp.name)/"ticks.csv"
        self.k.write_text("time_s,stage_rise_K\n0,0\n1,2\n2,0\n", encoding="utf-8")
        self.header = ",".join(observed.HEADER)+"\n"
        self.prefix = "2,0,.01,.02,.03,.04\n3,0,.01,.02,.03,.04\n"
        self.t.write_text(self.header+self.prefix, encoding="utf-8")

    def parse(self, **kw):
        return observed.prepare_arrays(self.k, self.t, error_mK=1, **kw)

    def test_alignment_and_units(self):
        data = self.parse()
        self.assertEqual(data.end_s, 2)
        self.assertEqual(data.through_s, 1)
        self.assertEqual(data.error_K, .001)
        self.assertEqual(data.readings.shape, (2,4))
        self.assertFalse(data.readings.flags.writeable)

    def test_future_rows_are_excluded(self):
        first = self.parse(through_s=0)
        self.t.write_text(self.header + self.prefix + "malformed,unreleased\n", encoding="utf-8")
        self.assertEqual(first.prefix_sha256, self.parse(through_s=0).prefix_sha256)
        self.assertEqual(self.parse(through_s=1).through_s, 1)
        with self.assertRaises(ValueError):
            self.parse()

    def test_baseline(self):
        rows = "0,0,293,292,291,290\n1,2,294,293,292,291\n2,0,293.5,293,292,291\n"
        self.t.write_text(self.header+rows, encoding="utf-8")
        data = self.parse(basis="cold-row")
        self.assertEqual(data.readings.tolist(), [[.5,1.,1.,1.]])
        self.assertEqual(data.baseline.tolist(), [0.]*4)

    def test_reject_incomplete_or_wrong_channels(self):
        for text in (self.prefix.splitlines(keepends=True)[1], self.prefix.replace("3,0,", "4,0,"),
                     self.prefix.replace("3,0,", "3,.001,"),
                     self.prefix.replace(".04","nan"),
                     self.prefix.replace(".02","-.0011")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.t.write_text(self.header+text, encoding="utf-8")
                self.parse()
        self.t.write_text(self.header.replace("SW_K,SE_K", "SE_K,SW_K")+self.prefix, encoding="utf-8")
        with self.assertRaises(ValueError):
            self.parse()

    def test_unavailable_waits(self):
        for n in (-1,2,1801):
            with self.subTest(time=n), self.assertRaises(ValueError):
                self.parse(through_s=n)
        with self.assertRaises(ValueError):
            self.parse(basis="cold-row")

    def test_incompatible_heater(self):
        for rows in ("0,0\n1,-1\n2,0\n","0,0\n1,2\n2,1\n","0,0\n0,1\n2,0\n"):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.k.write_text("time_s,stage_rise_K\n"+rows, encoding="utf-8")
                self.parse()

    def test_no_confirmation_no_action(self):
        complete = dict(confirm_calibration=True, confirm_frame=True,
                        confirm_history=True, error_mK=1.)
        for key in complete:
            missing = {k:v for k,v in complete.items() if k!=key}
            result, history = observed.assess(self.k, self.t, **missing)
            self.assertEqual(result["status"],"WITHHOLD")
            self.assertFalse(result["action_flag"])
            self.assertEqual(history,[])

    def tearDown(self):
        self.assertFalse(set(sys.modules).intersection({"guard16","rescan15","physics","trial"}))


class OperatorTests(unittest.TestCase):
    def test_probe_conflicts(self):
        header, *rows = (observed.EXAMPLE/"corners_A.csv").read_text().splitlines()
        cases = [(site, 0) for site in observed.SITES]
        cases += [(mode, wait) for mode in ("all", "scaled") for wait in (0, 300)]

        def run(case):
            name, wait = case
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder)/"readings.csv"
                with path.open("w") as f:
                    print(header, file=f)
                    for row in rows[:wait+1]:
                        tick, stage, *values = row.split(",")
                        for j, site in enumerate(observed.SITES):
                            if name in (site, "all"):
                                values[j] = "0"
                            elif name == "scaled":
                                values[j] = str(float(values[j])/1000)
                        print(tick, stage, *values, sep=",", file=f)
                p = subprocess.run([sys.executable, "-IB", HERE/"observed.py", "--json",
                                    "--heater", observed.EXAMPLE/"heater_A.csv", "--temperatures", path,
                                    "--error-mK", "1", "--confirm-calibration", "--confirm-frame",
                                    "--confirm-history", "--through-s", str(wait)], capture_output=True, text=True)
                return p.returncode, json.loads(p.stdout)

        with ThreadPoolExecutor(max_workers=4) as pool:
            for (name, wait), (code, result) in zip(cases, pool.map(run, cases)):
                with self.subTest(probe=name, wait=wait):
                    self.assertEqual((code, result["status"], result["action_flag"]), (3, "WITHHOLD", False))
                    self.assertEqual(result["first_conflict_wait_s"], 0)
                    self.assertIsNone(result["latest"]["observer16_nm"])

    def test_example_and_failed_screen(self):
        import observed18
        observed._setup.cache_clear()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"readings.csv"
            path.write_bytes((observed.EXAMPLE/"corners_A.csv").read_bytes().replace(b"256,0,", b"256,0.0,"))
            options = dict(error_mK=1, confirm_calibration=True, confirm_frame=True,
                           confirm_history=True, through_s=300)
            with patch.object(observed18, "_setup", side_effect=RuntimeError("unavailable")):
                failed, rows = observed.assess(observed.EXAMPLE/"heater_A.csv", path, **options)
                self.assertEqual((failed["status"], failed["action_flag"]), ("WITHHOLD", False))
                self.assertFalse(rows)
            valid, rows = observed.assess(observed.EXAMPLE/"heater_A.csv", path, **options)
            self.assertEqual(valid["status"], "MODEL_SUPPORTS_REPEAT")
            self.assertEqual([r["action_flag"] for r in rows], [t >= 289 for t in range(301)])
        result, rows = observed.assess(None, None, example=True, through_s=300)
        self.assertEqual(result["status"], "EXAMPLE_ONLY")
        self.assertEqual(result["first_met_wait_s"]["observer16_nm"], 289)
        self.assertEqual(len(rows), 301)
        self.assertTrue(all(not r["action_flag"] and not r["conflict"] for r in rows))
        self.assertEqual([r["observer16_nm"] <= 1. for r in rows], [t >= 289 for t in range(301)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
