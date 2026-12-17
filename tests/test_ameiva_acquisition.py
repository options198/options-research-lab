import io,tempfile,unittest,zipfile
from pathlib import Path
from ameiva_acquisition import acquire

class AcquisitionTests(unittest.TestCase):
    def sample(self):
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as z:
            z.writestr("day_by_date/manifest.json","{}")
        return out.getvalue()
    def test_archive_hash_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/"sample.zip"
            body=self.sample()
            r=acquire(dest,opener=lambda *a,**k:io.BytesIO(body))
            self.assertEqual(dest.read_bytes(),body)
            self.assertFalse(r["independent_validation"])
            with self.assertRaises(FileExistsError):acquire(dest)
    def test_html_not_published(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/"sample.zip"
            with self.assertRaises(ValueError):
                acquire(dest,opener=lambda *a,**k:io.BytesIO(b"access denied"))
            self.assertFalse(dest.exists())
