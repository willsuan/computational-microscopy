"""Regression checks for the manufactured fit and the unlabelled template."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from verify import call, check_score
from offline.score import score

TEMPLATE=ROOT/'examples/measurement-template.json'
WARNING='An estimate reached its allowed limit. Withhold physical interpretation.'


class DemoTests(unittest.TestCase):
    def test_normal_template(self):
        self.assertNotIn(WARNING,call('demo.py','--input',TEMPLATE,site=True))

    def test_reversed_gun_views(self):
        case=json.loads(TEMPLATE.read_text())
        for row in case['frames'][-4:]:
            row['x']=-row['x']
            row['y']=-row['y']
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'reversed.json'
            path.write_text(json.dumps(case))
            self.assertIn(WARNING,call('demo.py','--input',path,site=True))

    def test_fit_tolerances(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'report.json'
            call('demo.py','--output',path,site=True)
            report=json.loads(path.read_text())
            def set_height(stage,height):
                fit=report[stage+'_optional_gun_update']
                fit['estimates']['gun_deflector']['z_mm'][0]=height
                fit['arithmetic']=score(fit,report['reference'],report['reference'])
                path.write_text(json.dumps(report))

            set_height('after',339.644)
            check_score(path)
            set_height('after',339.74)
            with self.assertRaisesRegex(ValueError,'Height drift'):
                check_score(path)
            set_height('after',339.530406)
            set_height('before',337.706)
            with self.assertRaisesRegex(ValueError,'Height drift'):
                check_score(path)


if __name__=='__main__':unittest.main()
