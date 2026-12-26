"""Build the per-user Windows installer from the exact release ZIP."""

import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iscc", default="ISCC.exe", help="Path to the Inno Setup compiler")
    args = parser.parse_args()
    compiler = shutil.which(args.iscc)
    if not compiler:
        parser.error("Install Inno Setup or pass --iscc with the path to ISCC.exe.")
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        parser.error("VERSION must be Major.Minor.Patch.")
    output = ROOT / "dist"
    name = f"Whales-Union-v{version}-windows-x64"
    archive = output / f"{name}.zip"
    if not archive.is_file():
        parser.error(f"Build the portable ZIP first: {archive}")
    original_hash = sha256(archive)
    with tempfile.TemporaryDirectory(dir=ROOT / "build", prefix="setup-") as tmp:
        stage = Path(tmp)
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(stage)
        app = stage / "Whales Union"
        for item in ("Whales Union.exe", "_internal/whales_union/whales_union_api.dll",
                     "_internal/PySide6/plugins/platforms/qwindows.dll",
                     "licenses/Python-LICENSE.txt", "licenses/SymEngine-LICENSE",
                     "licenses/Boost-LICENSE.txt", "graphs.wun", "session-graphs.wun"):
            if not (app / item).is_file():
                parser.error(f"Missing portable file: {item}")
        subprocess.run([compiler, "/Qp", f"/DVersion={version}", f"/DBundle={app}",
                        f"/DDestination={stage}", str(ROOT / "tools" / "windows_setup.iss")],
                       check=True)
        installer = stage / f"{name}-Setup.exe"
        if sha256(archive) != original_hash:
            parser.error("Portable ZIP changed during compilation.")
        checksums = stage / f"{name}-SHA256.txt"
        checksums.write_text(f"{sha256(installer)}  {installer.name}\n{original_hash}  {archive.name}\n",
                             encoding="ascii", newline="\n")
        installer.replace(output / installer.name)
        checksums.replace(output / checksums.name)
        print(output / installer.name)
        print(output / checksums.name)


if __name__ == "__main__":
    main()
