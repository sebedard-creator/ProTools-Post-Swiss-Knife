"""Bootstrap for Mimetic-style precompiled py2app/CPython bundles."""

import logging
import os
from pathlib import Path
import subprocess
import sys
import traceback

resources = Path(os.environ["RESOURCEPATH"])
sys.path[:] = [
    str(resources / "app"), str(resources / "payload"),
    str(resources / "lib/python3.11/site-packages"),
    str(resources / "lib/python3.11"),
    str(resources / "lib/python3.11/lib-dynload"), str(resources),
]
sys.executable = str(resources / "bin/python3.11")
sys.dont_write_bytecode = True
os.environ.update(PYTHONHOME=str(resources), PYTHONNOUSERSITE="1",
                  PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")

try:
    logs = Path.home() / "Library/Logs/CSV to PTX"
    logs.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = (logs / "app.log").open("a", encoding="utf-8", buffering=1)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    from cocoa_app import main
    main()
except BaseException:
    traceback.print_exc()
    subprocess.run([
        "/usr/bin/osascript", "-e",
        'display alert "CSV to PTX ne peut pas démarrer" '
        'message "Consulte ~/Library/Logs/CSV to PTX/app.log."',
    ], check=False)
