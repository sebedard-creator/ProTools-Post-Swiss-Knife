"""Build a standalone Intel Mac droplet from verified precompiled components.

Adapted from Mimetic's Windows assembler (MIT), Sébastien Bédard, 2026.
The resulting app contains no paths or runtime dependency on Mimetic or PT SK.
"""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import plistlib
import shutil
import stat
import subprocess
import sys
import tarfile
import urllib.request
import uuid
import zipfile

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
APP_NAME = "CSV to PTX"
API_COMMIT = "355420284a383b87c72be0405483b8b56265273e"
API_SHA256 = "6bdc4abba1365c6ed5447e598a2fcc5919b23c49dea6986ec54a09bca818662f"
COMPONENTS = {
    "python-mac.tar.gz": (
        "https://github.com/astral-sh/python-build-standalone/releases/download/20241016/cpython-3.11.10%2B20241016-x86_64-apple-darwin-install_only.tar.gz",
        "1e23ffe5bc473e1323ab8f51464da62d77399afb423babf67f8e13c82b69c674"),
    "rcodesign-win.zip": (
        "https://github.com/indygreg/apple-platform-rs/releases/download/apple-codesign/0.29.0/apple-codesign-0.29.0-x86_64-pc-windows-msvc.zip",
        "54bb500e2da7a8de02fcae0f331d1cac6e6d7173b4281042ff9c528ba3159aaa"),
    "py2app-0.28.8-py2.py3-none-any.whl": (
        "https://pypi.org/pypi/py2app/0.28.8/json",
        "38b80f0c91f8d2dddb6396e6bbff8a84875f073c510f4f1a307e8ae44c7d73d8"),
    "pyobjc_core-10.3.2-cp311-cp311-macosx_10_9_universal2.whl": (
        "https://pypi.org/pypi/pyobjc-core/10.3.2/json",
        "cea5e77659619ad93c782ca07644b6efe7d7ec6f59e46128843a0a87c1af511a"),
    "pyobjc_framework_Cocoa-10.3.2-cp311-cp311-macosx_10_9_universal2.whl": (
        "https://pypi.org/pypi/pyobjc-framework-Cocoa/10.3.2/json",
        "7caaf8b260e81b27b7b787332846f644b9423bfc1536f6ec24edbde59ab77a87"),
}


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*args, **kwargs):
    return subprocess.run([str(arg) for arg in args], check=True, **kwargs)


def prepare_payload(api_repo=None):
    """Snapshot the unchanged web converter, its template and pinned pt_api."""
    payload = ROOT / "payload"
    if api_repo is None:
        api_repo = ROOT / "build/vendor/pt_api"
        if not api_repo.exists():
            api_repo.parent.mkdir(parents=True, exist_ok=True)
            run("git", "clone", "--no-checkout", "https://github.com/sebedard-creator/pt_api.git", api_repo)
    api = subprocess.check_output(["git", "-C", str(api_repo), "show", f"{API_COMMIT}:pt_api.py"])
    if hashlib.sha256(api).hexdigest() != API_SHA256:
        raise ValueError("Le source pt_api 1.5.1 n'a pas l'empreinte attendue.")
    (payload / "generators").mkdir(parents=True, exist_ok=True)
    (payload / "licenses").mkdir(exist_ok=True)
    (payload / "pt_api.py").write_bytes(api)
    (payload / "licenses/pt_api-MIT.txt").write_bytes(subprocess.check_output(
        ["git", "-C", str(api_repo), "show", f"{API_COMMIT}:LICENSE"]))
    (payload / "generators/__init__.py").write_text("", encoding="utf-8")
    originals = {}
    for relative in ("generators/pb_notes_ptx_generator.py", "pb_notes_sync_template.ptx"):
        shutil.copy2(PROJECT / relative, payload / relative)
        originals[relative] = sha(PROJECT / relative)
    shutil.copy2(PROJECT / "LICENSE", payload / "licenses/PT-SK-MIT.txt")
    manifest = {"pt_api_version": "1.5.1", "pt_api_commit": API_COMMIT,
                "pt_api_sha256": API_SHA256, "project_sources": originals}
    (payload / "snapshot.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def fetch_components(cache, reuse_cache):
    cache.mkdir(parents=True, exist_ok=True)
    for name, (url, expected) in COMPONENTS.items():
        destination = cache / name
        if destination.is_file() and sha(destination) == expected:
            continue
        reusable = reuse_cache / name if reuse_cache else None
        if reusable and reusable.is_file() and sha(reusable) == expected:
            shutil.copy2(reusable, destination)
        else:
            if url.endswith("/json"):
                with urllib.request.urlopen(url, timeout=60) as response:
                    metadata = json.load(response)
                entry = next(item for item in metadata["urls"] if item["filename"] == name)
                if entry["digests"]["sha256"] != expected:
                    raise ValueError("Empreinte PyPI inattendue : " + name)
                url = entry["url"]
            print("Téléchargement : " + name, flush=True)
            urllib.request.urlretrieve(url, destination)
        if sha(destination) != expected:
            raise ValueError("Composant corrompu : " + name)


def safe_relative(name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or any(":" in part or "\\" in part for part in path.parts):
        raise ValueError("Chemin d'archive invalide : " + name)
    return path


def copy_runtime(archive_path, resources, modes):
    with tarfile.open(archive_path) as archive:
        for member in archive.getmembers():
            parts = safe_relative(member.name).parts
            if not parts or parts[0] != "python":
                raise ValueError("Préfixe runtime inattendu")
            target = resources.joinpath(*parts[1:])
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if not (member.isfile() or member.issym() or member.islnk()):
                raise ValueError("Type d'entrée runtime inattendu")
            # Trusted aliases are materialized so Windows needs no symlink privilege.
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError("Ressource runtime absente")
            target.parent.mkdir(parents=True, exist_ok=True)
            with stream, target.open("wb") as output:
                shutil.copyfileobj(stream, output)
            modes[target] = member.mode & 0o777


def install_wheel(wheel, site, modes):
    with zipfile.ZipFile(wheel) as archive:
        for member in archive.infolist():
            parts = safe_relative(member.filename).parts
            if member.is_dir() or not parts:
                continue
            if parts[0].endswith(".data"):
                if parts[1] not in ("purelib", "platlib"):
                    continue
                parts = parts[2:]
            target = site.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))
            modes[target] = ((member.external_attr >> 16) & 0o777) or 0o644


def make_icon(resources):
    from PIL import Image, ImageDraw
    icon = Image.new("RGBA", (1024, 1024))
    draw = ImageDraw.Draw(icon)
    draw.rounded_rectangle((48, 48, 976, 976), radius=215, fill="#23253c")
    draw.rounded_rectangle((210, 180, 640, 680), radius=42, fill="#eeeeff")
    for y in (290, 385, 480):
        draw.line((270, y, 550, y), fill="#8b8aa3", width=20)
    draw.rounded_rectangle((340, 570, 855, 805), radius=42, fill="#6f5de7")
    for y, width in ((625, 330), (690, 240), (755, 285)):
        draw.rounded_rectangle((385, y-13, 385+width, y+13), radius=10, fill="#d8f6b0")
    icon.save(resources / "CSVtoPTX.icns", format="ICNS")


def bundle_zip(bundle, output, modes):
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(bundle.rglob("*")):
            name = bundle.name + "/" + path.relative_to(bundle).as_posix()
            info = zipfile.ZipInfo(name + ("/" if path.is_dir() else ""))
            info.create_system = 3
            if path.is_dir():
                info.external_attr = (stat.S_IFDIR | 0o755) << 16 | 0x10
                archive.writestr(info, b"")
            else:
                info.compress_type = zipfile.ZIP_DEFLATED
                mode = modes.get(path, 0o644)
                with path.open("rb") as stream:
                    if stream.read(4) in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
                        mode = 0o755
                info.external_attr = (stat.S_IFREG | mode) << 16
                with path.open("rb") as source, archive.open(info, "w") as target:
                    shutil.copyfileobj(source, target)


def build(args):
    if sys.platform != "win32":
        raise RuntimeError("Cet assembleur utilise rcodesign pour Windows.")
    snapshot = prepare_payload(args.api_repo)
    cache = ROOT / "build/components"
    fetch_components(cache, args.cache_from)
    workspace = ROOT / "build" / ("assembled-" + uuid.uuid4().hex[:10])
    bundle = workspace / f"{APP_NAME}.app"
    contents = bundle / "Contents"
    resources, macos = contents / "Resources", contents / "MacOS"
    resources.mkdir(parents=True)
    macos.mkdir()
    (contents / "Frameworks").mkdir()
    modes = {}
    print("Assemblage du runtime et de Cocoa…", flush=True)
    copy_runtime(cache / "python-mac.tar.gz", resources, modes)
    site = resources / "lib/python3.11/site-packages"
    for wheel in sorted(cache.glob("pyobjc*.whl")):
        install_wheel(wheel, site, modes)
    launcher_wheel = cache / "py2app-0.28.8-py2.py3-none-any.whl"
    with zipfile.ZipFile(launcher_wheel) as archive:
        launcher = macos / APP_NAME
        launcher.write_bytes(archive.read("py2app/apptemplate/prebuilt/main-x86_64"))
        source = resources / "Source/py2app"
        source.mkdir(parents=True)
        (source / "main.c").write_bytes(archive.read("py2app/apptemplate/src/main.c"))
        for name in archive.namelist():
            if ".dist-info/" in name and Path(name).name.lower().startswith(("license", "copying", "metadata")):
                (source / Path(name).name).write_bytes(archive.read(name))
    auxiliary = macos / "python"
    auxiliary.write_text(
        '#!/bin/sh\nTASK_ROOT="$(cd "$(dirname "$0")/../Resources" && pwd)"\n'
        'exec "$TASK_ROOT/bin/python3.11" "$@"\n', encoding="utf-8", newline="\n")
    modes[auxiliary] = modes[launcher] = 0o755
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
    shutil.copytree(ROOT / "app", resources / "app", ignore=ignore)
    shutil.copytree(ROOT / "payload", resources / "payload", ignore=ignore)
    shutil.copy2(ROOT / "app/mac_boot.py", resources / "__boot__.py")
    make_icon(resources)
    info = {
        "CFBundleExecutable": APP_NAME, "CFBundleName": APP_NAME, "CFBundleDisplayName": APP_NAME,
        "CFBundleIdentifier": "com.sebedard.csv-to-ptx", "CFBundlePackageType": "APPL",
        "CFBundleInfoDictionaryVersion": "6.0", "CFBundleShortVersionString": "1.0.0",
        "CFBundleVersion": "100", "CFBundleIconFile": "CSVtoPTX.icns", "LSUIElement": True,
        "LSMinimumSystemVersion": "12.0", "CFBundleDevelopmentRegion": "fr",
        "NSHighResolutionCapable": True, "NSPrincipalClass": "NSApplication",
        "NSHumanReadableCopyright": "© 2026 Sébastien Bédard",
        "PyMainFileNames": ["__boot__"], "PyExecutableName": "python",
        "PyRuntimeLocations": ["@executable_path/../Resources/lib/libpython3.11.dylib"],
        "PyResourcePackages": ["lib/python3.11", "lib/python3.11/lib-dynload",
                               "lib/python3.11/site-packages", "app", "payload"],
        "PyOptions": {"use_pythonpath": False, "optimize": 0},
        "LSEnvironment": {"PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"},
        "CFBundleDocumentTypes": [{"CFBundleTypeName": "Notes Playback CSV", "CFBundleTypeRole": "Viewer",
            "LSHandlerRank": "Alternate", "LSItemContentTypes": ["public.comma-separated-values-text"],
            "CFBundleTypeExtensions": ["csv"]}],
    }
    with (contents / "Info.plist").open("wb") as stream:
        plistlib.dump(info, stream)
    (contents / "PkgInfo").write_bytes(b"APPL????")
    sys.path.insert(0, str(ROOT / "tools"))
    from macho_audit import audit
    from signature_audit import verify
    print("Audit des binaires et signature…", flush=True)
    binaries = audit(bundle)
    signing = cache / "sign-tool"
    signing.mkdir(exist_ok=True)
    with zipfile.ZipFile(cache / "rcodesign-win.zip") as archive:
        for item in archive.infolist():
            safe_relative(item.filename)
        archive.extractall(signing)
    signer = next(signing.rglob("rcodesign.exe"))
    config = workspace / "empty.toml"
    config.write_text("", encoding="utf-8")
    with (workspace / "signing.log").open("w", encoding="utf-8") as log:
        run(signer, "-C", config, "sign", "--binary-identifier", info["CFBundleIdentifier"], bundle,
            stdout=log, stderr=subprocess.STDOUT)
    seal_bytes = (contents / "_CodeSignature/CodeResources").read_bytes()
    info_bytes = (contents / "Info.plist").read_bytes()
    pages = 0
    for binary in binaries:
        main_binary = binary["path"] == f"Contents/MacOS/{APP_NAME}"
        checks = verify(bundle / binary["path"], info=info_bytes if main_binary else None,
                        resources=seal_bytes if main_binary else None)
        pages += sum(check["pages"] for check in checks)
    resource_count = 0
    for relative, item in plistlib.loads(seal_bytes).get("files2", {}).items():
        digest = item.get("hash2") if isinstance(item, dict) else None
        if digest:
            if bytes.fromhex(sha(contents / relative)) != digest:
                raise ValueError("Ressource signée altérée : " + relative)
            resource_count += 1
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    output = dist / "CSV-to-PTX-Mac-Intel.zip"
    if output.exists():
        output.rename(dist / ("CSV-to-PTX-previous-" + uuid.uuid4().hex[:8] + ".zip"))
    print("Archivage…", flush=True)
    bundle_zip(bundle, output, modes)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip():
            raise ValueError("Archive ZIP corrompue")
        for relative in (f"Contents/MacOS/{APP_NAME}", "Contents/MacOS/python",
                         "Contents/Resources/bin/python3.11"):
            if not (archive.getinfo(bundle.name + "/" + relative).external_attr >> 16) & 0o111:
                raise ValueError("Permission d'exécution absente : " + relative)
    report = {"app": str(bundle), "zip": str(output), "version": "1.0.0", "build": "100",
              "target": "Intel macOS 12 Monterey", "python": "3.11.10", "pyobjc": "10.3.2",
              "components": COMPONENTS, "snapshot": snapshot, "signature": "ad hoc rcodesign 0.29.0",
              "binaries_checked": len(binaries), "code_pages_checked": pages,
              "resource_hashes_checked": resource_count, "bytes": output.stat().st_size,
              "sha256": sha(output), "native_mac_validation": "pending; not executable on Windows"}
    (dist / "release.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("zip", "bytes", "sha256", "binaries_checked")}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-repo", type=Path, help="Read-only local pt_api Git object source")
    parser.add_argument("--cache-from", type=Path, help="Optional read-only Mimetic cross-components cache")
    parser.add_argument("--snapshot-only", action="store_true")
    options = parser.parse_args()
    if options.snapshot_only:
        print(json.dumps(prepare_payload(options.api_repo), indent=2))
    else:
        build(options)
