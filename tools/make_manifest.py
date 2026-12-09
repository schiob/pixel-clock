#!/usr/bin/env python3
"""
Genera manifest.json con los archivos que la placa descarga por OTA.
Toma los archivos versionados en git, menos los del cargador (que solo se
cambian por USB) y los que no hacen falta en la placa.
"""
import hashlib
import json
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Archivos del cargador: si uno de estos se rompe, ya no puedes arreglarlo
# por OTA. Quítalos de aquí solo si sabes lo que haces.
CORE = {"boot.py", "code.py", "ota.py", "mqtt_manager.py", "settings.toml"}
EXCLUDE = CORE | {"manifest.json", "code_original.py", ".gitignore", "README.md", "secrets.py.example"}
EXCLUDE_DIRS = ("tools/", ".github/", "src/", "streamdeck/")  # src/ se compila a .mpy


def main():
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.split()
    files = {}
    for path in sorted(tracked):
        if path in EXCLUDE or path.startswith(EXCLUDE_DIRS):
            continue
        data = (ROOT / path).read_bytes()
        files[path] = {"v": hashlib.sha1(data).hexdigest()[:12], "size": len(data)}
    (ROOT / "manifest.json").write_text(json.dumps({"files": files}, indent=1) + "\n")
    print("manifest.json: %d archivos" % len(files))
    for path, meta in files.items():
        print("  %-24s %7d B  %s" % (path, meta["size"], meta["v"]))


if __name__ == "__main__":
    main()
