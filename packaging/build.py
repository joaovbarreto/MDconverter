"""Gera o executavel com PyInstaller: dist/ALLtoMD.exe no Windows (dist/ALLtoMD no Linux/macOS).

    python -m pip install -r requirements.txt pyinstaller
    python packaging/build.py

Precisa rodar no mesmo sistema operacional do executavel desejado.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdconverter import __version__  # noqa: E402


def write_version_file(path: Path) -> None:
    nums = tuple((list(map(int, __version__.split("."))) + [0, 0, 0])[:4])
    path.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041604B0', [
      StringStruct('CompanyName', 'ALLtoMD'),
      StringStruct('FileDescription', 'ALLtoMD - converte documentos em Markdown para LLMs'),
      StringStruct('FileVersion', '{__version__}'),
      StringStruct('InternalName', 'ALLtoMD'),
      StringStruct('LegalCopyright', 'Licença AGPL-3.0-or-later'),
      StringStruct('OriginalFilename', 'ALLtoMD.exe'),
      StringStruct('ProductName', 'ALLtoMD'),
      StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [0x0416, 1200])])
  ]
)
""", encoding="utf-8")


def main() -> None:
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    version_file = build / "version_info.txt"
    write_version_file(version_file)
    args = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed", "--noupx",
        "--name", "ALLtoMD",
        "--icon", str(ROOT / "packaging" / "alltomd.ico"),
        "--version-file", str(version_file),
        "--paths", str(ROOT),
        "--collect-data", "pptx",
        "--add-data", f"{ROOT / 'mdconverter' / 'tessdata'}{os.pathsep}mdconverter/tessdata",  # modelo do OCR
        "--add-data", f"{ROOT / 'mdconverter' / 'assets'}{os.pathsep}mdconverter/assets",  # icone da bandeja
        "--hidden-import", "pystray._win32",
        "--collect-submodules", "send2trash",
        "--exclude-module", "numpy",
        "--exclude-module", "pytest",
        "--exclude-module", "docx",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(build / "pyinstaller"),
        "--specpath", str(build),
        str(ROOT / "packaging" / "launcher.py"),
    ]
    subprocess.run(args, check=True)
    exe = ROOT / "dist" / ("ALLtoMD.exe" if sys.platform == "win32" else "ALLtoMD")
    print(f"\nPronto: {exe} ({exe.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
