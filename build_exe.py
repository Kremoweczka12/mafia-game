"""Buduje dist/MafiaGame.exe. Uruchamiać na Windows (patrz README.md)."""

import shutil
import subprocess
import sys

import start

ROOT = start.ROOT


def main():
    if not start.WINDOWS:
        sys.exit("Plik .exe można zbudować tylko na Windows.")
    images = ROOT / "build" / "resources"
    shutil.rmtree(images, ignore_errors=True)
    (images / "portraits").mkdir(parents=True)
    for path in (ROOT / "resources").rglob("*"):
        if path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
            shutil.copy(path, images / path.relative_to(ROOT / "resources"))
    tunnel = start.cloudflared()  # pobiera, jeśli trzeba
    data = [
        (ROOT / "static", "static"),
        (images, "resources"),
        (ROOT / "icon.png", "."),
        (ROOT / "icon.ico", "."),
    ]
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onefile", "--windowed", "--name", "MafiaGame",
        "--icon", str(ROOT / "icon.ico"),
        "--add-binary", f"{tunnel};.",
        "--collect-submodules", "uvicorn",
        "--collect-submodules", "websockets",
        "--hidden-import", "server",
    ]
    for source, target in data:
        command += ["--add-data", f"{source};{target}"]
    subprocess.run(command + [str(ROOT / "gui.py")], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
