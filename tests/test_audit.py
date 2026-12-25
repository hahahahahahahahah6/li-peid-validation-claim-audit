import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from li_peid_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Liechtenstein PEID', 'Liechtenstein Personenidentifikationsnummer', 'Personenidentifikationsnummer', 'li.peid'):
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate tax code', 'We check tax number', 'We verify PEID', 'We validate Liechtenstein tax code'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```python\nvalidate Liechtenstein PEID\n```\n~~~\ncheck li.peid\n~~~')), (False, False))

    def test_evidence(self):
        for func in ('validate', 'is_valid'):
            for source in (f'import stdnum.li.peid\nstdnum.li.peid.{func}(x)', f'import stdnum.li.peid as c\nc.{func}(x)', f'from stdnum.li import peid as c\nc.{func}(x)', f'from stdnum.li.peid import {func} as v\nv(x)'):
                self.assertTrue(evidence(source), source)
        for source in ('validate_li_peid(x)', 'is_valid_liechtenstein_peid(x)', 'check_personenidentifikationsnummer(x)', 'verify_liechtenstein_personenidentifikationsnummer(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.li.peid import validate as v\nv = other\nv(x)', 'from stdnum.li import peid as c\nc = other\nc.validate(x)', 'validate_li_peid = other\nvalidate_li_peid(x)', 'broken !', 'from stdnum.li import peid\npeid.compact(x)'):
            self.assertFalse(evidence(source), source)
        for module in ('stdnum.jp.in_', 'stdnum.ke.pin', 'stdnum.luhn', 'stdnum.vatin'):
            package, name = module.rsplit('.', 1)
            for source in (f'import {module}\n{module}.validate(x)', f'import {module} as c\nc.is_valid(x)', f'from {module} import validate as validate_li_peid\nvalidate_li_peid(x)', f'from {package} import {name} as c\nc.validate(x)'):
                self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Liechtenstein PEID.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.li.peid import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'li_peid_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-li-peid-validation-claim-false'
            self.assertEqual(run().returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Liechtenstein PEID.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.li.peid import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-li-peid-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check Liechtenstein tax code.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 2)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 2)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'li_peid_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        for args in (['audit', str(ROOT)], [str(ROOT)]):
            result = subprocess.run([sys.executable, '-m', 'li_peid_validation_claim_audit'] + args, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)




@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        from stdnum.li import peid
        for name in ('compact', 'validate', 'is_valid'):
            self.assertTrue(callable(getattr(peid, name)))
        for name in ('format', 'checksum', 'calc_check_digit', 'calc_check_digits', 'info', 'split', 'mask', 'get_type', 'convert', 'to_vat'):
            self.assertFalse(hasattr(peid, name), name)

    def test_compact(self):
        from stdnum.li import peid
        for value, expected in (('00001234567', '1234567'), ('0000', ''), ('', ''), ('.1234.', '1234'), ('12 34', '1234'), (' 1234 ', '1234'), ('\t1234567\t', '1234567'), ('123-4567', '123-4567'), ('123_4567', '123_4567'), ('+1234', '+1234'), ('1234\n567', '1234\n567'), ('LI1234567', 'LI1234567'), ('\uff11\uff12\uff13\uff14\uff15\uff16\uff17', '1234567')):
            self.assertEqual(peid.compact(value), expected)

    def test_valid_and_errors(self):
        from stdnum.li import peid
        from stdnum.exceptions import InvalidFormat, InvalidLength
        for value, expected in (('1234567', '1234567'), ('00001234567', '1234567'), ('1.234.567', '1234567'), ('12 34', '1234'), ('123456789012', '123456789012'), ('0000123456789012', '123456789012'), ('\uff11\uff12\uff13\uff14\uff15\uff16\uff17', '1234567')):
            self.assertEqual(peid.validate(value), expected)
            self.assertTrue(peid.is_valid(value))
        for error, values in ((InvalidLength, ('', ' ', '0', '0000', '123', '0000123', '1234567890123', '00001234568913454545')), (InvalidFormat, ('12a4', 'abcd', '123-4567', '123_4567', 'LI1234567', '+1234', '1234\n567'))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error):
                        peid.validate(value)
                    self.assertFalse(peid.is_valid(value))
