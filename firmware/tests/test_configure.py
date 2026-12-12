"""Exercise the per-board commissioning catalog format."""

import tempfile
import unittest
from pathlib import Path

from firmware.tools.configure import render

HEADER = "uid,ticket,person,order,start,until\n"
ROW = "01020304,WO1-00000000000000000000000000000001,101,901,1800000000,1800000300\n"


class PolicyTest(unittest.TestCase):
    """Policy generation defaults to locked outputs and silent RF."""

    def test_render(self) -> None:
        """Keep reader values out of the header and reject conflicting identities."""
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / "policy.csv"
            source.write_text(HEADER + ROW, encoding="ascii")
            out = render(source, "1", "2", False, False)
            self.assertIn("allowContacts = false", out)
            self.assertIn("allowRadio = false", out)
            self.assertNotIn("01020304", out)
            self.assertNotIn("WO1-", out)
            self.assertIn("9f64a747", out)
            for key in ("0", "26", "01", "2h"):
                with self.assertRaises(ValueError):
                    render(source, key, "1", False, False)
            for row in (
                ROW.replace("101", "102"),
                ROW.replace("901", "902"),
                ROW.replace("01020304", "01020305"),
                ROW.replace("WO1-", "wo1-"),
                ROW.replace("1800000300", "1799999999"),
            ):
                source.write_text(HEADER + ROW + row, encoding="ascii")
                with self.assertRaises(ValueError):
                    render(source, "1", "1", False, False)
