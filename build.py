"""Build an installable Pixelorama extension using Godot's resource exporter."""

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("zip", "pck"), default="zip")
    args = parser.parse_args()

    manifests = list((ROOT / "src" / "Extensions").glob("*/extension.json"))
    if len(manifests) != 1:
        raise SystemExit("Expected one src/Extensions/<plugin ID>/extension.json.")
    manifest = manifests[0]
    plugin_id = manifest.parent.name
    config = json.loads(manifest.read_text(encoding="utf-8-sig"))
    if config.get("name") != plugin_id:
        raise SystemExit(f'Set "name" in {manifest.name} to the folder name "{plugin_id}".')

    godot = shutil.which(os.environ.get("GODOT") or "godot")
    if godot is None:
        raise SystemExit("Add Godot 4.7.1 to PATH or set GODOT to its executable path.")
    command = [godot, "--headless", "--path", str(ROOT)]
    subprocess.run([*command, "--import"], check=True)

    destination = ROOT / "dist" / f"{plugin_id}.{args.format}"
    destination.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temporary:
        archive = Path(temporary) / destination.name
        subprocess.run([*command, "--export-pack", "Pixelorama", str(archive)], check=True)
        if args.format == "zip":
            with ZipFile(archive) as package:
                manifest_path = manifest.relative_to(ROOT)
                files = set(package.namelist())
                if manifest_path.as_posix() not in files:
                    raise SystemExit(f"Godot export is missing {manifest_path}.")
                for node in config.get("nodes", []):
                    scene = (manifest_path.parent / node).as_posix()
                    if scene not in files and f"{scene}.remap" not in files:
                        raise SystemExit(f"Godot export is missing the startup scene {scene}.")
        archive.replace(destination)
    print(f"Built {destination}")


if __name__ == "__main__":
    main()
