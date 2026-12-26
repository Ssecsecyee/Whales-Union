"""Build a portable Windows x64 Whales Union bundle."""

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
from importlib.metadata import distribution
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NAME = "Whales Union"


def version_resource(version: str) -> str:
    numbers = (*map(int, version.split(".")), 0)
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers},
                    mask=63, flags=0, OS=262148, fileType=1, subtype=0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('FileDescription', '{NAME}'),
    StringStruct('FileVersion', '{version}'),
    StringStruct('ProductName', '{NAME}'),
    StringStruct('ProductVersion', '{version}'),
    StringStruct('OriginalFilename', '{NAME}.exe')
  ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)"""


def copy_notices(destination: Path, native_notices: dict[str, Path]):
    destination.mkdir(parents=True, exist_ok=True)
    for name, path in native_notices.items():
        shutil.copyfile(path, destination / name)

    packages = (
        "PySide6-Essentials", "shiboken6", "matplotlib", "numpy", "pyinstaller",
        "contourpy", "cycler", "fonttools", "kiwisolver", "packaging",
        "pillow", "pyparsing", "python-dateutil", "tzdata",
    )
    for name in packages:
        package = distribution(name)
        for entry in package.files or ():
            if not any(part.lower().startswith(("license", "copying", "notice")) for part in entry.parts):
                continue
            source = package.locate_file(entry)
            if source.is_file():
                target = destination / name / entry
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dll", type=Path, required=True)
    parser.add_argument("--symengine-license", type=Path, required=True)
    parser.add_argument("--boost-license", type=Path, required=True)
    parser.add_argument("--python-license", type=Path, default=Path(sys.base_prefix) / "LICENSE.txt")
    args = parser.parse_args()
    if sys.platform != "win32" or platform.machine().upper() not in ("AMD64", "X86_64"):
        parser.error("Run the build with x64 Python on Windows.")
    notices = {
        "SymEngine-LICENSE": args.symengine_license,
        "Boost-LICENSE.txt": args.boost_license,
        "Python-LICENSE.txt": args.python_license,
    }
    for path in (args.dll, *notices.values()):
        if not path.is_file():
            parser.error(f"File not found: {path}")
    if args.dll.name.lower() != "whales_union_api.dll":
        parser.error("Provide the Release whales_union_api.dll.")

    assets = ROOT / "ui" / "assets"
    icon = assets / "icons" / "whales-union.ico"
    if not icon.is_file():
        parser.error(f"File not found: {icon}")

    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        parser.error("VERSION must be Major.Minor.Patch.")

    work = ROOT / "build" / "windows-package"
    output = ROOT / "dist" / f"Whales-Union-v{version}-windows-x64"
    work.mkdir(parents=True, exist_ok=True)
    resource = work / "version.txt"
    resource.write_text(version_resource(version), encoding="utf-8")
    # PyInstaller resolves binary dependencies through PATH. An inherited Conda
    # path can substitute its ICU for the Windows ICU expected by the Qt wheel.
    environment = os.environ.copy()
    windows = Path(os.environ["SystemRoot"])
    environment["PATH"] = os.pathsep.join(map(str, (
        Path(sys.executable).parent, Path(sys.base_prefix), windows / "System32", windows,
    )))
    subprocess.run(
        [
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir",
            "--windowed", "--noupx", "--name", NAME,
            "--workpath", str(work / "work"), "--specpath", str(work),
            "--distpath", str(output), "--version-file", str(resource),
            "--icon", str(icon),
            "--additional-hooks-dir", str(ROOT / "tools" / "pyinstaller_hooks"),
            "--exclude-module", "tkinter",
            "--paths", str(ROOT / "bindings" / "python"),
            "--add-binary", f"{args.dll.resolve()}:whales_union",
            "--add-data", f"{assets}:assets",
            str(ROOT / "ui" / "main.py"),
        ],
        cwd=ROOT,
        check=True,
        env=environment,
    )
    app = output / NAME
    if any(app.rglob("icuuc.dll")):
        parser.error("Unexpected private ICU DLL. Qt requires the Windows ICU provider.")
    copy_notices(app / "licenses", notices)
    for example in sorted((ROOT / "ui" / "examples").glob("*.wun")):
        if example.is_file():
            shutil.copyfile(example, app / example.name)
    archive = shutil.make_archive(str(output), "zip", root_dir=output, base_dir=NAME)
    print(f"App: {app / (NAME + '.exe')}", flush=True)
    print(f"Archive: {archive}", flush=True)


if __name__ == "__main__":
    main()
