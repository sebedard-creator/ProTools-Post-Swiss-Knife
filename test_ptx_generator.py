"""Verify Excel marker names and native comments after a PTX export/reload."""

from io import BytesIO
from pathlib import Path
import tempfile
import unittest

from openpyxl import Workbook
from pt_api import ProToolsSession

from app import app


class ExcelMarkerExportTests(unittest.TestCase):
    def test_comments_survive_web_export_and_ptx_reload(self):
        text = 'Été, "à revoir"\nDeuxième ligne 🎬'
        long_text = text * 12
        rows = [
            ("01:02:03:04", text, "Vérifier le mix"),
            ("01;02;04;05", "", text),
            ("01:02:05:06", long_text, "Fin du commentaire"),
            ("01:02:06:07", "", ""),
        ]
        expected_comments = [
            f"{text} - Note: Vérifier le mix",
            text,
            f"{long_text} - Note: Fin du commentaire",
            "",
        ]
        workbook = Workbook()
        workbook.active.append(["TC IN", "Description", "Notes particulières"])
        for row in rows:
            workbook.active.append(row)
        source = BytesIO()
        workbook.save(source)
        workbook.close()
        source.seek(0)

        template = Path(__file__).resolve().parent / "template_markers.ptx"
        original_template = template.read_bytes()
        with app.test_client() as client:
            response = client.post(
                "/xls-to-ptx",
                data={"file": (source, "Notes.xlsx")},
                content_type="multipart/form-data",
            )
        self.assertEqual(response.status_code, 200)
        self.assertIn("MARKERS_Notes.ptx", response.headers["Content-Disposition"])

        with tempfile.TemporaryDirectory() as folder:
            exported = Path(folder) / "markers.ptx"
            exported.write_bytes(response.data)
            session = ProToolsSession(str(exported))
            markers = session.get_markers(include_comments=True)
            self.assertEqual(len(markers), len(rows))
            for marker, row, comment in zip(markers, rows, expected_comments):
                with self.subTest(timecode=row[0]):
                    self.assertEqual(marker["name"], comment[:250] or "Marker")
                    self.assertEqual(marker["comment"], comment)
                    self.assertEqual(marker["timecode"], row[0].replace(";", ":"))
        self.assertEqual(template.read_bytes(), original_template)


if __name__ == "__main__":
    unittest.main()
