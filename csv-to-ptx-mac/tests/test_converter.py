"""Run against the generated, pinned payload, never an editable pt_api install."""

from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "payload")]

import pt_api
from converter import convert
from generators.pb_notes_ptx_generator import CSV_REQUIRED_COLUMNS, TRACK_BY_CSV_COLUMN


class ConverterTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.folder = Path(self.work.name)

    def csv(self, name="Notes.csv", rows=None):
        target = self.folder / name
        with target.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(CSV_REQUIRED_COLUMNS)
            for row in rows if rows is not None else [("4112", "DIAL", "Note")]:
                tc, category, text = row
                writer.writerow([tc, *["X" if column == category else "" for column in TRACK_BY_CSV_COLUMN], "", text])
        return target

    def test_pinned_payload_matches_service_sources(self):
        self.assertEqual(pt_api.__version__, "1.5.1")
        for name in ("generators/pb_notes_ptx_generator.py", "pb_notes_sync_template.ptx"):
            self.assertEqual((ROOT / "payload" / name).read_bytes(), (ROOT.parent / name).read_bytes())

    def test_all_tracks_timecodes_duration_and_names_survive_reload(self):
        text = 'Été, "à revoir"\nDeuxième ligne'
        rows = [("4112", column, text) for column in TRACK_BY_CSV_COLUMN]
        source = self.csv("Notes été.csv", rows)
        output, report = convert(source)
        session = pt_api.ProToolsSession(str(output))
        groups = session.get_timeline_clip_groups()
        engine = pt_api.TimecodeEngine(session.sample_rate, session.frame_rate_enum)
        self.assertEqual(report["group_count"], 7)
        self.assertEqual({group["track"] for group in groups}, set(TRACK_BY_CSV_COLUMN.values()))
        self.assertEqual({group["group_name"] for group in groups}, {text, *[f"{text} ({n})" for n in range(2, 8)]})
        for group in groups:
            self.assertEqual(group["start_samples"], engine.timecode_to_samples(10, 41, 12, 0))
            self.assertEqual(group["length_samples"], engine.duration_to_samples(0, 0, 2, 0))
        self.assertFalse(list(self.folder.glob(".csv-to-ptx-*")))

    def test_legacy_timecode_preserves_absolute_position(self):
        source = self.csv(rows=[("10:41:12:", "FX", "Note")])
        output, _ = convert(source)
        session = pt_api.ProToolsSession(str(output))
        engine = pt_api.TimecodeEngine(session.sample_rate, session.frame_rate_enum)
        self.assertEqual(session.get_timeline_clip_groups()[0]["start_samples"], engine.timecode_to_samples(10, 41, 12, 0))

    def test_existing_outputs_are_never_overwritten(self):
        source = self.csv()
        (self.folder / "Notes.ptx").write_bytes(b"existing session")
        (self.folder / "Notes_02.ptx").write_bytes(b"another session")
        original_csv = source.read_bytes()
        output, _ = convert(source)
        self.assertEqual(output.name, "Notes_03.ptx")
        self.assertEqual((self.folder / "Notes.ptx").read_bytes(), b"existing session")
        self.assertEqual((self.folder / "Notes_02.ptx").read_bytes(), b"another session")
        self.assertEqual(source.read_bytes(), original_csv)

    def test_concurrent_conversions_choose_distinct_outputs(self):
        source = self.csv()
        with ThreadPoolExecutor(max_workers=2) as executor:
            outputs = [result[0] for result in executor.map(convert, [source, source])]
        self.assertEqual({path.name for path in outputs}, {"Notes.ptx", "Notes_02.ptx"})
        for path in outputs:
            self.assertEqual(len(pt_api.ProToolsSession(str(path)).get_timeline_clip_groups()), 1)

    def test_impossible_timecodes_leave_no_ptx(self):
        for tc in ("10:25:66:", "10:60:00:", "10:00:00:12", "4199", "9:59:59:"):
            with self.subTest(tc=tc):
                source = self.csv(rows=[(tc, "MIX", "Note")])
                with self.assertRaisesRegex(ValueError, "Ligne 2"):
                    convert(source)
                self.assertEqual(list(self.folder.glob("*.ptx")), [])
                self.assertEqual(list(self.folder.glob(".csv-to-ptx-*")), [])

    def test_bad_header_and_empty_csv_leave_no_output(self):
        source = self.folder / "invalid.csv"
        for content in ("", "not,a,compatible,header\n"):
            source.write_text(content, encoding="utf-8")
            with self.assertRaises(ValueError):
                convert(source)
        self.assertEqual(list(self.folder.glob("*.ptx")), [])

    def test_invalid_extension_and_missing_file(self):
        for path in (self.folder / "missing.csv", self.folder / "notes.txt"):
            with self.assertRaises(ValueError):
                convert(path)

    def test_failed_write_cleans_up_staging(self):
        def fail(csv_path, output_path):
            Path(output_path).write_bytes(b"partial output")
            raise OSError("Simulated disk error")
        source = self.csv()
        with patch("generators.pb_notes_ptx_generator.create_pb_notes_ptx", side_effect=fail):
            with self.assertRaises(OSError):
                convert(source)
        self.assertEqual(list(self.folder.glob("*.ptx")), [])
        self.assertEqual(list(self.folder.glob(".csv-to-ptx-*")), [])

    def test_permission_error_does_not_use_another_output_name(self):
        with patch("converter.publish_exclusive", side_effect=PermissionError("Access denied")) as publish:
            with self.assertRaises(PermissionError):
                convert(self.csv())
        self.assertEqual(publish.call_count, 1)
        self.assertFalse(list(self.folder.glob("*.ptx")))


if __name__ == "__main__":
    unittest.main()
