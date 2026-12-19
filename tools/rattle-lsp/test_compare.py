# SPDX-License-Identifier: Apache-2.0
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from compare import differences


class CompareTests(unittest.TestCase):
    def test_hide_body_only_edits_reordering_and_doc_changes(self):
        old = "/// Before\nfn x(){1}\nfn y(){}"
        new = "fn y(){}\n/// After\nfn x(){2}"
        self.assertEqual(list(differences(old, new)), [])

    def test_shows_named_contract_change_even_with_same_body(self):
        old = "fn run()\nrequires ready { x < 4 }\nensures { ok }\n{}"
        diff = list(differences(old, old.replace("< 4", "< 3")))
        self.assertIn("-requires ready { x < 4 }", diff)
        self.assertIn("+requires ready { x < 3 }", diff)
        self.assertIn(" ensures { ok }", diff)

    def test_does_not_collapse_duplicate_methods(self):
        one = "impl A {fn run(){}}"
        two = one + "impl B {fn run(){}}"
        self.assertIn("-fn run()", list(differences(two, one)))
        self.assertIn("+fn run()", list(differences(one, two)))

    def test_exit_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = (Path(tmp) / name for name in ("before.rt", "after.rt"))
            a.write_text("fn first() {}")
            b.write_text("fn second() {}")
            for right, status in [(a, 0), (b, 1), (Path(tmp) / "missing", 2)]:
                result = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("compare.py")),
                                         str(a), str(right)], capture_output=True, timeout=5)
                self.assertEqual(result.returncode, status)


if __name__ == "__main__":
    unittest.main()
