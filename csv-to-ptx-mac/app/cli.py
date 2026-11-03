"""CLI and offline self-test, also usable with the embedded Mac runtime."""

import argparse
import csv
import json
from pathlib import Path
import sys
import tempfile

APP = Path(__file__).resolve().parent
sys.path[:0] = [str(APP), str(APP.parent / "payload")]

from converter import convert


def self_test():
    import pt_api
    from generators.pb_notes_ptx_generator import CSV_REQUIRED_COLUMNS

    if pt_api.__version__ != "1.5.1":
        raise RuntimeError("L'autotest doit utiliser le pt_api 1.5.1 embarqué.")
    with tempfile.TemporaryDirectory(prefix="csv-to-ptx-selftest-") as work:
        source = Path(work) / "Notes été.csv"
        with source.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(CSV_REQUIRED_COLUMNS)
            writer.writerow(["4112", "", "X", "", "", "", "", "", "", 'Réplique, "à revoir"'])
            writer.writerow(["10:41:13:", "", "", "X", "", "", "", "", "", 'Réplique, "à revoir"'])
        first, report = convert(source)
        original = first.read_bytes()
        second, _ = convert(source)
        assert first.name == "Notes été.ptx" and second.name == "Notes été_02.ptx"
        assert first.read_bytes() == original and len(original) > 0
        assert report["group_count"] == 2
        assert report["track_names"] == ["DIAL", "SFX"]
        print(json.dumps({"ok": True, "pt_api": pt_api.__version__, **report}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description="CSV to PTX - conversion locale")
    parser.add_argument("files", nargs="*")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not args.files:
        parser.error("Indiquez un CSV ou --self-test.")
    failed = False
    for filename in args.files:
        try:
            output, report = convert(filename)
            print(json.dumps({"output": str(output), **report}, ensure_ascii=False))
        except Exception as error:
            failed = True
            print(f"{filename} : {error}", file=sys.stderr)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
