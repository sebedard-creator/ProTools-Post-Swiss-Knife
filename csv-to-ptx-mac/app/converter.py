"""Offline CSV conversion and atomic, no-overwrite PTX publication."""

import ctypes
import os
from pathlib import Path
import sys
import tempfile


def publish_exclusive(source, target):
    """Publish a complete file, including on macOS network volumes."""
    if sys.platform == "darwin":
        rename = ctypes.CDLL(None, use_errno=True).renamex_np
        rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        rename.restype = ctypes.c_int
        if rename(os.fsencode(source), os.fsencode(target), 0x00000004) != 0:
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code), str(target))
    else:
        os.link(source, target)


def convert(csv_path):
    """Produce a PTX beside its CSV; return its path and the generator report."""
    from generators.pb_notes_ptx_generator import create_pb_notes_ptx

    source = Path(csv_path).expanduser().absolute()
    if source.suffix.lower() != ".csv":
        raise ValueError("Déposez un fichier .csv compatible avec Playback Notes Sync.")
    if not source.is_file():
        raise ValueError(f"Le fichier CSV est introuvable : {source.name}")

    # Stage on the same volume. An invalid CSV never leaves a partial PTX.
    with tempfile.TemporaryDirectory(prefix=".csv-to-ptx-", dir=source.parent) as work:
        staged = Path(work) / "session.ptx"
        report = create_pb_notes_ptx(source, staged)
        for index in range(1, 10000):
            suffix = "" if index == 1 else f"_{index:02d}"
            target = source.with_name(f"{source.stem}{suffix}.ptx")
            try:
                publish_exclusive(staged, target)
                return target, report
            except FileExistsError:
                continue
        raise ValueError("Trop de PTX du même nom existent dans ce dossier.")
