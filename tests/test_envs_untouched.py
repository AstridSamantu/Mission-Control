"""Member A: the board must not change any environment's scripts.

Every file of the hand-over pack in data/pack/ must be byte-identical to the
original archive data/handover/T11_Mission_Control_student.zip. Files the
environments write themselves when they run (build/, results/, out/) are not
part of the pack and are ignored.
"""
import unittest
import zipfile

from helpers import ROOT

PACK = ROOT / "data" / "pack"
ZIP = ROOT / "data" / "handover" / "T11_Mission_Control_student.zip"
GENERATED = ("build", "results", "out", "__pycache__")


class Untouched(unittest.TestCase):
    def test_every_pack_file_is_unchanged(self):
        with zipfile.ZipFile(ZIP) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            self.assertGreater(len(names), 20)
            for n in names:
                with self.subTest(file=n):
                    self.assertEqual((PACK / n).read_bytes(), z.read(n), f"{n} differs from the hand-over pack")
        on_disk = {str(p.relative_to(PACK)) for p in PACK.rglob("*") if p.is_file()
                   and not any(part in GENERATED for part in p.relative_to(PACK).parts)}
        self.assertEqual(on_disk, set(names), "files were added to or removed from the pack")


if __name__ == "__main__":
    unittest.main()
